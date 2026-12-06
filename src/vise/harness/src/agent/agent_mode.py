"""Execution-mode controls for evidence-regime experiments."""

from enum import Enum
from typing import Any, Dict, List


class AgentMode(str, Enum):
    DEFAULT = "default"
    STEP_ONLY = "step_only"


def select_subagents_for_mode(
    mode: AgentMode,
    *,
    part_feature: Dict[str, Any],
    knowledge_retriever: Dict[str, Any],
    visual_evidence: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Return only the subagents permitted by the selected evidence regime."""
    if mode == AgentMode.STEP_ONLY:
        return [part_feature, visual_evidence]
    return [part_feature, knowledge_retriever, visual_evidence]


def build_mode_system_prompt(base_prompt: str, mode: AgentMode) -> str:
    """Append hard constraints that supersede conflicting generic guidance."""
    if mode == AgentMode.DEFAULT:
        return base_prompt

    return (
        base_prompt
        + """

STEP-only hard isolation (this section supersedes every earlier KRA/Neo4j
instruction):
- This graph is for a formal geometry-only experiment. The only admissible
  inputs are the selected STEP model and facts/artifacts produced from it by
  CAD/PFA/VES/EvidenceGate tools.
- Do not call or plan a knowledge-retriever task. Do not query Neo4j, documents,
  external process cases, or product-specific expert rules. The
  knowledge-retriever subagent is intentionally unavailable in this graph.
- Use only L0/L1/L2/L3/L4 evidence. L_KG evidence is forbidden. The final
  knowledge_retrievals list must be empty and no evidence item may declare
  evidence_level=L_KG_traceable_triple.
- Ignore prior workflow text that says KRA is mandatory. Build candidate
  constraints from geometric facts, admissible visual artifacts, heuristic
  candidates, and explicitly labelled agent inference.
- Part names may identify instances but must not determine order. Material,
  fit, torque, tooling, process parameters, and functional roles must remain
  Unknown/blank unless directly supported by STEP-derived evidence.
- Missing process semantics are an expected result of this evidence regime:
  lower confidence and record knowledge gaps or human-review items instead of
  importing external knowledge.
"""
    )


__all__ = [
    "AgentMode",
    "build_mode_system_prompt",
    "select_subagents_for_mode",
]
