"""Executable ontology constraints for the assembly-process KG pipeline.

The definitions in this module mirror Section 3.2 of the manuscript:
O = (C, R, H, A), traceable triples, type legality, uniqueness merging,
and source-layer anchoring.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from .models import OpenKnowledgeRelation, SourceRef, TraceableTriple


SOURCE_LABELS = {"Doc", "Chunk", "Image", "ImageExtract", "StepFile", "StepComponent"}

CONCEPT_CLASSES = {
    # Process layer
    "Step",
    "Action",
    "Equipment",
    "Workstation",
    "Material",
    "Parameter",
    # Product and geometry layer
    "Product",
    "Assembly",
    "Part",
    "Face",
    "JointType",
    "MatingFeature",
    # Source layer
    *SOURCE_LABELS,
}

RELATION_DOMAINS: Dict[str, Tuple[Tuple[str, ...], Tuple[str, ...]]] = {
    # Product structure and geometry
    "HAS_ASSEMBLY": (("Product",), ("Assembly",)),
    "HAS_COMPONENT": (("Assembly",), ("Assembly", "Part")),
    "HAS_FACE": (("Part",), ("Face",)),
    "HAS_MATING": (("Part", "Assembly"), ("Part", "Assembly")),
    "JOINED_BY": (("Part",), ("JointType",)),
    "MAPS_TO": (("Part",), ("StepComponent",)),
    "HAS_PARAMETER": (("Part", "Step", "Assembly"), ("Parameter",)),
    "HAS_MATING_FEATURE": (("Part",), ("MatingFeature",)),
    "FEATURE_MATES_WITH": (("MatingFeature",), ("MatingFeature",)),
    "ENCLOSES": (("Assembly", "Part"), ("Part",)),
    # Process
    "HAS_STEP": (("Doc",), ("Step",)),
    "HAS_SUBSTEP": (("Step",), ("Step",)),
    "PRECEDES": (("Step",), ("Step",)),
    "OPERATES_ON": (("Step",), ("Part", "Assembly")),
    "REQUIRES_PREPROCESS": (("Step",), ("Step",)),
    "HAS_PRECONDITION": (("Part", "Assembly"), ("Action",)),
    "HAS_ORIENTATION": (("Step",), ("Part", "Assembly")),
    "HAS_ASSEMBLY_DIRECTION": (("Step",), ("Part", "Assembly")),
    # Resources
    "HAS_ACTION": (("Step",), ("Action",)),
    "USES_TOOL": (("Step",), ("Equipment",)),
    "REQUIRES_FIXTURE": (("Step",), ("Equipment",)),
    "USES_MATERIAL": (("Step",), ("Material",)),
    "LOCATED_AT": (("Step",), ("Workstation",)),
    # Source layer
    "FROM_SOURCE": (tuple(CONCEPT_CLASSES - SOURCE_LABELS), ("Chunk", "Image", "StepComponent")),
    "CONTAINS": (("Doc", "StepFile"), ("Chunk", "Image", "StepComponent")),
    "HAS_IMAGE": (("Chunk",), ("Image",)),
    "EXTRACTED_FROM": (("ImageExtract",), ("Image",)),
}

RELATION_ALIASES = {
    "USES_EQUIPMENT": "USES_TOOL",
    "CONSUMES": "USES_MATERIAL",
    "HAS_PARAM": "HAS_PARAMETER",
    "HAS_TECHNICAL_PARAMETER": "HAS_PARAMETER",
    "AT_WORKSTATION": "LOCATED_AT",
    "FROM": "HAS_STEP",
    "IMAGEINFO_EXTRACT": "EXTRACTED_FROM",
    "imageInfo_extract": "EXTRACTED_FROM",
}

UNIQUE_KEY_BY_LABEL = {
    "Doc": "doc_id",
    "Chunk": "chunk_id",
    "Image": "image_id",
    "ImageExtract": "extract_id",
    "StepFile": "file_path",
    "StepComponent": "component_id",
    "Step": "step_id",
    "Part": "part_id",
    "Face": "face_id",
    "Action": "name",
    "Equipment": "name",
    "Workstation": "name",
    "Material": "name",
    "Parameter": "parameter_id",
    "Product": "product_id",
    "Assembly": "assembly_id",
    "JointType": "name",
    "MatingFeature": "feature_id",
}


@dataclass
class ValidationIssue:
    triple: Dict[str, Any]
    reason: str


@dataclass
class ValidationReport:
    accepted: List[TraceableTriple] = field(default_factory=list)
    rejected: List[ValidationIssue] = field(default_factory=list)
    merged_count: int = 0
    generated_count: int = 0


@dataclass
class OpenKnowledgeValidationReport:
    accepted: List[OpenKnowledgeRelation] = field(default_factory=list)
    rejected: List[ValidationIssue] = field(default_factory=list)
    merged_count: int = 0


class AssemblyOntology:
    """Small executable schema for manuscript Section 3.2."""

    concept_classes = CONCEPT_CLASSES
    relation_domains = RELATION_DOMAINS
    relation_aliases = RELATION_ALIASES
    unique_key_by_label = UNIQUE_KEY_BY_LABEL

    def canonical_relation(self, relation: str) -> str:
        rel = relation.strip()
        return self.relation_aliases.get(rel, self.relation_aliases.get(rel.upper(), rel.upper()))

    def is_source_label(self, label: str) -> bool:
        return label in SOURCE_LABELS

    def node_key(self, label: str) -> str:
        return self.unique_key_by_label.get(label, "name")

    def entity_id(self, label: str, name: str, properties: Optional[Mapping[str, Any]] = None) -> str:
        props = properties or {}
        key = self.node_key(label)
        value = props.get(key) or props.get("id") or name
        if label == "Part" and not props.get("part_id"):
            value = self._stable_id("part", name)
        if label == "Parameter" and not props.get("parameter_id"):
            value = self._stable_id("param", f"{props.get('belongs_to', '')}:{name}:{props.get('value', '')}:{props.get('unit', '')}")
        if label == "MatingFeature" and not props.get("feature_id"):
            value = self._stable_id("feature", f"{props.get('belongs_to_part', '')}:{name}")
        if label == "Action":
            value = name
        return str(value)

    def validate_type(self, triple: TraceableTriple) -> Optional[str]:
        rel = self.canonical_relation(triple.relation)
        if triple.head_label not in self.concept_classes:
            return f"unknown head label: {triple.head_label}"
        if triple.tail_label not in self.concept_classes:
            return f"unknown tail label: {triple.tail_label}"
        if rel not in self.relation_domains:
            return f"unknown relation: {triple.relation}"
        valid_heads, valid_tails = self.relation_domains[rel]
        if triple.head_label not in valid_heads:
            return f"{rel} head must be one of {valid_heads}, got {triple.head_label}"
        if triple.tail_label not in valid_tails:
            return f"{rel} tail must be one of {valid_tails}, got {triple.tail_label}"
        return None

    def normalize_triple(self, triple: TraceableTriple) -> TraceableTriple:
        triple.relation = self.canonical_relation(triple.relation)
        triple.head = self.entity_id(triple.head_label, triple.head, triple.head_properties)
        triple.tail = self.entity_id(triple.tail_label, triple.tail, triple.tail_properties)
        triple.head_properties.setdefault(self.node_key(triple.head_label), triple.head)
        triple.tail_properties.setdefault(self.node_key(triple.tail_label), triple.tail)
        if triple.head_label in {"Action", "Equipment", "Workstation", "Material", "Parameter", "Product", "Assembly", "JointType", "MatingFeature"}:
            triple.head_properties.setdefault("name", triple.head)
        if triple.tail_label in {"Action", "Equipment", "Workstation", "Material", "Parameter", "Product", "Assembly", "JointType", "MatingFeature"}:
            triple.tail_properties.setdefault("name", triple.tail)
        return triple

    def validate_and_merge(self, triples: Iterable[TraceableTriple]) -> ValidationReport:
        report = ValidationReport()
        seen = set()
        accepted: List[TraceableTriple] = []

        for raw in triples:
            triple = self.normalize_triple(raw)
            reason = self.validate_type(triple)
            if reason:
                report.rejected.append(ValidationIssue(triple=self.triple_to_dict(triple), reason=reason))
                continue

            dedupe_key = (
                triple.head_label,
                triple.head,
                triple.relation,
                triple.tail_label,
                triple.tail,
                self._source_key(triple.sigma),
            )
            if dedupe_key in seen:
                report.merged_count += 1
                continue
            seen.add(dedupe_key)
            accepted.append(triple)

        report.accepted = accepted
        return report

    def validate_open_knowledge(self, relations: Iterable[OpenKnowledgeRelation]) -> OpenKnowledgeValidationReport:
        """Validate and deduplicate ontology-free relations.

        Open knowledge intentionally does not validate predicate labels. It only
        enforces evidence, provenance, confidence, and a safe technical relation
        token for storage.
        """
        report = OpenKnowledgeValidationReport()
        seen = set()
        accepted: List[OpenKnowledgeRelation] = []

        for relation in relations:
            relation.relation_type = self._safe_open_relation_type(relation.relation_type)
            reason = self.validate_open_relation(relation)
            if reason:
                report.rejected.append(ValidationIssue(triple=self.open_relation_to_dict(relation), reason=reason))
                continue
            relation.relation_id = relation.relation_id or self._stable_id(
                "okr",
                "|".join([
                    relation.head,
                    relation.predicate_text,
                    relation.tail,
                    relation.sigma.source_type,
                    relation.sigma.source_id,
                    relation.sigma.locator,
                ]),
            )
            relation.properties.setdefault("predicate_text", relation.predicate_text)
            relation.properties.setdefault("evidence_text", relation.evidence_text)
            relation.properties.setdefault("open_knowledge", True)

            dedupe_key = (
                relation.head,
                relation.predicate_text,
                relation.tail,
                relation.sigma.source_type,
                relation.sigma.source_id,
                relation.sigma.locator,
            )
            if dedupe_key in seen:
                report.merged_count += 1
                continue
            seen.add(dedupe_key)
            accepted.append(relation)

        report.accepted = accepted
        return report

    @staticmethod
    def validate_open_relation(relation: OpenKnowledgeRelation) -> Optional[str]:
        if not relation.head.strip():
            return "open relation head is empty"
        if not relation.tail.strip():
            return "open relation tail is empty"
        if not relation.predicate_text.strip():
            return "open relation predicate_text is empty"
        if not relation.evidence_text.strip():
            return "open relation evidence_text is empty"
        if not relation.sigma.source_id:
            return "open relation source_id is empty"
        if relation.confidence < 0 or relation.confidence > 1:
            return f"open relation confidence must be between 0 and 1, got {relation.confidence}"
        return None

    def schema_payload(self) -> Dict[str, Any]:
        return {
            "concept_classes": sorted(self.concept_classes),
            "relations": {
                rel: {"domain": list(domain), "range": list(range_)}
                for rel, (domain, range_) in sorted(self.relation_domains.items())
            },
            "unique_keys": dict(sorted(self.unique_key_by_label.items())),
        }

    @staticmethod
    def triple_to_dict(triple: TraceableTriple) -> Dict[str, Any]:
        return {
            "head": triple.head,
            "head_label": triple.head_label,
            "relation": triple.relation,
            "tail": triple.tail,
            "tail_label": triple.tail_label,
            "sigma": {
                "source_type": triple.sigma.source_type,
                "source_id": triple.sigma.source_id,
                "locator": triple.sigma.locator,
            },
        }

    @staticmethod
    def open_relation_to_dict(relation: OpenKnowledgeRelation) -> Dict[str, Any]:
        return {
            "relation_id": relation.relation_id,
            "head": relation.head,
            "predicate_text": relation.predicate_text,
            "tail": relation.tail,
            "relation_type": relation.relation_type,
            "evidence_text": relation.evidence_text,
            "confidence": relation.confidence,
            "sigma": {
                "source_type": relation.sigma.source_type,
                "source_id": relation.sigma.source_id,
                "locator": relation.sigma.locator,
            },
        }

    @staticmethod
    def _stable_id(prefix: str, value: str) -> str:
        return f"{prefix}_{hashlib.md5(value.encode('utf-8')).hexdigest()[:12]}"

    @staticmethod
    def _safe_open_relation_type(relation_type: str) -> str:
        rel = (relation_type or "RELATED_TO").strip().upper()
        rel = "".join(ch if ch.isalnum() else "_" for ch in rel)
        rel = "_".join(part for part in rel.split("_") if part)
        if not rel or rel[0].isdigit():
            return "RELATED_TO"
        return rel

    @staticmethod
    def _source_key(source: SourceRef) -> Tuple[str, str, str]:
        return source.source_type, source.source_id, source.locator

    @staticmethod
    def _reverse_mating(triple: TraceableTriple) -> TraceableTriple:
        props = dict(triple.properties)
        props["symmetric_generated"] = True
        return TraceableTriple(
            head=triple.tail,
            relation=triple.relation,
            tail=triple.head,
            sigma=triple.sigma,
            head_label=triple.tail_label,
            tail_label=triple.head_label,
            confidence=triple.confidence,
            properties=props,
            head_properties=dict(triple.tail_properties),
            tail_properties=dict(triple.head_properties),
        )


default_ontology = AssemblyOntology()


