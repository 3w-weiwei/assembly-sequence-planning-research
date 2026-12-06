"""
Read-only Neo4j tools used by the KRA subagent.

The tools return compact JSON strings so the knowledge-retriever subagent can
convert graph results into KnowledgeRetrievalResult records with source ids.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from langchain_core.tools import tool


_HARNESS_DIR = Path(__file__).resolve().parents[2]
load_dotenv(_HARNESS_DIR / ".env")

_WRITE_KEYWORDS = re.compile(
    r"\b(CREATE|MERGE|DELETE|DETACH|SET|REMOVE|DROP|LOAD\s+CSV|CALL\s+dbms|"
    r"CALL\s+apoc\.periodic|CALL\s+apoc\.create|CALL\s+apoc\.merge)\b",
    re.IGNORECASE,
)


def _json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, default=str)


SOURCE_LABELS = ["Doc", "Chunk", "Image", "ImageExtract", "StepFile", "StepComponent"]

CONCEPT_LAYERS = {
    "process_layer": ["Step", "Action", "Equipment", "Workstation", "Material", "Parameter"],
    "product_geometry_layer": ["Product", "Assembly", "Part", "Face", "JointType", "MatingFeature"],
    "source_layer": SOURCE_LABELS,
    "open_auxiliary_layer": ["OpenEntity", "OpenClaim"],
}

RELATION_DOMAINS: Dict[str, Dict[str, List[str]]] = {
    "HAS_ASSEMBLY": {"domain": ["Product"], "range": ["Assembly"]},
    "HAS_COMPONENT": {"domain": ["Assembly"], "range": ["Assembly", "Part"]},
    "HAS_FACE": {"domain": ["Part"], "range": ["Face"]},
    "HAS_MATING": {"domain": ["Part", "Assembly"], "range": ["Part", "Assembly"]},
    "JOINED_BY": {"domain": ["Part"], "range": ["JointType"]},
    "MAPS_TO": {"domain": ["Part"], "range": ["StepComponent"]},
    "HAS_PARAMETER": {"domain": ["Part", "Step", "Assembly"], "range": ["Parameter"]},
    "HAS_MATING_FEATURE": {"domain": ["Part"], "range": ["MatingFeature"]},
    "FEATURE_MATES_WITH": {"domain": ["MatingFeature"], "range": ["MatingFeature"]},
    "ENCLOSES": {"domain": ["Assembly", "Part"], "range": ["Part"]},
    "HAS_STEP": {"domain": ["Doc"], "range": ["Step"]},
    "HAS_SUBSTEP": {"domain": ["Step"], "range": ["Step"]},
    "PRECEDES": {"domain": ["Step"], "range": ["Step"]},
    "OPERATES_ON": {"domain": ["Step"], "range": ["Part", "Assembly"]},
    "REQUIRES_PREPROCESS": {"domain": ["Step"], "range": ["Step"]},
    "HAS_PRECONDITION": {"domain": ["Part", "Assembly"], "range": ["Action"]},
    "HAS_ORIENTATION": {"domain": ["Step"], "range": ["Part", "Assembly"]},
    "HAS_ASSEMBLY_DIRECTION": {"domain": ["Step"], "range": ["Part", "Assembly"]},
    "HAS_ACTION": {"domain": ["Step"], "range": ["Action"]},
    "USES_TOOL": {"domain": ["Step"], "range": ["Equipment"]},
    "REQUIRES_FIXTURE": {"domain": ["Step"], "range": ["Equipment"]},
    "USES_MATERIAL": {"domain": ["Step"], "range": ["Material"]},
    "LOCATED_AT": {"domain": ["Step"], "range": ["Workstation"]},
    "FROM_SOURCE": {"domain": ["instance_node", "OpenClaim"], "range": ["Chunk", "Image", "StepComponent"]},
    "CONTAINS": {"domain": ["Doc", "StepFile"], "range": ["Chunk", "Image", "StepComponent"]},
    "HAS_IMAGE": {"domain": ["Chunk"], "range": ["Image"]},
    "EXTRACTED_FROM": {"domain": ["ImageExtract"], "range": ["Image"]},
}

RELATION_ALIASES = {
    "USES_EQUIPMENT": "USES_TOOL",
    "CONSUMES": "USES_MATERIAL",
    "HAS_PARAM": "HAS_PARAMETER",
    "HAS_TECHNICAL_PARAMETER": "HAS_PARAMETER",
    "AT_WORKSTATION": "LOCATED_AT",
    "ASSEMBLED_BY": "HAS_ACTION",
    "HAS_SURFACE": "HAS_FACE",
}

OPEN_RELATION_TYPES = ["RELATED_TO", "MENTIONS", "SUPPORTED_BY", "CO_OCCURS_WITH", "HAS_OPEN_CLAIM", "CLAIM_TARGET"]

SEARCH_PROPERTIES = [
    "name",
    "title",
    "description",
    "step_id",
    "step_no",
    "sequence_index",
    "product_id",
    "assembly_id",
    "part_id",
    "face_id",
    "parameter_id",
    "feature_id",
    "component_id",
    "chunk_id",
    "image_id",
    "predicate_text",
    "evidence_text",
    "head",
    "tail",
    "alias",
]


def _canonical_relation(relation: str) -> str:
    rel = (relation or "").strip().upper()
    return RELATION_ALIASES.get(rel, rel)


def _source_projection(var_name: str = "src") -> str:
    labels_json = json.dumps(SOURCE_LABELS)
    return f"""{{
        node_id: elementId({var_name}),
        labels: labels({var_name}),
        source_id: coalesce(
            {var_name}.doc_id,
            {var_name}.chunk_id,
            {var_name}.image_id,
            {var_name}.extract_id,
            {var_name}.file_path,
            {var_name}.component_id
        ),
        source_type: coalesce(head([label IN labels({var_name}) WHERE label IN {labels_json}]), "unknown"),
        title: coalesce({var_name}.title, {var_name}.file_name, {var_name}.name),
        locator: coalesce(
            {var_name}.locator,
            {var_name}.file_path,
            {var_name}.image_path,
            toString({var_name}.page),
            {var_name}.component_id
        ),
        text_excerpt: coalesce({var_name}.text_excerpt, {var_name}.text, {var_name}.caption),
        properties: properties({var_name})
    }}"""


def _node_projection(var_name: str) -> str:
    return f"""{{
        id: elementId({var_name}),
        labels: labels({var_name}),
        display_name: coalesce(
            {var_name}.name,
            {var_name}.title,
            {var_name}.step_id,
            {var_name}.step_no,
            {var_name}.part_id,
            {var_name}.assembly_id,
            {var_name}.parameter_id,
            {var_name}.feature_id,
            {var_name}.component_id
        ),
        properties: properties({var_name})
    }}"""


def _neo4j_config() -> Dict[str, Optional[str]]:
    return {
        "uri": os.getenv("NEO4J_URI", "bolt://localhost:7687"),
        "username": os.getenv("NEO4J_USERNAME", os.getenv("NEO4J_USER", "neo4j")),
        "password": os.getenv("NEO4J_PASSWORD"),
        "database": os.getenv("NEO4J_DATABASE", "neo4j"),
    }


def _serialize_value(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, list):
        return [_serialize_value(item) for item in value]
    if isinstance(value, tuple):
        return [_serialize_value(item) for item in value]
    if isinstance(value, dict):
        return {str(k): _serialize_value(v) for k, v in value.items()}

    labels = getattr(value, "labels", None)
    rel_type = getattr(value, "type", None)
    if labels is not None:
        return {
            "element_id": getattr(value, "element_id", None),
            "labels": sorted(list(labels)),
            "properties": dict(value),
        }
    if rel_type is not None:
        return {
            "element_id": getattr(value, "element_id", None),
            "type": rel_type,
            "properties": dict(value),
        }
    if hasattr(value, "nodes") and hasattr(value, "relationships"):
        return {
            "nodes": [_serialize_value(node) for node in value.nodes],
            "relationships": [_serialize_value(rel) for rel in value.relationships],
        }
    return str(value)


def _parse_parameters(parameters_json: Optional[str]) -> Dict[str, Any]:
    if not parameters_json:
        return {}
    try:
        data = json.loads(parameters_json)
    except json.JSONDecodeError as exc:
        raise ValueError(f"parameters_json must be valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("parameters_json must decode to an object.")
    return data


def _assert_read_only(cypher: str) -> None:
    if _WRITE_KEYWORDS.search(cypher):
        raise ValueError("Only read-only Cypher queries are allowed in KRA tools.")


def _run_cypher(cypher: str, parameters: Optional[Dict[str, Any]] = None, limit: int = 50) -> List[Dict[str, Any]]:
    _assert_read_only(cypher)
    try:
        from neo4j import GraphDatabase
    except ImportError as exc:
        raise RuntimeError("The neo4j package is not installed in the harness Python environment.") from exc

    config = _neo4j_config()
    if not config["password"]:
        raise RuntimeError("NEO4J_PASSWORD is not set. Configure it in harness/.env or the environment.")

    driver = GraphDatabase.driver(
        config["uri"],
        auth=(config["username"], config["password"]),
    )
    try:
        session_kwargs = {}
        if config["database"]:
            session_kwargs["database"] = config["database"]
        with driver.session(**session_kwargs) as session:
            result = session.run(cypher, parameters or {})
            rows = []
            for idx, record in enumerate(result):
                if idx >= limit:
                    break
                rows.append({key: _serialize_value(record[key]) for key in record.keys()})
            return rows
    finally:
        driver.close()


def _format_cypher_error(exc: Exception) -> str:
    message = str(exc)
    if "Expected to be RELATIONSHIP" in message or "type()" in message:
        return (
            "Invalid Cypher: 'type()' can only be used on relationship variables. "
            "Use labels(n) for node labels or type(r) for relationships."
        )
    return message


def _run_cypher_safe(cypher: str, parameters: Optional[Dict[str, Any]] = None, limit: int = 50) -> str:
    try:
        rows = _run_cypher(cypher, parameters, limit=limit)
        return _json({"ok": True, "rows": rows})
    except Exception as exc:  # noqa: BLE001
        return _json({"ok": False, "error": _format_cypher_error(exc)})


@tool
def kg_schema_peek() -> str:
    """Peek the ontology/schema layer used for KRA query planning."""

    core_ontology = {
        "ontology_tuple": "O=(C,R,H,A)",
        "concept_layers": CONCEPT_LAYERS,
        "relations": RELATION_DOMAINS,
        "relation_aliases": RELATION_ALIASES,
        "open_auxiliary_layer": {
            "nodes": ["OpenEntity", "OpenClaim"],
            "stable_claim_edges": ["HAS_OPEN_CLAIM", "CLAIM_TARGET", "FROM_SOURCE"],
            "allowed_open_relation_tokens": OPEN_RELATION_TYPES,
            "use_for": [
                "drawing notes not covered by fixed ontology relations",
                "technical requirements and local annotations",
                "uncertain or non-canonical relation phrases",
                "evidence for KRA retrieval, not hard APO constraints",
            ],
        },
        "drawing_focused_relations": [
            "HAS_PARAMETER",
            "HAS_MATING_FEATURE",
            "FEATURE_MATES_WITH",
            "HAS_ORIENTATION",
            "HAS_ASSEMBLY_DIRECTION",
            "REQUIRES_FIXTURE",
            "HAS_PRECONDITION",
        ],
        "admission_rule": (
            "Core triples must use declared relation domains/ranges and carry sigma/source mapping. "
            "OpenClaim/OpenEntity records are retrieval evidence only and must not become hard APO constraints without corroboration."
        ),
        "max_hops_default": 2,
    }

    try:
        graph_stats = json.loads(kg_get_graph_statistics.invoke({}))
    except Exception as exc:  # noqa: BLE001
        graph_stats = {"error": str(exc)}
    return _json({"core_ontology": core_ontology, "graph_statistics": graph_stats})


@tool
def kg_health_check() -> str:
    """Check whether the Neo4j graph is reachable and return database metadata."""

    cypher = "RETURN 1 AS ok"
    try:
        rows = _run_cypher(cypher, limit=1)
        return _json({"ok": True, "config": {**_neo4j_config(), "password": "***"}, "rows": rows})
    except Exception as exc:  # noqa: BLE001 - tool must report structured failures.
        return _json({"ok": False, "error": str(exc), "config": {**_neo4j_config(), "password": "***"}})


@tool
def kg_get_graph_statistics() -> str:
    """Return node-label and relationship-type counts for the active Neo4j database."""

    node_rows = _run_cypher(
        """
        MATCH (n)
        RETURN labels(n) AS labels, count(*) AS count
        ORDER BY count DESC
        """,
        limit=200,
    )
    rel_rows = _run_cypher(
        """
        MATCH ()-[r]->()
        RETURN type(r) AS type, count(*) AS count
        ORDER BY count DESC
        """,
        limit=200,
    )
    return _json({"nodes": node_rows, "relationships": rel_rows})


@tool
def kg_search_entities(keyword: str, limit: int = 20) -> str:
    """Search graph nodes by common name/title/text properties."""

    cypher = """
    MATCH (n)
    WHERE any(prop IN $search_properties
              WHERE n[prop] IS NOT NULL AND toString(n[prop]) CONTAINS $keyword)
    RETURN elementId(n) AS element_id, labels(n) AS labels, properties(n) AS properties
    LIMIT $limit
    """
    return _json(
        _run_cypher(
            cypher,
            {"keyword": keyword, "limit": int(limit), "search_properties": SEARCH_PROPERTIES},
            limit=int(limit),
        )
    )


@tool
def kg_entity_resolve(mention: str, expected_type: str = "", limit: int = 10) -> str:
    """Resolve a fuzzy entity mention to candidate Neo4j entities."""

    label_filter = ""
    if expected_type:
        label_filter = "AND $expected_type IN labels(n)"
    cypher = f"""
    MATCH (n)
    WHERE any(prop IN $search_properties
              WHERE n[prop] IS NOT NULL AND toString(n[prop]) CONTAINS $mention)
          {label_filter}
    RETURN elementId(n) AS entity_id,
           labels(n) AS labels,
           coalesce(n.name, n.title, n.step_id, n.step_no, n.product_id, n.assembly_id, n.part_id, n.parameter_id, n.feature_id, n.component_id) AS display_name,
           properties(n) AS properties
    LIMIT $limit
    """
    rows = _run_cypher(
        cypher,
        {
            "mention": mention,
            "expected_type": expected_type,
            "limit": int(limit),
            "search_properties": SEARCH_PROPERTIES,
        },
        limit=int(limit),
    )
    return _json(
        {
            "mention": mention,
            "expected_type": expected_type or None,
            "candidates": rows,
            "human_review_required": len(rows) != 1,
        }
    )


@tool
def kg_get_product_process_steps(product_name: str, limit: int = 80) -> str:
    """Retrieve traceable process steps related to a product name."""

    source_projection = _source_projection("src")
    cypher = """
    OPTIONAL MATCH (prod:Product)
    WHERE prod.name CONTAINS $product_name OR toString(prod.product_id) CONTAINS $product_name
    MATCH (doc:Doc)-[:HAS_STEP]->(step:Step)
    OPTIONAL MATCH (step)-[:FROM_SOURCE]->(src)
    WITH prod, step, doc,
         [s IN collect(DISTINCT SOURCE_PROJECTION) WHERE s.node_id IS NOT NULL][0..5] AS sources
    ORDER BY step.step_no, step.sequence_index
    RETURN elementId(prod) AS product_node_id,
           coalesce(prod.name, $product_name) AS product_name,
           elementId(step) AS step_node_id,
           coalesce(step.step_no, step.step_id, step.sequence_index) AS step_no,
           coalesce(step.name, step.title) AS title,
           coalesce(step.description, step.search_text) AS description,
           elementId(doc) AS document_node_id,
           coalesce(doc.name, doc.title, doc.file_path, doc.doc_id) AS source_document,
           sources
    LIMIT $limit
    """.replace("SOURCE_PROJECTION", source_projection)
    return _json(_run_cypher(cypher, {"product_name": product_name, "limit": int(limit)}, limit=int(limit)))


@tool
def kg_get_step_context(step_no: str, limit: int = 30) -> str:
    """Retrieve actions, resources, parameters, outputs, and source chunks for a process step."""

    source_projection = _source_projection("src")
    cypher = """
    MATCH (step:Step)
    WHERE toString(step.step_no) = $step_no
       OR toString(step.step_id) = $step_no
       OR coalesce(step.name, step.title, "") CONTAINS $step_no
       OR coalesce(step.description, step.search_text, "") CONTAINS $step_no
    OPTIONAL MATCH (step)-[:HAS_ACTION]->(action:Action)
    OPTIONAL MATCH (step)-[:USES_TOOL|REQUIRES_FIXTURE]->(equip:Equipment)
    OPTIONAL MATCH (step)-[:USES_MATERIAL]->(material:Material)
    OPTIONAL MATCH (step)-[:OUTPUTS]->(sink)
    OPTIONAL MATCH (step)-[:HAS_PARAMETER]->(param:Parameter)
    OPTIONAL MATCH (step)-[op:OPERATES_ON]->(part:Part)
    OPTIONAL MATCH (step)-[:HAS_ORIENTATION|HAS_ASSEMBLY_DIRECTION]->(oriented)
    OPTIONAL MATCH (doc:Doc)-[:HAS_STEP]->(step)
    OPTIONAL MATCH (step)-[:FROM_SOURCE]->(src)
    RETURN elementId(step) AS step_node_id,
           coalesce(step.step_no, step.step_id) AS step_no,
           coalesce(step.name, step.title) AS title,
           coalesce(step.description, step.search_text) AS description,
           collect(DISTINCT properties(action)) AS actions,
           collect(DISTINCT properties(equip)) AS equipment,
           collect(DISTINCT properties(material)) AS materials,
           collect(DISTINCT properties(sink)) AS outputs,
           collect(DISTINCT properties(param)) AS params,
           collect(DISTINCT {role: op.role, part: properties(part), part_node_id: elementId(part)}) AS operated_parts,
           collect(DISTINCT {labels: labels(oriented), properties: properties(oriented), node_id: elementId(oriented)}) AS orientation_targets,
           elementId(doc) AS document_node_id,
           coalesce(doc.name, doc.title, doc.file_path, doc.doc_id) AS source_document,
           [s IN collect(DISTINCT SOURCE_PROJECTION) WHERE s.node_id IS NOT NULL][0..10] AS sources
    LIMIT $limit
    """.replace("SOURCE_PROJECTION", source_projection)
    return _json(_run_cypher(cypher, {"step_no": step_no, "limit": int(limit)}, limit=int(limit)))


@tool
def kg_trace_part_to_process(part_name: str, limit: int = 50) -> str:
    """Find process steps and KG records related to a part or subassembly name."""

    source_projection = _source_projection("src")
    cypher = """
    MATCH (step:Step)-[op:OPERATES_ON]->(part:Part)
    WHERE any(prop IN ["name", "part_id", "path", "component_name", "component_id"]
              WHERE part[prop] IS NOT NULL AND toString(part[prop]) CONTAINS $part_name)
       OR coalesce(step.name, step.title, "") CONTAINS $part_name
       OR coalesce(step.description, step.search_text, "") CONTAINS $part_name
    OPTIONAL MATCH (doc:Doc)-[:HAS_STEP]->(step)
    OPTIONAL MATCH (step)-[:FROM_SOURCE]->(src)
    WITH step, op, part, doc, [s IN collect(DISTINCT SOURCE_PROJECTION) WHERE s.node_id IS NOT NULL][0..5] AS sources
    ORDER BY step.step_no, step.sequence_index
    RETURN elementId(step) AS step_node_id,
           coalesce(step.step_no, step.step_id) AS step_no,
           coalesce(step.name, step.title) AS title,
           coalesce(step.description, step.search_text) AS description,
           op.role AS part_role,
           elementId(part) AS part_node_id,
           properties(part) AS part,
           elementId(doc) AS document_node_id,
           coalesce(doc.name, doc.title, doc.file_path, doc.doc_id) AS source_document,
           sources
    LIMIT $limit
    """.replace("SOURCE_PROJECTION", source_projection)
    rows = _run_cypher(cypher, {"part_name": part_name, "limit": int(limit)}, limit=int(limit))
    if rows:
        return _json(rows)

    fallback = """
    MATCH (n)
    WHERE any(prop IN $search_properties
              WHERE n[prop] IS NOT NULL AND toString(n[prop]) CONTAINS $part_name)
    OPTIONAL MATCH p=(n)-[r]-(m)
    RETURN elementId(n) AS node_id,
           labels(n) AS labels,
           properties(n) AS properties,
           collect(DISTINCT {rel: type(r), neighbor_id: elementId(m), neighbor_labels: labels(m), neighbor: properties(m)})[0..10] AS neighborhood
    LIMIT $limit
    """
    return _json(
        _run_cypher(
            fallback,
            {"part_name": part_name, "limit": int(limit), "search_properties": SEARCH_PROPERTIES},
            limit=int(limit),
        )
    )


@tool
def kg_path_query(
    seed_mention: str,
    relation_types_csv: str = "",
    max_hops: int = 2,
    limit: int = 30,
) -> str:
    """Run ontology-bounded multi-hop traversal from a seed mention."""

    max_hops = max(1, min(int(max_hops), 5))
    relation_types = [_canonical_relation(item) for item in relation_types_csv.split(",") if item.strip()]
    unknown_relations = [
        rel for rel in relation_types
        if rel not in RELATION_DOMAINS and rel not in OPEN_RELATION_TYPES
    ]
    if unknown_relations:
        return _json(
            {
                "ok": False,
                "error": "Unknown relation type(s) for ontology-bounded traversal.",
                "unknown_relations": unknown_relations,
                "known_relations": sorted(RELATION_DOMAINS),
                "relation_aliases": RELATION_ALIASES,
            }
        )
    rel_filter = ""
    if relation_types:
        rel_filter = "WHERE all(rel IN relationships(p) WHERE type(rel) IN $relation_types)"

    cypher = f"""
    MATCH (seed)
    WHERE any(prop IN $search_properties
              WHERE seed[prop] IS NOT NULL AND toString(seed[prop]) CONTAINS $seed_mention)
    MATCH p=(seed)-[*1..{max_hops}]-(neighbor)
    {rel_filter}
    RETURN elementId(seed) AS seed_id,
           labels(seed) AS seed_labels,
           properties(seed) AS seed_properties,
           [node IN nodes(p) | {_node_projection("node")}] AS nodes,
           [rel IN relationships(p) | {{
               id: elementId(rel),
               type: type(rel),
               start_node_id: elementId(startNode(rel)),
               end_node_id: elementId(endNode(rel)),
               properties: properties(rel),
               sigma: {{
                   source_type: rel.sigma_source_type,
                   source_id: rel.sigma_source_id,
                   locator: rel.sigma_locator,
                   text_excerpt: rel.sigma_excerpt
               }}
           }}] AS relationships
    LIMIT $limit
    """
    return _json(
        _run_cypher(
            cypher,
            {
                "seed_mention": seed_mention,
                "relation_types": relation_types,
                "limit": int(limit),
                "search_properties": SEARCH_PROPERTIES,
            },
            limit=int(limit),
        )
    )


@tool
def kg_get_drawing_context(entity_mention: str, limit: int = 40) -> str:
    """Retrieve drawing-oriented fixed-ontology facts around a part, assembly, step, parameter, or mating feature."""

    direct_relation_types = [
        "HAS_PARAMETER",
        "HAS_MATING_FEATURE",
        "FEATURE_MATES_WITH",
        "HAS_FACE",
        "HAS_MATING",
        "HAS_ORIENTATION",
        "HAS_ASSEMBLY_DIRECTION",
        "REQUIRES_FIXTURE",
        "HAS_PRECONDITION",
    ]
    relation_pattern = "|".join(direct_relation_types)
    source_projection = _source_projection("src")
    cypher = f"""
    MATCH (anchor)
    WHERE any(prop IN $search_properties
              WHERE anchor[prop] IS NOT NULL AND toString(anchor[prop]) CONTAINS $entity_mention)
      AND any(label IN labels(anchor)
              WHERE label IN ["Part", "Assembly", "Step", "Parameter", "MatingFeature", "Equipment", "Face"])
    OPTIONAL MATCH (anchor)-[r:{relation_pattern}]-(neighbor)
    OPTIONAL MATCH (anchor)-[:FROM_SOURCE]->(src)
    WITH anchor,
         [item IN collect(DISTINCT CASE WHEN r IS NULL THEN NULL ELSE {{
            rel_id: elementId(r),
            type: type(r),
            start_node_id: elementId(startNode(r)),
            end_node_id: elementId(endNode(r)),
            properties: properties(r),
            sigma: {{
                source_type: r.sigma_source_type,
                source_id: r.sigma_source_id,
                locator: r.sigma_locator,
                text_excerpt: r.sigma_excerpt
            }},
            neighbor: {_node_projection("neighbor")}
         }} END) WHERE item IS NOT NULL][0..$limit] AS drawing_relations,
         [s IN collect(DISTINCT {source_projection}) WHERE s.node_id IS NOT NULL][0..10] AS sources
    RETURN {_node_projection("anchor")} AS anchor,
           drawing_relations,
           sources
    LIMIT $limit
    """
    return _json(
        _run_cypher(
            cypher,
            {
                "entity_mention": entity_mention,
                "limit": int(limit),
                "search_properties": SEARCH_PROPERTIES,
            },
            limit=int(limit),
        )
    )


@tool
def kg_search_open_knowledge(query: str, limit: int = 30) -> str:
    """Search ontology-free OpenClaim/OpenEntity auxiliary knowledge with provenance."""

    source_projection = _source_projection("src")
    cypher = """
    MATCH (claim:OpenClaim)
    WHERE any(prop IN ["head", "tail", "predicate_text", "evidence_text"]
              WHERE claim[prop] IS NOT NULL AND toString(claim[prop]) CONTAINS $query)
    OPTIONAL MATCH (claim)-[:FROM_SOURCE]->(src)
    RETURN elementId(claim) AS claim_node_id,
           claim.relation_id AS relation_id,
           claim.head AS head,
           claim.predicate_text AS predicate_text,
           claim.tail AS tail,
           claim.evidence_text AS evidence_text,
           claim.confidence AS confidence,
           claim.source_type AS source_type,
           claim.source_id AS source_id,
           claim.locator AS locator,
           properties(claim) AS properties,
           [s IN collect(DISTINCT SOURCE_PROJECTION) WHERE s.node_id IS NOT NULL][0..5] AS sources
    ORDER BY claim.confidence DESC
    LIMIT $limit
    """.replace("SOURCE_PROJECTION", source_projection)
    return _json(_run_cypher(cypher, {"query": query, "limit": int(limit)}, limit=int(limit)))


@tool
def kg_read_only_cypher(cypher_query: str, parameters_json: str = "{}", limit: int = 50) -> str:
    """Run a custom read-only Cypher query with JSON parameters."""

    parameters = _parse_parameters(parameters_json)
    return _run_cypher_safe(cypher_query, parameters, limit=int(limit))


KG_TOOLS = [
    kg_schema_peek,
    kg_health_check,
    kg_get_graph_statistics,
    kg_search_entities,
    kg_entity_resolve,
    kg_get_product_process_steps,
    kg_get_step_context,
    kg_get_drawing_context,
    kg_search_open_knowledge,
    kg_trace_part_to_process,
    kg_path_query,
    kg_read_only_cypher,
]


__all__ = [
    "KG_TOOLS",
    "kg_entity_resolve",
    "kg_get_graph_statistics",
    "kg_get_drawing_context",
    "kg_get_product_process_steps",
    "kg_get_step_context",
    "kg_health_check",
    "kg_path_query",
    "kg_read_only_cypher",
    "kg_schema_peek",
    "kg_search_open_knowledge",
    "kg_search_entities",
    "kg_trace_part_to_process",
]
