# Vise Geometric Feasibility Gate Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build and run a reproducible OpenCascade interference gate that rejects the infeasible moving-jaw preassembly, feeds the corrected precedence constraint into the vise planner, archives quantitative/visual evidence, and updates the Chinese AEI case-study chapter.

**Architecture:** `pyoccenv` owns STEP/XCAF loading, sampled solid-intersection checks, CSV/JSON reports, and geometry figures. `llmagents` owns the planning schema, semantic evidence gate, corrected sequence, ablations, and manuscript-facing metrics. A versioned interference report is the only boundary between the two environments, so neither environment needs the other's dependency stack.

**Tech Stack:** Python 3.12, pythonOCC/OpenCascade 7.9.0, NumPy, Matplotlib, Pydantic, pytest, unittest, Neo4j-derived evidence JSONL, Markdown, Git.

## Global Constraints

- The output remains a rich-semantic assembly sequence, not a detailed process card or robot trajectory.
- Do not infer or evaluate fastening torque, insertion force, press-fit method, or final tooling model.
- The original candidate, interference result, feedback constraint, and replanned result must be separate traceable artifacts.
- Use exact OpenCascade solid Boolean intersection for the final collision decision; bounding boxes may only short-circuit obvious non-intersections.
- A Boolean failure or missing direction yields `NeedsReview`, never `Accepted`.
- The geometry result proves only the checked discrete path and recorded sampling parameters.
- Never persist API keys, Neo4j passwords, or personal e-mail metadata in committed artifacts.
- Keep the complete STEP local and record only its SHA-256 in Git.
- Use TDD for every production behavior change.
- Do not describe run identifiers, environment names, exception traces, or software debugging details in the manuscript正文.

---

## File Structure

- Create `harness/src/cad/__init__.py`: CAD feasibility package boundary.
- Create `harness/src/cad/occ_interference.py`: pure pythonOCC shape loading, translation sampling, Boolean intersection, and report helpers.
- Create `harness/config/vise_interference_candidates.json`: versioned node/name mapping and the original/corrected path definitions.
- Create `harness/scripts/run_vise_interference.py`: CLI that records immutable run artifacts and geometry figures.
- Create `harness/tests_occ/test_occ_interference.py`: pythonOCC unit tests executed in `pyoccenv`.
- Create `harness/tests/test_geometric_feasibility_gate.py`: schema/evidence-gate behavior tests executed in `llmagents`.
- Modify `harness/src/agent/assembly_plan_schema.py`: add geometric candidate status and step-level feasibility record.
- Modify `harness/src/agent/evidence_gate.py`: enforce geometric status for steps explicitly marked as requiring the geometry gate.
- Modify `harness/scripts/build_vise_case_result.py`: consume the report, generate the corrected 13-step sequence, and compute geometry-aware metrics/ablations.
- Modify `harness/tests/test_vise_case_sequence.py`: retain the author-confirmed ordering regression tests.
- Create `harness/scripts/build_vise_case_figures.py`: build manuscript-ready plots from archived JSON/CSV, without hard-coded metric values.
- Create/update manuscript workspace artifacts under `案例研究工作区/04_运行产物/huqian_complete_v2/`.
- Modify `虎钳案例研究_中文稿.md`: present initial rejection, feedback, replanning, final sequence, evaluation, ablations, and limitations.
- Modify `虎钳案例_作者确认与拼接清单.md`: replace resolved sequence questions with final figure/table and whole-paper synchronization items.

---

### Task 1: Add geometric feasibility schema and semantic gate enforcement

**Files:**
- Modify: `harness/src/agent/assembly_plan_schema.py`
- Modify: `harness/src/agent/evidence_gate.py`
- Create: `harness/tests/test_geometric_feasibility_gate.py`

**Interfaces:**
- Produces: `GeometricFeasibilityStatus`, `GeometricFeasibilityRecord`, and `AssemblyStep.requires_geometric_validation`.
- Consumes later: `build_vise_case_result.py` assigns a report record to the moving-jaw step.

- [ ] **Step 1: Write the failing schema and gate tests**

```python
from src.agent.assembly_plan_schema import (
    AssemblyPlanningResult,
    GeometricFeasibilityRecord,
)
from src.agent.evidence_gate import validate_assembly_plan
from scripts.build_vise_case_result import build_plan


def _plan_with_required_high_step():
    plan = build_plan()
    step = plan.sequence_steps[0]
    step.confidence = "High"
    step.requires_geometric_validation = True
    return plan, step


def test_required_geometry_step_without_report_is_not_valid():
    plan, step = _plan_with_required_high_step()
    report = validate_assembly_plan(plan, mutate=True)
    assert not report.valid
    assert step.confidence == "Medium"


def test_rejected_geometry_step_is_not_valid():
    plan, step = _plan_with_required_high_step()
    step.geometric_feasibility = GeometricFeasibilityRecord(
        candidate_id="candidate-original",
        status="Rejected",
        checked_path=True,
        max_interference_volume_mm3=12.5,
        threshold_mm3=1e-6,
        report_path="interference_report.json",
    )
    report = validate_assembly_plan(plan, mutate=True)
    assert not report.valid
    assert step.step_id in report.downgraded_steps


def test_accepted_geometry_step_can_pass_existing_evidence_gate():
    plan, step = _plan_with_required_high_step()
    step.geometric_feasibility = GeometricFeasibilityRecord(
        candidate_id="candidate-corrected",
        status="Accepted",
        checked_path=True,
        max_interference_volume_mm3=0.0,
        threshold_mm3=1e-6,
        report_path="interference_report.json",
    )
    report = validate_assembly_plan(plan, mutate=False)
    assert report.valid
```

- [ ] **Step 2: Run the new tests and verify RED**

Run:

```powershell
D:\Users\vv339\anaconda3\envs\llmagents\python.exe -m pytest -q tests/test_geometric_feasibility_gate.py
```

Expected: collection fails because the new schema types and fields do not exist.

- [ ] **Step 3: Add minimal schema types**

Add to `assembly_plan_schema.py`:

```python
GeometricFeasibilityStatus = Literal["Accepted", "Rejected", "NeedsReview", "NotChecked"]


class GeometricFeasibilityRecord(BaseModel):
    candidate_id: str
    status: GeometricFeasibilityStatus = "NotChecked"
    checked_path: bool = False
    max_interference_volume_mm3: Optional[float] = None
    first_interference_offset_mm: Optional[float] = None
    threshold_mm3: Optional[float] = None
    interfering_pairs: List[List[str]] = Field(default_factory=list)
    sample_count: int = 0
    report_path: Optional[str] = None
    figure_paths: List[str] = Field(default_factory=list)
    limitations: List[str] = Field(default_factory=list)
```

Add to `AssemblyStep`:

```python
requires_geometric_validation: bool = False
geometric_feasibility: Optional[GeometricFeasibilityRecord] = None
```

- [ ] **Step 4: Enforce the status in `validate_assembly_plan`**

Before the existing semantic-evidence checks for each step:

```python
if step.requires_geometric_validation:
    geometry = step.geometric_feasibility
    if geometry is None or not geometry.checked_path:
        _record_step_issue(
            report, plan, step, step_ids,
            "Required geometric path evidence is missing.",
            mutate, downgrade=True,
        )
    elif geometry.status == "Rejected":
        _record_step_issue(
            report, plan, step, step_ids,
            "Geometric feasibility gate rejected the candidate path.",
            mutate, downgrade=True,
        )
    elif geometry.status != "Accepted":
        _record_step_issue(
            report, plan, step, step_ids,
            "Geometric feasibility remains unresolved.",
            mutate, downgrade=True,
        )
```

- [ ] **Step 5: Run targeted and full tests**

Run:

```powershell
D:\Users\vv339\anaconda3\envs\llmagents\python.exe -m pytest -q tests/test_geometric_feasibility_gate.py
D:\Users\vv339\anaconda3\envs\llmagents\python.exe -m pytest -q
```

Expected: all tests pass.

- [ ] **Step 6: Commit**

```powershell
git add harness/src/agent/assembly_plan_schema.py harness/src/agent/evidence_gate.py harness/tests/test_geometric_feasibility_gate.py
git commit -m "Add geometric feasibility state to evidence gate"
```

---

### Task 2: Implement the OpenCascade sampled interference engine

**Files:**
- Create: `harness/src/cad/__init__.py`
- Create: `harness/src/cad/occ_interference.py`
- Create: `harness/tests_occ/test_occ_interference.py`

**Interfaces:**
- Produces:

```python
load_step_occurrences(step_path: Path) -> dict[str, TopoDS_Shape]
sample_interference(
    static_shapes: dict[str, TopoDS_Shape],
    moving_shapes: dict[str, TopoDS_Shape],
    axis: tuple[float, float, float],
    travel_mm: float,
    step_mm: float,
    threshold_mm3: float,
) -> dict[str, object]
```

- Output keys: `status`, `samples`, `max_interference_volume_mm3`, `first_interference_offset_mm`, `interfering_pairs`, `sample_count`, and `limitations`.

- [ ] **Step 1: Write the failing OCC unit tests**

Use real boxes, not mocks:

```python
import unittest
from OCC.Core.BRepPrimAPI import BRepPrimAPI_MakeBox
from OCC.Core.gp import gp_Pnt
from src.cad.occ_interference import sample_interference


class InterferenceTests(unittest.TestCase):
    def test_reports_rejected_when_sampled_path_crosses_static_solid(self):
        static = {"base": BRepPrimAPI_MakeBox(10, 10, 10).Shape()}
        moving = {"part": BRepPrimAPI_MakeBox(2, 2, 2).Shape()}
        result = sample_interference(
            static, moving, axis=(1, 0, 0),
            travel_mm=12, step_mm=1, threshold_mm3=1e-6,
        )
        self.assertEqual(result["status"], "Rejected")
        self.assertGreater(result["max_interference_volume_mm3"], 0)
        self.assertIn(["base", "part"], result["interfering_pairs"])

    def test_reports_accepted_when_path_stays_clear(self):
        static_shape = BRepPrimAPI_MakeBox(10, 10, 10).Shape()
        moving_shape = BRepPrimAPI_MakeBox(
            gp_Pnt(0, 20, 0), 2, 2, 2
        ).Shape()
        result = sample_interference(
            {"base": static_shape}, {"part": moving_shape},
            axis=(1, 0, 0), travel_mm=12, step_mm=1,
            threshold_mm3=1e-6,
        )
        self.assertEqual(result["status"], "Accepted")
        self.assertEqual(result["max_interference_volume_mm3"], 0.0)
```

- [ ] **Step 2: Run the OCC tests and verify RED**

Run:

```powershell
D:\Users\vv339\anaconda3\envs\pyoccenv\python.exe -m unittest discover -s tests_occ -p "test*.py"
```

Expected: import fails because `src.cad.occ_interference` does not exist.

- [ ] **Step 3: Implement translation sampling and exact intersection**

`occ_interference.py` must:

1. normalize the axis;
2. create offsets from `travel_mm` to `0` inclusive;
3. translate every moving shape using `BRepBuilderAPI_Transform`;
4. use `Bnd_Box` overlap only to skip pairs;
5. call `BRepAlgoAPI_Common` for non-skipped pairs;
6. check `IsDone()` and return `NeedsReview` on Boolean failure;
7. compute intersection volume using `brepgprop.VolumeProperties`;
8. record pair and per-offset totals;
9. classify `Rejected` when any total exceeds `threshold_mm3`.

Core implementation:

```python
common = BRepAlgoAPI_Common(static_shape, moved_shape)
common.Build()
if not common.IsDone():
    return {"status": "NeedsReview", "limitations": ["Boolean common failed"]}
props = GProp_GProps()
brepgprop.VolumeProperties(common.Shape(), props)
volume = max(0.0, props.Mass())
```

- [ ] **Step 4: Implement XCAF occurrence loading**

Use `STEPCAFControl_Reader`, `TDocStd_Document`, and `XCAFDoc_DocumentTool.ShapeTool`. Traverse component labels recursively, apply occurrence locations with `BRepBuilderAPI_Transform`, and key leaves by their source occurrence name. Reject duplicate unresolved names instead of silently overwriting.

- [ ] **Step 5: Run the OCC unit tests**

Run:

```powershell
D:\Users\vv339\anaconda3\envs\pyoccenv\python.exe -m unittest discover -s tests_occ -p "test*.py"
```

Expected: both synthetic geometry tests pass.

- [ ] **Step 6: Commit**

```powershell
git add harness/src/cad harness/tests_occ/test_occ_interference.py
git commit -m "Implement OpenCascade sampled interference engine"
```

---

### Task 3: Add the vise interference runner and immutable evidence artifacts

**Files:**
- Create: `harness/config/vise_interference_candidates.json`
- Create: `harness/scripts/run_vise_interference.py`
- Modify: `harness/tests_occ/test_occ_interference.py`

**Interfaces:**
- Consumes: complete STEP path and candidate config.
- Produces per run:
  - `run_manifest.json`
  - `interference_report.json`
  - `interference_samples.csv`
  - `figures/original_first_interference.png`
  - `figures/original_max_interference.png`
  - `figures/corrected_key_pose.png`

- [ ] **Step 1: Add a failing config/runner test**

Test a temporary synthetic STEP or call the runner's pure `evaluate_candidate` function with OCC shapes. Assert:

```python
self.assertEqual(report["schema_version"], "vise-interference/v1")
self.assertEqual(report["candidates"][0]["candidate_id"], "original-preassembly")
self.assertIn("elapsed_seconds", report["runtime"])
self.assertTrue(Path(report["samples_csv"]).exists())
```

- [ ] **Step 2: Verify RED**

Run:

```powershell
D:\Users\vv339\anaconda3\envs\pyoccenv\python.exe -m unittest discover -s tests_occ -p "test*.py"
```

Expected: runner functions/config do not exist.

- [ ] **Step 3: Create the versioned candidate config**

`vise_interference_candidates.json`:

```json
{
  "schema_version": "vise-interference-config/v1",
  "step_sha256": "B34293B60F71B9A9109D7FD783D3DC783DC6D238570A29592BBB96F81FE28879",
  "sampling": {
    "axis": [-1.0, 0.0, 0.0],
    "travel_mm": 160.0,
    "step_mm": 1.0,
    "threshold_mm3": 0.000001
  },
  "occurrences": {
    "node-2": "固定钳身",
    "node-3": "螺母",
    "node-4": "活动钳身",
    "node-11": "螺钉"
  },
  "candidates": [
    {
      "candidate_id": "original-preassembly",
      "static_part_ids": ["node-2"],
      "moving_part_ids": ["node-3", "node-4", "node-11"]
    },
    {
      "candidate_id": "corrected-moving-jaw",
      "static_part_ids": ["node-2"],
      "moving_part_ids": ["node-4"]
    }
  ]
}
```

- [ ] **Step 4: Implement immutable run directories**

The CLI accepts:

```text
--step <absolute path>
--config <config path>
--output-root <directory>
--run-label <paper-v1>
```

It creates `<UTC timestamp>-<run-label>` and refuses to overwrite an existing directory. Record SHA-256, file size, Python/OCC/NumPy/Matplotlib versions, sampling parameters, start/end time, and elapsed seconds. Do not record secrets.

- [ ] **Step 5: Implement CSV and figure output**

CSV columns:

```text
candidate_id,offset_mm,total_interference_volume_mm3,status,interfering_pairs
```

Use pythonOCC face triangulation plus Matplotlib `Poly3DCollection` to render static shapes in translucent gray, moving shapes in blue, and interfering shapes in red. Titles may contain candidate and step identifiers because these figures are evidence artifacts, not final manuscript captions.

- [ ] **Step 6: Run tests and then the complete STEP**

Run:

```powershell
D:\Users\vv339\anaconda3\envs\pyoccenv\python.exe -m unittest discover -s tests_occ -p "test*.py"
D:\Users\vv339\anaconda3\envs\pyoccenv\python.exe scripts/run_vise_interference.py `
  --step "D:\文档\论文备份\0726补充案例与图\案例原始资料\01虎钳-设计资料\虎钳装配体_complete.STEP" `
  --config "config/vise_interference_candidates.json" `
  --output-root "D:\文档\论文备份\0726补充案例与图\案例研究工作区\04_运行产物\huqian_complete_v2\interference" `
  --run-label "paper-v1"
```

Expected:

- original candidate is `Rejected`;
- corrected candidate is `Accepted` or `NeedsReview`;
- if the corrected candidate is `NeedsReview`, stop and diagnose rather than modifying the expected result.

- [ ] **Step 7: Commit code/config/tests, not local run outputs**

```powershell
git add harness/config/vise_interference_candidates.json harness/scripts/run_vise_interference.py harness/tests_occ/test_occ_interference.py
git commit -m "Add reproducible vise interference evidence runner"
```

---

### Task 4: Integrate the author-confirmed sequence and geometry report into planning

**Files:**
- Modify: `harness/scripts/build_vise_case_result.py`
- Modify: `harness/tests/test_vise_case_sequence.py`
- Create: `harness/tests/test_vise_case_geometry_integration.py`

**Interfaces:**
- Consumes: `interference_report.json` from Task 3.
- Produces: corrected plan JSON, semantic gate report, geometry-aware metrics, KG ablation, and geometry-gate ablation.

- [ ] **Step 1: Add failing integration tests**

Tests must assert:

```python
assert step_index("node-4") < step_index("node-3") < step_index("node-11")
assert step_index("node-5") < step_index("node-6") < step_index("node-4")
assert step_index("node-8") < step_index("node-9") < step_index("node-12")
assert plan.sequence_steps[5].geometric_feasibility.status == "Accepted"
assert plan.sequence_steps[5].requires_geometric_validation
assert plan.metadata["replanning"]["iterations"] == 1
assert plan.metadata["replanning"]["rejected_candidate_ids"] == ["original-preassembly"]
```

Add a negative fixture where the report is missing and assert the builder exits with an explanatory error rather than writing an accepted plan.

- [ ] **Step 2: Verify RED**

Run:

```powershell
D:\Users\vv339\anaconda3\envs\llmagents\python.exe -m pytest -q tests/test_vise_case_sequence.py tests/test_vise_case_geometry_integration.py
```

Expected: the geometry report is not yet consumed.

- [ ] **Step 3: Complete the corrected 13-step sequence**

Use the author-confirmed order from the design. The fixed and moving jaw-plate branches may be parallel in the DAG, but both must precede screw-rod installation, and the moving jaw-plate branch must precede moving-jaw insertion.

Remove:

- the former `SA-MOVING-JAW` preassembly;
- “由上方旋入” for the M10×1 screw;
- press/hand-insertion and force claims for the pin;
- torque/tool model gaps that are outside the ASP task.

- [ ] **Step 4: Consume and bind geometry records**

Load the selected immutable report. Attach `corrected-moving-jaw` to the moving-jaw sequence step. Add the rejected original candidate and feedback edge to:

```python
plan.metadata["replanning"] = {
    "iterations": 1,
    "rejected_candidate_ids": ["original-preassembly"],
    "feedback_constraint": ["node-4", "node-3", "node-11"],
    "interference_report": str(report_path),
}
```

The corrected plan cannot be written when the corrected candidate is not `Accepted`; emit a separate review result instead.

- [ ] **Step 5: Add geometry-gate ablation**

Keep input knowledge and the original APO candidate but remove the geometry gate. Record:

```json
{
  "original_candidate_passed_without_geometry_gate": true,
  "known_infeasible_candidate_rejected_with_full_method": true,
  "feedback_constraints_added": 1,
  "replanning_iterations": 1
}
```

Do not label this as accuracy over a dataset; it is a mechanism stress test for the vise case.

- [ ] **Step 6: Run targeted and full planner tests**

Run:

```powershell
D:\Users\vv339\anaconda3\envs\llmagents\python.exe -m pytest -q tests/test_vise_case_sequence.py tests/test_vise_case_geometry_integration.py
D:\Users\vv339\anaconda3\envs\llmagents\python.exe -m pytest -q
```

Expected: all tests pass.

- [ ] **Step 7: Commit**

```powershell
git add harness/scripts/build_vise_case_result.py harness/tests/test_vise_case_sequence.py harness/tests/test_vise_case_geometry_integration.py
git commit -m "Replan vise sequence from geometric interference feedback"
```

---

### Task 5: Generate the definitive case run and manuscript evidence package

**Files:**
- Modify/Create under: `案例研究工作区/04_运行产物/huqian_complete_v2/`
- Create: `harness/scripts/build_vise_case_figures.py`
- Create: `harness/tests/test_vise_case_figures.py`

**Interfaces:**
- Consumes: immutable interference run, corrected plan, KG ablation, geometry-gate ablation.
- Produces: stable `paper_evidence/` directory with JSON, CSV, PNG/SVG, and a manifest.

- [ ] **Step 1: Write a failing evidence-package test**

The test constructs a temporary minimal report and asserts:

```python
manifest = build_paper_evidence_package(input_dir, output_dir)
assert manifest["schema_version"] == "vise-paper-evidence/v1"
assert manifest["figures"]["interference_comparison"].endswith(".png")
assert manifest["metrics"]["component_coverage"] == "15/15"
assert sha256(output_dir / "interference_comparison.png")
```

- [ ] **Step 2: Verify RED**

Run:

```powershell
D:\Users\vv339\anaconda3\envs\llmagents\python.exe -m pytest -q tests/test_vise_case_figures.py
```

- [ ] **Step 3: Implement data-driven figures**

Create at least:

1. `fig_4x_vise_instances.png`: product/instance overview using archived rendering;
2. `fig_4x_interference_comparison.png`: original rejected vs corrected candidate;
3. `fig_4x_replanning_dag.png`: initial rejected branch, feedback edge, final DAG;
4. `fig_4x_ablation.png`: full, without KG, and without geometry gate;
5. `fig_4x_runtime_breakdown.png`: stage timings when available.

Plot labels must come from JSON/CSV, not duplicated literals.

- [ ] **Step 4: Run the corrected builder and validators**

Run:

```powershell
D:\Users\vv339\anaconda3\envs\llmagents\python.exe -m scripts.build_vise_case_result
D:\Users\vv339\anaconda3\envs\llmagents\python.exe scripts/validate_assembly_plan.py `
  "D:\文档\论文备份\0726补充案例与图\案例研究工作区\04_运行产物\huqian_complete_v2\paper_evidence\虎钳富语义装配序列.json" `
  --no-mutate
D:\Users\vv339\anaconda3\envs\llmagents\python.exe scripts/build_vise_case_figures.py `
  --input "D:\文档\论文备份\0726补充案例与图\案例研究工作区\04_运行产物\huqian_complete_v2" `
  --output "D:\文档\论文备份\0726补充案例与图\案例研究工作区\04_运行产物\huqian_complete_v2\paper_evidence"
```

- [ ] **Step 5: Verify the evidence manifest**

Assert:

- all referenced files exist;
- every file hash matches;
- no secret-like strings exist;
- each manuscript metric has a source JSON pointer;
- the original candidate is recorded as rejected;
- the corrected candidate state is derived from the geometry report.

- [ ] **Step 6: Commit the figure builder and tests**

```powershell
git add harness/scripts/build_vise_case_figures.py harness/tests/test_vise_case_figures.py
git commit -m "Build traceable vise case figures and evidence package"
```

---

### Task 6: Rewrite the Chinese AEI case study from the definitive evidence

**Files:**
- Modify: `D:\文档\论文备份\0726补充案例与图\虎钳案例研究_中文稿.md`
- Modify: `D:\文档\论文备份\0726补充案例与图\虎钳案例_作者确认与拼接清单.md`

**Interfaces:**
- Consumes: `paper_evidence_manifest.json` and referenced result/figure files.
- Produces: independent Chinese Chapter 4 candidate with no runtime-debugging prose.

- [ ] **Step 1: Freeze the one-sentence case argument**

Use:

> 在机用虎钳装配任务中，所提框架通过多源语义约束、关键装入步骤的几何可行性门和证据反馈重规划，拒绝了具有语义依据但发生实体干涉的候选方案，并生成了证据可追溯、显式保留边界的富语义装配序列。

- [ ] **Step 2: Rewrite Section 4.1**

Keep product complexity, input-source capability table, and case objectives. Change the validation target from generic “candidate generation” to:

- heterogeneous source integration;
- semantic sequence generation;
- infeasible-candidate rejection;
- constraint feedback and replanning;
- uncertainty preservation.

- [ ] **Step 3: Update Section 4.2**

Preserve verified STEP/BOM/KG counts and the large-washer cross-source conflict. Add the author-reviewed interference fact only as the validation reference for the geometry gate, not as a hidden rule preloaded into the initial candidate.

- [ ] **Step 4: Rebuild Section 4.3**

Use the order:

1. initial candidate and why it appeared semantically plausible;
2. geometry gate configuration;
3. measured interference and rejected state;
4. feedback hard constraint;
5. replanning;
6. final 13-step rich-semantic sequence.

The main table columns are:

```text
步骤 | 新增零件/子装配 | 形成的装配关系 | 前序约束 | 几何检查 | 证据与可信状态
```

- [ ] **Step 5: Rebuild Section 4.4**

Separate:

- structural/semantic metrics;
- geometric-gate results;
- KG ablation;
- geometry-gate ablation;
- runtime statistics.

State explicitly that DAG acyclicity and field completion do not prove physical feasibility.

- [ ] **Step 6: Rebuild Section 4.5**

Use “finding—mechanism—engineering meaning”:

1. multi-source KG makes implicit relations traceable;
2. geometry gate rejects a semantically plausible but infeasible candidate;
3. feedback replanning converts evidence into a hard constraint;
4. interface specification makes the corrected sequence auditable;
5. discrete-path validation is not continuous robot motion planning.

- [ ] **Step 7: Insert figure/table placeholders linked to real artifacts**

Each placeholder includes the actual local artifact path in an HTML comment for later manual typesetting, for example:

```markdown
<!-- source: D:/.../paper_evidence/fig_4x_interference_comparison.png -->
```

Do not expose local paths in the visible manuscript prose.

- [ ] **Step 8: Run manuscript consistency checks**

Scan for and reject:

- the former subassembly-first order;
- “由上方旋入M10×1专用螺钉”;
- pin pressure/force claims;
- 10 High/3 Medium and 5/18 gap counts from the obsolete run;
- claims that a valid semantic gate proves collision-free execution;
- run IDs, environment names, API errors, exception names, and database credentials.

- [ ] **Step 9: Commit the manuscript repository**

```powershell
git add 虎钳案例研究_中文稿.md 虎钳案例_作者确认与拼接清单.md 案例研究工作区/04_运行产物/huqian_complete_v2/paper_evidence
git commit -m "Revise vise case with geometric feasibility feedback"
```

---

### Task 7: Final verification and handoff

**Files:**
- Verify all modified files and three Git repositories.

- [ ] **Step 1: Run complete test suites**

```powershell
D:\Users\vv339\anaconda3\envs\pyoccenv\python.exe -m unittest discover -s tests_occ -p "test*.py"
D:\Users\vv339\anaconda3\envs\llmagents\python.exe -m pytest -q
D:\Users\vv339\anaconda3\envs\lang\python.exe -m unittest discover -s kg_construct/tests -p "test*.py"
```

- [ ] **Step 2: Re-run the validators and manifest audit**

All commands must return exit code 0. The final semantic gate must be valid, the corrected geometric record must be `Accepted`, and the original candidate must be `Rejected`.

- [ ] **Step 3: Verify manuscript/result alignment**

Programmatically compare manuscript numbers with:

- component coverage;
- DAG nodes/edges;
- confidence distribution;
- geometry statuses;
- interference volume;
- KG ablation;
- geometry-gate ablation;
- runtime fields.

- [ ] **Step 4: Check privacy and Git scope**

Run secret scans over staged files. Confirm the STEP, PID/log files, database credentials, and unrelated user image remain untracked or unstaged.

- [ ] **Step 5: Report bounded conclusions**

The handoff must distinguish:

- verified geometric rejection of the original candidate;
- verified result for the corrected sampled path;
- semantic evidence-gate validity;
- unresolved limits such as continuous motion and expert/generalization evaluation.
