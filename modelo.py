"""Cliente do modelo de linguagem, só para o roteiro da narração."""

import os

from openai import AsyncOpenAI


def _client():
    chave = os.environ.get("MODEL_API_KEY") or os.environ.get("OPENAI_API_KEY")
    if not chave:
        return None
    return (
        AsyncOpenAI(base_url=os.environ.get("LLM_BASE_URL", "https://api.meta.ai/v1"), api_key=chave),
        os.environ.get("LLM_MODEL", "muse-spark-1.3"),
    )
