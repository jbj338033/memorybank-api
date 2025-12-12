import os
import uuid
import base64
import aiofiles
from fastapi import UploadFile
from app.core.config import get_settings

settings = get_settings()


class FileService:
    @staticmethod
    async def save_file(file: UploadFile, user_id: uuid.UUID, file_type: str) -> str:
        user_dir = os.path.join(settings.upload_dir, str(user_id))
        os.makedirs(user_dir, exist_ok=True)

        file_ext = os.path.splitext(file.filename)[1] if file.filename else ".bin"
        file_name = f"{file_type}_{uuid.uuid4()}{file_ext}"
        file_path = os.path.join(user_dir, file_name)

        async with aiofiles.open(file_path, "wb") as f:
            content = await file.read()
            await f.write(content)

        return file_path

    @staticmethod
    async def save_base64(data: str, user_id: uuid.UUID, file_type: str, extension: str = ".bin") -> str:
        """Base64 인코딩된 데이터를 파일로 저장"""
        user_dir = os.path.join(settings.upload_dir, str(user_id))
        os.makedirs(user_dir, exist_ok=True)

        file_name = f"{file_type}_{uuid.uuid4()}{extension}"
        file_path = os.path.join(user_dir, file_name)

        decoded_data = base64.b64decode(data)
        async with aiofiles.open(file_path, "wb") as f:
            await f.write(decoded_data)

        return file_path

    @staticmethod
    async def read_file(file_path: str) -> bytes:
        """파일을 바이너리로 읽기"""
        async with aiofiles.open(file_path, "rb") as f:
            return await f.read()

    @staticmethod
    async def read_file_base64(file_path: str) -> str:
        """파일을 Base64 인코딩된 문자열로 읽기"""
        content = await FileService.read_file(file_path)
        return base64.b64encode(content).decode("utf-8")

    @staticmethod
    async def delete_file(file_path: str):
        if file_path and os.path.exists(file_path):
            os.remove(file_path)

    @staticmethod
    def get_url(file_path: str) -> str:
        return f"/files/{file_path}"


file_service = FileService()
