"""Call the registered local model and retain provider replies and telemetry."""

import argparse
import base64
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import json
from pathlib import Path
import time

import httpx

BASE = "http://127.0.0.1:11434"
MODEL = "qwen3-vl:2b"
DIGEST = "0635d9d857d497aeadba3d7d27485746c50554446f9f6ec01ef39788221adbe8"
OPTIONS = {"temperature": 0, "seed": 42, "num_ctx": 32768, "num_predict": 3072}


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def wait_hint(value):
    if not value:
        return 4
    if value.isdecimal():
        return int(value)
    try:
        return max(0, (parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds())
    except (ValueError, TypeError):
        return 4


def chat(messages, *, tool_defs=None, response_format=None, output_limit=3072, timeout=240):
    body = {"model": MODEL, "stream": False, "think": False,
            "options": {**OPTIONS, "num_predict": output_limit}, "messages": messages}
    if tool_defs:
        body["tools"] = tool_defs
    if response_format:
        body["format"] = response_format
    log = {"path": "/api/chat", "parameters": {key: value for key, value in body.items() if key not in {"messages", "tools"}},
           "message_roles": [message["role"] for message in messages],
           "tools": [entry.get("function", {}).get("name") for entry in tool_defs or []], "attempts": []}
    started = time.perf_counter()
    for retry in range(2):
        call = time.perf_counter()
        try:
            with httpx.Client(trust_env=False, timeout=timeout) as client:
                response = client.post(BASE + "/api/chat", json=body)
            log["attempts"].append({"status": response.status_code, "wall_s": time.perf_counter() - call})
            if response.status_code == 429:
                delay = wait_hint(response.headers.get("Retry-After"))
                log["attempts"][-1]["retry_after_s"] = delay
                if retry == 0 and delay < min(30, timeout - (time.perf_counter() - started)):
                    time.sleep(delay)
                    continue
            log["reply"] = response.json()
            break
        except (httpx.HTTPError, ValueError) as exc:
            log["attempts"].append({"error": type(exc).__name__, "wall_s": time.perf_counter() - call})
            break
    log["wall_s"] = time.perf_counter() - started
    return log


def inventory():
    with httpx.Client(trust_env=False, timeout=8) as client:
        tags = client.get(BASE + "/api/tags").json()["models"]
        version = client.get(BASE + "/api/version").json()["version"]
    fields = ("name", "digest", "capabilities", "size")
    return {"service_version": version, "models": [{key: model.get(key) for key in fields} for model in tags]}


def assert_model():
    found = inventory()
    if not any(row["name"] == MODEL and row["digest"] == DIGEST for row in found["models"]):
        raise RuntimeError("Registered model digest unavailable")
    return found


def smoke(output, limit, skip_vision):
    from sys import path
    path.insert(0, str(Path(__file__).resolve().parents[1]))
    from probe_services import red_square

    save(output / "inventory.json", assert_model())
    tiny_schema = {"type": "object", "properties": {"result": {"type": "integer"}}, "required": ["result"]}
    function = {"type": "function", "function": {"name": "lookup_marker", "description": "Resolve a marker code",
                 "parameters": {"type": "object", "properties": {"code": {"type": "string"}}, "required": ["code"]}}}
    for name, prompt, options in (
        ("text", "Reply with the single word OK.", {}),
        ("structured", "Compute 3 + 4 and write the integer in the JSON result field.", {"response_format": tiny_schema}),
        ("tool", "Call lookup_marker with code ZX-17 now. Use the tool rather than answering in prose.", {"tool_defs": [function]}),
        ("vision", "Name the predominant color in this image in one English word.", {}),
    ):
        if skip_vision and name == "vision":
            continue
        message = {"role": "user", "content": prompt}
        if name == "vision":
            message["images"] = [base64.b64encode(red_square()).decode("ascii")]
        result = chat([message], output_limit=limit, timeout=130, **options)
        result["prompt"] = prompt
        save(output / f"{name}.json", result)
        print(name, result["attempts"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--limit", type=int, default=128)
    parser.add_argument("--skip-vision", action="store_true")
    args = parser.parse_args()
    smoke(args.output, args.limit, args.skip_vision)
