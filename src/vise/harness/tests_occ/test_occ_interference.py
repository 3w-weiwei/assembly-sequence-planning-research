from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from OCC.Core.BRepPrimAPI import BRepPrimAPI_MakeBox
from OCC.Core.gp import gp_Pnt

from scripts.run_vise_interference import evaluate_candidate, write_run_artifacts
from src.cad.occ_interference import sample_interference


class InterferenceTests(unittest.TestCase):
    def test_reports_rejected_when_sampled_path_crosses_static_solid(self) -> None:
        static = {"base": BRepPrimAPI_MakeBox(10, 10, 10).Shape()}
        moving = {"part": BRepPrimAPI_MakeBox(2, 2, 2).Shape()}

        result = sample_interference(
            static,
            moving,
            axis=(1.0, 0.0, 0.0),
            travel_mm=12.0,
            step_mm=1.0,
            threshold_mm3=1e-6,
        )

        self.assertEqual(result["status"], "Rejected")
        self.assertGreater(result["max_interference_volume_mm3"], 0.0)
        self.assertIn(["base", "part"], result["interfering_pairs"])
        self.assertEqual(result["sample_count"], 13)

    def test_reports_accepted_when_path_stays_clear(self) -> None:
        static_shape = BRepPrimAPI_MakeBox(10, 10, 10).Shape()
        moving_shape = BRepPrimAPI_MakeBox(gp_Pnt(0, 20, 0), 2, 2, 2).Shape()

        result = sample_interference(
            {"base": static_shape},
            {"part": moving_shape},
            axis=(1.0, 0.0, 0.0),
            travel_mm=12.0,
            step_mm=1.0,
            threshold_mm3=1e-6,
        )

        self.assertEqual(result["status"], "Accepted")
        self.assertEqual(result["max_interference_volume_mm3"], 0.0)
        self.assertEqual(result["interfering_pairs"], [])

    def test_rejects_invalid_sampling_parameters(self) -> None:
        shape = BRepPrimAPI_MakeBox(1, 1, 1).Shape()

        with self.assertRaisesRegex(ValueError, "step_mm"):
            sample_interference(
                {"base": shape},
                {"part": shape},
                axis=(1.0, 0.0, 0.0),
                travel_mm=1.0,
                step_mm=0.0,
                threshold_mm3=1e-6,
            )

    def test_runner_writes_traceable_report_csv_and_figure(self) -> None:
        occurrences = {
            "node-static": BRepPrimAPI_MakeBox(10, 10, 10).Shape(),
            "node-moving": BRepPrimAPI_MakeBox(2, 2, 2).Shape(),
        }
        candidate = {
            "candidate_id": "original-preassembly",
            "static_part_ids": ["node-static"],
            "moving_part_ids": ["node-moving"],
        }
        sampling = {
            "start_offset_axis": [1.0, 0.0, 0.0],
            "assembly_direction": [-1.0, 0.0, 0.0],
            "travel_mm": 12.0,
            "step_mm": 1.0,
            "threshold_mm3": 1e-6,
        }

        result = evaluate_candidate(candidate, occurrences, sampling)
        with TemporaryDirectory() as temporary:
            manifest = write_run_artifacts(
                [result],
                Path(temporary),
                run_metadata={"elapsed_seconds": 0.1},
                render_occurrences=occurrences,
            )

            self.assertEqual(manifest["schema_version"], "vise-interference/v1")
            self.assertEqual(manifest["candidates"][0]["candidate_id"], "original-preassembly")
            self.assertIn("elapsed_seconds", manifest["runtime"])
            self.assertTrue(Path(manifest["samples_csv"]).is_file())
            self.assertTrue(Path(manifest["candidates"][0]["figure_paths"][0]).is_file())


if __name__ == "__main__":
    unittest.main()
