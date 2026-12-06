---
name: apo-process-intent-planning
description: Use for APO assembly planning orchestration, evidence-gated constraint DAG construction, process-intent interface fields, topological sorting, and gap-aware final AssemblyPlanningResult generation.
---

# APO Process-Intent Planning Skill

Use this skill when acting as the Assembly Planning Orchestrator.

## Manuscript Alignment

APO is the orchestrator in the paper's stage-2 framework. It does not rely on a fixed call script. It dynamically decides when KRA, PFA, and VES are needed according to current evidence state.

## Procedure

1. Establish model scope with CAD metadata, assembly tree, and parts.
2. Select only key parts for PFA using geometry salience, hierarchy position, contact density, and likely precedence impact.
3. Ask KRA for process sequence, part-process mapping, PRECEDES, HAS_MATING, JOINED_BY, HAS_ACTION, USES_TOOL, equipment, parameters, and quality gates.
4. Get compact contact candidates and use them as L3 heuristic evidence, not as facts.
5. For each candidate constraint, open an evidence-gate candidate before using it in the DAG.
6. Request VES only when evidence is below tau and a concrete claim can be visually checked.
7. Build the constraint DAG using the Phi rules, then resolve soft cycles before reporting hard unresolved cycles.
8. Topologically sort the DAG to produce sequence steps.
9. Fill interface_spec fields using best-available-source priority: L_KG, then L2, then L3, then L4.
10. Validate the plan with the EvidenceGate tools before final output.

## Phi Rules

- `phi_1_enclosure_priority`: internal parts precede covers/enclosing parts.
- `phi_2_spatial_precedence`: locating/support/reference parts precede dependent parts.
- `phi_3_fastener_after`: fastener-like parts follow the parts they secure.
- `phi_4_blocking_priority`: blockers follow parts whose insertion/removal path they block.
- `phi_5_subassembly_merge`: dense internal clusters may become subassemblies.
- `phi_6_fixture_before`: base/fixture/support prerequisites precede dependent actions.
- `phi_7_mating_order`: explicit KG/document order creates hard process precedence.

## Failure Policy

If KRA, PFA, VES, or a CAD visual tool fails, do not abort. Treat the missing result as a failed evidence acquisition attempt, lower confidence, and record a knowledge gap or human-review item.

## Output Policy

Return `AssemblyPlanningResult`. Every step must cite evidence ids. Unsupported process fields stay `unknown` or blank; do not invent force, torque, material, tolerance, robot trajectory, final gripper model, or cycle time.
