from pinecone import Pinecone
from openai import OpenAI
from app.core.config import get_settings
from uuid import UUID
from typing import Optional, List, Dict

settings = get_settings()

pc = Pinecone(api_key=settings.pinecone_api_key)
index = pc.Index(settings.pinecone_index_name)
openai_client = OpenAI(api_key=settings.openai_api_key)


class PineconeService:
    @staticmethod
    def get_embedding(text: str) -> List[float]:
        response = openai_client.embeddings.create(
            model="text-embedding-3-small",
            input=text
        )
        return response.data[0].embedding

    @staticmethod
    async def upsert_note(
        note_id: UUID,
        user_id: UUID,
        description: str,
        concepts: List[str],
        created_at: str
    ):
        embedding = PineconeService.get_embedding(description)
        index.upsert(
            vectors=[{
                "id": f"note_{note_id}",
                "values": embedding,
                "metadata": {
                    "user_id": str(user_id),
                    "note_id": str(note_id),
                    "concepts": concepts,
                    "created_at": created_at
                }
            }]
        )

    @staticmethod
    async def search_similar(
        user_id: UUID,
        query: str,
        concepts: Optional[List[str]] = None,
        top_k: int = 5
    ) -> List[Dict]:
        embedding = PineconeService.get_embedding(query)

        filter_dict = {"user_id": str(user_id)}
        if concepts:
            filter_dict["concepts"] = {"$in": concepts}

        results = index.query(
            vector=embedding,
            filter=filter_dict,
            top_k=top_k,
            include_metadata=True
        )

        return [
            {
                "note_id": match.metadata["note_id"],
                "score": match.score,
                "concepts": match.metadata.get("concepts", [])
            }
            for match in results.matches
        ]

    @staticmethod
    async def delete_note(note_id: UUID):
        index.delete(ids=[f"note_{note_id}"])


pinecone_service = PineconeService()
