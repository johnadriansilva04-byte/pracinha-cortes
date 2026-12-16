import hashlib
import hmac
import time
import json

import pytest
from fastapi.testclient import TestClient

import app as app_module
import pagamento


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("META_VERIFY_TOKEN", "tok")
    monkeypatch.setenv("IG_ID", "17841400000000000")
    monkeypatch.setenv("MP_WEBHOOK_SECRET", "segredo-de-teste")
    monkeypatch.setenv("PUBLIC_URL", "https://exemplo.test")
    monkeypatch.setattr(pagamento, "COMPRAS", tmp_path / "compras.jsonl")
    monkeypatch.setattr(app_module, "_seen_mids", type(app_module._seen_mids)())
    monkeypatch.setattr(app_module, "_history", {})
    monkeypatch.setattr(app_module, "_rate", {})
    monkeypatch.setattr(app_module, "_recent", {})
    monkeypatch.setattr(app_module, "_muted", {})

    async def sem_anexo(platform, sender, url):
        return False

    monkeypatch.setattr(app_module, "enviar_arquivo", sem_anexo)
    return TestClient(app_module.app)


def assinar(data_id: str, request_id: str = "req-1", segredo: str = "segredo-de-teste", ts: str | None = None) -> dict:
    ts = ts or str(int(time.time()))
    manifesto = f"id:{data_id};request-id:{request_id};ts:{ts};"
    v1 = hmac.new(segredo.encode(), manifesto.encode(), hashlib.sha256).hexdigest()
    return {"x-signature": f"ts={ts},v1={v1}", "x-request-id": request_id}


def test_assinatura_valida_aceita_hmac_correto(monkeypatch):
    monkeypatch.setenv("MP_WEBHOOK_SECRET", "segredo-de-teste")
    assert pagamento.assinatura_valida(assinar("123"), "123")


def test_assinatura_recusa_sem_segredo(monkeypatch):
    monkeypatch.delenv("MP_WEBHOOK_SECRET", raising=False)
    assert not pagamento.assinatura_valida(assinar("123"), "123")


def test_assinatura_recusa_hmac_errado(monkeypatch):
    monkeypatch.setenv("MP_WEBHOOK_SECRET", "segredo-de-teste")
    cabecalhos = assinar("123", segredo="outro")
    assert not pagamento.assinatura_valida(cabecalhos, "123")


def test_token_de_entrega_so_vale_para_a_propria_referencia(monkeypatch):
    monkeypatch.setenv("MP_WEBHOOK_SECRET", "segredo-de-teste")
    token = pagamento.token_entrega("instagram:123")
    assert pagamento.token_confere("instagram:123", token)
    assert not pagamento.token_confere("instagram:999", token)


def test_compra_repetida_e_detectada(tmp_path, monkeypatch):
    monkeypatch.setattr(pagamento, "COMPRAS", tmp_path / "compras.jsonl")
    pagamento.registrar_compra("instagram:1", "pay-1", 47.0)
    assert pagamento.ja_processado("pay-1")
    assert not pagamento.ja_processado("pay-2")


def test_webhook_sem_assinatura_e_recusado(client):
    resposta = client.post("/mp/webhook", json={"type": "payment", "data": {"id": "1"}})
    assert resposta.status_code == 401


def test_webhook_aprovado_entrega_o_kit(client, monkeypatch):
    enviados = []

    async def fake_send(account_id, igsid, text):
        enviados.append((igsid, text))
        return None

    monkeypatch.setattr(app_module, "send_dm", fake_send)
    monkeypatch.setattr(
        pagamento,
        "buscar_pagamento",
        lambda pid: {"status": "approved", "external_reference": "instagram:987", "transaction_amount": 47.0},
    )
    resposta = client.post(
        "/mp/webhook?data.id=1",
        json={"type": "payment", "data": {"id": "1"}},
        headers=assinar("1"),
    )
    assert resposta.status_code == 200
    assert resposta.json()["entregue"] is True
    assert enviados and "manual analítico" in enviados[0][1]
    assert pagamento.ja_processado("1")


def test_webhook_nao_entrega_duas_vezes(client, monkeypatch):
    enviados = []

    async def fake_send(account_id, igsid, text):
        enviados.append(text)
        return None

    monkeypatch.setattr(app_module, "send_dm", fake_send)
    monkeypatch.setattr(
        pagamento,
        "buscar_pagamento",
        lambda pid: {"status": "approved", "external_reference": "instagram:987", "transaction_amount": 47.0},
    )
    for _ in range(2):
        client.post("/mp/webhook?data.id=1", json={"type": "payment", "data": {"id": "1"}}, headers=assinar("1"))
    assert len(enviados) == 1


def test_pagamento_pendente_nao_entrega(client, monkeypatch):
    enviados = []

    async def fake_send(account_id, igsid, text):
        enviados.append(text)
        return None

    monkeypatch.setattr(app_module, "send_dm", fake_send)
    monkeypatch.setattr(pagamento, "buscar_pagamento", lambda pid: {"status": "pending"})
    resposta = client.post(
        "/mp/webhook?data.id=2", json={"type": "payment", "data": {"id": "2"}}, headers=assinar("2")
    )
    assert resposta.json()["status"] == "pending"
    assert not enviados


def test_entrega_do_pdf_exige_token_valido(client, monkeypatch):
    monkeypatch.setattr(pagamento, "link_do_kit", lambda *a, **k: "https://projeto.supabase.co/storage/v1/object/sign/docs/manual.pdf?token=abc")
    token = pagamento.token_entrega("instagram:987")
    ok = client.get(f"/metodo/{token}", params={"ref": "instagram:987"}, follow_redirects=False)
    assert ok.status_code == 302
    assert ok.headers["location"].startswith("https://projeto.supabase.co/storage/v1/object/sign/")
    antigo = client.get(f"/kit/{token}", params={"ref": "instagram:987"}, follow_redirects=False)
    assert antigo.status_code == 302
    ruim = client.get(f"/metodo/{token}", params={"ref": "instagram:000"}, follow_redirects=False)
    assert ruim.status_code == 403


def test_sem_supabase_o_manual_nao_some_sem_aviso(client, monkeypatch):
    monkeypatch.setattr(pagamento, "link_do_kit", lambda *a, **k: None)
    token = pagamento.token_entrega("instagram:987")
    resposta = client.get(f"/metodo/{token}", params={"ref": "instagram:987"}, follow_redirects=False)
    assert resposta.status_code in (200, 503)


def test_link_do_kit_assina_no_supabase(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://projeto.supabase.co")
    monkeypatch.setenv("SUPABASE_KEY", "chave")
    pedidos = []

    class Resposta:
        status_code = 200

        @staticmethod
        def json():
            return {"signedURL": "/object/sign/docs/manual.pdf?token=xyz"}

    def fake_post(url, **kwargs):
        pedidos.append((url, kwargs))
        return Resposta()

    monkeypatch.setattr(pagamento.httpx, "post", fake_post)

    link = pagamento.link_do_kit(120)
    assert link == "https://projeto.supabase.co/storage/v1/object/sign/docs/manual.pdf?token=xyz"
    assert pedidos[0][0].endswith("/storage/v1/object/sign/docs/metodo-pracinha-manual-analitico.pdf")
    assert pedidos[0][1]["json"] == {"expiresIn": 120}


def test_link_do_kit_sem_supabase_devolve_nada(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_KEY", raising=False)
    assert pagamento.link_do_kit() is None


@pytest.mark.parametrize("bruto,esperado", [("49.99", 49.99), ("49,99", 49.99), ("R$ 49,99", 49.99), ("1.299,90", 1299.9), ("", 49.99)])
def test_preco_aceita_virgula_e_ponto(monkeypatch, bruto, esperado):
    monkeypatch.setenv("KIT_PRECO_VALOR", bruto)
    assert pagamento.preco() == pytest.approx(esperado)


def test_assinatura_velha_demais_e_recusada(monkeypatch):
    monkeypatch.setenv("MP_WEBHOOK_SECRET", "segredo-de-teste")
    antiga = str(int(time.time()) - 3600)
    assert not pagamento.assinatura_valida(assinar("123", ts=antiga), "123")


def test_sem_segredo_de_entrega_nao_sai_link(monkeypatch):
    for nome in ("KIT_SEGREDO", "MP_WEBHOOK_SECRET", "APP_SECRET", "PAINEL_SENHA"):
        monkeypatch.delenv(nome, raising=False)
    assert pagamento.link_entrega("instagram:987") == ""
    assert not pagamento.token_confere("instagram:987", "9999999999.abc")
