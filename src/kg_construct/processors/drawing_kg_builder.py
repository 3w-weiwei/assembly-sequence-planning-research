"""Convert structured drawing VLM output into KG triples."""

from __future__ import annotations

import hashlib
import re
from typing import Any, Dict, List, Optional, Tuple

from ..models import ImageResult, OpenKnowledgeRelation, PipelineArtifact, SourceRef, TraceableTriple
from ..ontology import SOURCE_LABELS, default_ontology


FIXED_LABELS = set(default_ontology.concept_classes) - SOURCE_LABELS


class DrawingKGBuilder:
    """Build fixed KG and open KG from drawing-specific VLM JSON."""

    def build(self, artifact: PipelineArtifact) -> PipelineArtifact:
        for image in artifact.image_results:
            triples, open_relations = self.build_from_image(image)
            artifact.triples.extend(triples)
            artifact.open_knowledge.extend(open_relations)
        return artifact

    def build_from_image(self, image: ImageResult) -> Tuple[List[TraceableTriple], List[OpenKnowledgeRelation]]:
        content = image.content or {}
        if not isinstance(content, dict):
            return [], []
        if "fixed_kg" not in content and "open_kg" not in content:
            return [], []

        triples: List[TraceableTriple] = []
        open_relations: List[OpenKnowledgeRelation] = []
        fixed = content.get("fixed_kg") if isinstance(content.get("fixed_kg"), dict) else {}
        entities = fixed.get("entities", [])

        triples.extend(self._entity_source_triples(image, entities))
        triples.extend(self._parameter_triples(image, fixed.get("parameters", []), entities))
        triples.extend(self._mating_feature_triples(image, fixed.get("mating_features", []), entities))
        triples.extend(self._fixed_relation_triples(
            image,
            fixed.get("triples", []),
            entities,
        ))
        open_relations.extend(self._open_relations(image, content.get("open_kg")))

        return triples, open_relations

    def _entity_source_triples(self, image: ImageResult, entities: Any) -> List[TraceableTriple]:
        triples: List[TraceableTriple] = []
        if not isinstance(entities, list):
            return triples
        for entity in entities:
            if not isinstance(entity, dict):
                continue
            label, entity_id, props = self._entity_ref(entity, image)
            if not label or label not in FIXED_LABELS:
                continue
            triples.append(TraceableTriple(
                head=entity_id,
                relation="FROM_SOURCE",
                tail=image.image_id,
                head_label=label,
                tail_label="Image",
                sigma=self._sigma(image, entity.get("source_span", "")),
                properties={"extraction_method": "drawing_vlm", "modality": "image"},
                head_properties=props,
                tail_properties=self._image_props(image),
            ))
        return triples

    def _parameter_triples(
        self,
        image: ImageResult,
        parameters: Any,
        entities: Any = None,
    ) -> List[TraceableTriple]:
        triples: List[TraceableTriple] = []
        if not isinstance(parameters, list):
            return triples
        for parameter in parameters:
            if not isinstance(parameter, dict):
                continue
            belongs_to = str(parameter.get("belongs_to") or parameter.get("applies_to") or "").strip()
            if not belongs_to:
                continue
            owner_type = self._clean_label(str(parameter.get("belongs_to_type") or "Part"))
            if owner_type not in {"Part", "Step", "Assembly", "Equipment"}:
                owner_type = "Part"
            if owner_type == "Equipment":
                # Equipment parameters are useful but outside the fixed HAS_PARAMETER
                # domain. Preserve them through Open KG instead of forcing schema.
                continue
            owner = self._resolve_owner_entity(owner_type, belongs_to, entities)
            owner_label, owner_id, owner_props = self._entity_ref(owner, image)
            param_label, param_id, param_props = self._parameter_ref(parameter, belongs_to)
            triples.append(TraceableTriple(
                head=owner_id,
                relation="HAS_PARAMETER",
                tail=param_id,
                head_label=owner_label,
                tail_label=param_label,
                sigma=self._sigma(image, parameter.get("source_span", "")),
                properties={
                    "param_context": parameter.get("applies_to", ""),
                    "extraction_method": "drawing_vlm",
                    "modality": "image",
                },
                head_properties=owner_props,
                tail_properties=param_props,
            ))
            triples.append(TraceableTriple(
                head=param_id,
                relation="FROM_SOURCE",
                tail=image.image_id,
                head_label="Parameter",
                tail_label="Image",
                sigma=self._sigma(image, parameter.get("source_span", "")),
                properties={"extraction_method": "drawing_vlm", "modality": "image"},
                head_properties=param_props,
                tail_properties=self._image_props(image),
            ))
        return triples

    def _mating_feature_triples(
        self,
        image: ImageResult,
        features: Any,
        entities: Any = None,
    ) -> List[TraceableTriple]:
        triples: List[TraceableTriple] = []
        if not isinstance(features, list):
            return triples
        for feature in features:
            if not isinstance(feature, dict):
                continue
            belongs_to = str(feature.get("belongs_to_part") or feature.get("belongs_to") or "").strip()
            if not belongs_to:
                continue
            part = self._resolve_owner_entity("Part", belongs_to, entities)
            part_label, part_id, part_props = self._entity_ref(part, image)
            feature_label, feature_id, feature_props = self._feature_ref(feature, belongs_to)
            triples.append(TraceableTriple(
                head=part_id,
                relation="HAS_MATING_FEATURE",
                tail=feature_id,
                head_label=part_label,
                tail_label=feature_label,
                sigma=self._sigma(image, feature.get("source_span", "")),
                properties={"extraction_method": "drawing_vlm", "modality": "image"},
                head_properties=part_props,
                tail_properties=feature_props,
            ))
            triples.append(TraceableTriple(
                head=feature_id,
                relation="FROM_SOURCE",
                tail=image.image_id,
                head_label="MatingFeature",
                tail_label="Image",
                sigma=self._sigma(image, feature.get("source_span", "")),
                properties={"extraction_method": "drawing_vlm", "modality": "image"},
                head_properties=feature_props,
                tail_properties=self._image_props(image),
            ))
        return triples

    def _resolve_owner_entity(
        self,
        owner_type: str,
        owner_reference: str,
        entities: Any,
    ) -> Dict[str, Any]:
        fallback = {"type": owner_type, "name": owner_reference}
        if not isinstance(entities, list):
            return fallback
        for entity in entities:
            if not isinstance(entity, dict):
                continue
            label = self._clean_label(str(entity.get("type") or entity.get("label") or ""))
            if label != owner_type:
                continue
            name = str(entity.get("name") or entity.get("title") or "").strip()
            entity_id = str(
                entity.get("part_id")
                or entity.get("assembly_id")
                or entity.get("product_id")
                or entity.get("step_id")
                or ""
            ).strip()
            if owner_reference in {name, entity_id}:
                return dict(entity)
        return fallback

    def _fixed_relation_triples(
        self,
        image: ImageResult,
        relations: Any,
        entities: Any = None,
    ) -> List[TraceableTriple]:
        triples: List[TraceableTriple] = []
        if not isinstance(relations, list):
            return triples
        for item in relations:
            if not isinstance(item, dict):
                continue
            source_span = str(item.get("source_span", ""))
            head_raw = item.get("head") if isinstance(item.get("head"), dict) else {}
            tail_raw = item.get("tail") if isinstance(item.get("tail"), dict) else {}
            head_raw = self._resolve_relation_entity(head_raw, entities, source_span)
            tail_raw = self._resolve_relation_entity(tail_raw, entities, source_span)
            relation = str(item.get("relation", "")).strip().upper()
            if not head_raw or not tail_raw or not relation:
                continue
            head_label, head_id, head_props = self._entity_ref(head_raw, image)
            tail_label, tail_id, tail_props = self._entity_ref(tail_raw, image)
            if head_label not in FIXED_LABELS or tail_label not in FIXED_LABELS:
                continue
            props = item.get("attrs") if isinstance(item.get("attrs"), dict) else {}
            props = dict(props)
            props.setdefault("source_span", item.get("source_span", ""))
            props.setdefault("extraction_method", "drawing_vlm")
            props.setdefault("modality", "image")
            triples.append(TraceableTriple(
                head=head_id,
                relation=relation,
                tail=tail_id,
                head_label=head_label,
                tail_label=tail_label,
                sigma=self._sigma(image, item.get("source_span", "")),
                confidence=self._confidence(props.get("confidence", item.get("confidence", 0.75))),
                properties=props,
                head_properties=head_props,
                tail_properties=tail_props,
            ))
        return triples

    def _resolve_relation_entity(
        self,
        reference: Dict[str, Any],
        entities: Any,
        source_span: str,
    ) -> Dict[str, Any]:
        if not reference or not isinstance(entities, list):
            return reference
        label = self._clean_label(str(reference.get("type") or reference.get("label") or ""))
        name = str(reference.get("name") or reference.get("title") or "").strip()
        reference_id = str(
            reference.get("part_id")
            or reference.get("assembly_id")
            or reference.get("product_id")
            or reference.get("parameter_id")
            or reference.get("feature_id")
            or ""
        ).strip()
        candidates = []
        for entity in entities:
            if not isinstance(entity, dict):
                continue
            if self._clean_label(
                str(entity.get("type") or entity.get("label") or "")
            ) != label:
                continue
            candidate_name = str(
                entity.get("name") or entity.get("title") or ""
            ).strip()
            candidate_id = str(
                entity.get("part_id")
                or entity.get("assembly_id")
                or entity.get("product_id")
                or entity.get("parameter_id")
                or entity.get("feature_id")
                or ""
            ).strip()
            if (
                candidate_name == name
                or (name and candidate_id == name)
                or (reference_id and candidate_id == reference_id)
            ):
                candidates.append(entity)
        if not candidates:
            return reference
        selected = candidates[0] if len(candidates) == 1 else None
        if selected is None:
            for candidate in candidates:
                candidate_id = str(
                    candidate.get("part_id")
                    or candidate.get("assembly_id")
                    or candidate.get("product_id")
                    or ""
                ).strip()
                if candidate_id and re.search(
                    rf"(?<!\d){re.escape(candidate_id)}(?!\d)",
                    source_span,
                ):
                    selected = candidate
                    break
        if selected is None:
            return reference
        resolved = dict(reference)
        resolved.update(selected)
        return resolved

    def _open_relations(self, image: ImageResult, open_kg: Any) -> List[OpenKnowledgeRelation]:
        if not isinstance(open_kg, dict):
            return []
        triples = open_kg.get("triples")
        if not isinstance(triples, list):
            return []
        relations: List[OpenKnowledgeRelation] = []
        for item in triples:
            if not isinstance(item, dict):
                continue
            head = item.get("head") if isinstance(item.get("head"), dict) else {}
            tail = item.get("tail") if isinstance(item.get("tail"), dict) else {}
            attrs = item.get("attrs") if isinstance(item.get("attrs"), dict) else {}
            head_name = str(head.get("name", "")).strip()
            tail_name = str(tail.get("name", "")).strip()
            predicate = str(attrs.get("predicate_text") or item.get("predicate_text") or item.get("relation") or "").strip()
            evidence = str(attrs.get("evidence_text") or item.get("source_span") or predicate).strip()
            if not head_name or not tail_name or not predicate or not evidence:
                continue
            relations.append(OpenKnowledgeRelation(
                head=head_name,
                tail=tail_name,
                predicate_text=predicate,
                evidence_text=evidence,
                sigma=self._sigma(image, evidence),
                confidence=self._confidence(attrs.get("confidence", item.get("confidence", 0.7))),
                head_type=self._clean_label(str(head.get("type", "OpenEntity"))) or "OpenEntity",
                tail_type=self._clean_label(str(tail.get("type", "OpenEntity"))) or "OpenEntity",
                relation_type=str(item.get("relation") or "RELATED_TO"),
                properties={
                    "info_level": attrs.get("info_level", "L3"),
                    "modality": attrs.get("modality", "image"),
                    "relation_category": attrs.get("relation_category", "unclassified"),
                    "needs_review": bool(attrs.get("needs_review", False)),
                    "review_reason": attrs.get("review_reason", ""),
                    "extraction_method": "drawing_vlm",
                },
            ))
        return relations

    def _entity_ref(self, entity: Dict[str, Any], image: ImageResult) -> Tuple[str, str, Dict[str, Any]]:
        label = self._clean_label(str(entity.get("type") or entity.get("label") or ""))
        if label not in FIXED_LABELS:
            label = "Part" if entity.get("part_id") else label
        name = str(entity.get("name") or entity.get("title") or entity.get("part_id") or entity.get("assembly_id") or "").strip()
        props = {k: v for k, v in entity.items() if v not in (None, "") and k not in {"type", "label"}}
        props.setdefault("name", name)
        props.setdefault("source_image_id", image.image_id)
        props.setdefault("modality", "image")

        if label == "Part":
            entity_id = str(entity.get("part_id") or self._stable_id("part", f"{image.image_id}:{name}"))
            props["part_id"] = entity_id
        elif label == "Assembly":
            entity_id = str(entity.get("assembly_id") or self._stable_id("assembly", f"{image.image_id}:{name}"))
            props["assembly_id"] = entity_id
        elif label == "Product":
            entity_id = str(entity.get("product_id") or self._stable_id("product", f"{image.image_id}:{name}"))
            props["product_id"] = entity_id
        elif label == "Step":
            entity_id = str(entity.get("step_id") or self._stable_id("step", f"{image.image_id}:{entity.get('step_no', '')}:{name}"))
            props["step_id"] = entity_id
            if entity.get("step_no") not in (None, ""):
                props["step_no"] = entity.get("step_no")
        elif label == "Parameter":
            label, entity_id, props = self._parameter_ref(entity, str(entity.get("belongs_to", "")))
        elif label == "MatingFeature":
            label, entity_id, props = self._feature_ref(entity, str(entity.get("belongs_to_part", "")))
        elif label == "Face":
            entity_id = str(entity.get("face_id") or self._stable_id("face", f"{image.image_id}:{name}"))
            props["face_id"] = entity_id
        else:
            entity_id = name or self._stable_id(label.lower() or "entity", image.image_id)
        return label, entity_id, props

    def _parameter_ref(self, parameter: Dict[str, Any], belongs_to: str) -> Tuple[str, str, Dict[str, Any]]:
        name = str(parameter.get("name") or parameter.get("value") or "Parameter").strip()
        value = str(parameter.get("value", "")).strip()
        unit = str(parameter.get("unit", "")).strip()
        parameter_id = str(parameter.get("parameter_id") or self._stable_id("param", f"{belongs_to}:{name}:{value}:{unit}"))
        props = {k: v for k, v in parameter.items() if v not in (None, "") and k not in {"type", "label", "belongs_to_type"}}
        props.update({"parameter_id": parameter_id, "name": name, "belongs_to": belongs_to})
        return "Parameter", parameter_id, props

    def _feature_ref(self, feature: Dict[str, Any], belongs_to: str) -> Tuple[str, str, Dict[str, Any]]:
        name = str(feature.get("name") or feature.get("source_span") or "MatingFeature").strip()
        feature_id = str(feature.get("feature_id") or self._stable_id("feature", f"{belongs_to}:{name}"))
        props = {k: v for k, v in feature.items() if v not in (None, "") and k not in {"type", "label"}}
        props.update({"feature_id": feature_id, "name": name, "belongs_to_part": belongs_to})
        return "MatingFeature", feature_id, props

    @staticmethod
    def _clean_label(label: str) -> str:
        value = (label or "").strip()
        if "/" in value:
            value = value.split("/", 1)[0]
        value = value.replace(" ", "")
        aliases = {
            "Tool": "Equipment",
            "Fixture": "Equipment",
            "Station": "Workstation",
            "OpenEntity": "OpenEntity",
        }
        return aliases.get(value, value)

    @staticmethod
    def _confidence(value: Any) -> float:
        if isinstance(value, (int, float)):
            return max(0.0, min(1.0, float(value)))
        text = str(value).strip().lower()
        return {"high": 0.9, "medium": 0.7, "low": 0.5}.get(text, 0.75)

    @staticmethod
    def _stable_id(prefix: str, value: str) -> str:
        return f"{prefix}_{hashlib.md5(value.encode('utf-8')).hexdigest()[:12]}"

    @staticmethod
    def _image_props(image: ImageResult) -> Dict[str, Any]:
        return {
            "image_id": image.image_id,
            "image_path": image.image_path,
            "semantic_category": image.category,
        }

    @staticmethod
    def _sigma(image: ImageResult, excerpt: Any = "") -> SourceRef:
        base = image.source or SourceRef(source_type="image", source_id=image.image_id, locator=image.image_path)
        return SourceRef(
            source_type="image",
            source_id=image.image_id,
            locator=base.locator or image.image_path,
            text_excerpt=str(excerpt or "")[:500],
            metadata={**(base.metadata or {}), "category": image.category, "modality": "image"},
        )
