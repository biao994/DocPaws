"""
对话用 LLM 配置：DeepSeek V4-Flash + 快速/深度模式。
"""
from __future__ import annotations

import os
from typing import Any, Literal

from docpaws.config import get_default_config
from docpaws.infra.llm.deepseek_chat import DeepSeekChatOpenAI

ChatMode = Literal["fast", "deep"]

DEFAULT_CHAT_MODEL = "deepseek-v4-flash"


def resolve_chat_model(explicit: str | None = None) -> str:
    if explicit:
        return explicit
    cfg = get_default_config()
    return os.getenv("CHAT_MODEL") or cfg.get("model") or DEFAULT_CHAT_MODEL


def thinking_extra_body(chat_mode: ChatMode) -> dict[str, Any]:
    """深度模式在 Agent 主链开思考；快速模式关闭。工具保持默认 auto，不写 required。"""
    if chat_mode == "deep":
        return deep_thinking_extra_body()
    return {"thinking": {"type": "disabled"}}


def deep_thinking_extra_body() -> dict[str, Any]:
    return {"thinking": {"type": "enabled"}, "reasoning_effort": "high"}


def create_chat_llm(
    *,
    model_name: str | None = None,
    chat_mode: ChatMode = "fast",
    temperature: float | None = None,
) -> DeepSeekChatOpenAI:
    cfg = get_default_config()
    model = resolve_chat_model(model_name)
    extra = thinking_extra_body(chat_mode)
    timeout_key = "thinking_timeout" if chat_mode == "deep" else "llm_timeout"
    return DeepSeekChatOpenAI(
        model=model,
        temperature=temperature if temperature is not None else cfg["temperature"],
        timeout=cfg[timeout_key],
        max_retries=cfg["llm_max_retries"],
        api_key=cfg["llm_api_key"],
        base_url=cfg["llm_base_url"],
        extra_body=extra,
    )
