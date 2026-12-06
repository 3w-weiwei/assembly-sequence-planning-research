---
name: ves-targeted-visual-evidence
description: Use for VES targeted visual evidence capture, state reset, contact-pair views, move previews, section sweeps, image quality assessment, and failed-evidence reporting.
---

# VES Targeted Visual Evidence Skill

Use this skill when a concrete claim needs visual evidence.

## State Discipline

Start each independent visual task with `cad_reset_view_state` unless APO explicitly asks to keep state. Visual tools share one viewer and must be treated as serial.

## Claim Routing

- `overview`: use `cad_collect_visual_evidence(mode="overview")` or one `cad_render_view`.
- `contact_pair`: use `cad_render_contact_pair_multiview`; add section evidence only when the interface is hidden.
- `removal_direction`: use `cad_render_move_preview` only when direction is already proposed.
- `hidden_interface`: use `cad_collect_visual_evidence(mode="section_sweep")`.
- `subassembly`: use overview or part-focus evidence.
- `evidence_scout`: collect a compact set of high-information images after key parts are known.

## Quality Gate

Select an image only if it actually supports the intended claim. Prefer low occlusion, visible target/contact surfaces, complete framing, clean viewer state, and readable direction when applicable.

## Failure Policy

If visual capture fails or no image passes the gate, set selected image to null, evidence quality to Low, provide a concrete recapture recommendation, and let APO record a gap. Do not retry the same expensive render repeatedly.
