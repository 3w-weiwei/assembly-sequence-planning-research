"""
Smoke-test the Neo4j-backed KRA tools before a case-study run.

Usage:
    python scripts/kra_smoke.py
    python scripts/kra_smoke.py "锂电池模组"
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


HARNESS_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HARNESS_DIR))

from src.agent.kg_tools import (  # noqa: E402
    kg_get_graph_statistics,
    kg_get_product_process_steps,
    kg_health_check,
)


def _pretty(raw: str) -> str:
    try:
        return json.dumps(json.loads(raw), ensure_ascii=False, indent=2)
    except Exception:
        return raw


def main() -> int:
    product_name = sys.argv[1] if len(sys.argv) > 1 else "锂电池模组"

    print("== KRA / Neo4j health check ==")
    health = kg_health_check.invoke({})
    print(_pretty(health))

    try:
        ok = bool(json.loads(health).get("ok"))
    except Exception:
        ok = False
    if not ok:
        print("\nNeo4j is not ready. Check NEO4J_* variables in harness/.env.")
        return 2

    print("\n== Graph statistics ==")
    print(_pretty(kg_get_graph_statistics.invoke({})))

    print(f"\n== Product process steps: {product_name} ==")
    print(_pretty(kg_get_product_process_steps.invoke({"product_name": product_name, "limit": 80})))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
