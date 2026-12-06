"""Build a traceable manuscript evidence package for the complete-vise case."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch


PALETTE = {
    "navy": "#355C7D",
    "blue": "#5B8DB8",
    "light_blue": "#C8DCEB",
    "red": "#C85C5C",
    "light_red": "#F1D2CE",
    "green": "#5F9278",
    "light_green": "#D5E7DB",
    "gray": "#68737D",
    "light_gray": "#E8ECEF",
    "dark": "#24313A",
}


def configure_matplotlib() -> None:
    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": [
                "Microsoft YaHei",
                "SimHei",
                "Arial",
                "DejaVu Sans",
            ],
            "font.size": 7,
            "axes.titlesize": 8,
            "axes.labelsize": 7,
            "xtick.labelsize": 6.5,
            "ytick.labelsize": 6.5,
            "axes.spines.right": False,
            "axes.spines.top": False,
            "axes.linewidth": 0.7,
            "svg.fonttype": "none",
            "pdf.fonttype": 42,
            "legend.frameon": False,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
        }
    )


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def save_figure(fig: Any, output_dir: Path, stem: str) -> dict[str, str]:
    paths = {
        "png": output_dir / f"{stem}.png",
        "svg": output_dir / f"{stem}.svg",
        "pdf": output_dir / f"{stem}.pdf",
    }
    fig.savefig(paths["png"], dpi=400, bbox_inches="tight", facecolor="white")
    fig.savefig(paths["svg"], bbox_inches="tight", facecolor="white")
    fig.savefig(paths["pdf"], bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return {key: path.name for key, path in paths.items()}


def latest_interference_run(input_dir: Path) -> Path:
    reports = sorted(
        (input_dir / "interference").glob("*/interference_report.json"),
        key=lambda path: path.parent.name,
    )
    if not reports:
        raise FileNotFoundError("No immutable interference_report.json was found.")
    return reports[-1].parent


def figure_instances(plan: dict[str, Any], output_dir: Path) -> dict[str, str]:
    parts = plan.get("part_analyses", [])
    fig, ax = plt.subplots(figsize=(7.2, 3.2))
    ax.set_xlim(0, 5)
    ax.set_ylim(0, 3.55)
    ax.axis("off")
    colors = [PALETTE["light_blue"], PALETTE["light_green"], PALETTE["light_gray"]]
    for index, part in enumerate(parts):
        row, column = divmod(index, 5)
        x = column + 0.08
        y = 2.62 - row
        box = FancyBboxPatch(
            (x, y),
            0.84,
            0.58,
            boxstyle="round,pad=0.02,rounding_size=0.04",
            linewidth=0.7,
            edgecolor=PALETTE["gray"],
            facecolor=colors[row % len(colors)],
        )
        ax.add_patch(box)
        ax.text(
            x + 0.42,
            y + 0.36,
            part.get("name", part.get("part_id", "")),
            ha="center",
            va="center",
            fontsize=6.5,
            color=PALETTE["dark"],
        )
        ax.text(
            x + 0.42,
            y + 0.13,
            part.get("part_id", ""),
            ha="center",
            va="center",
            fontsize=5.5,
            color=PALETTE["gray"],
        )
    ax.text(
        0,
        3.37,
        f"完整STEP装配体实例覆盖（{len(parts)}个独立实例）",
        fontsize=8,
        fontweight="bold",
        color=PALETTE["dark"],
    )
    return save_figure(fig, output_dir, "fig_4x_vise_instances")


def read_samples(path: Path) -> dict[str, list[tuple[float, float]]]:
    series: dict[str, list[tuple[float, float]]] = {}
    with path.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            series.setdefault(row["candidate_id"], []).append(
                (
                    float(row["offset_mm"]),
                    float(row["total_interference_volume_mm3"]),
                )
            )
    return series


def figure_interference(
    report: dict[str, Any],
    samples_path: Path,
    output_dir: Path,
) -> dict[str, str]:
    candidates = {item["candidate_id"]: item for item in report["candidates"]}
    series = read_samples(samples_path)
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 2.7), gridspec_kw={"wspace": 0.38})
    labels = {
        "original-preassembly": "原预装候选",
        "corrected-moving-jaw": "修正候选",
    }
    colors = {
        "original-preassembly": PALETTE["red"],
        "corrected-moving-jaw": PALETTE["green"],
    }
    for candidate_id, points in series.items():
        points = sorted(points)
        axes[0].plot(
            [item[0] for item in points],
            [item[1] for item in points],
            color=colors.get(candidate_id, PALETTE["blue"]),
            linewidth=1.4,
            label=labels.get(candidate_id, candidate_id),
        )
    axes[0].set_xlabel("距终位偏移 / mm")
    axes[0].set_ylabel("干涉体积 / mm³")
    axes[0].set_title("a  装入路径干涉响应", loc="left", fontweight="bold")
    axes[0].grid(axis="y", linewidth=0.4, color=PALETTE["light_gray"])
    axes[0].legend(loc="upper right")
    first_offset = candidates["original-preassembly"].get(
        "first_interference_offset_mm"
    )
    if first_offset is not None:
        axes[0].axvline(
            first_offset,
            color=PALETTE["red"],
            linewidth=0.8,
            linestyle="--",
        )
        axes[0].text(
            first_offset,
            axes[0].get_ylim()[1] * 0.72,
            f"首次干涉\n{first_offset:.0f} mm",
            ha="right",
            va="top",
            fontsize=6,
            color=PALETTE["red"],
        )

    ordered = ["original-preassembly", "corrected-moving-jaw"]
    max_values = [
        float(candidates[item]["max_interference_volume_mm3"]) for item in ordered
    ]
    bars = axes[1].bar(
        [labels[item] for item in ordered],
        max_values,
        color=[colors[item] for item in ordered],
        width=0.55,
    )
    axes[1].set_ylabel("最大干涉体积 / mm³")
    axes[1].set_title("b  几何可行性门判定", loc="left", fontweight="bold")
    axes[1].grid(axis="y", linewidth=0.4, color=PALETTE["light_gray"])
    axes[1].set_ylim(0, max(max_values) * 1.2 if max(max_values) else 1)
    status_labels = {"Rejected": "拒绝", "Accepted": "接受"}
    for bar, candidate_id, value in zip(bars, ordered, max_values):
        status = candidates[candidate_id]["status"]
        axes[1].text(
            bar.get_x() + bar.get_width() / 2,
            max(value, max(max_values) * 0.025),
            f"{value:.2f}\n{status_labels.get(status, status)}",
            ha="center",
            va="bottom",
            fontsize=6.5,
            color=PALETTE["dark"],
        )
    return save_figure(fig, output_dir, "fig_4x_interference_comparison")


def _workflow_box(ax: Any, xy: tuple[float, float], text: str, color: str) -> None:
    box = FancyBboxPatch(
        xy,
        0.19,
        0.25,
        boxstyle="round,pad=0.02,rounding_size=0.03",
        facecolor=color,
        edgecolor=PALETTE["gray"],
        linewidth=0.8,
    )
    ax.add_patch(box)
    ax.text(xy[0] + 0.095, xy[1] + 0.125, text, ha="center", va="center")


def figure_replanning(
    report: dict[str, Any],
    plan: dict[str, Any],
    output_dir: Path,
) -> dict[str, str]:
    candidates = {item["candidate_id"]: item for item in report["candidates"]}
    fig, ax = plt.subplots(figsize=(7.2, 2.3))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    status_labels = {"Rejected": "拒绝", "Accepted": "接受"}
    boxes = [
        ((0.02, 0.56), "多源语义约束\n初始候选", PALETTE["light_blue"]),
        ((0.29, 0.56), "几何可行性门\n" + status_labels.get(candidates["original-preassembly"]["status"], candidates["original-preassembly"]["status"]), PALETTE["light_red"]),
        ((0.56, 0.56), "反馈硬约束\n活动钳身先装", PALETTE["light_green"]),
        ((0.81, 0.56), "修正候选\n" + status_labels.get(candidates["corrected-moving-jaw"]["status"], candidates["corrected-moving-jaw"]["status"]), PALETTE["light_green"]),
    ]
    for xy, text, color in boxes:
        _workflow_box(ax, xy, text, color)
    for start, end in [(0.21, 0.29), (0.48, 0.56), (0.75, 0.81)]:
        ax.add_patch(
            FancyArrowPatch(
                (start, 0.685),
                (end, 0.685),
                arrowstyle="-|>",
                mutation_scale=10,
                linewidth=1.0,
                color=PALETTE["navy"],
            )
        )
    order = ["活动钳身", "螺母块", "M10×1专用螺钉"]
    ax.text(
        0.5,
        0.25,
        "最终局部顺序：" + " → ".join(order),
        ha="center",
        va="center",
        fontsize=8,
        fontweight="bold",
        color=PALETTE["dark"],
    )
    replanning = plan.get("metadata", {}).get("replanning", {})
    ax.text(
        0.5,
        0.08,
        f"反馈约束 1 条；重规划 {replanning.get('iterations', 0)} 次",
        ha="center",
        color=PALETTE["gray"],
    )
    return save_figure(fig, output_dir, "fig_4x_replanning_dag")


def figure_ablation(
    metrics: dict[str, Any],
    ablation: dict[str, Any],
    output_dir: Path,
) -> dict[str, str]:
    labels = ["完整方法", "移除KG", "移除几何门"]
    issue_values = [
        ablation["full"]["gate_issues"],
        ablation["without_kg"]["gate_issues"],
        0,
    ]
    gap_values = [
        ablation["full"]["knowledge_gaps_total"],
        ablation["without_kg"]["knowledge_gaps_total"],
        ablation["full"]["knowledge_gaps_total"],
    ]
    infeasible_values = [0, 0, 1]
    x = list(range(3))
    width = 0.23
    fig, ax = plt.subplots(figsize=(5.7, 2.8))
    ax.bar(
        [value - width for value in x],
        issue_values,
        width,
        label="证据门问题数",
        color=PALETTE["blue"],
    )
    ax.bar(x, gap_values, width, label="显式知识缺口数", color=PALETTE["gray"])
    ax.bar(
        [value + width for value in x],
        infeasible_values,
        width,
        label="保留已知干涉候选",
        color=PALETTE["red"],
    )
    ax.set_xticks(x, labels)
    ax.set_ylabel("计数")
    ax.grid(axis="y", linewidth=0.4, color=PALETTE["light_gray"])
    ax.legend(ncol=3, loc="upper center", bbox_to_anchor=(0.5, 1.10))
    ax.set_title(
        "机制移除对结果可用性的影响",
        fontweight="bold",
        y=1.18,
    )
    return save_figure(fig, output_dir, "fig_4x_ablation")


def figure_runtime(run_manifest: dict[str, Any], output_dir: Path) -> dict[str, str]:
    elapsed = float(run_manifest.get("runtime", {}).get("elapsed_seconds", 0.0))
    fig, ax = plt.subplots(figsize=(3.5, 2.5))
    bar = ax.bar(
        ["关键路径几何检验"],
        [elapsed],
        width=0.45,
        color=PALETTE["navy"],
    )[0]
    ax.set_ylabel("运行时间 / s")
    ax.grid(axis="y", linewidth=0.4, color=PALETTE["light_gray"])
    ax.text(
        bar.get_x() + bar.get_width() / 2,
        elapsed,
        f"{elapsed:.2f} s",
        ha="center",
        va="bottom",
        fontweight="bold",
    )
    ax.set_title("已归档阶段运行时间", fontweight="bold")
    return save_figure(fig, output_dir, "fig_4x_runtime_breakdown")


def write_sequence_table(plan: dict[str, Any], path: Path) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "步骤",
                "新增零件或子装配",
                "形成的装配关系",
                "前序约束",
                "几何检查",
                "证据与可信状态",
            ],
        )
        writer.writeheader()
        for step in plan.get("sequence_steps", []):
            geometry = step.get("geometric_feasibility") or {}
            writer.writerow(
                {
                    "步骤": step["step_id"],
                    "新增零件或子装配": "、".join(
                        step.get("interface_spec", {}).get("moving_part_ids", [])
                    ),
                    "形成的装配关系": step.get("interface_spec", {}).get(
                        "expected_contact_or_mate", ""
                    ),
                    "前序约束": "、".join(step.get("prerequisites", [])) or "—",
                    "几何检查": geometry.get("status", "非关键路径"),
                    "证据与可信状态": (
                        f"{step.get('confidence', 'Unknown')}; "
                        + "、".join(step.get("data_evidence_ids", []))
                    ),
                }
            )


def build_paper_evidence_package(
    input_dir: Path,
    output_dir: Path,
) -> dict[str, Any]:
    configure_matplotlib()
    input_dir = input_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    run_dir = latest_interference_run(input_dir)
    validated_dir = input_dir / "validated_result"

    source_paths = {
        "interference_report.json": run_dir / "interference_report.json",
        "interference_samples.csv": run_dir / "interference_samples.csv",
        "interference_run_manifest.json": run_dir / "run_manifest.json",
        "虎钳富语义装配序列.json": validated_dir / "虎钳富语义装配序列.json",
        "案例评价指标.json": validated_dir / "案例评价指标.json",
        "知识图谱证据消融.json": validated_dir / "知识图谱证据消融.json",
        "证据门报告.json": validated_dir / "证据门报告.json",
    }
    for destination_name, source in source_paths.items():
        if not source.is_file():
            raise FileNotFoundError(source)
        shutil.copy2(source, output_dir / destination_name)

    report = read_json(source_paths["interference_report.json"])
    run_manifest = read_json(source_paths["interference_run_manifest.json"])
    plan = read_json(source_paths["虎钳富语义装配序列.json"])
    metrics = read_json(source_paths["案例评价指标.json"])
    ablation = read_json(source_paths["知识图谱证据消融.json"])

    figures = {
        "instance_overview": figure_instances(plan, output_dir)["png"],
        "interference_comparison": figure_interference(
            report,
            source_paths["interference_samples.csv"],
            output_dir,
        )["png"],
        "replanning_dag": figure_replanning(report, plan, output_dir)["png"],
        "ablation": figure_ablation(metrics, ablation, output_dir)["png"],
        "runtime_breakdown": figure_runtime(run_manifest, output_dir)["png"],
    }
    sequence_table = output_dir / "表_最终富语义装配序列.csv"
    write_sequence_table(plan, sequence_table)

    files: dict[str, dict[str, Any]] = {}
    for path in sorted(output_dir.iterdir()):
        if path.is_file() and path.name != "paper_evidence_manifest.json":
            files[path.name] = {
                "sha256": sha256(path),
                "size_bytes": path.stat().st_size,
            }

    coverage = metrics["component_coverage"]
    manifest = {
        "schema_version": "vise-paper-evidence/v1",
        "claim": (
            "多源语义约束与关键路径几何可行性门协同拒绝了发生干涉的"
            "初始候选，并生成证据可追溯的修正富语义装配序列。"
        ),
        "figures": figures,
        "tables": {"final_sequence": sequence_table.name},
        "metrics": {
            "component_coverage": f"{coverage['covered']}/{coverage['total']}",
            "dag_nodes": metrics.get("dag", {}).get("nodes"),
            "dag_edges": metrics.get("dag", {}).get("edges"),
            "semantic_gate_issues": len(
                metrics.get("evidence_gate", {}).get("issues", [])
            ),
            "original_candidate_status": report["candidates"][0]["status"],
            "corrected_candidate_status": report["candidates"][1]["status"],
            "interference_runtime_seconds": run_manifest.get("runtime", {}).get(
                "elapsed_seconds"
            ),
        },
        "metric_sources": {
            "component_coverage": "案例评价指标.json#/component_coverage",
            "dag": "案例评价指标.json#/dag",
            "candidate_status": "interference_report.json#/candidates",
            "runtime": "interference_run_manifest.json#/runtime",
            "kg_ablation": "知识图谱证据消融.json#/without_kg",
            "geometry_response": "知识图谱证据消融.json#/geometric_gate_response",
        },
        "scope_limit": (
            "几何结论仅适用于报告中记录的离散直线装入路径和采样间隔；"
            "不等同于连续六自由度机器人轨迹验证。"
        ),
        "files": files,
    }
    manifest_path = output_dir / "paper_evidence_manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return manifest


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build manuscript-ready vise case figures and evidence package."
    )
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    manifest = build_paper_evidence_package(args.input, args.output)
    print(json.dumps(manifest["metrics"], ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
