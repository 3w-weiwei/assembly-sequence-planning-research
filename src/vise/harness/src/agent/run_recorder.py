"""Local audit logging for multi-agent assembly planning runs.

Langfuse captures LangChain/LLM/tool traces. This module adds a deterministic
JSONL audit trail for the paper-level workflow: APO/KRA/PFA/VES events,
evidence-gate transitions, validator reports, and final artifacts.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

try:
    from langchain_core.callbacks import BaseCallbackHandler
except ModuleNotFoundError:  # Allows validator/report tooling without LangChain installed.
    class BaseCallbackHandler:  # type: ignore[no-redef]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass


_RECORD_ROOT = Path(__file__).resolve().parents[2] / "experiments" / "run_records"


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def make_run_id(prefix: str = "assembly-run") -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{prefix}-{stamp}-{uuid.uuid4().hex[:8]}"


def safe_jsonable(value: Any, max_text: int = 4000) -> Any:
    """Convert callback payloads into compact JSON-safe values."""

    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return value if len(value) <= max_text else value[:max_text] + "...<truncated>"
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(k): safe_jsonable(v, max_text=max_text) for k, v in list(value.items())[:80]}
    if isinstance(value, (list, tuple, set)):
        return [safe_jsonable(v, max_text=max_text) for v in list(value)[:80]]
    if hasattr(value, "model_dump"):
        try:
            return safe_jsonable(value.model_dump(mode="json"), max_text=max_text)
        except Exception:  # noqa: BLE001
            pass
    text = repr(value)
    return text if len(text) <= max_text else text[:max_text] + "...<truncated>"


class MultiAgentRunRecorder:
    """Append-only JSONL recorder plus manifest for one assembly planning run."""

    def __init__(
        self,
        run_id: Optional[str] = None,
        project_id: Optional[str] = None,
        root_dir: Optional[Path] = None,
        tags: Optional[Iterable[str]] = None,
    ) -> None:
        self.run_id = run_id or make_run_id()
        self.project_id = project_id
        self.tags = list(tags or [])
        self.root_dir = root_dir or _RECORD_ROOT
        self.run_dir = self.root_dir / self.run_id
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.events_path = self.run_dir / "events.jsonl"
        self.manifest_path = self.run_dir / "manifest.json"
        self.write_manifest(status="running")

    def write_manifest(self, status: str = "running", extra: Optional[Dict[str, Any]] = None) -> None:
        manifest = {
            "run_id": self.run_id,
            "project_id": self.project_id,
            "status": status,
            "tags": self.tags,
            "updated_at": utc_now_iso(),
            "events_path": str(self.events_path),
        }
        if extra:
            manifest.update(safe_jsonable(extra))
        self.manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    def record(
        self,
        event_type: str,
        agent: str = "unknown",
        phase: str = "runtime",
        payload: Optional[Dict[str, Any]] = None,
        candidate_id: Optional[str] = None,
        evidence_ids: Optional[List[str]] = None,
    ) -> None:
        event = {
            "event_id": uuid.uuid4().hex,
            "run_id": self.run_id,
            "project_id": self.project_id,
            "timestamp": utc_now_iso(),
            "phase": phase,
            "agent": agent,
            "event_type": event_type,
            "candidate_id": candidate_id,
            "evidence_ids": evidence_ids or [],
            "payload": safe_jsonable(payload or {}),
        }
        with self.events_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(event, ensure_ascii=False) + "\n")


    def record_gate_transition(
        self,
        candidate_id: str,
        from_status: Optional[str],
        to_status: str,
        reason: str = "",
        evidence_ids: Optional[List[str]] = None,
        payload: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.record(
            "evidence_gate_transition",
            agent="APO",
            phase="evidence_gate",
            candidate_id=candidate_id,
            evidence_ids=evidence_ids or [],
            payload={
                "from_status": from_status,
                "to_status": to_status,
                "reason": reason,
                **(payload or {}),
            },
        )
    def record_artifact(self, name: str, data: Any) -> Path:
        path = self.run_dir / name
        path.write_text(json.dumps(safe_jsonable(data), ensure_ascii=False, indent=2), encoding="utf-8")
        self.record("artifact_written", payload={"name": name, "path": str(path)})
        return path

    def record_evidence_gate_report(self, report: Any) -> Path:
        path = self.record_artifact("evidence_gate_report.json", report)
        self.write_manifest(
            status="validated",
            extra={"evidence_gate_report_path": str(path)},
        )
        return path


class AssemblyTraceCallbackHandler(BaseCallbackHandler):
    """LangChain callback handler that mirrors chain/tool/LLM events to JSONL."""

    def __init__(self, recorder: MultiAgentRunRecorder) -> None:
        super().__init__()
        self.recorder = recorder

    def on_chain_start(self, serialized: Dict[str, Any], inputs: Dict[str, Any], **kwargs: Any) -> None:
        self.recorder.record(
            "chain_start",
            agent=_agent_from_kwargs(kwargs),
            payload={"serialized": serialized, "inputs": inputs, "kwargs": _compact_kwargs(kwargs)},
        )

    def on_chain_end(self, outputs: Dict[str, Any], **kwargs: Any) -> None:
        self.recorder.record(
            "chain_end",
            agent=_agent_from_kwargs(kwargs),
            payload={"outputs": outputs, "kwargs": _compact_kwargs(kwargs)},
        )

    def on_chain_error(self, error: BaseException, **kwargs: Any) -> None:
        self.recorder.record(
            "chain_error",
            agent=_agent_from_kwargs(kwargs),
            payload={"error": repr(error), "kwargs": _compact_kwargs(kwargs)},
        )

    def on_tool_start(self, serialized: Dict[str, Any], input_str: str, **kwargs: Any) -> None:
        self.recorder.record(
            "tool_start",
            agent=_agent_from_kwargs(kwargs),
            phase="tool",
            payload={"tool": serialized, "input": input_str, "kwargs": _compact_kwargs(kwargs)},
        )

    def on_tool_end(self, output: Any, **kwargs: Any) -> None:
        self.recorder.record(
            "tool_end",
            agent=_agent_from_kwargs(kwargs),
            phase="tool",
            payload={"output": output, "kwargs": _compact_kwargs(kwargs)},
        )

    def on_tool_error(self, error: BaseException, **kwargs: Any) -> None:
        self.recorder.record(
            "tool_error",
            agent=_agent_from_kwargs(kwargs),
            phase="tool",
            payload={"error": repr(error), "kwargs": _compact_kwargs(kwargs)},
        )

    def on_llm_start(self, serialized: Dict[str, Any], prompts: List[str], **kwargs: Any) -> None:
        self.recorder.record(
            "llm_start",
            agent=_agent_from_kwargs(kwargs),
            phase="llm",
            payload={"model": serialized, "prompts": prompts, "kwargs": _compact_kwargs(kwargs)},
        )

    def on_llm_end(self, response: Any, **kwargs: Any) -> None:
        self.recorder.record(
            "llm_end",
            agent=_agent_from_kwargs(kwargs),
            phase="llm",
            payload={"response": response, "kwargs": _compact_kwargs(kwargs)},
        )

    def on_llm_error(self, error: BaseException, **kwargs: Any) -> None:
        self.recorder.record(
            "llm_error",
            agent=_agent_from_kwargs(kwargs),
            phase="llm",
            payload={"error": repr(error), "kwargs": _compact_kwargs(kwargs)},
        )


def build_trace_config(
    project_id: Optional[str] = None,
    run_id: Optional[str] = None,
    tags: Optional[List[str]] = None,
    user_id: str = "assembly-planner",
) -> Dict[str, Any]:
    """Return LangChain config metadata consumed by Langfuse and local recorder."""

    actual_run_id = run_id or make_run_id()
    actual_tags = tags or ["phase-2", "multi-agent", "evidence-gate"]
    return {
        "run_name": "phase-2-assembly-planning",
        "metadata": {
            "run_id": actual_run_id,
            "project_id": project_id,
            "langfuse_user_id": user_id,
            "langfuse_session_id": actual_run_id,
            "langfuse_tags": actual_tags,
        },
    }


def _agent_from_kwargs(kwargs: Dict[str, Any]) -> str:
    name = kwargs.get("name") or kwargs.get("run_name")
    if name:
        return str(name)
    metadata = kwargs.get("metadata") or {}
    return str(metadata.get("agent", "unknown"))


def _compact_kwargs(kwargs: Dict[str, Any]) -> Dict[str, Any]:
    keep = {"run_id", "parent_run_id", "tags", "metadata", "name", "run_name"}
    return {key: value for key, value in kwargs.items() if key in keep}


__all__ = [
    "AssemblyTraceCallbackHandler",
    "MultiAgentRunRecorder",
    "build_trace_config",
    "make_run_id",
]


