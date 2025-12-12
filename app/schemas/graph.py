from pydantic import BaseModel
from typing import Literal


class GraphNode(BaseModel):
    id: str
    name: str
    type: Literal["Concept", "Note"]


class GraphEdge(BaseModel):
    source: str
    target: str
    type: str


class GraphResponse(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]


class ConnectedConcept(BaseModel):
    concept: str
    relation: str
    depth: int


class ConceptCenter(BaseModel):
    name: str
    user_id: str


class ConceptGraphResponse(BaseModel):
    center: ConceptCenter
    connected: list[ConnectedConcept]
