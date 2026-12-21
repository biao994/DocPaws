from docpaws.infra.llm.deepseek_chat import DeepSeekChatOpenAI
from docpaws.usecases.chat_llm import create_chat_llm, thinking_extra_body


def test_deep_mode_enables_thinking_on_agent_chain():
    extra = thinking_extra_body("deep")
    assert extra["thinking"]["type"] == "enabled"


def test_fast_mode_keeps_thinking_disabled():
    extra = thinking_extra_body("fast")
    assert extra["thinking"]["type"] == "disabled"


def test_create_chat_llm_uses_deepseek_adapter_that_keeps_reasoning(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test")
    llm = create_chat_llm(model_name="deepseek-v4-flash", chat_mode="deep")
    assert isinstance(llm, DeepSeekChatOpenAI)
    extra = getattr(llm, "extra_body", None) or {}
    assert extra.get("thinking", {}).get("type") == "enabled"
