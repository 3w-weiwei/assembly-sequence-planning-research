# Thresholds And Multi-Round Validation

This file is the paper-aligned source of truth for phase-2 evidence gates. The executable constants live in `src/agent/planning_config.py`.

## Global Controls

- `tau = L2_or_LKG`: a process-intent field is admissible when it has either a valid L2 visual artifact or an L_KG traceable KG triple. High confidence also requires L1 geometry or another independent evidence class.
- `Kmax = 2`: APO may delegate VES at most two rounds for the same candidate constraint. After two failed rounds, leave unsupported fields blank or `unknown` and create a `KnowledgeGap`.
- `q_min = 0.65`: VES selected evidence should meet or exceed this score.
- `target_area_ratio >= 0.15`: target part/contact face should occupy enough of the image to be judged.
- `occlusion_ratio <= 0.40`: background or enclosing parts should not hide more than 40% of the target region.
- `kra_h_max = 2`: KRA defaults to two-hop typed path retrieval unless APO explicitly justifies a deeper query.
- `pfa_render_size = 256`, `pfa_required_views = 8`: PFA uses exactly one multi-view render call per part.

## Multi-Round Evidence Loop

1. APO creates a candidate constraint from KRA triples or L3 geometric candidates.
2. APO gathers base evidence from L0/L1 model facts and L_KG triples when available.
3. If evidence does not reach `tau`, APO formalizes a concrete visual claim and delegates VES.
4. VES returns a selected image path or a failure with recapture advice.
5. APO repeats VES only while evidence is below `tau` and visual attempts are below `Kmax`.
6. If still below `tau`, APO records a `KnowledgeGap` instead of lowering the threshold.

## Confidence Admission

- High: L_KG or valid L2 plus direct L1 geometry or another independent supporting source.
- Medium: two weaker sources agree, or one strong tool result is mechanically plausible but lacks full visual/KG support.
- Low: mainly L3 candidate, naming, incomplete visual evidence, or L4 inference.
- Unknown: no usable evidence or unresolved contradiction.

## Cycle Resolution

- Soft-edge cycles: remove or downgrade the weakest soft edge and keep the evidence in `open_risks`.
- Hard-edge cycles: do not invent a resolution. Write the cycle to `constraint_dag.unresolved_cycles` and `knowledge_gaps`.

## Executable Enforcement

The hard gate is implemented in `src/agent/evidence_gate.py`:

- `EvidenceGate`: runtime candidate state machine for `Kmax` visual rounds and tau admission.
- `validate_assembly_plan(plan, mutate=True)`: final validator that downgrades unsupported High confidence, writes `KnowledgeGap`, flags hard-edge evidence failures, and records gate metadata.
- `scripts/validate_assembly_plan.py`: command-line validator for saved `AssemblyPlanningResult` JSON files.

A final plan is not considered evidence-gated until this validator has been run or its logic has been applied in-process.

- src/agent/run_recorder.py: local JSONL audit logging for chain/tool/LLM events and validator artifacts.


## EvidenceGate Tool Contract

During APO execution, prompt-level self-checks are not sufficient. APO must use the runtime gate tools exposed by `src/agent/evidence_gate_tools.py`:

- `evidence_gate_register_evidence`: register L0/L1/L2/L_KG/L3/L4 evidence before citing it in DAG edges or steps.
- `evidence_gate_open_candidate`: create a state-machine record for every candidate edge or process-intent claim.
- `evidence_gate_should_request_visual`: decide whether VES may be delegated; this enforces tau and Kmax.
- `evidence_gate_record_visual_attempt`: increment visual-round accounting after each VES response.
- `evidence_gate_get_candidate_states`: inspect current states for audit/debugging.
- `evidence_gate_validate_plan_json`: run the final validator and use the returned mutated plan.

Each candidate must progress through explicit states: `candidate`, `needs_visual_evidence`, `accepted`, or `gap_recorded`. A `gap_recorded` state means APO must stop visual escalation for that candidate and preserve the uncertainty in `knowledge_gaps`/`human_review_items`.
