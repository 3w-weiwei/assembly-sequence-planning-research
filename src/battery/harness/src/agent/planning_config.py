"""Manuscript-aligned planning controls for phase-2 assembly planning.

The prompts and schemas import these constants so the evidence gate is not only
buried in prose.  Keep this file synchronized with the paper's phase-2 settings.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Tuple


@dataclass(frozen=True)
class PlanningControls:
    """Evidence-gating constants used by APO/KRA/PFA/VES."""

    tau: str = "L2_or_LKG"
    max_visual_rounds: int = 2
    q_min: float = 0.65
    min_target_area_ratio: float = 0.15
    max_occlusion_ratio: float = 0.40
    kra_max_hops: int = 2
    pfa_render_size: int = 256
    pfa_required_views: int = 8
    shaft_aspect_ratio_min: float = 4.0
    plate_thickness_ratio_max: float = 0.30
    disk_cylindrical_ratio_min: float = 0.60

    def prompt_block(self) -> str:
        return (
            f"- tau={self.tau}: key process-intent fields require valid L2 visual "
            "evidence or L_KG traceable triples; High confidence also needs L1 "
            "geometry or another independent evidence class.\n"
            f"- Kmax={self.max_visual_rounds}: VES may be delegated at most this "
            "many times per candidate constraint.\n"
            f"- q_min={self.q_min}: selected visual evidence must meet the quality "
            "score and hard visual gates.\n"
            f"- Visual hard gates: target_area_ratio>={self.min_target_area_ratio}, "
            f"occlusion_ratio<={self.max_occlusion_ratio}, readable direction when "
            "applicable, clean viewer state, and actual claim support.\n"
            f"- KRA h_max={self.kra_max_hops}; PFA uses exactly one "
            f"cad_render_part_multiview call with size={self.pfa_render_size} and "
            f"expects {self.pfa_required_views} views."
        )


PLANNING_CONTROLS = PlanningControls()

EVIDENCE_ORDER: Tuple[str, ...] = (
    "L0_metadata_fact",
    "L1_geometry_fact",
    "L2_visual_artifact",
    "L_KG_traceable_triple",
    "L3_heuristic_candidate",
    "L4_agent_inference",
)

PHI_RULES: Dict[str, Dict[str, str]] = {
    "phi_1_enclosure_priority": {
        "dependency_type": "enclosure_priority",
        "strength": "hard",
        "summary": "Internal parts precede covers or enclosing parts.",
    },
    "phi_2_spatial_precedence": {
        "dependency_type": "spatial_precedence",
        "strength": "hard",
        "summary": "Locating/support/reference parts precede dependent parts.",
    },
    "phi_3_fastener_after": {
        "dependency_type": "fastener_after",
        "strength": "hard",
        "summary": "Fastener-like parts follow the parts they secure when supported.",
    },
    "phi_4_blocking_priority": {
        "dependency_type": "blocking_priority",
        "strength": "hard",
        "summary": "A blocking part follows the part whose path it blocks.",
    },
    "phi_5_subassembly_merge": {
        "dependency_type": "subassembly_merge",
        "strength": "soft",
        "summary": "Dense internal clusters may be built as subassemblies first.",
    },
    "phi_6_fixture_before": {
        "dependency_type": "fixture_before",
        "strength": "soft",
        "summary": "Base, fixture, or support prerequisites precede dependent actions.",
    },
    "phi_7_mating_order": {
        "dependency_type": "mating_order",
        "strength": "hard",
        "summary": "Explicit KG/document process order creates hard precedence.",
    },
}


__all__ = ["EVIDENCE_ORDER", "PHI_RULES", "PLANNING_CONTROLS", "PlanningControls"]
