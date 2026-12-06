import os
import tempfile
import unittest
from pathlib import Path

import kg_construct.config as config


class ProjectEnvLoadingTests(unittest.TestCase):
    def test_loads_sibling_harness_env_when_local_env_is_missing(self):
        keys = ("KG_LLM_API_KEY", "KG_LLM_BASE_URL", "KG_LLM_MODEL")
        previous = {key: os.environ.get(key) for key in keys}

        with tempfile.TemporaryDirectory() as tmp:
            project_root = Path(tmp)
            package_dir = project_root / "kg_construct"
            harness_dir = project_root / "harness"
            package_dir.mkdir()
            harness_dir.mkdir()
            (harness_dir / ".env").write_text(
                "\n".join(
                    [
                        "KG_LLM_API_KEY=test-key",
                        "KG_LLM_BASE_URL=https://example.test/v1",
                        "KG_LLM_MODEL=test-model",
                    ]
                ),
                encoding="utf-8",
            )

            try:
                for key in keys:
                    os.environ.pop(key, None)

                loader = getattr(config, "_load_project_env", None)
                self.assertIsNotNone(loader, "config must expose the project env loader")
                loader(package_dir)

                self.assertEqual(os.environ["KG_LLM_API_KEY"], "test-key")
                self.assertEqual(os.environ["KG_LLM_BASE_URL"], "https://example.test/v1")
                self.assertEqual(os.environ["KG_LLM_MODEL"], "test-model")
            finally:
                for key, value in previous.items():
                    if value is None:
                        os.environ.pop(key, None)
                    else:
                        os.environ[key] = value


if __name__ == "__main__":
    unittest.main()
