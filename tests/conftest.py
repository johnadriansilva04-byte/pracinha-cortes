import hashlib
import hmac
import json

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
def busca_sem_rede(monkeypatch):
    """A busca por assunto não pode depender do archive.org responder durante os testes."""
    monkeypatch.setenv("BUSCA_DESLIGADA", "1")


@pytest.fixture(autouse=True)
def cliente_http_limpo(monkeypatch):
    """O lifespan fecha o cliente global; cada teste precisa do seu."""
    import app as app_module

    monkeypatch.setattr(app_module, "_http", httpx.AsyncClient(timeout=15))


@pytest.fixture(autouse=True)
def modulos_em_temporario(tmp_path, monkeypatch):
    """Nenhum teste escreve agenda, presença ou votos no repositório.

    O nome não pode repetir o de fixture de módulo: a de módulo venceria esta.
    """
    import presenca
    import reunioes
    import temporada
    import votos

    monkeypatch.setattr(reunioes, "LOCAL", tmp_path / "reunioes.json")
    monkeypatch.setattr(presenca, "ARQUIVO", tmp_path / "presenca.json")
    for modulo in (temporada, votos):
        if hasattr(modulo, "ARQUIVO"):
            monkeypatch.setattr(modulo, "ARQUIVO", tmp_path / f"{modulo.__name__}.json")


@pytest.fixture(autouse=True)
def fila_em_temporario(tmp_path, monkeypatch):
    """Fila e lista de publicados nunca encostam nos arquivos de produção."""
    import posts

    monkeypatch.setattr(posts, "ARQUIVO", tmp_path / "posts.jsonl")
    monkeypatch.setattr(posts, "PUBLICADOS", tmp_path / "publicados.jsonl")


@pytest.fixture(autouse=True)
def conversa_de_agenda_limpa():
    """Estado do agendamento não vaza de um teste para o outro."""
    import reunioes

    reunioes._ESTADO.clear()
    yield
    reunioes._ESTADO.clear()


@pytest.fixture(autouse=True)
def arquivo_de_estado_temporario(tmp_path, monkeypatch):
    """O estado do WhatsApp não pode cair no arquivo de produção."""
    import app as app_module

    monkeypatch.setattr(app_module, "ESPERANDO_ARQUIVO", tmp_path / "esperando.json")


@pytest.fixture(autouse=True)
def webhook_assinado(monkeypatch):
    """Todo POST de teste em /webhook vai assinado, como a Meta faz de verdade."""
    from starlette.testclient import TestClient

    segredo = "segredo-de-teste-1234567890"
    monkeypatch.setenv("APP_SECRET", segredo)
    original = TestClient.send

    def send_assinado(self, request, *args, **kwargs):
        if "/webhook" in str(request.url) and "x-hub-signature-256" not in request.headers:
            assinatura = "sha256=" + hmac.new(segredo.encode(), request.content, hashlib.sha256).hexdigest()
            request.headers["X-Hub-Signature-256"] = assinatura
        return original(self, request, *args, **kwargs)

    monkeypatch.setattr(TestClient, "send", send_assinado)
