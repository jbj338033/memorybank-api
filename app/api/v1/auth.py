from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
import bcrypt
from google.oauth2 import id_token
from google.auth.transport import requests
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import create_access_token, create_refresh_token, verify_token
from app.core.logging import get_logger
from app.models.user import User
from app.schemas.auth import (
    GoogleAuthRequest,
    EmailRegisterRequest,
    EmailLoginRequest,
    RefreshTokenRequest,
    TokenResponse,
    AccessTokenResponse,
    UserResponse
)

router = APIRouter(prefix="/auth", tags=["auth"])
settings = get_settings()
logger = get_logger(__name__)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode(), hashed.encode())


@router.post("/register", response_model=TokenResponse)
async def register(request: EmailRegisterRequest, db: AsyncSession = Depends(get_db)):
    logger.info(f"[REGISTER] 회원가입 시도 - email: {request.email}, name: {request.name}")

    result = await db.execute(select(User).where(User.email == request.email))
    if result.scalar_one_or_none():
        logger.warning(f"[REGISTER] 이미 존재하는 이메일 - email: {request.email}")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email already registered")

    password_hash = hash_password(request.password)
    logger.debug(f"[REGISTER] 비밀번호 해시 완료")

    user = User(email=request.email, password_hash=password_hash, name=request.name)
    db.add(user)
    await db.commit()
    await db.refresh(user)
    logger.info(f"[REGISTER] 유저 생성 완료 - user_id: {user.id}")

    access_token = create_access_token(data={"sub": str(user.id)})
    refresh_token = create_refresh_token(data={"sub": str(user.id)})
    logger.debug(f"[REGISTER] 토큰 생성 완료 - user_id: {user.id}")

    logger.info(f"[REGISTER] 회원가입 성공 - user_id: {user.id}, email: {user.email}")
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        user=UserResponse.model_validate(user)
    )


@router.post("/login", response_model=TokenResponse)
async def login(request: EmailLoginRequest, db: AsyncSession = Depends(get_db)):
    logger.info(f"[LOGIN] 로그인 시도 - email: {request.email}")

    result = await db.execute(select(User).where(User.email == request.email))
    user = result.scalar_one_or_none()

    if not user or not user.password_hash:
        logger.warning(f"[LOGIN] 유저 없음 또는 비밀번호 미설정 - email: {request.email}")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    if not verify_password(request.password, user.password_hash):
        logger.warning(f"[LOGIN] 비밀번호 불일치 - email: {request.email}")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    logger.debug(f"[LOGIN] 비밀번호 검증 성공 - user_id: {user.id}")

    access_token = create_access_token(data={"sub": str(user.id)})
    refresh_token = create_refresh_token(data={"sub": str(user.id)})
    logger.debug(f"[LOGIN] 토큰 생성 완료 - user_id: {user.id}")

    logger.info(f"[LOGIN] 로그인 성공 - user_id: {user.id}, email: {user.email}")
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        user=UserResponse.model_validate(user)
    )


@router.post("/google", response_model=TokenResponse)
async def google_auth(request: GoogleAuthRequest, db: AsyncSession = Depends(get_db)):
    logger.info(f"[GOOGLE] 구글 로그인 시도")

    try:
        idinfo = id_token.verify_oauth2_token(
            request.id_token,
            requests.Request(),
            settings.google_client_id
        )
        logger.debug(f"[GOOGLE] 토큰 검증 성공")
    except ValueError as e:
        logger.error(f"[GOOGLE] 토큰 검증 실패 - error: {e}")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

    google_id = idinfo["sub"]
    email = idinfo["email"]
    name = idinfo.get("name")
    logger.info(f"[GOOGLE] 구글 정보 - google_id: {google_id}, email: {email}, name: {name}")

    result = await db.execute(select(User).where(User.google_id == google_id))
    user = result.scalar_one_or_none()

    if not user:
        logger.info(f"[GOOGLE] 신규 유저 생성 - google_id: {google_id}")
        user = User(google_id=google_id, email=email, name=name)
        db.add(user)
        await db.commit()
        await db.refresh(user)
        logger.info(f"[GOOGLE] 유저 생성 완료 - user_id: {user.id}")
    else:
        logger.info(f"[GOOGLE] 기존 유저 로그인 - user_id: {user.id}")

    access_token = create_access_token(data={"sub": str(user.id)})
    refresh_token = create_refresh_token(data={"sub": str(user.id)})

    logger.info(f"[GOOGLE] 구글 로그인 성공 - user_id: {user.id}, email: {email}")
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        user=UserResponse.model_validate(user)
    )


@router.post("/refresh", response_model=AccessTokenResponse)
async def refresh_token(request: RefreshTokenRequest, db: AsyncSession = Depends(get_db)):
    logger.info(f"[REFRESH] 토큰 갱신 시도")

    payload = verify_token(request.refresh_token, token_type="refresh")
    if not payload:
        logger.warning(f"[REFRESH] 유효하지 않은 리프레시 토큰")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")

    user_id = payload.get("sub")
    logger.debug(f"[REFRESH] 토큰 검증 성공 - user_id: {user_id}")

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if not user:
        logger.warning(f"[REFRESH] 유저 없음 - user_id: {user_id}")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

    access_token = create_access_token(data={"sub": str(user.id)})
    logger.info(f"[REFRESH] 토큰 갱신 성공 - user_id: {user.id}")

    return AccessTokenResponse(access_token=access_token)
