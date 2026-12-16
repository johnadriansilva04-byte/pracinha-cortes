import httpx
import pytest

SERVICOS_REAIS = (
    "SUPABASE_URL",
    "SUPABASE_KEY",
    "MP_ACCESS_TOKEN",
    "MP_WEBHOOK_SECRET",
    "HACKERS_LINK",
    "LLM_MODEL",
    "CF_API_TOKEN",
    "CF_ACCOUNT_ID",
    "MODEL_API_KEY",
    "OPENAI_API_KEY",
    "IG_ACCESS_TOKEN",
)


@pytest.fixture(autouse=True)
def sem_servicos_reais(monkeypatch):
    """Nenhum teste pode falar com Supabase, Mercado Pago ou modelo de verdade."""
    for nome in SERVICOS_REAIS:
        monkeypatch.delenv(nome, raising=False)


@pytest.fixture(autouse=True)
def cliente_http_limpo(monkeypatch):
    """O lifespan fecha o cliente global; cada teste precisa do seu."""
    import app as app_module

    monkeypatch.setattr(app_module, "_http", httpx.AsyncClient(timeout=15))


@pytest.fixture(autouse=True)
def fila_em_temporario(tmp_path, monkeypatch):
    """Fila e lista de publicados nunca encostam nos arquivos de produção."""
    import posts

    monkeypatch.setattr(posts, "ARQUIVO", tmp_path / "posts.jsonl")
    monkeypatch.setattr(posts, "PUBLICADOS", tmp_path / "publicados.jsonl")


@pytest.fixture(autouse=True)
def arquivo_de_estado_temporario(tmp_path, monkeypatch):
    """O estado do WhatsApp não pode cair no arquivo de produção."""
    import app as app_module

    monkeypatch.setattr(app_module, "ESPERANDO_ARQUIVO", tmp_path / "esperando.json")
