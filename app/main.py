from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from app.api.v1.router import router as api_router
from app.core.config import get_settings
from app.core.database import engine, Base
from app.core.logging import setup_logging, get_logger
import os

setup_logging()
logger = get_logger(__name__)

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("=" * 60)
    logger.info("MemoryBank API 서버 시작")
    logger.info("=" * 60)

    logger.info("[STARTUP] 데이터베이스 테이블 생성 중...")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("[STARTUP] 데이터베이스 테이블 생성 완료")

    os.makedirs(settings.upload_dir, exist_ok=True)
    logger.info(f"[STARTUP] 업로드 디렉토리 확인: {settings.upload_dir}")

    logger.info("[STARTUP] 서버 준비 완료")
    logger.info("=" * 60)

    yield

    logger.info("=" * 60)
    logger.info("MemoryBank API 서버 종료")
    logger.info("=" * 60)


app = FastAPI(
    title="MemoryBank API",
    description="RAG 기반 개인화 지식 관리 시스템",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)

app.mount("/files", StaticFiles(directory=settings.upload_dir), name="files")


@app.get("/health")
async def health_check():
    logger.debug("[HEALTH] 헬스체크 요청")
    return {"status": "healthy"}
