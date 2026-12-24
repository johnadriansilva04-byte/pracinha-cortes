"""Testes do motor: sem rede, sem Supabase, sem modelo de verdade."""

import pytest

SERVICOS_REAIS = (
    "SUPABASE_URL",
    "SUPABASE_KEY",
    "MODEL_API_KEY",
    "OPENAI_API_KEY",
    "CORTES_CHAVE",
    "PAINEL_SENHA",
)


@pytest.fixture(autouse=True)
def sem_servicos_reais(monkeypatch):
    for nome in SERVICOS_REAIS:
        monkeypatch.delenv(nome, raising=False)
    for nome in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.delenv(nome, raising=False)
    # busca de filme por assunto fala com o archive.org: suíte não tem rede
    monkeypatch.setenv("BUSCA_DESLIGADA", "1")
    monkeypatch.delenv("PIPER_MODEL", raising=False)


@pytest.fixture(autouse=True)
def fila_em_temporario(tmp_path, monkeypatch):
    import posts

    monkeypatch.setattr(posts, "ARQUIVO", tmp_path / "posts.jsonl")
    monkeypatch.setattr(posts, "PUBLICADOS", tmp_path / "publicados.jsonl")

    # estado do motor (rodízio de trilha, filmes) fora do repositório
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
