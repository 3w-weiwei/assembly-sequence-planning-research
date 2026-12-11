"""Read local case graphs and probe model connectivity without storing secrets."""

import argparse
import base64
import json
import logging
import os
from pathlib import Path
import re
import socket
import struct
import time
import urllib.error
import urllib.request
import zlib

from dotenv import dotenv_values
from neo4j import GraphDatabase, READ_ACCESS, Query

QUERIES = {
    "runtime": "CALL dbms.components() YIELD name, versions, edition RETURN name, versions, edition",
    "nodes": "MATCH (n) RETURN count(n) AS total",
    "edges": "MATCH ()-[r]->() RETURN count(r) AS total",
    "node_labels": "MATCH (n) UNWIND labels(n) AS label RETURN label, count(*) AS total ORDER BY label",
    "edge_types": "MATCH ()-[r]->() RETURN type(r) AS type, count(*) AS total ORDER BY type",
    "node_source_fields": """
        MATCH (n) RETURN count(n.source_id) AS source_id_present,
        count(n.source_file) AS source_file_present, count(n.source_artifact) AS source_artifact_present,
        count(n.locator) AS locator_present, count(n.sigma_json) AS sigma_json_present,
        count(CASE WHEN 'TraceableTriple' IN labels(n) THEN 1 END) AS traceable_triples
    """,
    "edge_source_fields": """
        MATCH ()-[r]->() RETURN count(r.sigma_source_id) AS sigma_source_id_present,
        count(r.sigma_locator) AS sigma_locator_present, count(r.source_file) AS source_file_present,
        count(r.source_artifact) AS source_artifact_present,
        count(r.source_line) AS source_line_present, count(r.triple_uid) AS triple_uid_present
    """,
    "source_links": """
        MATCH (n)-[r:FROM_SOURCE]->(s) RETURN count(r) AS edge_count,
        count(DISTINCT n) AS distinct_subjects, count(DISTINCT s) AS distinct_targets,
        count(CASE WHEN 'Source' IN labels(s) THEN 1 END) AS edges_to_source_label
    """,
    "process_step_links": """
        MATCH (n:Step) OPTIONAL MATCH (n)-[:FROM_SOURCE]->(s)
        RETURN count(DISTINCT n) AS step_nodes,
        count(DISTINCT CASE WHEN s IS NOT NULL THEN n END) AS steps_with_direct_link,
        count(DISTINCT CASE WHEN 'Source' IN labels(s) THEN n END) AS steps_with_direct_source_label
    """,
    "source_target_labels": """
        MATCH ()-[r:FROM_SOURCE]->(s) UNWIND labels(s) AS label
        RETURN label, count(r) AS edge_count, count(DISTINCT s) AS distinct_targets ORDER BY label
    """,
}
ACCEPTED_URL = "https://nxyxs.cn/v1"
ACCEPTED_MODEL = "deepseek-v4.1-flash"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def http_probe(url, *, body=None, key=None, timeout=12):
    started = time.perf_counter()
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    request = urllib.request.Request(url, data=body, headers=headers)
    opener = urllib.request.build_opener(NoRedirect)
    data = None
    try:
        with opener.open(request, timeout=timeout) as response:
            code = response.status
            if body is not None or url.startswith("http://127.0.0.1"):
                data = json.load(response)
        result = {"http_status": code}
    except urllib.error.HTTPError as exc:
        result = {"http_status": exc.code}
        if exc.code == 429:
            retry_after = exc.headers.get("Retry-After")
            result["retry_after"] = retry_after if retry_after and retry_after.isdecimal() else None
            result["retry_policy"] = "Probe stopped without retry or additional requests to this provider"
    except (OSError, ValueError) as exc:
        result = {"error_type": type(exc).__name__}
        reason = getattr(exc, "reason", None)
        if reason is not None:
            result["cause_type"] = type(reason).__name__
            result["cause_errno"] = getattr(reason, "errno", None)
    result["wall_s"] = time.perf_counter() - started
    return result, data


def model_name(value):
    # Restrict provider/model output to model-like identifiers.
    return value if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,63}", value) else None


def red_square():
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    width = 32
    image = b"\x89PNG\r\n\x1a\n"
    image += chunk(b"IHDR", struct.pack(">IIBBBBB", width, width, 8, 2, 0, 0, 0))
    image += chunk(b"IDAT", zlib.compress((b"\0" + b"\xff\0\0" * width) * width))
    return image + chunk(b"IEND", b"")


def probe_models(local, vlm_context, vlm_timeout):
    prefixes = ("STEP_PROCESS_LLM", "QWEN", "OPENAI", "KG_LLM")
    sources = {"process": os.environ, "original_local_config": local}
    results = {
        "configured": {source: {prefix: model_name(values.get(prefix + "_MODEL")) for prefix in prefixes}
                       for source, values in sources.items()},
        "acceptance_target": {"url": ACCEPTED_URL, "model": ACCEPTED_MODEL},
    }
    source = next((name for name, values in sources.items()
                   if (values.get("STEP_PROCESS_LLM_BASE_URL") or "").rstrip("/") == ACCEPTED_URL
                   and values.get("STEP_PROCESS_LLM_MODEL") == ACCEPTED_MODEL
                   and values.get("STEP_PROCESS_LLM_API_KEY")), None)
    if source:
        params = {"model": ACCEPTED_MODEL, "temperature": 0, "max_tokens": 32,
                  "messages": [{"role": "user", "content": "Reply with OK."}]}
        result, data = http_probe(ACCEPTED_URL + "/chat/completions", body=json.dumps(params).encode(),
                                  key=sources[source]["STEP_PROCESS_LLM_API_KEY"])
        results["authenticated_request"] = {
            "source": source, "parameters": params, **result,
            "response_model": model_name((data or {}).get("model")),
            "has_choices": bool((data or {}).get("choices")),
        }
    else:
        results["authenticated_request"] = {"attempted": False,
            "reason": "No credential bound to both the accepted endpoint and model in the process or local configuration"}
        results["unauthenticated_route"] = http_probe(ACCEPTED_URL + "/models")[0]
    result, data = http_probe("http://127.0.0.1:11434/api/tags")
    results["local_ollama"] = {**result, "installed_model_names": [
        name for item in (data or {}).get("models", []) if (name := model_name(item.get("name")))
    ]}
    version_probe, version_data = http_probe("http://127.0.0.1:11434/api/version")
    results["local_ollama"]["version"] = {**version_probe, "reported": model_name((version_data or {}).get("version"))}
    local_vlm = "qwen3-vl:2b"
    if local_vlm in results["local_ollama"]["installed_model_names"]:
        prompt = "What is the color of the square? Reply with one English word."
        params = {"model": local_vlm, "stream": False, "think": False,
                  "options": {"temperature": 0, "num_predict": 24}}
        if vlm_context:
            params["options"]["num_ctx"] = vlm_context
        image = base64.b64encode(red_square()).decode("ascii")
        body = {**params, "messages": [{"role": "user", "content": prompt, "images": [image]}]}
        result, data = http_probe("http://127.0.0.1:11434/api/chat", body=json.dumps(body).encode(), timeout=vlm_timeout)
        answer = (((data or {}).get("message") or {}).get("content") or "").strip().casefold().rstrip(".")
        results["vlm_request"] = {"attempted": True, "parameters": params, "prompt": prompt,
                                  "input": "generated 32x32 red PNG", "answered_red": answer == "red",
                                  "response_model": model_name((data or {}).get("model")), **result}
    else:
        results["vlm_request"] = {"attempted": False, "reason": "Requested local visual model absent"}
    return results


def probe_graph(port, local):
    def setting(name, default=None):
        return os.getenv(name) or local.get(name) or default

    report = {"uri": f"bolt://127.0.0.1:{port}", "database": setting("NEO4J_DATABASE", "neo4j"), "queries": {}}
    user = setting("NEO4J_USERNAME") or setting("NEO4J_USER", "neo4j")
    password = setting("NEO4J_PASSWORD")
    if not password:
        report["error_type"] = "NoLocalCredential"
        return report
    with GraphDatabase.driver(report["uri"], auth=(user, password), connection_timeout=5) as driver:
        with driver.session(database=report["database"], default_access_mode=READ_ACCESS) as session:
            for name, cypher in QUERIES.items():
                started = time.perf_counter()
                item = {"cypher": cypher.strip()}
                try:
                    result = session.run(Query(cypher, timeout=15))
                    item["rows"] = result.data()
                    item["notifications"] = sorted({status.gql_status for status in result.consume().gql_status_objects
                                                    if status.is_notification})
                except Exception as exc:
                    item.update(error_type=type(exc).__name__, code=getattr(exc, "code", None))
                item["wall_s"] = time.perf_counter() - started
                report["queries"][name] = item
                if item.get("error_type") in ("AuthError", "ServiceUnavailable"):
                    break
    return report


def tcp(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=2):
            return {"connected": True}
    except OSError as exc:
        return {"connected": False, "error_type": type(exc).__name__, "errno": exc.errno}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("local_config", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--vlm-context", type=int)
    parser.add_argument("--vlm-timeout", type=int, default=90)
    args = parser.parse_args()
    local = dotenv_values(args.local_config, interpolate=False)
    logging.getLogger("neo4j.notifications").setLevel(logging.ERROR)
    result = {"tcp": {port: tcp(port) for port in (3100, 7687, 17687, 11434)}, "neo4j": {}}
    for case, port in (("battery", 7687), ("vise", 17687)):
        result["neo4j"][case] = probe_graph(port, local)
    result["models"] = probe_models(local, args.vlm_context, args.vlm_timeout)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
