"""Stable instruction prefix so providers can reuse a prompt cache."""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


def split_instruction_prefix(prompt: str, static_prefix: str = "") -> tuple[str, str]:
    text = prompt or ""
    if static_prefix and text.startswith(static_prefix) and len(text) > len(static_prefix):
        rest = text[len(static_prefix) :].strip()
        return static_prefix, rest or "Identify the item from the user content."
    marker = "\nTitle:"
    if marker in text:
        head, tail = text.split(marker, 1)
        return head, "Title:" + tail
    return "", text


def anthropic_system_blocks(system_text: str, *, cache: bool) -> list[dict[str, Any]]:
    block: dict[str, Any] = {"type": "text", "text": system_text}
    if cache:
        block["cache_control"] = {"type": "ephemeral"}
    return [block]


def log_prompt_cache_usage(model_name: str, usage: dict[str, Any] | None) -> None:
    if not isinstance(usage, dict):
        return
    cached = usage.get("cache_read_input_tokens")
    details = usage.get("prompt_tokens_details")
    if isinstance(details, dict) and details.get("cached_tokens") is not None:
        cached = details.get("cached_tokens")
    logger.info("prompt_cache model=%s cached_tokens=%s", model_name, cached or 0)
