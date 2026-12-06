import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.agent.agent_mode import (
    AgentMode,
    build_mode_system_prompt,
    select_subagents_for_mode,
)


class AgentModeTests(unittest.TestCase):
    def test_step_only_mode_excludes_knowledge_retriever(self):
        part_feature = {"name": "part-feature-analyzer"}
        knowledge_retriever = {"name": "knowledge-retriever"}
        visual_evidence = {"name": "visual-evidence-selector"}

        selected = select_subagents_for_mode(
            AgentMode.STEP_ONLY,
            part_feature=part_feature,
            knowledge_retriever=knowledge_retriever,
            visual_evidence=visual_evidence,
        )

        self.assertEqual(
            [subagent["name"] for subagent in selected],
            ["part-feature-analyzer", "visual-evidence-selector"],
        )

    def test_default_mode_keeps_all_subagents(self):
        part_feature = {"name": "part-feature-analyzer"}
        knowledge_retriever = {"name": "knowledge-retriever"}
        visual_evidence = {"name": "visual-evidence-selector"}

        selected = select_subagents_for_mode(
            AgentMode.DEFAULT,
            part_feature=part_feature,
            knowledge_retriever=knowledge_retriever,
            visual_evidence=visual_evidence,
        )

        self.assertEqual(
            [subagent["name"] for subagent in selected],
            [
                "part-feature-analyzer",
                "knowledge-retriever",
                "visual-evidence-selector",
            ],
        )

    def test_step_only_prompt_supersedes_knowledge_graph_instructions(self):
        prompt = build_mode_system_prompt("base prompt", AgentMode.STEP_ONLY)

        self.assertIn("STEP-only hard isolation", prompt)
        self.assertIn("Do not call or plan a knowledge-retriever task", prompt)
        self.assertIn("L0/L1/L2/L3/L4", prompt)
        self.assertIn("L_KG", prompt)

    def test_graph_config_exposes_dedicated_step_only_agent(self):
        graph_path = Path(__file__).resolve().parents[1] / "graph.json"
        graph_config = json.loads(graph_path.read_text(encoding="utf-8"))

        self.assertEqual(
            graph_config["graphs"]["cad_agent_step_only"]["path"],
            "./src/agent/cad_agent.py:step_only_agent",
        )


if __name__ == "__main__":
    unittest.main()
