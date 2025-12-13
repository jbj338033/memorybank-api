from uuid import UUID
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.core.security import get_current_user
from app.core.logging import get_logger
from app.models.user import User
from app.models.note import Note
from app.services.file_service import file_service
from app.services.openai_service import openai_service
from app.services.pinecone_service import pinecone_service
from app.services.neo4j_service import neo4j_service
from app.schemas.note import (
    NoteResponse,
    NoteListItem,
    NoteCreateRequest,
    NoteCreateResponse,
    NoteUpdateRequest,
    DeleteResponse,
)

router = APIRouter(prefix="/notes", tags=["notes"])
logger = get_logger(__name__)


def _build_response(note: Note) -> dict:
    """Note 객체를 응답 딕셔너리로 변환"""
    return {
        "id": note.id,
        "drawing_data": note.drawing_data,
        "pdf_url": f"/files/{note.pdf_file}" if note.pdf_file else None,
        "thumbnail_url": f"/files/{note.thumbnail}" if note.thumbnail else None,
        "description": note.description,
        "concepts": note.concepts,
        "relations": note.relations,
        "created_at": note.created_at,
        "updated_at": note.updated_at,
    }


# ============================================================
# CREATE
# ============================================================

@router.post("", response_model=NoteCreateResponse, status_code=status.HTTP_201_CREATED)
async def create_note(
    request: NoteCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    새 노트 생성

    Request Body:
    - drawing_data: Base64 인코딩된 PKDrawing.dataRepresentation()
    - thumbnail: Base64 인코딩된 PNG 이미지

    Process:
    1. 파일 저장 (drawing + thumbnail)
    2. GPT-4o Vision으로 분석
    3. PostgreSQL 저장
    4. Pinecone 임베딩 저장
    5. Neo4j 개념/관계 저장
    """
    logger.info(f"[NOTE:CREATE] 시작 - user_id: {current_user.id}")

    # 1. 파일 저장
    pdf_path = None
    if request.pdf_file:
        pdf_path = await file_service.save_base64(
            request.pdf_file, current_user.id, "pdf", ".pdf"
        )
        logger.debug(f"[NOTE:CREATE] PDF 저장 완료: {pdf_path}")

    thumbnail_path = await file_service.save_base64(
        request.thumbnail, current_user.id, "thumbnail", ".png"
    )
    logger.debug(f"[NOTE:CREATE] thumbnail 저장 완료: {thumbnail_path}")

    # 2. GPT-4o Vision 분석
    logger.info("[NOTE:CREATE] GPT-4o 분석 시작")
    analysis = await openai_service.analyze_note(thumbnail_path)
    logger.info("[NOTE:CREATE] GPT-4o 분석 완료")
    logger.debug(f"[NOTE:CREATE] 분석 결과 - concepts: {[c['name'] for c in analysis.get('concepts', [])]}")

    # 3. PostgreSQL 저장
    note = Note(
        user_id=current_user.id,
        drawing_data=request.drawing_data,  # 벡터 문자열 저장
        pdf_file=pdf_path,
        thumbnail=thumbnail_path,
        description=analysis.get("description"),
        concepts=analysis.get("concepts"),
        relations=analysis.get("relations")
    )
    db.add(note)
    await db.commit()
    await db.refresh(note)
    logger.info(f"[NOTE:CREATE] DB 저장 완료 - note_id: {note.id}")

    # 4. Pinecone 임베딩 저장
    concept_names = [c["name"] for c in analysis.get("concepts", [])]
    await pinecone_service.upsert_note(
        note_id=note.id,
        user_id=current_user.id,
        description=analysis.get("description", ""),
        concepts=concept_names,
        created_at=note.created_at.isoformat()
    )
    logger.info("[NOTE:CREATE] Pinecone 저장 완료")

    # 5. Neo4j 그래프 저장
    await neo4j_service.create_note_with_concepts(
        note_id=note.id,
        user_id=current_user.id,
        concepts=analysis.get("concepts", []),
        relations=analysis.get("relations", [])
    )
    logger.info("[NOTE:CREATE] Neo4j 저장 완료")

    logger.info(f"[NOTE:CREATE] 완료 - note_id: {note.id}")
    return NoteCreateResponse(**_build_response(note))


# ============================================================
# READ
# ============================================================

@router.get("", response_model=List[NoteListItem])
async def list_notes(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """사용자의 노트 목록 조회"""
    logger.info(f"[NOTE:LIST] user_id: {current_user.id}")

    result = await db.execute(
        select(Note)
        .where(Note.user_id == current_user.id)
        .order_by(Note.created_at.desc())
    )
    notes = result.scalars().all()

    logger.info(f"[NOTE:LIST] 조회 완료 - count: {len(notes)}")

    return [
        NoteListItem(
            id=note.id,
            thumbnail_url=f"/files/{note.thumbnail}" if note.thumbnail else None,
            description=note.description,
            concepts=note.concepts,
            created_at=note.created_at,
        )
        for note in notes
    ]


@router.get("/{note_id}", response_model=NoteResponse)
async def get_note(
    note_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """노트 상세 조회"""
    logger.info(f"[NOTE:GET] note_id: {note_id}, user_id: {current_user.id}")

    result = await db.execute(
        select(Note)
        .where(Note.id == note_id, Note.user_id == current_user.id)
    )
    note = result.scalar_one_or_none()

    if not note:
        logger.warning(f"[NOTE:GET] 노트 없음 - note_id: {note_id}")
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found")

    logger.info(f"[NOTE:GET] 조회 완료 - note_id: {note_id}")
    return NoteResponse(**_build_response(note))


@router.get("/{note_id}/pdf")
async def get_pdf(
    note_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    PDF 파일 다운로드
    """
    logger.info(f"[NOTE:PDF] note_id: {note_id}, user_id: {current_user.id}")

    result = await db.execute(
        select(Note)
        .where(Note.id == note_id, Note.user_id == current_user.id)
    )
    note = result.scalar_one_or_none()

    if not note:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found")

    if not note.pdf_file:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PDF file not found")

    pdf_bytes = await file_service.read_file(note.pdf_file)

    logger.info(f"[NOTE:PDF] 반환 - size: {len(pdf_bytes)} bytes")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename={note_id}.pdf"
        }
    )


# ============================================================
# UPDATE
# ============================================================

@router.put("/{note_id}", response_model=NoteResponse)
async def update_note(
    note_id: UUID,
    request: NoteUpdateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    노트 수정

    변경된 필드만 전송:
    - drawing_data: 새 PKDrawing 데이터 (Base64)
    - thumbnail: 새 썸네일 (Base64)

    thumbnail이 변경되면 AI 재분석 수행
    """
    logger.info(f"[NOTE:UPDATE] 시작 - note_id: {note_id}, user_id: {current_user.id}")

    result = await db.execute(
        select(Note)
        .where(Note.id == note_id, Note.user_id == current_user.id)
    )
    note = result.scalar_one_or_none()

    if not note:
        logger.warning(f"[NOTE:UPDATE] 노트 없음 - note_id: {note_id}")
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found")

    # Drawing 데이터 업데이트 (벡터 문자열)
    if request.drawing_data:
        note.drawing_data = request.drawing_data
        logger.debug("[NOTE:UPDATE] drawing 업데이트 완료")

    # PDF 파일 업데이트
    if request.pdf_file:
        if note.pdf_file:
            await file_service.delete_file(note.pdf_file)

        pdf_path = await file_service.save_base64(
            request.pdf_file, current_user.id, "pdf", ".pdf"
        )
        note.pdf_file = pdf_path
        logger.debug("[NOTE:UPDATE] PDF 업데이트 완료")

    # Thumbnail 업데이트 + AI 재분석
    if request.thumbnail:
        if note.thumbnail:
            await file_service.delete_file(note.thumbnail)

        thumbnail_path = await file_service.save_base64(
            request.thumbnail, current_user.id, "thumbnail", ".png"
        )
        note.thumbnail = thumbnail_path
        logger.debug("[NOTE:UPDATE] thumbnail 업데이트 완료")

        # AI 재분석
        logger.info("[NOTE:UPDATE] GPT-4o 재분석 시작")
        analysis = await openai_service.analyze_note(thumbnail_path)

        note.description = analysis.get("description")
        note.concepts = analysis.get("concepts")
        note.relations = analysis.get("relations")
        logger.info("[NOTE:UPDATE] GPT-4o 재분석 완료")

        # Pinecone 업데이트
        concept_names = [c["name"] for c in analysis.get("concepts", [])]
        await pinecone_service.upsert_note(
            note_id=note.id,
            user_id=current_user.id,
            description=analysis.get("description", ""),
            concepts=concept_names,
            created_at=note.created_at.isoformat()
        )
        logger.info("[NOTE:UPDATE] Pinecone 업데이트 완료")

        # Neo4j 업데이트
        await neo4j_service.delete_note_relations(note.id)
        await neo4j_service.create_note_with_concepts(
            note_id=note.id,
            user_id=current_user.id,
            concepts=analysis.get("concepts", []),
            relations=analysis.get("relations", [])
        )
        logger.info("[NOTE:UPDATE] Neo4j 업데이트 완료")

    await db.commit()
    await db.refresh(note)

    logger.info(f"[NOTE:UPDATE] 완료 - note_id: {note_id}")
    return NoteResponse(**_build_response(note))


# ============================================================
# DELETE
# ============================================================

@router.delete("/{note_id}", response_model=DeleteResponse)
async def delete_note(
    note_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    노트 삭제

    Process:
    1. Pinecone 벡터 삭제
    2. Neo4j 관계 삭제
    3. 파일 삭제
    4. PostgreSQL 삭제
    """
    logger.info(f"[NOTE:DELETE] 시작 - note_id: {note_id}, user_id: {current_user.id}")

    result = await db.execute(
        select(Note)
        .where(Note.id == note_id, Note.user_id == current_user.id)
    )
    note = result.scalar_one_or_none()

    if not note:
        logger.warning(f"[NOTE:DELETE] 노트 없음 - note_id: {note_id}")
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found")

    # 1. Pinecone 삭제
    await pinecone_service.delete_note(note_id)
    logger.debug("[NOTE:DELETE] Pinecone 삭제 완료")

    # 2. Neo4j 삭제
    await neo4j_service.delete_note_relations(note_id)
    logger.debug("[NOTE:DELETE] Neo4j 삭제 완료")

    # 3. 파일 삭제
    if note.pdf_file:
        await file_service.delete_file(note.pdf_file)
    if note.thumbnail:
        await file_service.delete_file(note.thumbnail)
    logger.debug("[NOTE:DELETE] 파일 삭제 완료")

    # 4. DB 삭제
    await db.delete(note)
    await db.commit()

    logger.info(f"[NOTE:DELETE] 완료 - note_id: {note_id}")
    return DeleteResponse(success=True, message="Note deleted successfully")
