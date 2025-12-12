from uuid import UUID
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.core.database import get_db
from app.core.security import get_current_user
from app.core.logging import get_logger
from app.models.user import User
from app.models.note import Note
from app.models.chat_history import ChatHistory
from app.services.openai_service import openai_service
from app.services.pinecone_service import pinecone_service
from app.services.neo4j_service import neo4j_service
from app.services.file_service import file_service
from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    HandwritingChatResponse,
    ChatHistoryItem,
    SourceItem,
    QuestionBounds
)

router = APIRouter(prefix="/chat", tags=["chat"])
logger = get_logger(__name__)


@router.post("", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    logger.info(f"[CHAT] RAG 채팅 시작 - user_id: {current_user.id}")
    logger.info(f"[CHAT] 질문: {request.message}")

    logger.info(f"[CHAT] 개념 추출 시작")
    concepts = await openai_service.extract_concepts(request.message)
    logger.info(f"[CHAT] 추출된 개념: {concepts}")

    logger.info(f"[CHAT] Neo4j 관련 개념 확장 시작")
    expanded_concepts = await neo4j_service.get_related_concepts(
        user_id=current_user.id,
        concepts=concepts,
        depth=2
    )
    logger.info(f"[CHAT] 확장된 개념: {expanded_concepts}")

    all_concepts = list(set(concepts + expanded_concepts))
    logger.debug(f"[CHAT] 전체 개념 목록: {all_concepts}")

    logger.info(f"[CHAT] Pinecone 유사도 검색 시작")
    search_results = await pinecone_service.search_similar(
        user_id=current_user.id,
        query=request.message,
        concepts=all_concepts if all_concepts else None,
        top_k=5
    )
    logger.info(f"[CHAT] 검색 결과: {len(search_results)}개 노트")
    for r in search_results:
        logger.debug(f"[CHAT]   - note_id: {r['note_id']}, score: {r['score']:.4f}")

    note_ids = list(set([r["note_id"] for r in search_results]))
    result = await db.execute(
        select(Note).where(Note.id.in_([UUID(nid) for nid in note_ids]))
    )
    notes = {str(note.id): note for note in result.scalars().all()}

    context_parts = []
    sources = []
    for note_id in note_ids:
        note = notes.get(note_id)
        if note:
            context_parts.append(f"[노트 {note_id[:8]}]\n{note.description}")
            sources.append(SourceItem(note_id=UUID(note_id), description=note.description))

    context = "\n\n".join(context_parts)
    logger.debug(f"[CHAT] 컨텍스트 길이: {len(context)} chars")

    logger.info(f"[CHAT] GPT-4o RAG 답변 생성 시작")
    answer = await openai_service.generate_rag_answer(context, request.message)
    logger.info(f"[CHAT] 답변 생성 완료 - length: {len(answer)} chars")
    logger.debug(f"[CHAT] 답변: {answer[:200]}...")

    chat_history = ChatHistory(
        user_id=current_user.id,
        question=request.message,
        answer=answer,
        sources=[{"note_id": str(s.note_id), "description": s.description} for s in sources]
    )
    db.add(chat_history)
    await db.commit()
    logger.debug(f"[CHAT] 채팅 기록 저장 완료")

    logger.info(f"[CHAT] RAG 채팅 완료 - sources: {len(sources)}개")
    return ChatResponse(answer=answer, sources=sources)


@router.post("/handwriting", response_model=HandwritingChatResponse)
async def chat_handwriting(
    note_id: str = Form(...),
    canvas_image: UploadFile = File(...),
    question_bounds_x: float = Form(...),
    question_bounds_y: float = Form(...),
    question_bounds_width: float = Form(...),
    question_bounds_height: float = Form(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    logger.info(f"[HANDWRITING] 손글씨 채팅 시작 - user_id: {current_user.id}, note_id: {note_id}")

    bounds = QuestionBounds(
        x=question_bounds_x,
        y=question_bounds_y,
        width=question_bounds_width,
        height=question_bounds_height
    )
    logger.debug(f"[HANDWRITING] 질문 영역: x={bounds.x}, y={bounds.y}, w={bounds.width}, h={bounds.height}")

    image_path = await file_service.save_file(canvas_image, current_user.id, "canvas")
    logger.info(f"[HANDWRITING] 캔버스 이미지 저장 - path: {image_path}")

    logger.info(f"[HANDWRITING] GPT-4o 손글씨 해석 시작")
    interpretation = await openai_service.interpret_handwriting_question(
        image_path=image_path,
        bounds=bounds.model_dump()
    )
    logger.info(f"[HANDWRITING] 손글씨 해석 완료")
    logger.debug(f"[HANDWRITING] 해석 결과: {interpretation}")

    question_text = interpretation.get("question_text", "")
    logger.info(f"[HANDWRITING] 해석된 질문: {question_text}")

    result = await db.execute(
        select(Note).where(Note.id == UUID(note_id), Note.user_id == current_user.id)
    )
    note = result.scalar_one_or_none()

    note_context = ""
    if note:
        note_context = f"[현재 노트]\n{note.description}\n\n"
        logger.debug(f"[HANDWRITING] 현재 노트 컨텍스트 추가")

    logger.info(f"[HANDWRITING] 개념 추출 시작")
    concepts = await openai_service.extract_concepts(question_text)
    logger.info(f"[HANDWRITING] 추출된 개념: {concepts}")

    expanded_concepts = await neo4j_service.get_related_concepts(
        user_id=current_user.id,
        concepts=concepts,
        depth=2
    )
    logger.info(f"[HANDWRITING] 확장된 개념: {expanded_concepts}")

    all_concepts = list(set(concepts + expanded_concepts))

    logger.info(f"[HANDWRITING] Pinecone 유사도 검색 시작")
    search_results = await pinecone_service.search_similar(
        user_id=current_user.id,
        query=question_text,
        concepts=all_concepts if all_concepts else None,
        top_k=5
    )
    logger.info(f"[HANDWRITING] 검색 결과: {len(search_results)}개 노트")

    note_ids = list(set([r["note_id"] for r in search_results if r["note_id"] != note_id]))
    related_notes = []
    if note_ids:
        result = await db.execute(
            select(Note).where(Note.id.in_([UUID(nid) for nid in note_ids]))
        )
        related_notes = result.scalars().all()
    logger.debug(f"[HANDWRITING] 관련 노트: {len(related_notes)}개")

    context_parts = [note_context] if note_context else []
    sources = []

    if note:
        sources.append(SourceItem(note_id=note.id, description=note.description))

    for related_note in related_notes:
        context_parts.append(f"[관련 노트]\n{related_note.description}")
        sources.append(SourceItem(note_id=related_note.id, description=related_note.description))

    context = "\n\n".join(context_parts)

    logger.info(f"[HANDWRITING] GPT-4o RAG 답변 생성 시작")
    answer = await openai_service.generate_rag_answer(context, question_text)
    logger.info(f"[HANDWRITING] 답변 생성 완료 - length: {len(answer)} chars")

    chat_history = ChatHistory(
        user_id=current_user.id,
        note_id=UUID(note_id) if note else None,
        question=question_text,
        answer=answer,
        sources=[{"note_id": str(s.note_id), "description": s.description} for s in sources]
    )
    db.add(chat_history)
    await db.commit()

    await file_service.delete_file(image_path)
    logger.debug(f"[HANDWRITING] 임시 이미지 삭제")

    logger.info(f"[HANDWRITING] 손글씨 채팅 완료")
    return HandwritingChatResponse(
        question_text=question_text,
        answer=answer,
        sources=sources
    )


@router.get("/history", response_model=List[ChatHistoryItem])
async def get_chat_history(
    limit: int = 20,
    offset: int = 0,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    logger.info(f"[CHAT_HISTORY] 채팅 기록 조회 - user_id: {current_user.id}, limit: {limit}, offset: {offset}")

    result = await db.execute(
        select(ChatHistory)
        .where(ChatHistory.user_id == current_user.id)
        .order_by(ChatHistory.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    history = result.scalars().all()

    logger.info(f"[CHAT_HISTORY] 조회 완료 - count: {len(history)}")
    return [ChatHistoryItem.model_validate(item) for item in history]
