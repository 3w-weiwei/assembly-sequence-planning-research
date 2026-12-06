"""
Schema for the Neo4j-backed knowledge retrieval agent.

KRA returns traceable process knowledge. APO should treat these records as
candidate KG/document evidence and still validate geometry or visual support
before placing a high-confidence statement in the final assembly plan.
"""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


Confidence = Literal["High", "Medium", "Low", "Unknown"]

KnowledgeQueryIntent = Literal[
    "product_process_sequence",
    "step_context",
    "part_to_process",
    "resource_requirement",
    "quality_gate",
    "process_parameter",
    "drawing_parameter",
    "mating_feature",
    "open_knowledge",
    "entity_disambiguation",
    "graph_statistics",
    "generic",
    "unknown",
]

RetrievalStatus = Literal["hit", "partial", "no_match", "conflict", "error", "unknown"]

KnowledgeSourceType = Literal[
    "neo4j_node",
    "document_chunk",
    "document",
    "image",
    "step_file",
    "step_component",
    "step_model",
    "open_claim",
    "open_knowledge",
    "cypher_result",
    "unknown",
]


class KnowledgeSourceReference(BaseModel):
    source_id: str
    source_type: KnowledgeSourceType = "unknown"
    title: Optional[str] = None
    locator: Optional[str] = Field(
        default=None,
        description="Document path, page, chunk id, image path, or Neo4j node id.",
    )
    text_excerpt: Optional[str] = Field(
        default=None,
        description="Short excerpt only. Do not paste full source documents.",
    )
    metadata: Dict[str, Any] = Field(default_factory=dict)


class KnowledgeEntityMatch(BaseModel):
    entity_id: Optional[str] = None
    name: str
    labels: List[str] = Field(default_factory=list)
    match_reason: str = ""
    source_ids: List[str] = Field(default_factory=list)
    confidence: Confidence = "Unknown"


class KnowledgeTriple(BaseModel):
    triple_id: str
    head: str
    relation: str
    tail: str
    sigma: Dict[str, Any] = Field(
        default_factory=dict,
        description="Source mapping for this triple, equivalent to sigma in the manuscript.",
    )
    source_ids: List[str] = Field(default_factory=list)
    cypher_query_id: Optional[str] = None
    properties: Dict[str, Any] = Field(default_factory=dict)
    confidence: Confidence = "Unknown"


class KnowledgePath(BaseModel):
    path_id: str
    nodes: List[str] = Field(default_factory=list)
    relations: List[str] = Field(default_factory=list)
    summary: str = ""
    source_ids: List[str] = Field(default_factory=list)
    confidence: Confidence = "Unknown"


class OpenKnowledgeClaim(BaseModel):
    claim_id: str
    head: str
    predicate_text: str
    tail: str
    relation_type: str = "RELATED_TO"
    evidence_text: str = ""
    sigma: Dict[str, Any] = Field(
        default_factory=dict,
        description="Source mapping for this auxiliary claim.",
    )
    source_ids: List[str] = Field(default_factory=list)
    properties: Dict[str, Any] = Field(default_factory=dict)
    confidence: Confidence = "Unknown"


class CypherQueryRecord(BaseModel):
    query_id: str
    purpose: str
    cypher: str
    parameters: Dict[str, Any] = Field(default_factory=dict)
    result_count: int = 0


class KnowledgeQueryPlan(BaseModel):
    """Ontology-guided query plan used by KRA before graph traversal."""

    query_id: str
    need: str
    query_type: KnowledgeQueryIntent = "unknown"
    target_entities: List[Dict[str, Any]] = Field(default_factory=list)
    target_relations: List[str] = Field(default_factory=list)
    allowed_entity_types: List[str] = Field(default_factory=list)
    max_hops: int = Field(default=2, ge=1, le=5)
    require_source_sigma: bool = True
    fallback: Literal["return_empty_with_gap", "ask_human_review", "unknown"] = "return_empty_with_gap"


class KnowledgeRetrievalResult(BaseModel):
    schema_version: Literal["step-to-process/kra/v1"] = "step-to-process/kra/v1"
    query_id: str = "kra-q-unknown"
    query: str
    status: RetrievalStatus = "unknown"
    query_plan: Optional[KnowledgeQueryPlan] = None
    product_name: Optional[str] = None
    part_names: List[str] = Field(default_factory=list)
    process_names: List[str] = Field(default_factory=list)
    query_intent: KnowledgeQueryIntent = "unknown"
    matched_entities: List[KnowledgeEntityMatch] = Field(default_factory=list)
    triples: List[KnowledgeTriple] = Field(default_factory=list)
    paths: List[KnowledgePath] = Field(default_factory=list)
    auxiliary_claims: List[OpenKnowledgeClaim] = Field(default_factory=list)
    sources: List[KnowledgeSourceReference] = Field(default_factory=list)
    cypher_queries: List[CypherQueryRecord] = Field(default_factory=list)
    conflicts: List[str] = Field(default_factory=list)
    missing_knowledge: List[str] = Field(default_factory=list)
    empty_reason: Optional[str] = None
    human_review_required: bool = False
    final_answer: str = ""
    confidence: Confidence = "Unknown"


def get_knowledge_retrieval_json_schema() -> Dict[str, Any]:
    return KnowledgeRetrievalResult.model_json_schema()


__all__ = [
    "Confidence",
    "CypherQueryRecord",
    "KnowledgeEntityMatch",
    "KnowledgePath",
    "OpenKnowledgeClaim",
    "KnowledgeQueryIntent",
    "KnowledgeQueryPlan",
    "KnowledgeRetrievalResult",
    "KnowledgeSourceReference",
    "KnowledgeSourceType",
    "KnowledgeTriple",
    "RetrievalStatus",
    "get_knowledge_retrieval_json_schema",
]
