"""Execute the model's diagnostic tool request and return its result to Ollama."""

import json
from pathlib import Path

from ollama import BASE, MODEL, chat, save
import httpx


def main():
    root = Path(__file__).resolve().parent
    original = json.loads((root / "smoke_retry/tool.json").read_text(encoding="utf-8"))
    prompt = original["prompt"]
    reply = original["reply"]["message"]
    calls = reply["tool_calls"]
    assert len(calls) == 1
    function = calls[0]["function"]
    assert function["name"] == "lookup_marker" and function["arguments"] == {"code": "ZX-17"}
    marker_table = {"ZX-17": "ALPHA"}
    marker = marker_table[function["arguments"]["code"]]
    message = {"role": "tool", "tool_name": function["name"], "content": marker}
    follow_up = "State only the marker text returned by the tool."
    args = [{"role": "user", "content": prompt}, reply, message, {"role": "user", "content": follow_up}]
    run = chat(args, output_limit=768, timeout=130)
    run["tool_execution"] = {"name": function["name"], "arguments": function["arguments"], "returned": marker}
    run["follow_up"] = follow_up
    run["answer_match"] = (run.get("reply", {}).get("message", {}).get("content") or "").strip() == marker
    save(root / "native_roundtrip.json", run)
    with httpx.Client(trust_env=False, timeout=5) as client:
        response = client.post(BASE + "/api/show", json={"model": MODEL})
        data = response.json() if response.is_success else {}
    details = data.get("details", {})
    save(root / "model_details.json", {"status": response.status_code, "model": MODEL, "capabilities": data.get("capabilities"),
         "details": {key: details.get(key) for key in ("format", "family", "parameter_size", "quantization_level", "runner")}})


if __name__ == "__main__":
    main()
