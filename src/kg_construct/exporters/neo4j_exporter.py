"""Neo4j exporter for ontology-aligned traceable triples."""

from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

try:
    from langchain_neo4j import Neo4jGraph
    _HAS_NEO4J = True
except ImportError:
    _HAS_NEO4J = False

from ..config import Neo4jConfig
from ..models import OpenKnowledgeRelation, PipelineArtifact, SourceRef, TraceableTriple
from ..ontology import AssemblyOntology, default_ontology

logger = logging.getLogger(__name__)


class Neo4jExporter:
    """Export schema, source layer, and instance layer to Neo4j."""

    def __init__(self, config: Optional[Neo4jConfig] = None, ontology: Optional[AssemblyOntology] = None):
        if not _HAS_NEO4J:
            raise ImportError("langchain-neo4j is not installed. Install with: pip install langchain-neo4j")
        self.config = config or Neo4jConfig()
        self.ontology = ontology or default_ontology
        self.graph: Optional[Neo4jGraph] = None

    def connect(self) -> None:
        self.graph = Neo4jGraph(
            url=self.config.uri,
            username=self.config.username,
            password=self.config.password,
            database=self.config.database,
        )
        logger.info("Connected to Neo4j: %s / %s", self.config.uri, self.config.database)

    def close(self) -> None:
        self.graph = None

    def health_check(self) -> bool:
        try:
            if not self.graph:
                self.connect()
            self.graph.query("RETURN 1")
            return True
        except Exception as e:
            logger.warning("Neo4j connection failed: %s", e)
            return False

    def ensure_schema(self) -> None:
        if not self.graph:
            self.connect()

        constraints = [
            ("Doc", "doc_id"),
            ("Chunk", "chunk_id"),
            ("Image", "image_id"),
            ("ImageExtract", "extract_id"),
            ("StepFile", "file_path"),
            ("StepComponent", "component_id"),
            ("Step", "step_id"),
            ("Product", "product_id"),
            ("Assembly", "assembly_id"),
            ("Part", "part_id"),
            ("Face", "face_id"),
            ("JointType", "name"),
            ("Action", "name"),
            ("Equipment", "name"),
            ("Workstation", "name"),
            ("Material", "name"),
            ("Parameter", "parameter_id"),
            ("MatingFeature", "feature_id"),
            ("OntologyClass", "name"),
            ("OntologyRelation", "name"),
            ("OpenEntity", "entity_id"),
            ("OpenClaim", "relation_id"),
        ]
        for label, key in constraints:
            try:
                self.graph.query(f"CREATE CONSTRAINT IF NOT EXISTS FOR (n:{label}) REQUIRE n.{key} IS UNIQUE")
            except Exception as e:
                logger.warning("Constraint creation failed for %s.%s: %s", label, key, e)

        indexes = [
            "CREATE INDEX IF NOT EXISTS FOR (c:Chunk) ON (c.page)",
            "CREATE INDEX IF NOT EXISTS FOR (img:Image) ON (img.semantic_category)",
            "CREATE INDEX IF NOT EXISTS FOR (p:Part) ON (p.name)",
            "CREATE INDEX IF NOT EXISTS FOR (s:Step) ON (s.sequence_index)",
            "CREATE INDEX IF NOT EXISTS FOR (p:Parameter) ON (p.name)",
            "CREATE INDEX IF NOT EXISTS FOR (f:MatingFeature) ON (f.name)",
            "CREATE INDEX IF NOT EXISTS FOR (e:OpenEntity) ON (e.name)",
            "CREATE INDEX IF NOT EXISTS FOR (c:OpenClaim) ON (c.predicate_text)",
        ]
        for stmt in indexes:
            try:
                self.graph.query(stmt)
            except Exception:
                pass

    def export_schema_layer(self) -> None:
        payload = self.ontology.schema_payload()
        for class_name in payload["concept_classes"]:
            self.graph.query(
                "MERGE (c:OntologyClass {name: $name}) SET c.updated_at = $updated_at",
                params={"name": class_name, "updated_at": datetime.now().isoformat()},
            )
        for rel, spec in payload["relations"].items():
            self.graph.query(
                """
                MERGE (r:OntologyRelation {name: $name})
                SET r.domain = $domain,
                    r.range = $range,
                    r.updated_at = $updated_at
                """,
                params={"name": rel, "domain": spec["domain"], "range": spec["range"], "updated_at": datetime.now().isoformat()},
            )

    def export_all(self, artifacts: List[PipelineArtifact]) -> Dict[str, Any]:
        self.ensure_schema()
        self.export_schema_layer()
        report = {"artifacts": [], "total_triples": 0, "total_open_knowledge": 0, "errors": []}
        for i, artifact in enumerate(artifacts):
            try:
                result = self.export_artifact(artifact)
                report["artifacts"].append(result)
                report["total_triples"] += result.get("triples", 0)
                report["total_open_knowledge"] += result.get("open_knowledge", 0)
                logger.info("Exported [%s/%s]: %s", i + 1, len(artifacts), artifact.source_file)
            except Exception as e:
                logger.error("Export failed [%s/%s]: %s - %s", i + 1, len(artifacts), artifact.source_file, e)
                report["errors"].append({"file": artifact.source_file, "error": str(e)})
        return report

    def export_artifact(self, artifact: PipelineArtifact) -> Dict[str, Any]:
        if not self.graph:
            self.connect()

        count = 0
        for triple in artifact.triples:
            self._export_triple(triple)
            count += 1
        open_count = 0
        for relation in artifact.open_knowledge:
            self._export_open_relation(relation)
            open_count += 1
        return {
            "source_file": artifact.source_file,
            "triples": count,
            "open_knowledge": open_count,
            "validation_report": artifact.validation_report,
        }

    def _export_triple(self, triple: TraceableTriple) -> None:
        rel = self._safe_token(self.ontology.canonical_relation(triple.relation))
        head_label = self._safe_token(triple.head_label)
        tail_label = self._safe_token(triple.tail_label)
        head_key = self.ontology.node_key(triple.head_label)
        tail_key = self.ontology.node_key(triple.tail_label)

        head_props = dict(triple.head_properties or {})
        tail_props = dict(triple.tail_properties or {})
        head_props.setdefault(head_key, triple.head)
        tail_props.setdefault(tail_key, triple.tail)
        head_props.setdefault("updated_at", datetime.now().isoformat())
        tail_props.setdefault("updated_at", datetime.now().isoformat())

        self._merge_node(head_label, head_key, triple.head, head_props)
        self._merge_node(tail_label, tail_key, triple.tail, tail_props)

        rel_props = dict(triple.properties or {})
        rel_props.update({
            "confidence": float(triple.confidence),
            "sigma_source_type": triple.sigma.source_type,
            "sigma_source_id": triple.sigma.source_id,
            "sigma_locator": triple.sigma.locator,
            "sigma_excerpt": triple.sigma.text_excerpt,
            "sigma_metadata": json.dumps(triple.sigma.metadata or {}, ensure_ascii=False),
            "updated_at": datetime.now().isoformat(),
        })

        self.graph.query(
            f"""
            MATCH (h:{head_label} {{{head_key}: $head_value}})
            MATCH (t:{tail_label} {{{tail_key}: $tail_value}})
            MERGE (h)-[r:{rel}]->(t)
            SET r += $props
            """,
            params={"head_value": triple.head, "tail_value": triple.tail, "props": rel_props},
        )

        if rel != "FROM_SOURCE":
            source_ref = self._source_node_ref(triple.sigma)
            if source_ref:
                self._export_from_source(head_label, head_key, triple.head, source_ref, triple.sigma)

    def _export_open_relation(self, relation: OpenKnowledgeRelation) -> None:
        rel = self._safe_open_token(relation.relation_type or "RELATED_TO")
        head_id = self._open_entity_id(relation.head)
        tail_id = self._open_entity_id(relation.tail)
        now = datetime.now().isoformat()

        head_props = {
            "entity_id": head_id,
            "name": relation.head,
            "entity_type": relation.head_type,
            "updated_at": now,
        }
        tail_props = {
            "entity_id": tail_id,
            "name": relation.tail,
            "entity_type": relation.tail_type,
            "updated_at": now,
        }
        claim_props = {
            "relation_id": relation.relation_id,
            "head": relation.head,
            "tail": relation.tail,
            "predicate_text": relation.predicate_text,
            "evidence_text": relation.evidence_text,
            "confidence": float(relation.confidence),
            "source_type": relation.sigma.source_type,
            "source_id": relation.sigma.source_id,
            "locator": relation.sigma.locator,
            "metadata": json.dumps(relation.sigma.metadata or {}, ensure_ascii=False),
            "updated_at": now,
        }
        claim_props.update(relation.properties or {})

        self._merge_node("OpenEntity", "entity_id", head_id, head_props)
        self._merge_node("OpenEntity", "entity_id", tail_id, tail_props)
        self._merge_node("OpenClaim", "relation_id", relation.relation_id, claim_props)

        rel_props = {
            "relation_id": relation.relation_id,
            "predicate_text": relation.predicate_text,
            "evidence_text": relation.evidence_text,
            "confidence": float(relation.confidence),
            "sigma_source_type": relation.sigma.source_type,
            "sigma_source_id": relation.sigma.source_id,
            "sigma_locator": relation.sigma.locator,
            "sigma_excerpt": relation.sigma.text_excerpt,
            "sigma_metadata": json.dumps(relation.sigma.metadata or {}, ensure_ascii=False),
            "updated_at": now,
        }
        rel_props.update(relation.properties or {})

        self.graph.query(
            f"""
            MATCH (h:OpenEntity {{entity_id: $head_id}})
            MATCH (t:OpenEntity {{entity_id: $tail_id}})
            MERGE (h)-[r:{rel} {{relation_id: $relation_id}}]->(t)
            SET r += $props
            """,
            params={
                "head_id": head_id,
                "tail_id": tail_id,
                "relation_id": relation.relation_id,
                "props": rel_props,
            },
        )
        self.graph.query(
            """
            MATCH (h:OpenEntity {entity_id: $head_id})
            MATCH (t:OpenEntity {entity_id: $tail_id})
            MATCH (c:OpenClaim {relation_id: $relation_id})
            MERGE (h)-[:HAS_OPEN_CLAIM]->(c)
            MERGE (c)-[:CLAIM_TARGET]->(t)
            """,
            params={"head_id": head_id, "tail_id": tail_id, "relation_id": relation.relation_id},
        )

        source_ref = self._source_node_ref(relation.sigma)
        if source_ref:
            self._export_open_source_link(relation.relation_id, source_ref, relation.sigma)

    def _merge_node(self, label: str, key: str, value: str, props: Dict[str, Any]) -> None:
        self.graph.query(
            f"MERGE (n:{label} {{{key}: $value}}) SET n += $props",
            params={"value": value, "props": props},
        )

    def _export_from_source(self, head_label: str, head_key: str, head_value: str, source_ref: Tuple[str, str, str], sigma: SourceRef) -> None:
        src_label, src_key, src_value = source_ref
        self.graph.query(
            f"""
            MERGE (src:{src_label} {{{src_key}: $src_value}})
            WITH src
            MATCH (n:{head_label} {{{head_key}: $head_value}})
            MERGE (n)-[r:FROM_SOURCE]->(src)
            SET r.extraction_method = $method,
                r.confidence = $confidence,
                r.locator = $locator,
                r.updated_at = $updated_at
            """,
            params={
                "src_value": src_value,
                "head_value": head_value,
                "method": self._source_method(source_ref[0]),
                "confidence": 1.0,
                "locator": sigma.locator,
                "updated_at": datetime.now().isoformat(),
            },
        )

    def _export_open_source_link(self, relation_id: str, source_ref: Tuple[str, str, str], sigma: SourceRef) -> None:
        src_label, src_key, src_value = source_ref
        self.graph.query(
            f"""
            MERGE (src:{src_label} {{{src_key}: $src_value}})
            WITH src
            MATCH (claim:OpenClaim {{relation_id: $relation_id}})
            MERGE (claim)-[r:FROM_SOURCE]->(src)
            SET r.extraction_method = $method,
                r.confidence = $confidence,
                r.locator = $locator,
                r.updated_at = $updated_at
            """,
            params={
                "src_value": src_value,
                "relation_id": relation_id,
                "method": self._source_method(source_ref[0]),
                "confidence": 1.0,
                "locator": sigma.locator,
                "updated_at": datetime.now().isoformat(),
            },
        )

    def _source_node_ref(self, sigma: SourceRef) -> Optional[Tuple[str, str, str]]:
        stype = (sigma.source_type or "").lower()
        if stype in {"document", "doc"}:
            return "Doc", "doc_id", sigma.source_id
        if stype in {"document_chunk", "chunk"}:
            return "Chunk", "chunk_id", sigma.source_id
        if stype == "image":
            return "Image", "image_id", sigma.source_id
        if stype == "step_component":
            return "StepComponent", "component_id", sigma.source_id
        if stype in {"step_file", "step_model"}:
            return "StepFile", "file_path", sigma.locator or sigma.source_id
        return None

    @staticmethod
    def _source_method(source_label: str) -> str:
        return {
            "Chunk": "text_llm",
            "Image": "image_vlm",
            "StepComponent": "step_geometry",
            "StepFile": "step_geometry",
            "Doc": "text_llm",
        }.get(source_label, "unknown")

    def _safe_token(self, token: str) -> str:
        allowed = set(self.ontology.concept_classes) | set(self.ontology.relation_domains) | {"OntologyClass", "OntologyRelation"}
        if token not in allowed:
            raise ValueError(f"Unsafe or unknown Neo4j token: {token}")
        return token

    @staticmethod
    def _safe_open_token(token: str) -> str:
        rel = (token or "RELATED_TO").strip().upper()
        rel = "".join(ch if ch.isalnum() else "_" for ch in rel)
        rel = "_".join(part for part in rel.split("_") if part)
        if not rel or rel[0].isdigit():
            return "RELATED_TO"
        return rel

    @staticmethod
    def _open_entity_id(name: str) -> str:
        import hashlib

        return f"open_{hashlib.md5(name.strip().lower().encode('utf-8')).hexdigest()[:16]}"



