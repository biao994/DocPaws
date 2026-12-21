"""深度模式：Agent 同链输出思考，并把 reasoning_content 带回下一跳。"""
from __future__ import annotations

import asyncio
from typing import Any
from unittest.mock import MagicMock

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage, ToolCallChunk
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult
from typing_extensions import override

from docpaws.usecases.chat_agent_runner import run_agent_stream
from docpaws.usecases.chat_agent_tools import AgentToolContext
from docpaws.usecases.chat_scope import SCOPE_KB


class _ReasoningToolFake(BaseChatModel):
    """第一跳：思考后调计数工具；第二跳：继续思考并作答。记录带工具结果的那一跳入参。"""

    hop: int = 0
    tool_followup_messages: list[BaseMessage] | None = None

    @property
    def _llm_type(self) -> str:
        return "reasoning-tool-fake"

    def bind_tools(self, tools: Any, **kwargs: Any):
        return self

    def _next_message(self, messages: list[BaseMessage]) -> AIMessage:
        if any(getattr(m, "type", None) == "tool" for m in messages):
            self.tool_followup_messages = list(messages)
            return AIMessage(
                content="当前范围共有文档。",
                additional_kwargs={"reasoning_content": "工具已返回数量，可以作答。"},
            )
        self.hop = 1
        return AIMessage(
            content="",
            additional_kwargs={"reasoning_content": "数量题，先统计范围内文档。"},
            tool_calls=[
                {
                    "name": "count_scope_documents",
                    "args": {},
                    "id": "call_count_1",
                    "type": "tool_call",
                }
            ],
        )

    @override
    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        return ChatResult(generations=[ChatGeneration(message=self._next_message(messages))])

    @override
    def _stream(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ):
        msg = self._next_message(messages)
        reasoning = str(msg.additional_kwargs.get("reasoning_content") or "")
        if reasoning:
            yield ChatGenerationChunk(
                message=AIMessageChunk(
                    content="",
                    additional_kwargs={"reasoning_content": reasoning},
                )
            )
        if msg.tool_calls:
            tc = msg.tool_calls[0]
            yield ChatGenerationChunk(
                message=AIMessageChunk(
                    content="",
                    tool_call_chunks=[
                        ToolCallChunk(
                            name=tc["name"],
                            args="{}",
                            id=tc["id"],
                            index=0,
                        )
                    ],
                )
            )
        elif msg.content:
            yield ChatGenerationChunk(message=AIMessageChunk(content=str(msg.content)))

    def _combine_llm_outputs(self, llm_outputs: list[dict | None]) -> dict:
        return {}


def _ctx() -> AgentToolContext:
    return AgentToolContext(
        kb_id="kb-think",
        scope_type=SCOPE_KB,
        scope_id=None,
        vectorstore=MagicMock(),
        metadata_filter=None,
        search_k=5,
        cache_redis=None,
        artifact_id="art",
        scope_token="kb:",
        model_name="dummy",
        chat_mode="deep",
    )


def test_deep_agent_streams_reasoning_and_passes_it_to_next_hop(db_session):
    llm = _ReasoningToolFake()

    async def _run():
        events = []
        async for event in run_agent_stream(
            llm=llm,
            ctx=_ctx(),
            question="有几个文件",
            history_text="",
            chat_mode="deep",
        ):
            events.append(event)
        return events

    events = asyncio.run(_run())
    thinking = "".join(e["content"] for e in events if e.get("kind") == "thinking_delta")
    answers = "".join(e["content"] for e in events if e.get("kind") == "answer_delta")

    assert "数量题，先统计范围内文档。" in thinking
    assert "工具已返回数量，可以作答。" in thinking
    assert thinking.count("工具已返回数量，可以作答。") == 1
    assert "当前范围共有文档。" in answers
    assert "将使用 query_knowledge_base" not in thinking

    assert llm.tool_followup_messages, "工具结果回来后应有下一跳"
    assistant_with_reason = [
        m
        for m in llm.tool_followup_messages
        if getattr(m, "additional_kwargs", {}).get("reasoning_content")
    ]
    assert assistant_with_reason, "下一跳必须带回第一跳的 reasoning_content"
    assert "数量题，先统计范围内文档。" in assistant_with_reason[0].additional_kwargs["reasoning_content"]
