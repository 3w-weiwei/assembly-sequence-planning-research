from pathlib import Path

from harness.scripts.rebuild_case_neo4j import load_env


def test_load_env_supports_comments_quotes_and_embedded_equals(tmp_path: Path) -> None:
    path = tmp_path / ".env"
    path.write_text(
        "# comment\nNEO4J_USER=neo4j\nNEO4J_PASSWORD=\"a=b\"\nEMPTY=\n",
        encoding="utf-8",
    )

    values = load_env(path)

    assert values["NEO4J_USER"] == "neo4j"
    assert values["NEO4J_PASSWORD"] == "a=b"
    assert values["EMPTY"] == ""
