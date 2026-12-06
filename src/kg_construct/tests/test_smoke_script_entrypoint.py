import subprocess
import sys
import unittest
from pathlib import Path


class SmokeScriptEntrypointTests(unittest.TestCase):
    def test_module_entrypoint_loads_configuration_package(self):
        """Catches package imports that break before the smoke request is sent."""
        code_root = Path(__file__).resolve().parents[2]
        completed = subprocess.run(
            [
                sys.executable,
                "-m",
                "kg_construct.scripts.smoke_test_llm",
                "--help",
            ],
            cwd=code_root,
            capture_output=True,
            text=True,
            timeout=20,
        )

        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn("--response-format", completed.stdout)


if __name__ == "__main__":
    unittest.main()
