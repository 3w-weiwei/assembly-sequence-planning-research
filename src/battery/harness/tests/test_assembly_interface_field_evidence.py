import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.agent.assembly_plan_schema import AssemblyInterfaceSpec


def test_interface_preserves_evidence_for_each_definition_5_field() -> None:
    """Catches dropping the field-to-evidence mapping during validation/serialization."""
    expected = {
        "prim": ["E-PRIM"],
        "B_M": ["E-ROLE"],
        "F": ["E-SURFACE"],
        "Theta": ["E-POSE"],
        "Gamma": ["E-TOOLING"],
    }

    spec = AssemblyInterfaceSpec.model_validate(
        {
            "process_primitive": "threaded_fastening",
            "field_evidence_ids": expected,
        }
    )

    assert spec.model_dump(mode="json")["field_evidence_ids"] == expected
