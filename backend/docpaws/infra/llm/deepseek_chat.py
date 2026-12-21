"""
DeepSeek Chat Completions 适配：保留 reasoning_content。

LangChain ChatOpenAI 按官方 OpenAI 字段转换，会丢掉 DeepSeek 的思考字段。
带 tools 时必须把上一跳思考写回请求，否则接口会 400。
"""
from __future__ import annotations

from typing import Any

from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGenerationChunk, ChatResult
from langchain_openai import ChatOpenAI


def _reasoning_text(value: Any) -> str | None:
    if isinstance(value, str):
        return value
    return None


def _choice_reasoning(choice: dict | None) -> str | None:
    if not isinstance(choice, dict):
        return None
    for key in ("message", "delta"):
        block = choice.get(key)
        if isinstance(block, dict) and "reasoning_content" in block:
            text = _reasoning_text(block.get("reasoning_content"))
            if text is not None:
                return text
    return None


def _attach_reasoning(message: BaseMessage, reasoning: str | None) -> None:
    if reasoning is None or not isinstance(message, AIMessage):
        return
    message.additional_kwargs["reasoning_content"] = reasoning


class DeepSeekChatOpenAI(ChatOpenAI):
    """ChatOpenAI 子类：进出请求都带上 reasoning_content。"""

    def _convert_chunk_to_generation_chunk(
        self,
        chunk: dict,
        default_chunk_class: type,
        base_generation_info: dict | None,
    ) -> ChatGenerationChunk | None:
        generation_chunk = super()._convert_chunk_to_generation_chunk(
            chunk, default_chunk_class, base_generation_info
        )
        if generation_chunk is None:
            return None
        choices = chunk.get("choices") or chunk.get("chunk", {}).get("choices") or []
        if choices:
            _attach_reasoning(generation_chunk.message, _choice_reasoning(choices[0]))
        return generation_chunk

    def _create_chat_result(
        self,
        response: dict | Any,
        generation_info: dict | None = None,
    ) -> ChatResult:
        result = super()._create_chat_result(response, generation_info)
        response_dict = response if isinstance(response, dict) else response.model_dump()
        choices = response_dict.get("choices") or []
        for generation, choice in zip(result.generations, choices):
            _attach_reasoning(generation.message, _choice_reasoning(choice))
        return result

    def _get_request_payload(
        self,
        input_: Any,
        *,
        stop: list[str] | None = None,
        **kwargs: Any,
    ) -> dict:
        payload = super()._get_request_payload(input_, stop=stop, **kwargs)
        messages = self._convert_input(input_).to_messages()
        payload_messages = payload.get("messages")
        if not isinstance(payload_messages, list):
            return payload
        for src, dst in zip(messages, payload_messages):
            if not isinstance(src, AIMessage) or not isinstance(dst, dict):
                continue
            if "reasoning_content" not in src.additional_kwargs:
                continue
            reasoning = _reasoning_text(src.additional_kwargs.get("reasoning_content"))
            if reasoning is not None:
                dst["reasoning_content"] = reasoning
        return payload
