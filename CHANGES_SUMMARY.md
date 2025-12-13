# API 변경 사항 요약

## 1. AI 질문하기 기능 제거
- `/chat` 엔드포인트 완전 제거
- `/chat/handwriting` 엔드포인트 완전 제거
- `/chat/history` 엔드포인트 완전 제거
- 관련 파일: `app/api/v1/chat.py` 라우터에서 제거됨

## 2. Notes 생성 시 PDF 파일 지원
- `pdf_file` 필드 추가 (Base64 인코딩된 PDF 파일)
- PDF 파일은 서버에 저장되며 `/notes/{note_id}/pdf` 엔드포인트로 다운로드 가능

## 3. PencilKit 필기 벡터 문자열 저장
- `drawing_data` 필드가 이제 파일 경로가 아닌 벡터 문자열을 직접 저장
- 데이터베이스 컬럼 타입이 VARCHAR(500)에서 TEXT로 변경됨
- PKDrawing 파일 저장 대신 벡터 문자열을 직접 데이터베이스에 저장

## 데이터베이스 마이그레이션
```bash
# 마이그레이션 적용 명령
alembic upgrade head
```

## API 변경 사항

### NoteCreateRequest
```python
{
    "drawing_data": "벡터 문자열 (optional)",
    "pdf_file": "Base64 인코딩된 PDF (optional)",
    "thumbnail": "Base64 인코딩된 PNG 썸네일 (required)"
}
```

### NoteResponse
```python
{
    "id": "UUID",
    "drawing_data": "벡터 문자열",
    "pdf_url": "PDF 다운로드 URL",
    "thumbnail_url": "썸네일 이미지 URL",
    "description": "설명",
    "concepts": ["개념들"],
    "relations": ["관계들"],
    "created_at": "생성일시",
    "updated_at": "수정일시"
}
```

### 제거된 엔드포인트
- `GET /notes/{note_id}/drawing` → 제거됨 (drawing_data가 응답에 직접 포함)

### 새로운 엔드포인트
- `GET /notes/{note_id}/pdf` → PDF 파일 다운로드