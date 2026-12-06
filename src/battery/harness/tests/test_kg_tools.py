import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.agent import kg_tools


def test_kg_read_only_cypher_reports_invalid_type_query(monkeypatch):
    def fake_run_cypher(cypher, parameters=None, limit=50):
        raise RuntimeError("Neo4j error: Invalid input 'NODE' for argument at index 0 of function type(). Expected to be RELATIONSHIP.")

    monkeypatch.setattr(kg_tools, "_run_cypher", fake_run_cypher)

    result = kg_tools.kg_read_only_cypher.func("RETURN type(n)", "{}", limit=5)
    payload = json.loads(result)

    assert payload["ok"] is False
    assert "type()" in payload["error"]
    assert "relationships" in payload["error"]


def test_product_process_steps_orders_after_projecting_step(monkeypatch):
    def fake_run_cypher(cypher, parameters=None, limit=50):
        assert cypher.index("WITH prod, step, doc") < cypher.index("ORDER BY step.step_no")
        assert cypher.index("ORDER BY step.step_no") < cypher.index("RETURN elementId(prod)")
        assert parameters == {"product_name": "锂电池模组", "limit": 3}
        assert limit == 3
        return []

    monkeypatch.setattr(kg_tools, "_run_cypher", fake_run_cypher)

    payload = json.loads(kg_tools.kg_get_product_process_steps.func("锂电池模组", limit=3))

    assert payload == []


def test_trace_part_to_process_orders_after_projecting_step(monkeypatch):
    def fake_run_cypher(cypher, parameters=None, limit=50):
        assert cypher.index("WITH step, op, part, doc") < cypher.index("ORDER BY step.step_no")
        assert cypher.index("ORDER BY step.step_no") < cypher.index("RETURN elementId(step)")
        assert parameters == {"part_name": "端板", "limit": 2}
        assert limit == 2
        return [{"step_no": 1}]

    monkeypatch.setattr(kg_tools, "_run_cypher", fake_run_cypher)

    payload = json.loads(kg_tools.kg_trace_part_to_process.func("端板", limit=2))

    assert payload == [{"step_no": 1}]


def test_schema_peek_exposes_updated_ontology(monkeypatch):
    class FakeStatsTool:
        @staticmethod
        def invoke(_args):
            return json.dumps({"nodes": [], "relationships": []})

    monkeypatch.setattr(kg_tools, "kg_get_graph_statistics", FakeStatsTool)

    payload = json.loads(kg_tools.kg_schema_peek.func())
    ontology = payload["core_ontology"]

    assert "Parameter" in ontology["concept_layers"]["process_layer"]
    assert "MatingFeature" in ontology["concept_layers"]["product_geometry_layer"]
    assert ontology["relations"]["HAS_PARAMETER"]["range"] == ["Parameter"]
    assert "open_auxiliary_layer" in ontology
    assert "OpenClaim" in ontology["open_auxiliary_layer"]["nodes"]


def test_drawing_context_uses_drawing_relations_and_source_labels(monkeypatch):
    def fake_run_cypher(cypher, parameters=None, limit=50):
        assert "HAS_MATING_FEATURE" in cypher
        assert "FEATURE_MATES_WITH" in cypher
        assert "HAS_ASSEMBLY_DIRECTION" in cypher
        assert "REQUIRES_FIXTURE" in cypher
        assert "StepComponent" in cypher
        assert parameters["entity_mention"] == "端板"
        assert parameters["limit"] == 4
        assert limit == 4
        return [{"anchor": {"display_name": "端板"}}]

    monkeypatch.setattr(kg_tools, "_run_cypher", fake_run_cypher)

    payload = json.loads(kg_tools.kg_get_drawing_context.func("端板", limit=4))

    assert payload == [{"anchor": {"display_name": "端板"}}]


def test_open_knowledge_search_reads_open_claims(monkeypatch):
    def fake_run_cypher(cypher, parameters=None, limit=50):
        assert "MATCH (claim:OpenClaim)" in cypher
        assert "predicate_text" in cypher
        assert "evidence_text" in cypher
        assert "FROM_SOURCE" in cypher
        assert parameters == {"query": "技术要求", "limit": 5}
        assert limit == 5
        return [{"relation_id": "okr_1"}]

    monkeypatch.setattr(kg_tools, "_run_cypher", fake_run_cypher)

    payload = json.loads(kg_tools.kg_search_open_knowledge.func("技术要求", limit=5))

    assert payload == [{"relation_id": "okr_1"}]
