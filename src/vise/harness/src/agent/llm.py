"""
LLM factory for the STEP-to-Process harness.

Configuration is intentionally environment-driven so case-study runs can be
reproduced without committing provider credentials.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

from dotenv import load_dotenv


logger = logging.getLogger(__name__)
load_dotenv(Path(__file__).resolve().parents[2] / ".env")

DEFAULT_MODEL = "qwen3.6-plus"
DEFAULT_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"


def _get_env_value(*names: str, default: str | None = None) -> str | None:
    for name in names:
        value = os.getenv(name)
        if value:
            return value
    return default


def create_model():
    """Create the chat model used by the deepagents harness."""

    from langchain_openai import ChatOpenAI

    api_key = _get_env_value(
        "STEP_PROCESS_LLM_API_KEY",
        "QWEN_API_KEY",
        "OPENAI_API_KEY",
    )
    if not api_key:
        raise RuntimeError(
            "No LLM API key configured. Set STEP_PROCESS_LLM_API_KEY in "
            "harness/.env or the shell environment."
        )

    base_url = _get_env_value(
        "STEP_PROCESS_LLM_BASE_URL",
        "QWEN_BASE_URL",
        "OPENAI_BASE_URL",
        default=DEFAULT_BASE_URL,
    )
    model_name = _get_env_value(
        "STEP_PROCESS_LLM_MODEL",
        "QWEN_MODEL",
        "OPENAI_MODEL",
        default=DEFAULT_MODEL,
    )

    logger.info("Creating STEP-to-Process model: %s", model_name)
    return ChatOpenAI(
        base_url=base_url,
        api_key=api_key,
        model=model_name,
    )


model = create_model()
