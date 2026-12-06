"""Load manuscript-aligned skill reference text for each phase-2 agent."""

from __future__ import annotations

from pathlib import Path


_SKILL_REF_DIR = (
    Path(__file__).resolve().parents[2]
    / "experiments"
    / "skills"
    / "cad-assembly-sequence-analysis"
    / "references"
)


def load_agent_skill(filename: str) -> str:
    """Return a skill reference block, or a compact warning if it is unavailable."""

    path = _SKILL_REF_DIR / filename
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        return f"\n\n[Skill reference unavailable: {filename}; {exc}]\n"
    return f"\n\nLoaded skill reference `{filename}`:\n\n{text}\n"


__all__ = ["load_agent_skill"]

