"""Probe an explicitly paired model, URL and key from an existing configuration."""

import argparse
import os
from pathlib import Path
import subprocess
import time
from urllib.parse import urlsplit

from dotenv import dotenv_values
import httpx

from ollama import save, wait_hint


def bound_configs(local):
    profiles = ("STEP_PROCESS_LLM", "QWEN", "OPENAI", "KG_LLM")
    seen = set()
    for origin, values in (("process", os.environ), ("original Windows harness configuration", local)):
        for prefix in profiles:
            url, model, key = (values.get(prefix + suffix) for suffix in ("_BASE_URL", "_MODEL", "_API_KEY"))
            if not all((url, model, key)):
                continue
            parts = urlsplit(url)
            if parts.scheme != "https" or not parts.hostname or parts.username or parts.password or parts.query or parts.fragment:
                continue
            if model in ("qwen3.7-plus", "deepseek-v4.1-flash") and (url, model, key) not in seen:
                seen.add((url, model, key))
                yield origin, prefix, url.rstrip("/"), model, key


def request(url, key, body):
    attempts = []
    for index in range(2):
        clock = time.perf_counter()
        try:
            with httpx.Client(trust_env=False, follow_redirects=False, timeout=35) as client:
                response = client.post(url + "/chat/completions", json=body,
                                       headers={"Authorization": "Bearer " + key})
            attempts.append({"http_status": response.status_code, "wall_s": time.perf_counter() - clock})
            if response.status_code == 429:
                delay = wait_hint(response.headers.get("Retry-After"))
                attempts[-1]["retry_after_s"] = delay
                if index == 0 and delay <= 30:
                    time.sleep(delay)
                    continue
            if response.is_success:
                return attempts, response.json()
        except (httpx.HTTPError, ValueError) as exc:
            attempts.append({"error_type": type(exc).__name__, "wall_s": time.perf_counter() - clock})
        break
    return attempts, None


def probe(local_file, output, anonymous_report=None):
    locally_bound = dotenv_values(local_file, interpolate=False)
    result = {"bindings": [], "deduplication": "Same endpoint, model and credential tested once"}
    routes = []
    for origin, prefix, url, model, key in bound_configs(locally_bound):
        test = {"source": origin, "profile": prefix, "model": model, "temperature": 0, "max_tokens": 768}
        # These known strings let us record a success test without copying raw
        # cloud exception objects, URLs, request/response headers or free text.
        text = {"model": model, "temperature": 0, "max_tokens": 768,
                "messages": [{"role": "user", "content": "Respond with the single word OK."}]}
        attempts, reply = request(url, key, text)
        data = reply or {}
        message = next(iter(data.get("choices") or [{}])).get("message") or {}
        test["plain_text"] = {"attempts": attempts, "matched_ok": str(message.get("content", "")).strip().casefold() == "ok",
                             "returned_model_matches": data.get("model") == model,
                             "usage": {key: data.get("usage", {}).get(key) for key in ("prompt_tokens", "completion_tokens")}}
        if reply:
            tool = {"type": "function", "function": {"name": "verify_marker", "description": "Check a marker",
                    "parameters": {"type": "object", "properties": {"code": {"type": "string"}}, "required": ["code"]}}}
            tool_request = {**text, "tools": [tool], "messages": [{"role": "user", "content": "Call verify_marker with code ZX17."}]}
            tool_attempts, tool_reply = request(url, key, tool_request)
            tool_message = next(iter((tool_reply or {}).get("choices") or [{}])).get("message") or {}
            test["tool"] = {"attempts": tool_attempts, "matched_name": any(
                item.get("function", {}).get("name") == "verify_marker" for item in tool_message.get("tool_calls") or [])}
            formatted = {**text, "response_format": {"type": "json_object"},
                         "messages": [{"role": "user", "content": 'Return JSON with key "result" and integer 7.'}]}
            json_attempts, json_reply = request(url, key, formatted)
            json_message = next(iter((json_reply or {}).get("choices") or [{}])).get("message") or {}
            try:
                import json
                structured_ok = json.loads(json_message.get("content") or "null") == {"result": 7}
            except (TypeError, ValueError):
                structured_ok = False
            test["json"] = {"attempts": json_attempts, "matched": structured_ok}
        result["bindings"].append(test)
        save(output, result)
        if anonymous_report is not None:
            route = subprocess.run(["curl.exe", "--silent", "--connect-timeout", "6", "--max-time", "12",
                                    "--output", "NUL", "--write-out", "%{http_code} %{time_total}", url + "/models"],
                                   capture_output=True, check=False)
            routes.append({"model": model, "source": origin, "method": "anonymous HTTPS /models via Windows curl",
                           "exit_code": route.returncode, "http_wall": route.stdout.decode().strip()})
    result["deepseek_binding_found"] = any(item["model"] == "deepseek-v4.1-flash" for item in result["bindings"])
    save(output, result)
    if anonymous_report is not None:
        save(anonymous_report, routes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--anonymous-report", type=Path)
    args = parser.parse_args()
    probe(args.config, args.output, args.anonymous_report)
