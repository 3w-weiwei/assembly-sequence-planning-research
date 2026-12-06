from pathlib import Path

from harness.src.case_study.battery_kg_builder import (
    build_component_alignment_triples,
    build_process_triples,
    classify_assembly_steps,
    parse_work_instruction_html,
)


SAMPLE_HTML = """
<table>
  <tbody>
    <tr>
      <td>1</td>
      <td>电芯上料</td>
      <td>机器人夹取电芯并放置到回转工作台。</td>
      <td><span class="equipment-tag">六轴上料机器人</span></td>
      <td><img src="step1.png"></td>
    </tr>
    <tr>
      <td>2</td>
      <td>电芯堆叠组装</td>
      <td>机器人抓取电芯，堆叠至半成品模组中。</td>
      <td><span class="equipment-tag">六轴协作机器人</span></td>
      <td><img src="step2.png"></td>
    </tr>
  </tbody>
</table>
"""


def test_parse_work_instruction_html_preserves_structured_fields(tmp_path: Path) -> None:
    source = tmp_path / "作业指导书.html"
    source.write_text(SAMPLE_HTML, encoding="utf-8")

    steps = parse_work_instruction_html(source)

    assert [step.number for step in steps] == [1, 2]
    assert steps[1].name == "电芯堆叠组装"
    assert steps[1].equipment == ("六轴协作机器人",)
    assert steps[1].image == "step2.png"


def test_build_process_triples_is_traceable_and_keeps_process_order(tmp_path: Path) -> None:
    source = tmp_path / "作业指导书.html"
    source.write_text(SAMPLE_HTML, encoding="utf-8")
    steps = parse_work_instruction_html(source)

    triples = build_process_triples(steps, source)

    precedence = [item for item in triples if item["relation"] == "PRECEDES"]
    assert len(precedence) == 1
    assert next(item for item in triples if item["relation"] == "HAS_STEP")["head_label"] == "Doc"
    assert precedence[0]["head"] == "battery_process_step_01"
    assert precedence[0]["tail"] == "battery_process_step_02"
    assert precedence[0]["sigma"]["locator"] == "table/tbody/tr[1:2]"
    assert any(
        item["relation"] == "HAS_VISUAL_EVIDENCE"
        and item["tail_properties"]["image_path"] == "step2.png"
        and item["sigma"]["source_type"] == "image"
        and item["sigma"]["locator"].endswith("step2.png")
        for item in triples
    )
    has_step_sources = {
        item["sigma"]["source_id"]
        for item in triples
        if item["relation"] == "HAS_STEP"
    }
    assert len(has_step_sources) == 2


def test_classify_assembly_steps_separates_asp_scope() -> None:
    assert classify_assembly_steps(4, "电芯堆叠组装") == "assembly"
    assert classify_assembly_steps(5, "端板/绝缘板堆叠") == "assembly"
    assert classify_assembly_steps(6, "端板与侧板焊接") == "assembly"
    assert classify_assembly_steps(9, "底板组装") == "assembly"
    assert classify_assembly_steps(10, "线束隔离板组装") == "assembly"
    assert classify_assembly_steps(2, "电芯等离子清洗") == "preprocess"
    assert classify_assembly_steps(8, "模组低压绝缘检测") == "inspection"


def test_component_alignment_covers_all_step_instances(tmp_path: Path) -> None:
    step_model = tmp_path / "step_model.json"
    components = []
    for name, count in (
        ("dianxin", 11),
        ("jueyuanban", 2),
        ("duanban", 2),
        ("ceban", 2),
        ("diban", 1),
        ("geliban", 1),
    ):
        for index in range(count):
            suffix = "" if index == 0 else f"#{index + 1}"
            components.append(
                {
                    "component_id": f"{name}_{index + 1}",
                    "name": f"zongzhuang/{name}{suffix}",
                    "path": f"zongzhuang/{name}{suffix}",
                }
            )
    step_model.write_text(
        __import__("json").dumps({"components": components}, ensure_ascii=False),
        encoding="utf-8",
    )
    (tmp_path / "triples.jsonl").write_text(
        "".join(
            __import__("json").dumps(
                {
                    "head": f"part_{component['component_id']}",
                    "relation": "MAPS_TO",
                    "tail": component["component_id"],
                    "head_label": "Part",
                    "tail_label": "StepComponent",
                },
                ensure_ascii=False,
            )
            + "\n"
            for component in components
        ),
        encoding="utf-8",
    )

    triples = build_component_alignment_triples(step_model, tmp_path / "作业指导书.html")

    aligned_ids = {item["tail"] for item in triples}
    assert len(aligned_ids) == 19
    assert all(item["tail"].startswith("part_") for item in triples)
    assert all(item["tail_label"] == "Part" for item in triples)
    assert next(
        item["head_properties"]["name"]
        for item in triples
        if item["head"] == "battery_process_step_04"
    ) == "电芯堆叠组装"
    assert sum(item["head"] == "battery_process_step_04" for item in triples) == 11
    assert sum(item["head"] == "battery_process_step_05" for item in triples) == 4
    assert sum(item["head"] == "battery_process_step_06" for item in triples) == 4
    assert sum(item["head"] == "battery_process_step_09" for item in triples) == 1
    assert sum(item["head"] == "battery_process_step_10" for item in triples) == 1
