import uuid
from datetime import datetime
from sqlalchemy import String, Text, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base


class Note(Base):
    """
    PencilKit 기반 노트 모델

    - drawing_data: PKDrawing.dataRepresentation() 바이너리 데이터 파일 경로
    - thumbnail: 렌더링된 썸네일 이미지 경로
    """
    __tablename__ = "notes"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)

    # PencilKit 데이터 및 PDF
    drawing_data: Mapped[str] = mapped_column(Text, nullable=True)  # PencilKit 벡터 문자열
    pdf_file: Mapped[str] = mapped_column(String(500), nullable=True)  # PDF 파일 경로
    thumbnail: Mapped[str] = mapped_column(String(500), nullable=True)     # .png 썸네일 경로

    # AI 분석 결과
    description: Mapped[str] = mapped_column(Text, nullable=True)
    concepts: Mapped[dict] = mapped_column(JSONB, nullable=True)
    relations: Mapped[dict] = mapped_column(JSONB, nullable=True)

    # 타임스탬프
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # 관계
    user: Mapped["User"] = relationship("User", back_populates="notes")
    chat_history: Mapped[list["ChatHistory"]] = relationship("ChatHistory", back_populates="note")
