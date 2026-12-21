import json


def _seed_kb(auth_client, db_session, tmp_path, name: str) -> str:
    r = auth_client.post(
        "/api/v1/knowledge-bases",
        json={"name": name, "description": ""},
    )
    assert r.status_code == 200
    kb_id = r.json()["data"]["id"]

    from docpaws.domain.models.document import Document, Chunk
    from docpaws.domain.models.index import IndexArtifact

    doc = Document(kb_id=kb_id, title="t1", content="c")
    db_session.add(doc)
    db_session.commit()
    db_session.refresh(doc)
    db_session.add(Chunk(document_id=doc.id, content="文档内容"))
    db_session.commit()

    artifact = IndexArtifact(
        kb_id=kb_id,
        version=1,
        index_path=str(tmp_path / "fake_index"),
        index_job_id="job1",
        is_active=True,
    )
    db_session.add(artifact)
    db_session.commit()
    return kb_id


def _patch_retriever(monkeypatch, chat_service):
    def _fake_build_retriever(index_path: str):
        class _VS:
            def similarity_search(self, question, k=5, filter=None, fetch_k=20, **kwargs):
                return []

            def similarity_search_with_score(self, question, k=5, filter=None, fetch_k=20, **kwargs):
                return []

        return None, _VS()

    monkeypatch.setattr(chat_service, "build_retriever", _fake_build_retriever)


def _collect_sse(auth_client, kb_id: str, chat_mode: str):
    events: list[str] = []
    thinking_parts: list[str] = []
    with auth_client.stream(
        "POST",
        "/api/v1/chat/stream",
        json={
            "kb_id": kb_id,
            "question": "有几个文件",
            "conversation_id": None,
            "chat_mode": chat_mode,
        },
    ) as resp:
        assert resp.status_code == 200
        for line in resp.iter_lines():
            if not line or not line.startswith("data:"):
                continue
            payload = json.loads(line[5:].strip())
            ev = payload.get("event") or payload.get("type")
            if ev:
                events.append(ev)
            if ev == "thinking_chunk":
                thinking_parts.append(payload.get("content", ""))
    return events, "".join(thinking_parts)


def test_chat_stream_deep_emits_agent_reasoning(auth_client, db_session, monkeypatch, tmp_path):
    kb_id = _seed_kb(auth_client, db_session, tmp_path, "kb-deep")

    import docpaws.usecases.chat_service as chat_service
    import docpaws.usecases.chat_agent_runner as agent_runner

    async def _fake_run_agent_stream(**kwargs):
        yield {"kind": "thinking_delta", "content": "先判断这是内容题，再检索。"}
        yield {"kind": "tool_running", "content": "正在检索知识库…"}
        yield {"kind": "thinking_delta", "content": "片段已返回，可以作答。"}
        yield {"kind": "answer_delta", "content": "最终回答"}

    _patch_retriever(monkeypatch, chat_service)
    monkeypatch.setattr(agent_runner, "run_agent_stream", _fake_run_agent_stream)

    events, thinking = _collect_sse(auth_client, kb_id, "deep")
    assert "thinking_chunk" in events
    assert "先判断这是内容题，再检索。" in thinking
    assert "片段已返回，可以作答。" in thinking
    assert "将使用 query_knowledge_base" not in thinking
    assert "answer_chunk" in events


def test_chat_stream_deep_without_reasoning_says_no_thinking(
    auth_client, db_session, monkeypatch, tmp_path
):
    kb_id = _seed_kb(auth_client, db_session, tmp_path, "kb-deep-empty")

    import docpaws.usecases.chat_service as chat_service
    import docpaws.usecases.chat_agent_runner as agent_runner

    async def _fake_run_agent_stream(**kwargs):
        yield {"kind": "answer_delta", "content": "最终回答"}

    _patch_retriever(monkeypatch, chat_service)
    monkeypatch.setattr(agent_runner, "run_agent_stream", _fake_run_agent_stream)

    events, thinking = _collect_sse(auth_client, kb_id, "deep")
    assert "thinking_chunk" in events
    assert thinking == "无思考内容"
    assert "将使用 query_knowledge_base" not in thinking
    assert "answer_chunk" in events


def test_chat_stream_deep_preflight_reject_says_no_thinking(
    auth_client, db_session, monkeypatch, tmp_path
):
    kb_id = _seed_kb(auth_client, db_session, tmp_path, "kb-deep-reject")

    import docpaws.usecases.chat_service as chat_service

    _patch_retriever(monkeypatch, chat_service)

    events: list[str] = []
    thinking_parts: list[str] = []
    answer_parts: list[str] = []
    with auth_client.stream(
        "POST",
        "/api/v1/chat/stream",
        json={
            "kb_id": kb_id,
            "question": "这篇文档讲了什么",
            "conversation_id": None,
            "chat_mode": "deep",
        },
    ) as resp:
        assert resp.status_code == 200
        for line in resp.iter_lines():
            if not line or not line.startswith("data:"):
                continue
            payload = json.loads(line[5:].strip())
            ev = payload.get("event") or payload.get("type")
            if ev:
                events.append(ev)
            if ev == "thinking_chunk":
                thinking_parts.append(payload.get("content", ""))
            if ev == "answer_chunk" and payload.get("content"):
                answer_parts.append(payload.get("content", ""))

    assert "".join(thinking_parts) == "无思考内容"
    assert "未检索到足够相关内容" in "".join(answer_parts)
    assert "thinking_chunk" in events
