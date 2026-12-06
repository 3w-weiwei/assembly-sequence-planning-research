"""Small live smoke test for the configured OpenAI-compatible LLM.

The script intentionally prints no credentials. It is useful after changing
the shared harness ``.env`` to distinguish connectivity failures from request
parameter incompatibilities.
"""

from __future__ import annotations

import argparse
import json
import time

from openai import APIStatusError, OpenAI

from kg_construct.config import LLMConfig


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--response-format",
        action="store_true",
        help="Request the OpenAI json_object response format.",
    )
    args = parser.parse_args()

    config = LLMConfig()
    client = OpenAI(
        api_key=config.api_key,
        base_url=config.base_url,
        timeout=60.0,
        max_retries=0,
    )
    request = {
        "model": config.model,
        "messages": [
            {
                "role": "user",
                "content": '只返回 JSON 对象，不要解释：{"status":"ok"}',
            }
        ],
        "temperature": 0,
        "max_tokens": 128,
    }
    if args.response_format:
        request["response_format"] = {"type": "json_object"}

    started = time.perf_counter()
    try:
        response = client.chat.completions.create(**request)
    except APIStatusError as exc:
        elapsed = time.perf_counter() - started
        print(
            json.dumps(
                {
                    "ok": False,
                    "status_code": exc.status_code,
                    "elapsed_seconds": round(elapsed, 3),
                    "error": str(exc),
                },
                ensure_ascii=False,
            )
        )
        return 1
    except Exception as exc:
        elapsed = time.perf_counter() - started
        print(
            json.dumps(
                {
                    "ok": False,
                    "elapsed_seconds": round(elapsed, 3),
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                },
                ensure_ascii=False,
            )
        )
        return 1

    content = response.choices[0].message.content or ""
    print(
        json.dumps(
            {
                "ok": bool(content.strip()),
                "model": config.model,
                "elapsed_seconds": round(time.perf_counter() - started, 3),
                "content_preview": content[:200],
            },
            ensure_ascii=False,
        )
    )
    return 0 if content.strip() else 2


if __name__ == "__main__":
    raise SystemExit(main())
