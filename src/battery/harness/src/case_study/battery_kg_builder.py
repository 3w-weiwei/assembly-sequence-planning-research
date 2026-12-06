from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Iterable


@dataclass(frozen=True)
class ProcessStep:
    number: int
    name: str
    description: str
    equipment: tuple[str, ...]
    image: str


class _WorkInstructionParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[ProcessStep] = []
        self._in_body = False
        self._in_row = False
        self._in_cell = False
        self._cell_text: list[str] = []
        self._cells: list[str] = []
        self._equipment: list[str] = []
        self._in_equipment = False
        self._image = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = dict(attrs)
        if tag == "tbody":
            self._in_body = True
        elif tag == "tr" and self._in_body:
            self._in_row = True
            self._cells = []
            self._equipment = []
            self._image = ""
        elif tag == "td" and self._in_row:
            self._in_cell = True
            self._cell_text = []
        elif tag == "span" and self._in_cell:
            classes = (attr.get("class") or "").split()
            self._in_equipment = "equipment-tag" in classes
        elif tag == "img" and self._in_row:
            self._image = (attr.get("src") or "").strip()

    def handle_endtag(self, tag: str) -> None:
        if tag == "span":
            self._in_equipment = False
        elif tag == "td" and self._in_cell:
            text = _clean_text("".join(self._cell_text))
            self._cells.append(text)
            self._in_cell = False
        elif tag == "tr" and self._in_row:
            if len(self._cells) >= 4 and self._cells[0].isdigit():
                self.rows.append(
                    ProcessStep(
                        number=int(self._cells[0]),
                        name=self._cells[1],
                        description=self._cells[2],
                        equipment=tuple(dict.fromkeys(self._equipment)),
                        image=self._image,
                    )
                )
            self._in_row = False
        elif tag == "tbody":
            self._in_body = False

    def handle_data(self, data: str) -> None:
        if not self._in_cell:
            return
        self._cell_text.append(data)
        if self._in_equipment:
            value = _clean_text(data)
            if value:
                self._equipment.append(value)


def _clean_text(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def parse_work_instruction_html(path: Path) -> list[ProcessStep]:
    parser = _WorkInstructionParser()
    parser.feed(path.read_text(encoding="utf-8"))
    steps = sorted(parser.rows, key=lambda item: item.number)
    if not steps:
        raise ValueError(f"No process rows found in {path}")
    expected = list(range(steps[0].number, steps[-1].number + 1))
    actual = [item.number for item in steps]
    if actual != expected:
        raise ValueError(f"Non-contiguous process sequence: {actual}")
    return steps


def classify_assembly_steps(number: int, name: str) -> str:
    if number in {4, 5, 6, 9, 10}:
        return "assembly"
    if "检测" in name or "测试" in name:
        return "inspection"
    if number in {1, 12}:
        return "logistics"
    return "preprocess"


ACTION_RULES: tuple[tuple[str, str], ...] = (
    ("视觉定位", "视觉定位"),
    ("夹紧", "夹紧"),
    ("夹取", "夹取"),
    ("抓取", "夹取"),
    ("吸取", "夹取"),
    ("放置", "放置/定位"),
    ("堆叠", "堆叠"),
    ("清洗", "清洗"),
    ("涂胶", "涂胶"),
    ("压合", "压合"),
    ("焊接", "焊接"),
    ("清理", "清理"),
    ("检测", "检测"),
    ("测试", "检测"),
    ("下料", "下料"),
    ("输送", "输送"),
)


def normalized_actions(step: ProcessStep) -> tuple[str, ...]:
    text = f"{step.name} {step.description}"
    actions = [normalized for token, normalized in ACTION_RULES if token in text]
    return tuple(dict.fromkeys(actions))


def _source_id(path: Path, locator: str) -> str:
    payload = f"{path.resolve()}::{locator}"
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()


def _triple(
    head: str,
    relation: str,
    tail: str,
    head_label: str,
    tail_label: str,
    source: Path,
    locator: str,
    excerpt: str,
    *,
    head_properties: dict[str, Any] | None = None,
    tail_properties: dict[str, Any] | None = None,
    properties: dict[str, Any] | None = None,
    confidence: float = 1.0,
    source_type: str = "document_chunk",
) -> dict[str, Any]:
    return {
        "head": head,
        "relation": relation,
        "tail": tail,
        "head_label": head_label,
        "tail_label": tail_label,
        "sigma": {
            "source_type": source_type,
            "source_id": _source_id(source, locator),
            "locator": locator,
            "text_excerpt": excerpt,
            "metadata": {"file_name": source.name, "encoding": "utf-8"},
        },
        "confidence": confidence,
        "properties": properties or {},
        "head_properties": head_properties or {},
        "tail_properties": tail_properties or {},
    }


def build_process_triples(steps: Iterable[ProcessStep], source: Path) -> list[dict[str, Any]]:
    ordered = list(steps)
    doc_id = "battery_process_case"
    triples: list[dict[str, Any]] = []
    for step in ordered:
        step_id = f"battery_process_step_{step.number:02d}"
        row_locator = f"table/tbody/tr[{step.number}]"
        scope = classify_assembly_steps(step.number, step.name)
        step_props = {
            "step_id": step_id,
            "step_no": step.number,
            "sequence_index": step.number - 1,
            "name": step.name,
            "description": step.description,
            "asp_scope": scope,
        }
        triples.append(
            _triple(
                doc_id,
                "HAS_STEP",
                step_id,
                "Doc",
                "Step",
                source,
                row_locator,
                f"{step.number}. {step.name}：{step.description}",
                head_properties={
                    "doc_id": doc_id,
                    "name": "锂电池模组自动化装配产线工艺流程",
                    "source_kind": "existing_production_line_case",
                    "case_type": "ProcessCase",
                },
                tail_properties=step_props,
                properties={"sequence_index": step.number - 1, "asp_scope": scope},
            )
        )
        for action in normalized_actions(step):
            action_id = f"battery_action_{hashlib.sha1(action.encode('utf-8')).hexdigest()[:10]}"
            triples.append(
                _triple(
                    step_id,
                    "HAS_ACTION",
                    action_id,
                    "Step",
                    "Action",
                    source,
                    row_locator,
                    step.description,
                    head_properties=step_props,
                    tail_properties={"name": action, "action_type": action},
                    properties={"asp_scope": scope},
                )
            )
        for equipment in step.equipment:
            equipment_id = f"battery_equipment_{hashlib.sha1(equipment.encode('utf-8')).hexdigest()[:10]}"
            triples.append(
                _triple(
                    step_id,
                    "USES_EQUIPMENT",
                    equipment_id,
                    "Step",
                    "Equipment",
                    source,
                    row_locator,
                    equipment,
                    head_properties=step_props,
                    tail_properties={"name": equipment, "equipment_type": equipment},
                    properties={"asp_scope": scope},
                )
            )
        if step.image:
            image_id = f"battery_process_image_{step.number:02d}"
            image_path = source.parent / step.image
            triples.append(
                _triple(
                    step_id,
                    "HAS_VISUAL_EVIDENCE",
                    image_id,
                    "Step",
                    "Image",
                    image_path,
                    str(image_path.resolve()),
                    step.image,
                    head_properties=step_props,
                    tail_properties={
                        "name": f"工位{step.number}示意图",
                        "image_path": step.image,
                        "depicts_step_no": step.number,
                    },
                    properties={"evidence_role": "production_station_illustration"},
                    source_type="image",
                )
            )

    for left, right in zip(ordered, ordered[1:]):
        triples.append(
            _triple(
                f"battery_process_step_{left.number:02d}",
                "PRECEDES",
                f"battery_process_step_{right.number:02d}",
                "Step",
                "Step",
                source,
                f"table/tbody/tr[{left.number}:{right.number}]",
                f"{left.number}. {left.name} → {right.number}. {right.name}",
                head_properties={
                    "step_no": left.number,
                    "name": left.name,
                    "asp_scope": classify_assembly_steps(left.number, left.name),
                },
                tail_properties={
                    "step_no": right.number,
                    "name": right.name,
                    "asp_scope": classify_assembly_steps(right.number, right.name),
                },
                properties={"order_source": "existing_production_line_case"},
            )
        )
    return triples


STEP_TO_COMPONENT_TYPES: dict[int, tuple[str, ...]] = {
    4: ("dianxin",),
    5: ("jueyuanban", "duanban"),
    6: ("duanban", "ceban"),
    9: ("diban",),
    10: ("geliban",),
}

ASSEMBLY_STEP_NAMES: dict[int, str] = {
    4: "电芯堆叠组装",
    5: "端板/绝缘板堆叠",
    6: "端板与侧板焊接",
    9: "底板组装",
    10: "线束隔离板组装",
}


def _component_type(component: dict[str, Any]) -> str:
    path = str(component.get("path") or component.get("name") or "")
    return path.rsplit("/", 1)[-1].split("#", 1)[0].strip().lower()


def build_component_alignment_triples(
    step_model_path: Path,
    process_source: Path,
) -> list[dict[str, Any]]:
    model = json.loads(step_model_path.read_text(encoding="utf-8"))
    components = model.get("components")
    if not isinstance(components, list):
        raise ValueError(f"Missing components in {step_model_path}")

    triples_path = step_model_path.with_name("triples.jsonl")
    if not triples_path.exists():
        raise ValueError(f"Missing STEP triples needed for MAPS_TO alignment: {triples_path}")
    component_to_part: dict[str, tuple[str, dict[str, Any]]] = {}
    with triples_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            item = json.loads(line)
            if item.get("relation") != "MAPS_TO":
                continue
            component_to_part[str(item.get("tail"))] = (
                str(item.get("head")),
                dict(item.get("head_properties") or {}),
            )

    triples: list[dict[str, Any]] = []
    for step_no, part_types in STEP_TO_COMPONENT_TYPES.items():
        for component in components:
            if _component_type(component) not in part_types:
                continue
            component_id = str(component.get("component_id") or "")
            if not component_id:
                raise ValueError(f"Component without component_id: {component}")
            if component_id not in component_to_part:
                raise ValueError(f"Component missing MAPS_TO Part: {component_id}")
            part_id, part_props = component_to_part[component_id]
            component_path = str(component.get("path") or component.get("name") or component_id)
            triples.append(
                _triple(
                    f"battery_process_step_{step_no:02d}",
                    "OPERATES_ON",
                    part_id,
                    "Step",
                    "Part",
                    process_source,
                    f"table/tbody/tr[{step_no}]",
                    component_path,
                    head_properties={
                        "step_no": step_no,
                        "name": ASSEMBLY_STEP_NAMES[step_no],
                        "asp_scope": "assembly",
                    },
                    tail_properties={
                        **part_props,
                        **component,
                        "name": component_path,
                        "part_id": part_id,
                        "step_component_id": component_id,
                        "component_type": _component_type(component),
                    },
                    properties={
                        "alignment_method": "process_term_to_step_instance_name",
                        "step_model_file": str(step_model_path.resolve()),
                        "process_source_file": str(process_source.resolve()),
                    },
                    source_type="cross_source_alignment",
                )
            )
    aligned = {item["tail"] for item in triples}
    expected = {
        component_to_part[str(item.get("component_id"))][0]
        for item in components
        if _component_type(item) in {part for parts in STEP_TO_COMPONENT_TYPES.values() for part in parts}
    }
    missing = expected - aligned
    if missing:
        raise ValueError(f"Unaligned STEP components: {sorted(missing)}")
    return triples


def write_jsonl(records: Iterable[dict[str, Any]], path: Path) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            count += 1
    return count
