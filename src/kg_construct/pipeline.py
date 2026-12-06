"""Main orchestrator for the ontology-aligned KG construction pipeline."""

from __future__ import annotations

import hashlib
import json
import logging
import os
from datetime import datetime
from typing import Any, Dict, List, Optional

from .config import PipelineConfig, default_config
from .models import ImageResult, OpenKnowledgeRelation, PipelineArtifact, PipelineReport, SourceRef, STEPResult, TraceableTriple
from .ontology import AssemblyOntology, default_ontology
from .exporters import Neo4jExporter

logger = logging.getLogger(__name__)


class Pipeline:
    """LLM/VLM-driven assembly-process KG construction pipeline."""

    def __init__(self, config: Optional[PipelineConfig] = None, ontology: Optional[AssemblyOntology] = None):
        self.config = config or default_config
        self.ontology = ontology or default_ontology
        self._init_components()

    def _init_components(self) -> None:
        self.pdf_extractor = None
        self.image_extractor = None
        self.step_extractor = None
        self.llm_extractor = None
        self.workflow_builder = None
        self.drawing_kg_builder = None

        if self.config.enable_pdf:
            from .extractors.pdf_extractor import PDFExtractor

            self.pdf_extractor = PDFExtractor(self.config.pdf)
        if self.config.enable_image:
            from .extractors.image_extractor import ImageExtractor
            from .processors import DrawingKGBuilder

            self.image_extractor = ImageExtractor(self.config.llm, self.config.image, ontology=self.ontology)
            self.drawing_kg_builder = DrawingKGBuilder()
        if self.config.enable_step:
            try:
                from .extractors.step_extractor import STEPExtractor

                self.step_extractor = STEPExtractor(self.config.step)
            except ImportError:
                logger.warning("pythonOCC is unavailable; STEP processing disabled")
                self.config.enable_step = False
        if self.config.enable_llm_extraction:
            from .processors import LLMExtractor, WorkflowBuilder

            self.llm_extractor = LLMExtractor(self.config.llm, self.config.extraction)
            self.workflow_builder = WorkflowBuilder(self.config.extraction)
        self.neo4j_exporter = None
        if self.config.export_to_neo4j and self.config.enable_neo4j_export:
            try:
                self.neo4j_exporter = Neo4jExporter(self.config.neo4j, ontology=self.ontology)
                if not self.neo4j_exporter.health_check():
                    logger.warning("Neo4j is unavailable; falling back to file output")
                    self.neo4j_exporter = None
                else:
                    self.neo4j_exporter.ensure_schema()
            except Exception as e:
                logger.warning("Neo4j initialization failed: %s; falling back to file output", e)
                self.neo4j_exporter = None

    def run(self, files: List[str]) -> PipelineReport:
        os.makedirs(self.config.output_dir, exist_ok=True)

        report = PipelineReport(
            total_files=len(files),
            started_at=datetime.now().isoformat(),
            neo4j_exported=False,
        )

        logger.info("Pipeline started: %s files", len(files))
        logger.info("Output directory: %s", self.config.output_dir)
        logger.info(
            "Stages: PDF=%s, Image=%s, STEP=%s, LLM=%s, Neo4j=%s",
            self.config.enable_pdf,
            self.config.enable_image,
            self.config.enable_step,
            self.config.enable_llm_extraction,
            self.neo4j_exporter is not None,
        )
        llm_backend = "openai-compatible" if (self.config.llm.api_key and self.config.llm.base_url and self.config.llm.model) else "ollama-fallback"
        logger.info(
            "LLM backend: %s (model=%s, base_url=%s)",
            llm_backend,
            self.config.llm.model if llm_backend == "openai-compatible" else self.config.llm.ollama_model,
            self.config.llm.base_url if llm_backend == "openai-compatible" else self.config.llm.ollama_base_url,
        )

        for i, filepath in enumerate(files):
            logger.info("[%s/%s] %s", i + 1, len(files), filepath)
            try:
                artifact = self._process_one(filepath)
                report.artifacts.append(artifact)
                report.success_count += 1
            except Exception as e:
                logger.error("Processing failed: %s - %s", filepath, e)
                import traceback

                traceback.print_exc()
                artifact = PipelineArtifact(source_file=filepath, errors=[str(e)])
                report.artifacts.append(artifact)
                report.error_count += 1

        if self.neo4j_exporter and report.artifacts:
            try:
                valid = [a for a in report.artifacts if not a.errors]
                if valid:
                    self.neo4j_exporter.export_all(valid)
                    report.neo4j_exported = True
                    logger.info("Neo4j export completed: %s artifacts", len(valid))
            except Exception as e:
                logger.error("Neo4j export failed: %s", e)
                report.neo4j_exported = False

        report.validation_summary = self._summarize_validation(report.artifacts)
        report.finished_at = datetime.now().isoformat()
        self._save_report(report)
        logger.info("Pipeline finished: %s/%s succeeded", report.success_count, report.total_files)
        return report

    def _process_one(self, filepath: str) -> PipelineArtifact:
        artifact = PipelineArtifact(source_file=filepath)
        ext = os.path.splitext(filepath)[1].lower()

        if self.config.enable_pdf and ext == ".pdf":
            artifact.pdf_result = self.pdf_extractor.extract(filepath)
            logger.info("  PDF: %s chunks, %s images", len(artifact.pdf_result.chunks), len(artifact.pdf_result.images))

            for img_info in artifact.pdf_result.images:
                if not self.config.enable_image:
                    continue
                try:
                    img_path = os.path.join(self.config.output_dir, "images", img_info.get("filename", ""))
                    os.makedirs(os.path.dirname(img_path), exist_ok=True)
                    img_bytes = img_info.get("bytes")
                    if img_bytes:
                        with open(img_path, "wb") as f:
                            f.write(img_bytes)
                        img_result = self.image_extractor.process(img_path)
                        img_result.source = SourceRef(
                            source_type="image",
                            source_id=img_result.image_id,
                            locator=img_path,
                            metadata={"page": img_info.get("page"), "category": img_result.category},
                        )
                        artifact.image_results.append(img_result)
                except Exception as e:
                    logger.warning("  Image processing failed: %s - %s", img_info.get("filename", "?"), e)

        elif self.config.enable_image and ext in (".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp"):
            img_result = self.image_extractor.process(filepath)
            img_result.source = SourceRef(source_type="image", source_id=img_result.image_id, locator=filepath, metadata={"category": img_result.category})
            artifact.image_results.append(img_result)

        if self.config.enable_step and ext in (".step", ".stp", ".stl") and self.step_extractor:
            artifact.step_result = self.step_extractor.extract(filepath)
            logger.info("  STEP: %s components", artifact.step_result.component_count)

        if self.config.enable_llm_extraction and artifact.pdf_result:
            texts = [c.text for c in artifact.pdf_result.chunks if c.text.strip()]
            chunk_ids = [c.chunk_id for c in artifact.pdf_result.chunks if c.text.strip()]
            if texts:
                extraction_results = self.llm_extractor.extract_from_chunks(texts, chunk_ids=chunk_ids, file_path=filepath)
                artifact = self.workflow_builder.build(extraction_results, artifact)
                logger.info(
                    "  Workflow: %s steps, %s text triples, %s open knowledge relations",
                    len(artifact.workflow),
                    len(artifact.triples),
                    len(artifact.open_knowledge),
                )

        if self.drawing_kg_builder and artifact.image_results:
            artifact = self.drawing_kg_builder.build(artifact)
            logger.info(
                "  Drawing KG: %s total triples, %s open knowledge relations",
                len(artifact.triples),
                len(artifact.open_knowledge),
            )

        artifact.triples.extend(self._source_layer_triples(artifact))
        artifact.triples.extend(self._image_triples(artifact.image_results))
        if artifact.step_result:
            artifact.triples.extend(self._step_triples(artifact.step_result))

        self._validate_artifact(artifact)
        self._save_artifact(artifact)
        return artifact

    def _source_layer_triples(self, artifact: PipelineArtifact) -> List[TraceableTriple]:
        triples: List[TraceableTriple] = []
        if not artifact.pdf_result:
            return triples

        doc_source = SourceRef(source_type="document", source_id=artifact.doc_id, locator=artifact.pdf_result.file_path)
        doc_props = {"doc_id": artifact.doc_id, "file_path": artifact.pdf_result.file_path, "title": artifact.pdf_result.metadata.get("title", "")}

        for chunk in artifact.pdf_result.chunks:
            chunk_props = {
                "chunk_id": chunk.chunk_id,
                "text": chunk.text,
                "page": chunk.page,
                "char_offset_start": chunk.source.metadata.get("char_offset_start", 0) if chunk.source else 0,
                "char_offset_end": chunk.source.metadata.get("char_offset_end", 0) if chunk.source else 0,
            }
            sigma = chunk.source or SourceRef(source_type="document_chunk", source_id=chunk.chunk_id, locator=f"page_{chunk.page}")
            triples.append(TraceableTriple(
                head=artifact.doc_id,
                relation="CONTAINS",
                tail=chunk.chunk_id,
                head_label="Doc",
                tail_label="Chunk",
                sigma=doc_source,
                head_properties=doc_props,
                tail_properties=chunk_props,
            ))
            for image_path in chunk.images:
                image_id = hashlib.md5(os.path.join(self.config.output_dir, "images", image_path).encode()).hexdigest()
                triples.append(TraceableTriple(
                    head=chunk.chunk_id,
                    relation="HAS_IMAGE",
                    tail=image_id,
                    head_label="Chunk",
                    tail_label="Image",
                    sigma=sigma,
                    tail_properties={"image_id": image_id, "image_path": image_path},
                    head_properties=chunk_props,
                ))

        return triples

    def _image_triples(self, image_results: List[ImageResult]) -> List[TraceableTriple]:
        triples: List[TraceableTriple] = []
        for image in image_results:
            sigma = image.source or SourceRef(source_type="image", source_id=image.image_id, locator=image.image_path)
            image_props = {"image_id": image.image_id, "image_path": image.image_path, "semantic_category": image.category}
            for key, value in (image.content or {}).items():
                if not value:
                    continue
                items = value if isinstance(value, list) else [value]
                for idx, item in enumerate(items):
                    raw = json.dumps(item, ensure_ascii=False) if isinstance(item, (dict, list)) else str(item)
                    extract_id = hashlib.md5(f"{image.image_id}:{key}:{idx}:{raw}".encode("utf-8")).hexdigest()
                    triples.append(TraceableTriple(
                        head=extract_id,
                        relation="EXTRACTED_FROM",
                        tail=image.image_id,
                        head_label="ImageExtract",
                        tail_label="Image",
                        sigma=sigma,
                        properties={"extraction_method": "image_vlm", "confidence": 1.0},
                        head_properties={"extract_id": extract_id, "type": key, "value": raw, "index": idx},
                        tail_properties=image_props,
                    ))
        return triples

    def _step_triples(self, step_result: STEPResult) -> List[TraceableTriple]:
        triples: List[TraceableTriple] = []
        model_id = step_result.model_id
        file_source = SourceRef(source_type="step_file", source_id=model_id, locator=step_result.file_path, metadata={"unit": step_result.unit})
        step_file_props = {
            "file_path": step_result.file_path,
            "file_name": os.path.basename(step_result.file_path),
            "model_id": model_id,
            "unit": step_result.unit,
            "schema": (step_result.metadata or {}).get("schema", ""),
        }
        product_id = self._stable_id("product", step_result.model_name or step_result.file_path)
        product_props = {
            "name": step_result.model_name or os.path.splitext(os.path.basename(step_result.file_path))[0],
            "product_id": product_id,
            "model_id": model_id,
            "file_path": step_result.file_path,
            "unit": step_result.unit,
        }

        assembly_props_by_id: Dict[str, Dict[str, Any]] = {}
        for assembly in step_result.assemblies:
            assembly_props_by_id[assembly.assembly_id] = {
                "assembly_id": assembly.assembly_id,
                "name": assembly.name or assembly.assembly_id,
                "entry": assembly.entry,
                "path": assembly.path,
                "parent_id": assembly.parent_id,
                "parent_path": assembly.parent_path,
                "level": assembly.level,
            }

        for assembly in [a for a in step_result.assemblies if not a.parent_id]:
            triples.append(TraceableTriple(
                head=product_id,
                relation="HAS_ASSEMBLY",
                tail=assembly.assembly_id,
                head_label="Product",
                tail_label="Assembly",
                sigma=file_source,
                properties={"extraction_method": "step_geometry", "confidence": 1.0},
                head_properties=product_props,
                tail_properties=assembly_props_by_id[assembly.assembly_id],
            ))

        for assembly in step_result.assemblies:
            if not assembly.parent_id:
                continue
            parent_props = assembly_props_by_id.get(assembly.parent_id, {"assembly_id": assembly.parent_id, "name": assembly.parent_path or assembly.parent_id})
            triples.append(TraceableTriple(
                head=assembly.parent_id,
                relation="HAS_COMPONENT",
                tail=assembly.assembly_id,
                head_label="Assembly",
                tail_label="Assembly",
                sigma=file_source,
                properties={"extraction_method": "step_geometry", "confidence": 1.0},
                head_properties=parent_props,
                tail_properties=assembly_props_by_id[assembly.assembly_id],
            ))

        part_id_by_name: Dict[str, str] = {}
        part_props_by_name: Dict[str, Dict[str, Any]] = {}
        for idx, comp in enumerate(step_result.components):
            component_id = comp.component_id or hashlib.md5(f"{model_id}:{comp.name}:{idx}".encode("utf-8")).hexdigest()
            part_name = comp.path or comp.name or comp.entry or f"Part_{idx + 1}"
            part_id = self._stable_id("part", f"{model_id}:{part_name}")
            part_id_by_name[comp.name] = part_id
            source = SourceRef(
                source_type="step_component",
                source_id=component_id,
                locator=part_name,
                metadata={"step_file": step_result.file_path, "entry": comp.entry, "ref_entry": comp.ref_entry},
            )
            comp_props = {
                "component_id": component_id,
                "component_name": part_name,
                "entry": comp.entry,
                "ref_entry": comp.ref_entry,
                "instance_entry": comp.instance_entry,
                "parent_path": comp.parent_path,
                "path": comp.path,
                "level": comp.level,
                "index": idx,
            }
            part_props = {
                "part_id": part_id,
                "name": part_name,
                "entry": comp.entry,
                "path": comp.path,
                "parent_assembly_id": comp.parent_assembly_id,
                "parent_path": comp.parent_path,
                "level": comp.level,
                "volume": comp.volume,
                "surface_area": comp.surface_area,
                "bbox_min": self._bbox_vec(comp.bbox, "min"),
                "bbox_max": self._bbox_vec(comp.bbox, "max"),
                "bbox_size": self._bbox_size(comp.bbox),
                "center_of_gravity": self._cog_vec(comp.cog),
                "topo_solid_count": (comp.topology or {}).get("solids", 0),
                "topo_shell_count": (comp.topology or {}).get("shells", 0),
                "topo_face_count": (comp.topology or {}).get("faces", 0),
                "topo_edge_count": (comp.topology or {}).get("edges", 0),
                "topo_vertex_count": (comp.topology or {}).get("vertices", 0),
                "feature_tags": comp.features,
                "geometry_hash": comp.geometry_hash,
            }
            part_props_by_name[comp.name] = part_props

            triples.append(TraceableTriple(
                head=step_result.file_path,
                relation="CONTAINS",
                tail=component_id,
                head_label="StepFile",
                tail_label="StepComponent",
                sigma=file_source,
                head_properties=step_file_props,
                tail_properties=comp_props,
            ))
            triples.append(TraceableTriple(
                head=part_id,
                relation="MAPS_TO",
                tail=component_id,
                head_label="Part",
                tail_label="StepComponent",
                sigma=source,
                properties={"extraction_method": "step_geometry", "confidence": 1.0},
                head_properties=part_props,
                tail_properties=comp_props,
            ))

            parent_props = assembly_props_by_id.get(comp.parent_assembly_id)
            if parent_props:
                triples.append(TraceableTriple(
                    head=comp.parent_assembly_id,
                    relation="HAS_COMPONENT",
                    tail=part_id,
                    head_label="Assembly",
                    tail_label="Part",
                    sigma=source,
                    properties={"extraction_method": "step_geometry", "confidence": 1.0},
                    head_properties=parent_props,
                    tail_properties=part_props,
                ))

            for face in comp.faces:
                face_id = self._stable_id("face", f"{part_id}:{face.face_index}:{face.face_type}")
                face_props = {
                    "face_id": face_id,
                    "part_id": part_id,
                    "face_index": face.face_index,
                    "face_type": face.face_type,
                    "area": face.area,
                    "normal_vector": face.normal_vector,
                    "location": face.location,
                    "radius": face.radius,
                    "is_hole": face.is_hole,
                    "axis_direction": face.axis_direction,
                    "axis_location": face.axis_location,
                    "axis_range": face.axis_range,
                }
                triples.append(TraceableTriple(
                    head=part_id,
                    relation="HAS_FACE",
                    tail=face_id,
                    head_label="Part",
                    tail_label="Face",
                    sigma=source,
                    properties={"extraction_method": "step_geometry", "confidence": 1.0},
                    head_properties=part_props,
                    tail_properties=face_props,
                ))

        for constraint in step_result.constraints:
            a = constraint.get("component_a")
            b = constraint.get("component_b")
            if not a or not b or a not in part_id_by_name or b not in part_id_by_name:
                continue
            triples.append(TraceableTriple(
                head=part_id_by_name[a],
                relation="HAS_MATING",
                tail=part_id_by_name[b],
                head_label="Part",
                tail_label="Part",
                sigma=file_source,
                confidence=float(constraint.get("confidence", 0.8) or 0.8),
                properties={
                    "mating_type": constraint.get("type", "geometry_adjacency"),
                    "description": constraint.get("description", constraint.get("type", "geometry_adjacency")),
                    "contact_area": constraint.get("contact_area", 0.0),
                    "contact_normal": constraint.get("contact_normal", []),
                    "face_a_index": constraint.get("face_a_index", -1),
                    "face_b_index": constraint.get("face_b_index", -1),
                    "face_a_type": constraint.get("face_a_type", ""),
                    "face_b_type": constraint.get("face_b_type", ""),
                    "distance": constraint.get("distance", 0.0),
                    "extraction_method": "step_geometry",
                },
                head_properties=part_props_by_name.get(a, {"part_id": part_id_by_name[a], "name": a}),
                tail_properties=part_props_by_name.get(b, {"part_id": part_id_by_name[b], "name": b}),
            ))

        return triples

    def _validate_artifact(self, artifact: PipelineArtifact) -> None:
        validation = self.ontology.validate_and_merge(artifact.triples)
        artifact.triples = validation.accepted
        open_validation = self.ontology.validate_open_knowledge(artifact.open_knowledge)
        artifact.open_knowledge = open_validation.accepted
        artifact.validation_report = {
            "fixed_triples": {
                "accepted": len(validation.accepted),
                "rejected": len(validation.rejected),
                "merged_count": validation.merged_count,
                "generated_count": validation.generated_count,
                "issues": [issue.__dict__ for issue in validation.rejected[:50]],
            },
            "open_knowledge": {
                "accepted": len(open_validation.accepted),
                "rejected": len(open_validation.rejected),
                "merged_count": open_validation.merged_count,
                "issues": [issue.__dict__ for issue in open_validation.rejected[:50]],
            },
        }
        if validation.rejected:
            logger.warning("Ontology validation rejected %s triples for %s", len(validation.rejected), artifact.source_file)
        if open_validation.rejected:
            logger.warning("Open knowledge validation rejected %s relations for %s", len(open_validation.rejected), artifact.source_file)

    @staticmethod
    def _summarize_validation(artifacts: List[PipelineArtifact]) -> Dict[str, Any]:
        summary = {
            "fixed_triples": {"accepted": 0, "rejected": 0, "merged_count": 0, "generated_count": 0},
            "open_knowledge": {"accepted": 0, "rejected": 0, "merged_count": 0},
        }
        for artifact in artifacts:
            report = artifact.validation_report or {}
            fixed = report.get("fixed_triples", {})
            open_knowledge = report.get("open_knowledge", {})
            for key in summary["fixed_triples"]:
                summary["fixed_triples"][key] += int(fixed.get(key, 0) or 0)
            for key in summary["open_knowledge"]:
                summary["open_knowledge"][key] += int(open_knowledge.get(key, 0) or 0)
        return summary

    def _save_artifact(self, artifact: PipelineArtifact) -> None:
        base = os.path.splitext(os.path.basename(artifact.source_file))[0]
        out_dir = os.path.join(self.config.output_dir, base)
        os.makedirs(out_dir, exist_ok=True)

        if artifact.workflow:
            wf_data = []
            for step in artifact.workflow:
                wf_data.append({
                    "step_no": step.step_no,
                    "step_title": step.step_title,
                    "source": self._source_to_dict(step.source),
                    "actions": [{"text": a.text, "verb": a.verb, "action_category": a.action_category, "phase": a.phase, "source": self._source_to_dict(a.source)} for a in step.actions],
                    "equipments": [{"text": e.text, "normalized_name": e.normalized_name, "category": e.category, "source": self._source_to_dict(e.source)} for e in step.equipments],
                    "materials": [{"text": m.text, "normalized_name": m.normalized_name, "category": m.category, "source": self._source_to_dict(m.source)} for m in step.materials],
                    "workstations": [{"text": w.text, "normalized_name": w.normalized_name, "category": w.category, "source": self._source_to_dict(w.source)} for w in step.workstations],
                    "params": [{"text": p.text, "normalized_name": p.normalized_name, "category": p.category, "source": self._source_to_dict(p.source)} for p in step.params],
                    "sinks": [{"text": s.text, "normalized_name": s.normalized_name, "category": s.category, "source": self._source_to_dict(s.source)} for s in step.sinks],
                })
            with open(os.path.join(out_dir, "workflow.json"), "w", encoding="utf-8") as f:
                json.dump(wf_data, f, ensure_ascii=False, indent=2)

        if artifact.triples:
            with open(os.path.join(out_dir, "triples.jsonl"), "w", encoding="utf-8") as f:
                for t in artifact.triples:
                    f.write(json.dumps({
                        "head": t.head,
                        "relation": t.relation,
                        "tail": t.tail,
                        "head_label": t.head_label,
                        "tail_label": t.tail_label,
                        "sigma": self._source_to_dict(t.sigma),
                        "confidence": t.confidence,
                        "properties": t.properties,
                        "head_properties": t.head_properties,
                        "tail_properties": t.tail_properties,
                    }, ensure_ascii=False) + "\n")

        if artifact.open_knowledge:
            with open(os.path.join(out_dir, "open_knowledge.jsonl"), "w", encoding="utf-8") as f:
                for relation in artifact.open_knowledge:
                    f.write(json.dumps(self._open_relation_to_dict(relation), ensure_ascii=False) + "\n")

        if artifact.validation_report:
            with open(os.path.join(out_dir, "validation_report.json"), "w", encoding="utf-8") as f:
                json.dump(artifact.validation_report, f, ensure_ascii=False, indent=2)

        if artifact.image_results:
            img_data = [{"image_path": ir.image_path, "image_id": ir.image_id, "category": ir.category, "content": ir.content, "source": self._source_to_dict(ir.source)} for ir in artifact.image_results]
            with open(os.path.join(out_dir, "images.json"), "w", encoding="utf-8") as f:
                json.dump(img_data, f, ensure_ascii=False, indent=2)

        if artifact.step_result:
            step_data = {
                "model_name": artifact.step_result.model_name,
                "model_id": artifact.step_result.model_id,
                "file_path": artifact.step_result.file_path,
                "unit": artifact.step_result.unit,
                "component_count": artifact.step_result.component_count,
                "metadata": artifact.step_result.metadata,
                "assemblies": [
                    {
                        "name": a.name,
                        "assembly_id": a.assembly_id,
                        "entry": a.entry,
                        "parent_id": a.parent_id,
                        "parent_path": a.parent_path,
                        "path": a.path,
                        "level": a.level,
                    }
                    for a in artifact.step_result.assemblies
                ],
                "components": [
                    {
                        "name": c.name,
                        "entry": c.entry,
                        "component_id": c.component_id,
                        "parent_assembly_id": c.parent_assembly_id,
                        "parent_path": c.parent_path,
                        "path": c.path,
                        "level": c.level,
                        "ref_entry": c.ref_entry,
                        "instance_entry": c.instance_entry,
                        "volume": c.volume,
                        "surface_area": c.surface_area,
                        "bbox": c.bbox,
                        "cog": c.cog,
                        "topology": c.topology,
                        "features": c.features,
                        "geometry_hash": c.geometry_hash,
                        "faces": [
                            {
                                "face_index": f.face_index,
                                "face_type": f.face_type,
                                "area": f.area,
                                "normal_vector": f.normal_vector,
                                "location": f.location,
                                "radius": f.radius,
                                "is_hole": f.is_hole,
                                "axis_direction": f.axis_direction,
                                "axis_location": f.axis_location,
                                "axis_range": f.axis_range,
                            }
                            for f in c.faces
                        ],
                    }
                    for c in artifact.step_result.components
                ],
                "constraints": artifact.step_result.constraints,
            }
            with open(os.path.join(out_dir, "step_model.json"), "w", encoding="utf-8") as f:
                json.dump(step_data, f, ensure_ascii=False, indent=2)

    def _save_report(self, report: PipelineReport) -> None:
        report_path = os.path.join(self.config.output_dir, "pipeline_report.json")
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(report.to_dict(), f, ensure_ascii=False, indent=2)
        logger.info("Report saved: %s", report_path)

    @staticmethod
    def _stable_id(prefix: str, value: str) -> str:
        return f"{prefix}_{hashlib.md5(value.encode('utf-8')).hexdigest()[:12]}"

    @staticmethod
    def _bbox_vec(bbox: Optional[Dict[str, float]], kind: str) -> List[float]:
        if not bbox:
            return []
        if kind == "min":
            return [bbox.get("xmin", 0.0), bbox.get("ymin", 0.0), bbox.get("zmin", 0.0)]
        return [bbox.get("xmax", 0.0), bbox.get("ymax", 0.0), bbox.get("zmax", 0.0)]

    @staticmethod
    def _bbox_size(bbox: Optional[Dict[str, float]]) -> List[float]:
        if not bbox:
            return []
        return [bbox.get("size_x", 0.0), bbox.get("size_y", 0.0), bbox.get("size_z", 0.0)]

    @staticmethod
    def _cog_vec(cog: Optional[Dict[str, float]]) -> List[float]:
        if not cog:
            return []
        return [cog.get("x", 0.0), cog.get("y", 0.0), cog.get("z", 0.0)]

    @staticmethod
    def _source_to_dict(source: Optional[SourceRef]) -> Dict[str, Any]:
        if not source:
            return {}
        return {
            "source_type": source.source_type,
            "source_id": source.source_id,
            "locator": source.locator,
            "text_excerpt": source.text_excerpt,
            "metadata": source.metadata,
        }

    @classmethod
    def _open_relation_to_dict(cls, relation: OpenKnowledgeRelation) -> Dict[str, Any]:
        return {
            "relation_id": relation.relation_id,
            "head": relation.head,
            "head_type": relation.head_type,
            "predicate_text": relation.predicate_text,
            "tail": relation.tail,
            "tail_type": relation.tail_type,
            "relation_type": relation.relation_type,
            "evidence_text": relation.evidence_text,
            "sigma": cls._source_to_dict(relation.sigma),
            "confidence": relation.confidence,
            "properties": relation.properties,
        }
