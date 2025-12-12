from fastapi import APIRouter, Depends, HTTPException, status
from app.core.security import get_current_user
from app.core.logging import get_logger
from app.models.user import User
from app.services.neo4j_service import neo4j_service
from app.schemas.graph import (
    GraphResponse,
    GraphNode,
    GraphEdge,
    ConceptGraphResponse,
    ConceptCenter,
    ConnectedConcept
)

router = APIRouter(prefix="/graph", tags=["graph"])
logger = get_logger(__name__)


@router.get("", response_model=GraphResponse)
async def get_graph(current_user: User = Depends(get_current_user)):
    logger.info(f"[GRAPH] 전체 그래프 조회 - user_id: {current_user.id}")

    graph_data = await neo4j_service.get_user_graph(current_user.id)

    nodes = [
        GraphNode(id=node["id"], name=node["name"], type=node["type"])
        for node in graph_data["nodes"]
    ]

    edges = [
        GraphEdge(source=edge["source"], target=edge["target"], type=edge["type"])
        for edge in graph_data["edges"]
    ]

    logger.info(f"[GRAPH] 조회 완료 - nodes: {len(nodes)}, edges: {len(edges)}")
    logger.debug(f"[GRAPH] 노드 목록: {[n.name for n in nodes]}")

    return GraphResponse(nodes=nodes, edges=edges)


@router.get("/concept/{name}", response_model=ConceptGraphResponse)
async def get_concept_graph(
    name: str,
    current_user: User = Depends(get_current_user)
):
    logger.info(f"[CONCEPT_GRAPH] 개념 중심 그래프 조회 - user_id: {current_user.id}, concept: {name}")

    graph_data = await neo4j_service.get_concept_graph(current_user.id, name)

    if not graph_data["center"]:
        logger.warning(f"[CONCEPT_GRAPH] 개념 없음 - concept: {name}")
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Concept not found")

    center = ConceptCenter(
        name=graph_data["center"]["name"],
        user_id=graph_data["center"]["user_id"]
    )

    connected = [
        ConnectedConcept(
            concept=item["concept"],
            relation=item["relation"],
            depth=item["depth"]
        )
        for item in graph_data["connected"]
    ]

    logger.info(f"[CONCEPT_GRAPH] 조회 완료 - center: {center.name}, connected: {len(connected)}")
    logger.debug(f"[CONCEPT_GRAPH] 연결된 개념: {[c.concept for c in connected]}")

    return ConceptGraphResponse(center=center, connected=connected)
