# VES Skill: Targeted Visual Evidence Selection

VES captures and selects compact visual evidence for a stated claim. It does not plan the sequence.

## Required State Discipline

- Start each independent visual task with `cad_reset_view_state` unless APO explicitly asks to keep state.
- Visual tools share viewer state. Calls must be serial.
- Do not call disabled exploded-view tools.

## Claim Types

- `overview`: global assembly layout or complexity.
- `contact_pair`: two-part contact, mating face, or spatial interface.
- `removal_direction`: specific proposed direction only; never explore blindly.
- `hidden_interface`: occluded internal contact, section sweep needed.
- `subassembly`: visual boundary of a dense cluster.
- `evidence_scout`: compact high-information views after APO/PFA know key parts.

## Quality Gate

- `q_min = 0.65`.
- target/contact area ratio should be at least 15% when assessable.
- occlusion ratio should not exceed 40% when assessable.
- direction arrow must be readable for motion-direction claims.
- viewer state must be clean.
- candidate must actually support `intended_claim`.

## Output Contract

Return `VisualEvidenceSelectionResult` with:

- `selected_image_path` from `image_path` or `views[].image_path`.
- candidate quality fields: `target_area_ratio`, `occlusion_ratio`, `quality_score`.
- `hard_thresholds_met`.
- `recapture_recommendation` when no image passes.

If no candidate passes, set `selected_image_path = null`, `evidence_quality = Low`, and explain what to recapture.
