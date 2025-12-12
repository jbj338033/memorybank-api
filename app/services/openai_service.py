import base64
import json
from openai import OpenAI
from app.core.config import get_settings

settings = get_settings()
client = OpenAI(api_key=settings.openai_api_key)


class OpenAIService:
    @staticmethod
    async def analyze_note(image_path: str) -> dict:
        with open(image_path, "rb") as f:
            image_data = base64.standard_b64encode(f.read()).decode("utf-8")

        response = client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": """이 손글씨 노트 이미지를 분석해.

응답 형식 (JSON만 출력):
{
  "description": "노트 내용을 자연어로 설명. 시각적 강조(동그라미, 밑줄, 화살표 등)도 포함해서 묘사",
  "concepts": [
    {
      "name": "정규화된 개념명 (한국어, 표준 용어)",
      "context": "이 노트에서 어떻게 언급됐는지",
      "confidence": "확실함|이해함|헷갈림|모름"
    }
  ],
  "relations": [
    {
      "from": "개념명",
      "to": "개념명",
      "type": "REQUIRES|CONTAINS|LEADS_TO|RELATED"
    }
  ]
}"""
                        },
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/png;base64,{image_data}"}
                        }
                    ]
                }
            ],
            max_tokens=2000
        )

        content = response.choices[0].message.content
        content = content.strip()
        if content.startswith("```json"):
            content = content[7:]
        if content.startswith("```"):
            content = content[3:]
        if content.endswith("```"):
            content = content[:-3]

        return json.loads(content.strip())

    @staticmethod
    async def extract_concepts(question: str) -> list[str]:
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {
                    "role": "user",
                    "content": f"""다음 질문에서 핵심 개념들을 추출해.
정규화된 한국어 표준 용어로 출력.

질문: {question}

응답 형식 (JSON 배열만):
["개념1", "개념2"]"""
                }
            ],
            max_tokens=500
        )

        content = response.choices[0].message.content
        content = content.strip()
        if content.startswith("```json"):
            content = content[7:]
        if content.startswith("```"):
            content = content[3:]
        if content.endswith("```"):
            content = content[:-3]

        return json.loads(content.strip())

    @staticmethod
    async def generate_rag_answer(context: str, question: str) -> str:
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {
                    "role": "system",
                    "content": """너는 사용자의 개인 학습 튜터야.
사용자가 과거에 작성한 노트를 기반으로 답변해.

규칙:
- 내 노트 기반으로 설명
- "네가 X에서 정리했던 것처럼" 같은 표현 사용
- 노트에 없는 내용은 일반 지식으로 보충하되 명확히 구분
- 헷갈려했던 부분(confidence가 낮은 것) 있으면 언급"""
                },
                {
                    "role": "user",
                    "content": f"""[내 노트들]
{context}

[질문]
{question}"""
                }
            ],
            max_tokens=2000
        )

        return response.choices[0].message.content

    @staticmethod
    async def interpret_handwriting_question(
        image_path: str,
        bounds: dict
    ) -> dict:
        with open(image_path, "rb") as f:
            image_data = base64.standard_b64encode(f.read()).decode("utf-8")

        response = client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": f"""이 이미지는 사용자의 노트야.
좌표 ({bounds['x']}, {bounds['y']}, {bounds['width']}, {bounds['height']}) 영역이 방금 쓴 질문/표시야.

1. 해당 영역의 손글씨/표시 해석
2. 주변 맥락과의 관계 파악
3. 사용자의 의도 파악

응답 형식 (JSON만):
{{
  "question_text": "해석된 질문",
  "target": "질문이 가리키는 대상 (있으면)",
  "intent": "사용자 의도 설명"
}}"""
                        },
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/png;base64,{image_data}"}
                        }
                    ]
                }
            ],
            max_tokens=1000
        )

        content = response.choices[0].message.content
        content = content.strip()
        if content.startswith("```json"):
            content = content[7:]
        if content.startswith("```"):
            content = content[3:]
        if content.endswith("```"):
            content = content[:-3]

        return json.loads(content.strip())


openai_service = OpenAIService()
