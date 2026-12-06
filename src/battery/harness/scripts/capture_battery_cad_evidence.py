from __future__ import annotations

import argparse
import asyncio
import json
import shutil
from pathlib import Path
from typing import Any

from src.agent.cad_tools import get_mcp_tools_async


PROJECT_ID = "3f85f5b4-84d2-4670-b598-0e143402fcb2"


def unpack_text(result: Any) -> dict[str, Any]:
    if isinstance(result, list):
        for item in result:
            if isinstance(item, dict) and item.get("type") == "text":
                return json.loads(item["text"])
    if isinstance(result, str):
        return json.loads(result)
    raise ValueError(f"Unsupported MCP result: {type(result)!r}")


async def main_async(output_dir: Path) -> None:
    tools = await get_mcp_tools_async()
    by_name = {tool.name: tool for tool in tools}
    output_dir.mkdir(parents=True, exist_ok=True)

    evidence: dict[str, Any] = {}
    for name, args in (
        ("model_summary", ("cad_get_model_summary", {"project_id": PROJECT_ID})),
        ("assembly_tree", ("cad_get_assembly_tree", {"project_id": PROJECT_ID})),
        ("parts", ("cad_get_parts", {"project_id": PROJECT_ID})),
        (
            "contact_pairs",
            (
                "cad_get_contact_pairs",
                {
                    "project_id": PROJECT_ID,
                    "compact": True,
                    "max_pairs": 100,
                    "max_face_pairs": 3,
                },
            ),
        ),
    ):
        tool_name, tool_args = args
        evidence[name] = unpack_text(await by_name[tool_name].ainvoke(tool_args))

    render_specs = (
        ("cell_representative", "node-3"),
        ("insulation_plate_representative", "node-15"),
        ("end_plate_representative", "node-16"),
        ("side_plate_representative", "node-18"),
        ("bottom_plate_representative", "node-20"),
        ("isolation_plate_representative", "node-21"),
    )
    renders: list[dict[str, Any]] = []
    for label, part_id in render_specs:
        result = unpack_text(
            await by_name["cad_render_part_multiview"].ainvoke(
                {
                    "project_id": PROJECT_ID,
                    "part_id": part_id,
                    "size": 512,
                }
            )
        )
        selected_view = next(
            (view for view in result["views"] if view["name"] == "front-2"),
            result["views"][0],
        )
        source_path = Path(selected_view["image_path"])
        target_path = output_dir / f"{label}.png"
        shutil.copy2(source_path, target_path)
        result["selected_evidence_view"] = {
            **selected_view,
            "copied_image_path": str(target_path),
        }
        renders.append({"label": label, **result})
    evidence["renders"] = renders

    (output_dir / "cad_evidence.json").write_text(
        json.dumps(evidence, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "part_count": evidence["model_summary"]["stats"]["partCount"],
                "face_count": evidence["model_summary"]["stats"]["faceCount"],
                "contact_pair_count": len(evidence["contact_pairs"]["contact_pairs"]),
                "render_count": len(renders),
                "output_dir": str(output_dir),
            },
            ensure_ascii=False,
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    asyncio.run(main_async(args.output_dir.resolve()))


if __name__ == "__main__":
    main()
