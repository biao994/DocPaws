from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.outputs import ChatGenerationChunk
from langchain_core.messages import AIMessageChunk

from docpaws.infra.llm.deepseek_chat import DeepSeekChatOpenAI


def _llm() -> DeepSeekChatOpenAI:
    return DeepSeekChatOpenAI(
        model="deepseek-v4-flash",
        api_key="sk-test",
        base_url="http://localhost",
    )


def test_non_stream_result_keeps_reasoning_content():
    llm = _llm()
    result = llm._create_chat_result(
        {
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": "终答",
                        "reasoning_content": "先判断该查库还是计数",
                    },
                    "finish_reason": "stop",
                }
            ],
            "model": "deepseek-v4-flash",
        }
    )
    msg = result.generations[0].message
    assert msg.additional_kwargs["reasoning_content"] == "先判断该查库还是计数"


def test_stream_chunk_keeps_reasoning_delta():
    llm = _llm()
    chunk = llm._convert_chunk_to_generation_chunk(
        {
            "choices": [
                {
                    "delta": {
                        "role": "assistant",
                        "content": None,
                        "reasoning_content": "正在想",
                    },
                    "finish_reason": None,
                }
            ]
        },
        AIMessageChunk,
        None,
    )
    assert isinstance(chunk, ChatGenerationChunk)
    assert chunk.message.additional_kwargs["reasoning_content"] == "正在想"


def test_next_hop_payload_passes_reasoning_content_back():
    llm = _llm()
    payload = llm._get_request_payload(
        [
            HumanMessage(content="有几个文件"),
            AIMessage(
                content="",
                additional_kwargs={"reasoning_content": "这是数量题，应先统计"},
                tool_calls=[
                    {
                        "name": "count_scope_documents",
                        "args": {},
                        "id": "call_1",
                        "type": "tool_call",
                    }
                ],
            ),
            ToolMessage(content="3", tool_call_id="call_1"),
        ]
    )
    assistant = payload["messages"][1]
    assert assistant["role"] == "assistant"
    assert assistant["reasoning_content"] == "这是数量题，应先统计"
    assert assistant["tool_calls"]


def test_next_hop_payload_keeps_empty_reasoning_content():
    llm = _llm()
    payload = llm._get_request_payload(
        [
            HumanMessage(content="继续"),
            AIMessage(
                content="上一轮直接作答",
                additional_kwargs={"reasoning_content": ""},
            ),
            HumanMessage(content="再问一句"),
        ]
    )
    assistant = payload["messages"][1]
    assert assistant["role"] == "assistant"
    assert assistant["reasoning_content"] == ""
