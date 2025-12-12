from neo4j import AsyncGraphDatabase
from app.core.config import get_settings
from uuid import UUID
from typing import List, Dict

settings = get_settings()

driver = AsyncGraphDatabase.driver(
    settings.neo4j_uri,
    auth=(settings.neo4j_user, settings.neo4j_password)
)


class Neo4jService:
    @staticmethod
    async def create_note_with_concepts(
        note_id: UUID,
        user_id: UUID,
        concepts: List[Dict],
        relations: List[Dict]
    ):
        async with driver.session() as session:
            await session.run(
                """
                MERGE (n:Note {id: $note_id, user_id: $user_id})
                SET n.created_at = datetime()
                """,
                note_id=str(note_id),
                user_id=str(user_id)
            )

            for concept in concepts:
                await session.run(
                    """
                    MERGE (c:Concept {name: $name, user_id: $user_id})
                    WITH c
                    MATCH (n:Note {id: $note_id})
                    MERGE (n)-[:MENTIONS {context: $context, confidence: $confidence}]->(c)
                    """,
                    name=concept["name"],
                    user_id=str(user_id),
                    note_id=str(note_id),
                    context=concept.get("context", ""),
                    confidence=concept.get("confidence", "")
                )

            for relation in relations:
                await session.run(
                    """
                    MATCH (c1:Concept {name: $from_concept, user_id: $user_id})
                    MATCH (c2:Concept {name: $to_concept, user_id: $user_id})
                    CALL apoc.merge.relationship(c1, $rel_type, {}, {}, c2, {}) YIELD rel
                    RETURN rel
                    """,
                    from_concept=relation["from"],
                    to_concept=relation["to"],
                    rel_type=relation["type"],
                    user_id=str(user_id)
                )

    @staticmethod
    async def get_related_concepts(user_id: UUID, concepts: List[str], depth: int = 2) -> List[str]:
        async with driver.session() as session:
            result = await session.run(
                """
                UNWIND $concepts AS concept_name
                MATCH (c:Concept {name: concept_name, user_id: $user_id})
                CALL apoc.path.subgraphNodes(c, {maxLevel: $depth, relationshipFilter: 'REQUIRES|CONTAINS|LEADS_TO|RELATED'})
                YIELD node
                WHERE node:Concept
                RETURN DISTINCT node.name AS name
                """,
                concepts=concepts,
                user_id=str(user_id),
                depth=depth
            )
            records = await result.data()
            return [record["name"] for record in records]

    @staticmethod
    async def get_user_graph(user_id: UUID) -> Dict:
        async with driver.session() as session:
            nodes_result = await session.run(
                """
                MATCH (n {user_id: $user_id})
                WHERE n:Concept OR n:Note
                RETURN
                    CASE WHEN n:Concept THEN n.name ELSE n.id END AS id,
                    CASE WHEN n:Concept THEN n.name ELSE n.id END AS name,
                    CASE WHEN n:Concept THEN 'Concept' ELSE 'Note' END AS type
                """,
                user_id=str(user_id)
            )
            nodes = await nodes_result.data()

            edges_result = await session.run(
                """
                MATCH (a {user_id: $user_id})-[r]->(b {user_id: $user_id})
                WHERE (a:Concept OR a:Note) AND (b:Concept OR b:Note)
                RETURN
                    CASE WHEN a:Concept THEN a.name ELSE a.id END AS source,
                    CASE WHEN b:Concept THEN b.name ELSE b.id END AS target,
                    type(r) AS type
                """,
                user_id=str(user_id)
            )
            edges = await edges_result.data()

            return {"nodes": nodes, "edges": edges}

    @staticmethod
    async def get_concept_graph(user_id: UUID, concept_name: str) -> Dict:
        async with driver.session() as session:
            center_result = await session.run(
                """
                MATCH (c:Concept {name: $name, user_id: $user_id})
                RETURN c.name AS name, c.user_id AS user_id
                """,
                name=concept_name,
                user_id=str(user_id)
            )
            center_data = await center_result.single()

            if not center_data:
                return {"center": None, "connected": []}

            connected_result = await session.run(
                """
                MATCH (c:Concept {name: $name, user_id: $user_id})
                CALL apoc.path.subgraphAll(c, {maxLevel: 3, relationshipFilter: 'REQUIRES|CONTAINS|LEADS_TO|RELATED'})
                YIELD nodes, relationships
                UNWIND relationships AS r
                WITH c, endNode(r) AS connected, type(r) AS rel_type, length(shortestPath((c)-[*]-(endNode(r)))) AS depth
                WHERE connected <> c AND connected:Concept
                RETURN DISTINCT connected.name AS concept, rel_type AS relation, depth
                ORDER BY depth
                """,
                name=concept_name,
                user_id=str(user_id)
            )
            connected = await connected_result.data()

            return {
                "center": {"name": center_data["name"], "user_id": center_data["user_id"]},
                "connected": connected
            }

    @staticmethod
    async def delete_note_relations(note_id: UUID):
        async with driver.session() as session:
            await session.run(
                """
                MATCH (n:Note {id: $note_id})
                DETACH DELETE n
                """,
                note_id=str(note_id)
            )


neo4j_service = Neo4jService()
