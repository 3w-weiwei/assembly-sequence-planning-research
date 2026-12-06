# Run Recording And Observability

The implementation uses two complementary recording layers.

## 1. Langfuse Trace Layer

Langfuse is attached through `langfuse.langchain.CallbackHandler` in `src/agent/cad_agent.py`.

It is suitable for monitoring:

- LLM calls and token/cost/latency if the provider exposes them.
- LangChain/DeepAgents chain execution.
- tool calls, including MCP tool invocations when propagated through LangChain callbacks.
- subagent delegation traces when they are represented as LangChain runs/tools.
- session/user/tags through LangChain `metadata` keys: `langfuse_session_id`, `langfuse_user_id`, and `langfuse_tags`.

Langfuse is not the only source of truth for paper-level validation, because it does not know by itself whether a candidate has reached `tau`, exhausted `Kmax`, or should become a `KnowledgeGap`.

## 2. Local Audit Layer

The local recorder lives in `src/agent/run_recorder.py`.

It writes append-only JSONL events to:

```text
experiments/run_records/<run_id>/events.jsonl
```

and a run manifest to:

```text
experiments/run_records/<run_id>/manifest.json
```

It records:

- chain start/end/error.
- tool start/end/error.
- LLM start/end/error.
- validator artifacts.`r`n- evidence-gate reports.`r`n- `candidate_opened`, `evidence_registered`, `visual_round_recorded`, `evidence_gate_transition`, and `evidence_gate_validated` events.

## 3. Evidence-Gate Report

The executable state machine and validator live in `src/agent/evidence_gate.py`.

Use the CLI to validate a saved plan and archive the report under a run id:

```powershell
python .\scripts\validate_assembly_plan.py result.json --output result.enforced.json --report report.json --run-id <run_id>
```

The report records:

- unsupported High confidence downgrades.
- added `KnowledgeGap` ids.
- downgraded hard edges.
- unresolved hard cycles.
- candidate state snapshots when validation is run through `EvidenceGate.validate_plan()`.

## Recommended Paper-Grade Artifact Bundle

For each experiment/case study, preserve:

- Langfuse trace URL or trace id.
- `events.jsonl` local run log.
- `manifest.json`.
- raw `AssemblyPlanningResult`.
- enforced `AssemblyPlanningResult` after validator.
- `EvidenceGateReport`.
- selected visual evidence image paths.
- KG source ids/sigma values cited by KRA.

## State Transition Completeness

A run is considered paper-grade only when the local audit log contains the EvidenceGate events for candidate creation, evidence attachment, visual-round accounting, state transitions, and final validation. Langfuse remains useful for LLM/tool observability, while `events.jsonl` is the deterministic source for reconstructing the phase-2 algorithm state changes.

