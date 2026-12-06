from __future__ import annotations

import argparse
import importlib
import json
import sys
from pathlib import Path
from typing import Any


def load_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        values[key.strip()] = value
    return values


def audit_database(
    uri: str,
    username: str,
    password: str,
    database: str,
) -> dict[str, Any]:
    from neo4j import GraphDatabase

    driver = GraphDatabase.driver(uri, auth=(username, password))
    try:
        with driver.session(database="system") as session:
            databases = session.run(
                "SHOW DATABASES YIELD name, currentStatus, default "
                "RETURN name, currentStatus, default ORDER BY name"
            ).data()
        target = next((item for item in databases if item["name"] == database), None)
        if target is None:
            raise RuntimeError(f"Database {database!r} does not exist")
        if target["currentStatus"] != "online":
            raise RuntimeError(f"Database {database!r} is not online: {target}")

        with driver.session(database=database) as session:
            summary = session.run(
                "MATCH (n) WITH count(n) AS nodes "
                "OPTIONAL MATCH ()-[r]->() "
                "RETURN nodes, count(r) AS relationships"
            ).single()
            labels = session.run(
                "MATCH (n) UNWIND labels(n) AS label "
                "RETURN label, count(*) AS count ORDER BY count DESC, label"
            ).data()
            relationships = session.run(
                "MATCH ()-[r]->() RETURN type(r) AS type, count(*) AS count "
                "ORDER BY count DESC, type"
            ).data()
            constraints = session.run(
                "SHOW CONSTRAINTS YIELD name, type, labelsOrTypes, properties "
                "RETURN name, type, labelsOrTypes, properties ORDER BY name"
            ).data()
            indexes = session.run(
                "SHOW INDEXES YIELD name, type, state, labelsOrTypes, properties "
                "RETURN name, type, state, labelsOrTypes, properties ORDER BY name"
            ).data()
        return {
            "uri": uri,
            "database": database,
            "database_state": target,
            "available_databases": databases,
            "summary": dict(summary or {}),
            "labels": labels,
            "relationships": relationships,
            "constraints": constraints,
            "indexes": indexes,
        }
    finally:
        driver.close()


def write_report(path: Path, report: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, default=str) + "\n",
        encoding="utf-8",
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Audit and rebuild one explicitly confirmed Neo4j case-study database."
    )
    parser.add_argument("--env", type=Path, required=True)
    parser.add_argument("--kg-code-root", type=Path, required=True)
    parser.add_argument("--triples-root", type=Path, required=True)
    parser.add_argument("--audit-output", type=Path, required=True)
    parser.add_argument("--confirm-clear", required=True)
    args = parser.parse_args()

    env = load_env(args.env.resolve())
    uri = env.get("NEO4J_URI", "bolt://127.0.0.1:7687")
    username = env.get("NEO4J_USERNAME") or env.get("NEO4J_USER") or "neo4j"
    password = env.get("NEO4J_PASSWORD", "")
    database = env.get("NEO4J_DATABASE", "neo4j")
    if not password:
        raise RuntimeError("NEO4J_PASSWORD is missing")
    if args.confirm_clear != database:
        raise RuntimeError(
            f"Refusing destructive rebuild: confirmation {args.confirm_clear!r} "
            f"does not match configured database {database!r}"
        )
    if database == "system":
        raise RuntimeError("Refusing to clear the system database")

    audit_output = args.audit_output.resolve()
    pre = audit_database(uri, username, password, database)
    write_report(audit_output / "neo4j_pre_rebuild_audit.json", pre)

    kg_code_root = args.kg_code_root.resolve()
    sys.path.insert(0, str(kg_code_root))
    importer = importlib.import_module(
        "kg_construct.scripts.import_case_schema_to_neo4j"
    )
    records = importer.load_records(args.triples_root.resolve())
    import_report = importer.import_records(
        records=records,
        uri=uri,
        username=username,
        password=password,
        database=database,
        clear=True,
    )
    write_report(
        audit_output / "neo4j_import_report.json",
        {
            "database": database,
            "input_record_count": len(records),
            **import_report,
        },
    )

    post = audit_database(uri, username, password, database)
    write_report(audit_output / "neo4j_post_rebuild_audit.json", post)
    print(
        json.dumps(
            {
                "database": database,
                "input_record_count": len(records),
                "pre": pre["summary"],
                "post": post["summary"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
