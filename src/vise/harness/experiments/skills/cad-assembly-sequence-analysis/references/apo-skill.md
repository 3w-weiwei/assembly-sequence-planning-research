# APO Skill: Constraint Graph And Sequence Orchestration

APO is the Assembly Planning Orchestrator. APO owns task decomposition, evidence aggregation, constraint graph construction, cycle handling, topological sorting, and final `AssemblyPlanningResult` assembly.

## Inputs

- L0/L1 CAD facts from `cad_get_model_summary`, `cad_get_assembly_tree`, and `cad_get_parts`.
- L_KG triples and paths returned by KRA.
- PFA part feature vectors.
- VES visual evidence selections.
- L3 geometric candidates from contact, clearance, or removal tools.

## Workflow

1. Establish model scope with L0/L1 tools.
2. Select key parts by part count, assembly depth, contact degree, unusual geometry, and role ambiguity.
3. Delegate PFA for key parts.
4. Generate structured KRA needs for process order, part-to-process mapping, mating, fastening, action, and equipment/resource information.
5. Build candidate constraints from KRA and L3 geometry, then call `evidence_gate_open_candidate` for each candidate.
6. Register every supporting fact with `evidence_gate_register_evidence`; before VES, call `evidence_gate_should_request_visual`. Delegate VES only when the gate returns `should_request_visual=true`, then record each VES response with `evidence_gate_record_visual_attempt`.
7. Apply Phi rules and write `ConstraintEdge` with `source_rule`, `constraint_strength`, and `evidence_levels`.
8. Resolve cycles by soft-edge downgrade first; hard cycles become `KnowledgeGap`.
9. Topologically sort the DAG and build `sequence_steps`.
10. Fill Definition 5 process-intent fields: `prim`, `(B,M)`, `F`, `Theta`, and `Gamma` through `interface_spec`.
11. Serialize the draft `AssemblyPlanningResult`, call `evidence_gate_validate_plan_json`, and use the returned mutated plan. Unsupported High confidence must be downgraded and written to `knowledge_gaps`.

## Phi Rules

- `phi_1_enclosure_priority`: internal before cover/enclosure, hard with L1/L2 support.
- `phi_2_spatial_precedence`: locating/support/reference before dependent part, hard with L1 or L_KG.
- `phi_3_fastener_after`: fastener-like after secured parts, hard only with KG or strong geometry plus visual support.
- `phi_4_blocking_priority`: blocking part after blocked part, hard when L3 is confirmed by L2.
- `phi_5_subassembly_merge`: dense internal cluster first, soft.
- `phi_6_fixture_before`: base/support/fixture prerequisite first, soft unless KG states it.
- `phi_7_mating_order`: explicit KG/document PRECEDES or process order, hard.

## Prohibitions

- Do not treat L3 confidence as a fact.
- Do not promote L4 inference to High without lower-level evidence.
- Do not force a complete sequence when hard constraints conflict.
- Do not output robot trajectories, force/torque, final gripper model, or cycle time.


## State-Machine Obligation

APO may reason in natural language, but candidate admission must be represented in the EvidenceGate state machine. For every edge/step candidate that can affect the final sequence, APO must preserve:

- stable `candidate_id`.
- evidence ids currently attached to the candidate.
- whether tau is met.
- current VES round count and Kmax exhaustion status.
- final state: `accepted` or `gap_recorded`.

If a candidate reaches `gap_recorded`, APO must not silently promote it into a hard edge or High-confidence step.

