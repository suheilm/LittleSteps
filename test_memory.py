import store as db


def test_vector(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "HOME", tmp_path)
    monkeypatch.setattr(db, "DB", tmp_path / "families.db")
    db.init()
    owner = db.sql("select id from profiles")[0]["id"]
    for k, v in {
        "OPENAI_API_KEY": "fake",
        "STEPS_OWNER": owner,
        "STEPS_TURN": "test",
        "MEM0_DIR": str(tmp_path),
        "MEM0_TELEMETRY": "False",
    }.items():
        monkeypatch.setenv(k, v)
    from mem0.embeddings.openai import OpenAIEmbedding

    monkeypatch.setattr(OpenAIEmbedding, "embed", lambda *a, **kw: [0.1] * 1536)
    import server

    result = server.search_memories("animals")
    assert result["source"] == "Mem0", result
    assert result["ranked"]
