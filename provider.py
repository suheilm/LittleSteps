"""Shared chat and embedding settings. Read local changes on each new turn."""

from dataclasses import dataclass, field
import os
from pathlib import Path
from dotenv import dotenv_values

ROUTER = "https://openrouter.ai/api/v1"
OPENAI = "https://api.openai.com/v1"


@dataclass(frozen=True)
class Provider:
    name: str
    key: str = field(repr=False)
    url: str
    model: str
    embedding: str

    def chat(self):
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            api_key=self.key,
            base_url=self.url,
            model=self.model,
            timeout=20,
            max_retries=1,
            use_responses_api=False,
        )

    def memory(self):
        common = {"api_key": self.key, "openai_base_url": self.url}
        return {
            "llm": {"provider": "openai", "config": {**common, "model": self.model}},
            "embedder": {
                "provider": "openai",
                "config": {**common, "model": self.embedding},
            },
        }


def configured():
    env = (
        {}
        if os.getenv("STEPS_IGNORE_DOTENV")
        else dotenv_values(Path(__file__).with_name(".env"))
    )

    def value(name):
        return (os.environ.get(name, env.get(name)) or "").strip()

    router = value("OPENROUTER_API_KEY")
    direct = value("OPENAI_API_KEY")
    if not router and (
        direct.startswith("sk-or-") or value("OPENAI_BASE_URL").rstrip("/") == ROUTER
    ):
        router = direct
    if router:
        return Provider(
            "OpenRouter",
            router,
            ROUTER,
            value("OPENROUTER_MODEL") or "openai/gpt-4.1-mini",
            "openai/text-embedding-3-small",
        )
    if direct:
        return Provider(
            "OpenAI",
            direct,
            OPENAI,
            value("OPENAI_MODEL") or "gpt-4.1-mini",
            "text-embedding-3-small",
        )
    return None


def check_connection(provider):
    """Explicit, paid probe. No family information in either request."""
    from mem0.embeddings.openai import OpenAIEmbedding
    from mem0.configs.embeddings.base import BaseEmbedderConfig

    stage = "Chat"
    try:
        model = provider.chat().bind_tools(
            [
                {
                    "name": "ping",
                    "description": "Check tool support",
                    "parameters": {"type": "object", "properties": {}},
                }
            ],
            tool_choice="ping",
        )
        reply = model.invoke("Call ping once.")
        if not reply.tool_calls or reply.tool_calls[0]["name"] != "ping":
            return "Chat responded without the requested tool call."
        stage = "Mem0 embeddings"
        config = BaseEmbedderConfig(**provider.memory()["embedder"]["config"])
        embedder = OpenAIEmbedding(config)
        embedder.client = embedder.client.with_options(timeout=15, max_retries=0)
        if len(embedder.embed("connection test")) != 1536:
            return "Unexpected embedding size. Expected 1,536 dimensions."
    except Exception as exc:
        return f"{stage} check failed ({getattr(exc, 'status_code', None) or type(exc).__name__}). Check your key, credits and model access."
    return None
