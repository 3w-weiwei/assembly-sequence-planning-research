#!/usr/bin/env python3
r"""Import generated case-study triples into a manuscript-aligned Neo4j schema.

This importer preserves the ontology labels and relation types already present
in `triples.jsonl` artifacts instead of collapsing everything into
Entity/RELATED_TO. It also materializes traceable triples so the source operator
sigma can be queried explicitly in phase-2 KRA.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any

from neo4j import GraphDatabase


LABEL_ALIASES = {
    "Doc": ["Document"],
    "StepFile": ["Document"],
}

SOURCE_LABEL_BY_TYPE = {
    "document_chunk": "Chunk",
    "image": "Image",
    "step_file": "StepFile",
    "step_component": "StepComponent",
}

RELATION_ALIASES = {
    "USES_EQUIPMENT": "USES_TOOL",
    "HAS_PARAM": "HAS_PARAMETER",
}


def _clean_identifier(value: str, fallback: str) -> str:
    text = re.sub(r"[^A-Za-z0-9_]", "_", str(value or "").strip())
    text = re.sub(r"_+", "_", text).strip("_")
    if not text:
        return fallback
    if text[0].isdigit():
        text = f"{fallback}_{text}"
    return text[:80]


def node_labels(label: str) -> list[str]:
    base = _clean_identifier(label, "Entity")
    labels = ["KGNode", base]
    labels.extend(LABEL_ALIASES.get(base, []))
    return list(dict.fromkeys(labels))


def source_labels(source_type: str) -> list[str]:
    labels = ["KGNode", "Source"]
    mapped = SOURCE_LABEL_BY_TYPE.get(source_type)
    if mapped:
        labels.append(mapped)
    return list(dict.fromkeys(labels))


def rel_type(relation: str) -> str:
    rel = _clean_identifier(relation, "RELATED_TO").upper()
    return RELATION_ALIASES.get(rel, rel)


def normalize_props(props: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(props, dict):
        return {}
    normalized: dict[str, Any] = {}
    for key, value in props.items():
        safe_key = _clean_identifier(key, "prop")
        if value is None or isinstance(value, (str, int, float, bool)):
            normalized[safe_key] = value
        elif isinstance(value, list) and all(
            item is None or isinstance(item, (str, int, float, bool)) for item in value
        ):
            normalized[safe_key] = value
        else:
            normalized[f"{safe_key}_json"] = json.dumps(value, ensure_ascii=False, default=str)
    return normalized


def display_name(uid: str, props: dict[str, Any]) -> str:
    for key in ("name", "title", "step_no", "product_id", "part_id", "assembly_id", "face_id", "image_path"):
        value = props.get(key)
        if value not in (None, ""):
            return str(value)
    return uid


def triple_uid(item: dict[str, Any], source_artifact: str) -> str:
    sigma = item.get("sigma") if isinstance(item.get("sigma"), dict) else {}
    payload = {
        "h": item.get("head"),
        "r": item.get("relation"),
        "t": item.get("tail"),
        "source_type": sigma.get("source_type"),
        "source_id": sigma.get("source_id"),
        "locator": sigma.get("locator"),
        "source_artifact": source_artifact,
    }
    return hashlib.sha1(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def discover_triples(root: Path) -> list[Path]:
    paths = sorted(root.rglob("triples.jsonl"))
    if not paths:
        raise FileNotFoundError(f"No triples.jsonl files found under {root}")
    return paths


def load_records(root: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for path in discover_triples(root):
        source_artifact = path.parent.name
        with path.open("r", encoding="utf-8") as handle:
            for line_no, line in enumerate(handle, start=1):
                line = line.strip()
                if not line:
                    continue
                item = json.loads(line)
                sigma = item.get("sigma") if isinstance(item.get("sigma"), dict) else {}
                head_props = normalize_props(item.get("head_properties"))
                tail_props = normalize_props(item.get("tail_properties"))
                edge_props = normalize_props(item.get("properties"))
                uid = triple_uid(item, source_artifact)
                source_type = str(sigma.get("source_type") or "unknown")
                source_id = str(sigma.get("source_id") or f"{uid}:source")
                source_uid = f"{source_type}:{source_id}"

                records.append(
                    {
                        "triple_uid": uid,
                        "head_uid": str(item.get("head") or ""),
                        "tail_uid": str(item.get("tail") or ""),
                        "head_labels": node_labels(str(item.get("head_label") or "Entity")),
                        "tail_labels": node_labels(str(item.get("tail_label") or "Entity")),
                        "relation": rel_type(str(item.get("relation") or "RELATED_TO")),
                        "original_relation": _clean_identifier(str(item.get("relation") or "RELATED_TO"), "RELATED_TO").upper(),
                        "head_props": {
                            **head_props,
                            "uid": str(item.get("head") or ""),
                            "name": display_name(str(item.get("head") or ""), head_props),
                            "ontology_label": str(item.get("head_label") or "Entity"),
                        },
                        "tail_props": {
                            **tail_props,
                            "uid": str(item.get("tail") or ""),
                            "name": display_name(str(item.get("tail") or ""), tail_props),
                            "ontology_label": str(item.get("tail_label") or "Entity"),
                        },
                        "edge_props": {
                            **edge_props,
                            "confidence": float(item.get("confidence", 1.0) or 1.0),
                            "source_artifact": source_artifact,
                            "source_file": str(path),
                            "source_line": line_no,
                            "triple_uid": uid,
                            "original_relation": str(item.get("relation") or "RELATED_TO"),
                        },
                        "source_uid": source_uid,
                        "source_labels": source_labels(source_type),
                        "source_props": normalize_props(
                            {
                                "uid": source_uid,
                                "source_type": source_type,
                                "source_id": source_id,
                                "locator": sigma.get("locator"),
                                "text_excerpt": sigma.get("text_excerpt"),
                                "metadata": sigma.get("metadata") if isinstance(sigma.get("metadata"), dict) else {},
                                "source_artifact": source_artifact,
                            }
                        ),
                        "triple_props": normalize_props(
                            {
                                "uid": uid,
                                "head_uid": item.get("head"),
                                "relation": rel_type(str(item.get("relation") or "RELATED_TO")),
                                "original_relation": item.get("relation"),
                                "tail_uid": item.get("tail"),
                                "head_label": item.get("head_label"),
                                "tail_label": item.get("tail_label"),
                                "confidence": float(item.get("confidence", 1.0) or 1.0),
                                "source_artifact": source_artifact,
                                "source_file": str(path),
                                "source_line": line_no,
                                "sigma": sigma,
                            }
                        ),
                    }
                )
    return records


def merge_node_cypher(labels: list[str]) -> str:
    extra_labels = [label for label in labels if label != "KGNode"]
    label_set = "".join(f":{label}" for label in extra_labels)
    return f"MERGE (n:KGNode {{uid: $uid}}) SET n += $props SET n{label_set}"


def merge_source_cypher(labels: list[str]) -> str:
    extra_labels = [label for label in labels if label != "KGNode"]
    label_set = "".join(f":{label}" for label in extra_labels)
    return f"MERGE (s:KGNode {{uid: $uid}}) SET s += $props SET s{label_set}"


def import_records(
    records: list[dict[str, Any]],
    uri: str,
    username: str,
    password: str,
    database: str,
    clear: bool,
) -> dict[str, Any]:
    driver = GraphDatabase.driver(uri, auth=(username, password))
    try:
        with driver.session(database=database) as session:
            session.run("RETURN 1").consume()
            if clear:
                session.run("MATCH (n) DETACH DELETE n").consume()

            session.run("CREATE CONSTRAINT kg_node_uid IF NOT EXISTS FOR (n:KGNode) REQUIRE n.uid IS UNIQUE").consume()
            session.run("CREATE CONSTRAINT traceable_triple_uid IF NOT EXISTS FOR (t:TraceableTriple) REQUIRE t.uid IS UNIQUE").consume()
            session.run("CREATE INDEX kg_node_name IF NOT EXISTS FOR (n:KGNode) ON (n.name)").consume()
            session.run("CREATE INDEX kg_node_ontology_label IF NOT EXISTS FOR (n:KGNode) ON (n.ontology_label)").consume()

            for index, record in enumerate(records, start=1):
                session.execute_write(_merge_record, record)
                if index % 500 == 0:
                    print(f"imported={index}/{len(records)}")

            summary = session.run(
                """
MATCH (n:KGNode) WITH count(n) AS nodes
MATCH ()-[r]->() WITH nodes, count(r) AS relationships
MATCH (t:TraceableTriple) WITH nodes, relationships, count(t) AS triples
MATCH (s:Source)
RETURN nodes, relationships, triples, count(s) AS sources
"""
            ).single()
            label_counts = session.run(
                """
MATCH (n:KGNode)
UNWIND labels(n) AS label
WITH label, count(*) AS count
WHERE label <> 'KGNode'
RETURN label, count ORDER BY count DESC
"""
            ).data()
            rel_counts = session.run(
                """
MATCH ()-[r]->()
RETURN type(r) AS type, count(*) AS count
ORDER BY count DESC
"""
            ).data()
            return {
                "summary": dict(summary or {}),
                "labels": label_counts,
                "relationships": rel_counts,
            }
    finally:
        driver.close()


def _merge_record(tx: Any, record: dict[str, Any]) -> None:
    tx.run(
        merge_node_cypher(record["head_labels"]),
        uid=record["head_uid"],
        props=record["head_props"],
    ).consume()
    tx.run(
        merge_node_cypher(record["tail_labels"]),
        uid=record["tail_uid"],
        props=record["tail_props"],
    ).consume()
    tx.run(
        merge_source_cypher(record["source_labels"]),
        uid=record["source_uid"],
        props=record["source_props"],
    ).consume()

    rel = record["relation"]
    tx.run(
        f"""
MATCH (h:KGNode {{uid: $head_uid}})
MATCH (t:KGNode {{uid: $tail_uid}})
MERGE (h)-[r:{rel} {{triple_uid: $triple_uid}}]->(t)
SET r += $edge_props
""",
        head_uid=record["head_uid"],
        tail_uid=record["tail_uid"],
        triple_uid=record["triple_uid"],
        edge_props=record["edge_props"],
    ).consume()
    tx.run(
        """
MATCH (h:KGNode {uid: $head_uid})
MATCH (t:KGNode {uid: $tail_uid})
MATCH (s:Source {uid: $source_uid})
MERGE (tr:KGNode:TraceableTriple {uid: $triple_uid})
SET tr += $triple_props
MERGE (h)-[:TRIPLE_HEAD]->(tr)
MERGE (tr)-[:TRIPLE_TAIL]->(t)
MERGE (tr)-[:FROM_SOURCE]->(s)
MERGE (h)-[:FROM_SOURCE]->(s)
MERGE (t)-[:FROM_SOURCE]->(s)
""",
        head_uid=record["head_uid"],
        tail_uid=record["tail_uid"],
        source_uid=record["source_uid"],
        triple_uid=record["triple_uid"],
        triple_props=record["triple_props"],
    ).consume()

    if record["original_relation"] != record["relation"]:
        tx.run(
            f"""
MATCH (h:KGNode {{uid: $head_uid}})
MATCH (t:KGNode {{uid: $tail_uid}})
MERGE (h)-[r:{record["original_relation"]} {{triple_uid: $triple_uid}}]->(t)
SET r += $edge_props
""",
            head_uid=record["head_uid"],
            tail_uid=record["tail_uid"],
            triple_uid=record["triple_uid"],
            edge_props=record["edge_props"],
        ).consume()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "case_study" / "output" / "kg",
    )
    parser.add_argument("--uri", default="bolt://127.0.0.1:7687")
    parser.add_argument("--username", default="neo4j")
    parser.add_argument("--password", required=True)
    parser.add_argument("--database", default="neo4j")
    parser.add_argument("--clear", action="store_true")
    parser.add_argument("--dry-run", action="store_true", help="Load artifacts and print schema counts without touching Neo4j.")
    args = parser.parse_args()

    records = load_records(args.root.resolve())
    print(f"records={len(records)}")
    if args.dry_run:
        label_counts: dict[str, int] = {}
        rel_counts: dict[str, int] = {}
        source_counts: dict[str, int] = {}
        for record in records:
            for label in record["head_labels"] + record["tail_labels"]:
                if label != "KGNode":
                    label_counts[label] = label_counts.get(label, 0) + 1
            rel_counts[record["relation"]] = rel_counts.get(record["relation"], 0) + 1
            for label in record["source_labels"]:
                if label not in {"KGNode", "Source"}:
                    source_counts[label] = source_counts.get(label, 0) + 1
        print(json.dumps(
            {
                "labels": dict(sorted(label_counts.items(), key=lambda item: item[1], reverse=True)),
                "relationships": dict(sorted(rel_counts.items(), key=lambda item: item[1], reverse=True)),
                "source_labels": dict(sorted(source_counts.items(), key=lambda item: item[1], reverse=True)),
            },
            ensure_ascii=False,
            indent=2,
        ))
        return

    report = import_records(
        records=records,
        uri=args.uri,
        username=args.username,
        password=args.password,
        database=args.database,
        clear=args.clear,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
