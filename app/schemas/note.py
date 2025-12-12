from pydantic import BaseModel, Field
from uuid import UUID
from datetime import datetime
from typing import Any, Optional, List


# ============================================================
# 공통 모델
# ============================================================

class ConceptItem(BaseModel):
    """추출된 개념"""
    name: str
    context: str
    confidence: str  # 확실함|이해함|헷갈림|모름


class RelationItem(BaseModel):
    """개념 간 관계"""
    from_concept: str = Field(alias="from")
    to_concept: str = Field(alias="to")
    type: str  # REQUIRES|CONTAINS|LEADS_TO|RELATED

    class Config:
        populate_by_name = True


# ============================================================
# Request 모델
# ============================================================

class NoteCreateRequest(BaseModel):
    """
    노트 생성 요청

    iOS PencilKit에서:
    - drawing_data: canvasView.drawing.dataRepresentation().base64EncodedString()
    - thumbnail: canvasView.drawing.image(from:scale:).pngData()?.base64EncodedString()
    """
    drawing_data: str = Field(..., description="Base64 인코딩된 PKDrawing 데이터")
    thumbnail: str = Field(..., description="Base64 인코딩된 PNG 썸네일")


class NoteUpdateRequest(BaseModel):
    """
    노트 수정 요청

    변경된 필드만 전송
    """
    drawing_data: Optional[str] = Field(None, description="Base64 인코딩된 PKDrawing 데이터")
    thumbnail: Optional[str] = Field(None, description="Base64 인코딩된 PNG 썸네일")


# ============================================================
# Response 모델
# ============================================================

class NoteResponse(BaseModel):
    """노트 상세 응답"""
    id: UUID
    drawing_url: Optional[str] = Field(None, description="PKDrawing 데이터 다운로드 URL")
    thumbnail_url: Optional[str] = Field(None, description="썸네일 이미지 URL")
    description: Optional[str] = None
    concepts: Optional[List[Any]] = None
    relations: Optional[List[Any]] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class NoteListItem(BaseModel):
    """노트 목록 아이템"""
    id: UUID
    thumbnail_url: Optional[str] = None
    description: Optional[str] = None
    concepts: Optional[List[Any]] = None
    created_at: datetime

    class Config:
        from_attributes = True


class NoteCreateResponse(BaseModel):
    """노트 생성 응답"""
    id: UUID
    drawing_url: Optional[str] = None
    thumbnail_url: Optional[str] = None
    description: Optional[str] = None
    concepts: Optional[List[Any]] = None
    relations: Optional[List[Any]] = None
    created_at: datetime

    class Config:
        from_attributes = True


class DeleteResponse(BaseModel):
    """삭제 응답"""
    success: bool
    message: Optional[str] = None
