"""Post-process LLM extractions into ontology-aligned KG triples."""

from __future__ import annotations

import hashlib
import logging
import re
from collections import OrderedDict
from typing import List, Optional

from ..config import ExtractionConfig
from ..models import (
    ActionItem,
    ExtractedEntity,
    ExtractionResult,
    NamedItem,
    PipelineArtifact,
    SourceRef,
    TraceableTriple,
    WorkflowStep,
)

logger = logging.getLogger(__name__)


_DEFAULT_ACTION_RULES = [
    ("上料", "feeding", "上料", "preprocess"),
    ("抓取", "grasp_move", "抓取/搬运", "preprocess"),
    ("放置", "place_locate", "放置/定位", "preprocess"),
    ("定位", "place_locate", "放置/定位", "preprocess"),
    ("图像获取", "vision_acquire", "视觉/感知", "inspection"),
    ("图像预处理", "vision_preprocess", "视觉/感知", "inspection"),
    ("视觉检测", "vision_inspect", "视觉/感知", "inspection"),
    ("上锡", "solder_apply", "预焊/上锡", "pre_weld"),
    ("装入", "insert", "装配/插装", "assembly"),
    ("插入", "insert", "装配/插装", "assembly"),
    ("拧紧", "screw", "螺纹紧固", "assembly"),
    ("焊接", "weld", "焊接", "weld"),
    ("压装", "press_fit", "压装", "assembly"),
    ("铆接", "rivet", "铆接", "assembly"),
]

_DEFAULT_EQUIPMENT_RULES = [
    ("AGV", "mobile_transport", "AGV"),
    ("送料", "feeding_device", "送料装置"),
    ("振动盘", "feeding_device", "振动盘"),
    ("机械臂", "robot_end_effector", "机械臂"),
    ("夹具", "fixture", "夹具"),
    ("导轨", "guide", "导轨"),
    ("视觉单元", "vision_unit", "视觉单元"),
    ("上位机", "controller", "上位机"),
    ("上锡单元", "process_unit", "上锡单元"),
    ("加热单元", "process_unit", "加热单元"),
]

_DEFAULT_MATERIAL_RULES = [
    ("装配产品", "part", "装配产品"),
    ("螺钉", "standard_part", "螺钉"),
    ("螺栓", "standard_part", "螺栓"),
    ("电容", "component", "电容"),
    ("基座", "base_part", "基座"),
]

_DEFAULT_WORKSTATION_RULES = [
    ("视觉检测位置", "workstation", "视觉检测位置"),
    ("上锡位置", "workstation", "上锡位置"),
    ("焊接位置", "workstation", "焊接位置"),
]

_DEFAULT_PARAM_RULES = [("角度信息", "parameter", "角度信息")]
_DEFAULT_SINK_RULES = [("数据库", "data_sink", "数据库")]


class WorkflowBuilder:
    """Build workflow steps and traceable triples from LLM extraction output."""

    def __init__(self, config: Optional[ExtractionConfig] = None):
        self.config = config or ExtractionConfig()

    def build(
        self,
        extraction_results: List[ExtractionResult],
        artifact: PipelineArtifact,
    ) -> PipelineArtifact:
        all_extractions: List[ExtractedEntity] = []
        open_knowledge = []
        for er in extraction_results:
            all_extractions.extend(er.extractions)
            open_knowledge.extend(er.open_knowledge)
        artifact.open_knowledge.extend(open_knowledge)

        if not all_extractions:
            artifact.extraction_result = ExtractionResult(
                text="\n".join(er.text for er in extraction_results),
                extractions=[],
                open_knowledge=open_knowledge,
            )
            logger.warning("No fixed-field extraction results; preserved %s open knowledge relations", len(open_knowledge))
            return artifact

        self._propagate_step_numbers(all_extractions)
        self._enrich_extractions(all_extractions)
        workflow = self._aggregate_to_workflow(all_extractions)
        artifact.workflow = workflow
        artifact.triples.extend(self._generate_triples(workflow, artifact.doc_id))
        artifact.extraction_result = ExtractionResult(
            text="\n".join(er.text for er in extraction_results),
            extractions=all_extractions,
            open_knowledge=open_knowledge,
        )

        logger.info(
            "Workflow built: %s steps, %s triples, %s open knowledge relations",
            len(workflow),
            len(artifact.triples),
            len(artifact.open_knowledge),
        )
        return artifact

    @staticmethod
    def _propagate_step_numbers(extractions: List[ExtractedEntity]) -> None:
        current_step_no: Optional[int] = None
        fallback_step_no = 0
        for extr in extractions:
            if extr.extraction_class == "step_no":
                match = re.search(r"(\d+)", extr.extraction_text)
                if match:
                    current_step_no = int(match.group(1))
                else:
                    fallback_step_no += 1
                    current_step_no = fallback_step_no
                extr.attributes["step_no"] = current_step_no
            elif current_step_no is not None:
                extr.attributes["step_no"] = current_step_no
            else:
                extr.attributes["step_no"] = 0

    def _enrich_extractions(self, extractions: List[ExtractedEntity]) -> None:
        for extr in extractions:
            ec = extr.extraction_class
            text = extr.extraction_text

            if ec == "action_or_process":
                cat, norm, phase = self._classify_by_rules(
                    text,
                    self.config.action_rules or _DEFAULT_ACTION_RULES,
                    defaults=("other_action", text[:16], "unclassified"),
                )
                extr.attributes.update({"action_category": cat, "verb": norm, "phase": phase})
            elif ec == "equipment_or_agent":
                cat, norm = self._classify_by_rules(
                    text,
                    self.config.equipment_rules or _DEFAULT_EQUIPMENT_RULES,
                    defaults=("equipment", text),
                )[:2]
                extr.attributes.update({"category": cat, "normalized_name": norm})
            elif ec == "material_or_part":
                cat, norm = self._classify_by_rules(
                    text,
                    self.config.material_rules or _DEFAULT_MATERIAL_RULES,
                    defaults=("part", text),
                )[:2]
                extr.attributes.update({"category": cat, "normalized_name": norm})
            elif ec == "workstation_or_position":
                cat, norm = self._classify_by_rules(
                    text,
                    self.config.workstation_rules or _DEFAULT_WORKSTATION_RULES,
                    defaults=("workstation", text),
                )[:2]
                extr.attributes.update({"category": cat, "normalized_name": norm})
            elif ec == "parameter_or_datapoint":
                cat, norm = self._classify_by_rules(
                    text,
                    self.config.parameter_rules or _DEFAULT_PARAM_RULES,
                    defaults=("parameter", text),
                )[:2]
                extr.attributes.update({"category": cat, "normalized_name": norm})
            elif ec == "data_sink":
                cat, norm = self._classify_by_rules(
                    text,
                    self.config.sink_rules or _DEFAULT_SINK_RULES,
                    defaults=("data_sink", text),
                )[:2]
                extr.attributes.update({"category": cat, "normalized_name": norm})
            else:
                extr.attributes["normalized_name"] = text

    @staticmethod
    def _classify_by_rules(text: str, rules: list, defaults: tuple) -> tuple:
        for rule in rules:
            if isinstance(rule, (list, tuple)) and rule and str(rule[0]) in text:
                return tuple(rule[1:]) + defaults[len(rule[1:]):]
            if isinstance(rule, dict) and rule.get("key", "") in text:
                return (
                    rule.get("category", defaults[0]),
                    rule.get("normalized_name", text),
                    rule.get("phase", defaults[2] if len(defaults) > 2 else ""),
                )
        return defaults

    def _aggregate_to_workflow(self, extractions: List[ExtractedEntity]) -> List[WorkflowStep]:
        steps: OrderedDict[int, WorkflowStep] = OrderedDict()

        for extr in extractions:
            ec = extr.extraction_class
            text = extr.extraction_text
            step_no = int(extr.attributes.get("step_no") or 0)
            if step_no not in steps:
                steps[step_no] = WorkflowStep(step_no=step_no)

            step = steps[step_no]
            if step.source is None:
                step.source = extr.source
            attrs = extr.attributes

            if ec == "step_title" and not step.step_title:
                step.step_title = text
            elif ec == "action_or_process":
                step.actions.append(ActionItem(
                    text=text,
                    verb=attrs.get("verb", ""),
                    action_category=attrs.get("action_category", ""),
                    phase=attrs.get("phase", ""),
                    source=extr.source,
                ))
            elif ec == "equipment_or_agent":
                step.equipments.append(NamedItem(
                    text=text,
                    normalized_name=attrs.get("normalized_name", ""),
                    category=attrs.get("category", ""),
                    source=extr.source,
                ))
            elif ec == "material_or_part":
                step.materials.append(NamedItem(
                    text=text,
                    normalized_name=attrs.get("normalized_name", ""),
                    category=attrs.get("category", ""),
                    source=extr.source,
                ))
            elif ec == "workstation_or_position":
                step.workstations.append(NamedItem(
                    text=text,
                    normalized_name=attrs.get("normalized_name", ""),
                    category=attrs.get("category", ""),
                    source=extr.source,
                ))
            elif ec == "parameter_or_datapoint":
                step.params.append(NamedItem(text=text, normalized_name=attrs.get("normalized_name", ""), category=attrs.get("category", ""), source=extr.source))
            elif ec == "data_sink":
                step.sinks.append(NamedItem(text=text, normalized_name=attrs.get("normalized_name", ""), category=attrs.get("category", ""), source=extr.source))

        return list(steps.values())

    def _generate_triples(self, workflow: List[WorkflowStep], doc_id: str) -> List[TraceableTriple]:
        triples: List[TraceableTriple] = []
        ordered = sorted(workflow, key=lambda s: s.step_no)

        for index, step in enumerate(ordered):
            step_id = self._step_id(doc_id, step.step_no)
            sigma = step.source or SourceRef(source_type="document_chunk", source_id=doc_id, locator=f"step_{step.step_no}")
            step_props = {
                "step_id": step_id,
                "step_no": step.step_no,
                "sequence_index": index,
                "name": step.step_title or f"step_{step.step_no}",
                "description": step.step_title,
            }
            doc_props = {"doc_id": doc_id}

            triples.append(TraceableTriple(
                head=doc_id,
                relation="HAS_STEP",
                tail=step_id,
                head_label="Doc",
                tail_label="Step",
                sigma=sigma,
                properties={"sequence_index": index},
                head_properties=doc_props,
                tail_properties=step_props,
            ))

            if index > 0:
                prev = ordered[index - 1]
                triples.append(TraceableTriple(
                    head=self._step_id(doc_id, prev.step_no),
                    relation="PRECEDES",
                    tail=step_id,
                    head_label="Step",
                    tail_label="Step",
                    sigma=sigma,
                    properties={"constraint_type": "sequential"},
                    head_properties={"step_id": self._step_id(doc_id, prev.step_no)},
                    tail_properties=step_props,
                ))

            for action in step.actions:
                name = action.verb or action.text
                triples.append(TraceableTriple(
                    head=step_id,
                    relation="HAS_ACTION",
                    tail=name,
                    head_label="Step",
                    tail_label="Action",
                    sigma=action.source or sigma,
                    properties={"category": action.action_category, "phase": action.phase, "raw_text": action.text},
                    head_properties=step_props,
                    tail_properties={"name": name, "action_type": name},
                ))

            for part in step.materials:
                name = part.normalized_name or part.text
                part_id = self._stable_id("part", name)
                triples.append(TraceableTriple(
                    head=step_id,
                    relation="OPERATES_ON",
                    tail=part_id,
                    head_label="Step",
                    tail_label="Part",
                    sigma=part.source or sigma,
                    properties={"role": "primary_target", "raw_text": part.text},
                    head_properties=step_props,
                    tail_properties={"part_id": part_id, "name": name, "category": part.category},
                ))

            for equipment in step.equipments:
                name = equipment.normalized_name or equipment.text
                triples.append(TraceableTriple(
                    head=step_id,
                    relation="USES_TOOL",
                    tail=name,
                    head_label="Step",
                    tail_label="Equipment",
                    sigma=equipment.source or sigma,
                    properties={"category": equipment.category, "raw_text": equipment.text},
                    head_properties=step_props,
                    tail_properties={"name": name, "type": equipment.category},
                ))

            for workstation in step.workstations:
                name = workstation.normalized_name or workstation.text
                triples.append(TraceableTriple(
                    head=step_id,
                    relation="LOCATED_AT",
                    tail=name,
                    head_label="Step",
                    tail_label="Workstation",
                    sigma=workstation.source or sigma,
                    properties={"raw_text": workstation.text},
                    head_properties=step_props,
                    tail_properties={"name": name},
                ))

        return triples

    @staticmethod
    def _step_id(doc_id: str, step_no: int) -> str:
        return f"{doc_id}:step_{step_no}"

    @staticmethod
    def _stable_id(prefix: str, value: str) -> str:
        return f"{prefix}_{hashlib.md5(value.encode('utf-8')).hexdigest()[:12]}"
