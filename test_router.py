import asyncio
import json
import httpx2 as httpx
from provider import configured, ROUTER, check_connection


def test_router(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "fake-router")
    monkeypatch.setenv("MEM0_DIR", str(tmp_path))
    monkeypatch.setenv("MEM0_TELEMETRY", "False")
    provider = configured()
    assert "fake-router" not in repr(provider)
    seen = []

    def send(self, request, **kwargs):
        body = json.loads(request.content)
        assert request.headers["authorization"] == "Bearer fake-router"
        seen.append(str(request.url))
        if str(request.url) == ROUTER + "/embeddings":
            assert body["model"] == "openai/text-embedding-3-small"
            data = {
                "object": "list",
                "data": [
                    {"object": "embedding", "index": 0, "embedding": [0.1] * 1536}
                ],
            }
        else:
            assert str(request.url) == ROUTER + "/chat/completions"
            assert body["model"] == "openai/gpt-4.1-mini"
            name = body["tools"][0]["function"]["name"]
            assert name in ("find_meals", "ping")
            data = {
                "id": "chat",
                "model": body["model"],
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "tool_calls",
                        "message": {
                            "role": "assistant",
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": "m",
                                    "type": "function",
                                    "function": {"name": name, "arguments": "{}"},
                                }
                            ],
                        },
                    }
                ],
            }
        return httpx.Response(200, json=data, request=request)

    async def async_send(self, request, **kwargs):
        return send(self, request, **kwargs)

    monkeypatch.setattr(httpx.Client, "send", send)
    monkeypatch.setattr(httpx.AsyncClient, "send", async_send)
    chat = provider.chat().bind_tools(
        [
            {
                "name": "find_meals",
                "description": "List meals",
                "parameters": {"type": "object", "properties": {}},
            }
        ]
    )
    assert asyncio.run(chat.ainvoke("meal")).tool_calls[0]["name"] == "find_meals"
    from mem0 import Memory

    m = Memory.from_config(
        {
            **provider.memory(),
            "history_db_path": str(tmp_path / "history.db"),
            "vector_store": {
                "provider": "qdrant",
                "config": {"path": str(tmp_path / "vectors"), "on_disk": True},
            },
        }
    )
    assert str(m.llm.client.base_url).rstrip("/") == ROUTER
    m.add("Likes pears", user_id="sample", infer=False)
    assert (
        m.search("fruit", filters={"user_id": "sample"})["results"][0]["memory"]
        == "Likes pears"
    )
    assert seen.count(ROUTER + "/embeddings") >= 2
    assert check_connection(provider) is None
