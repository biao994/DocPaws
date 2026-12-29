"""Agent 流式：只推主链助手消息；带 tool_calls 的回合不当终答。"""
from __future__ import annotations

import pytest

from docpaws.usecases.chat_agent_runner import _should_stream_answer_message


@pytest.mark.parametrize(
    "tool_calls,expect",
    [
        (None, True),
        ([{"name": "x"}], False),
    ],
)
def test_should_stream_answer_message(tool_calls, expect):
    class Msg:
        type = "ai"

        def __init__(self):
            self.tool_calls = tool_calls
            self.content = "hi"

    assert _should_stream_answer_message(Msg()) is expect


def test_should_not_stream_non_ai_message():
    class Msg:
        type = "tool"
        tool_calls = None
        content = "检索片段"

    assert _should_stream_answer_message(Msg()) is False
