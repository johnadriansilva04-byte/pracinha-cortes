"""Cliente do modelo de linguagem, só para o roteiro da narração.

Cadeia de provedores na ordem: conta CF `_1`, conta CF sem sufixo,
MODEL_API_KEY/OPENAI_API_KEY e por fim o reserva do env
(LLM_RESERVA_URL + LLM_RESERVA_KEY + LLM_RESERVA_MODEL — aceita
qualquer endpoint compatível com OpenAI, como o Gemini).
"""

import os

from openai import AsyncOpenAI

CF_BASE = "https://api.cloudflare.com/client/v4/accounts/{}/ai/v1"
CF_DEFAULT_MODEL = "@cf/meta/llama-3.3-70b-instruct-fp8-fast"


def _contas_cf() -> list[tuple[AsyncOpenAI, str]]:
    modelo = os.environ.get("LLM_MODEL") or CF_DEFAULT_MODEL
    contas = []
    for nome_token, nome_conta in (("CF_API_TOKEN_1", "CF_ACCOUNT_ID_1"), ("CF_API_TOKEN", "CF_ACCOUNT_ID")):
        token = (os.environ.get(nome_token) or "").strip()
        conta = (os.environ.get(nome_conta) or "").strip()
        if token and conta:
            contas.append((AsyncOpenAI(timeout=75, max_retries=0, base_url=CF_BASE.format(conta), api_key=token), modelo))
    return contas


def _todos() -> list[tuple[AsyncOpenAI, str]]:
    """Todos os provedores configurados, na ordem de tentativa."""
    todos = _contas_cf()
    url = (os.environ.get("LLM_RESERVA_URL") or "").strip()
    key = (os.environ.get("LLM_RESERVA_KEY") or "").strip()
    if url and key:
        todos.append((
            AsyncOpenAI(timeout=75, max_retries=0, base_url=url, api_key=key),
            os.environ.get("LLM_RESERVA_MODEL") or "gemini-3.5-flash-lite",
        ))
    chave = os.environ.get("MODEL_API_KEY") or os.environ.get("OPENAI_API_KEY")
    if chave:
        todos.append((
            AsyncOpenAI(timeout=75, max_retries=0, base_url=os.environ.get("LLM_BASE_URL", "https://api.meta.ai/v1"), api_key=chave),
            os.environ.get("LLM_MODEL", "muse-spark-1.3"),
        ))
    return todos


def _client():
    """Primeiro provedor configurado; None quando nenhum está no env."""
    todos = _todos()
    return todos[0] if todos else None
