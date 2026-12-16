import asyncio
import json

import httpx
import pytest
from fastapi.testclient import TestClient

import agenda
import alerta
import app as app_module
import banco
import pagamento
import painel as painel_mod
import vendas


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("META_VERIFY_TOKEN", "tok")
    monkeypatch.setenv("IG_ACCESS_TOKEN", "ig-token")
    monkeypatch.setenv("IG_ID", "17841400000000000")
    monkeypatch.setenv("PUBLIC_URL", "https://exemplo.test")
    monkeypatch.delenv("MODEL_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("FALLBACK_REPLY", raising=False)
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_KEY", raising=False)
    monkeypatch.delenv("ALERTA_WEBHOOK", raising=False)
    monkeypatch.setenv("APP_SECRET", "segredo-de-teste-1234567890")
    monkeypatch.setattr(agenda, "ARQUIVO", tmp_path / "agenda.jsonl")
    monkeypatch.setattr(vendas, "LEADS", tmp_path / "leads.jsonl")
    monkeypatch.setattr(pagamento, "COMPRAS", tmp_path / "compras.jsonl")
    monkeypatch.setattr(app_module, "_seen_mids", type(app_module._seen_mids)())
    monkeypatch.setattr(app_module, "_history", {})
    monkeypatch.setattr(app_module, "_rate", {})
    monkeypatch.setattr(app_module, "_recent", {})
    monkeypatch.setattr(app_module, "_muted", {})
    monkeypatch.setattr(app_module, "_esperando_zap", {})
    return TestClient(app_module.app)


@pytest.fixture
def graph_calls(monkeypatch, client):
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json={"message_id": "y"})

    monkeypatch.setattr(app_module, "_http", httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    return calls


def dm_payload(mid="mid.1", text="Oi", **extra):
    return {
        "object": "instagram",
        "entry": [
            {
                "id": "17841400000000000",
                "messaging": [
                    {
                        "sender": {"id": "987654321"},
                        "recipient": {"id": "17841400000000000"},
                        "timestamp": 1700000000,
                        "message": {"mid": mid, "text": text, **extra},
                    }
                ],
            }
        ],
    }


def test_agenda_entrega_na_hora_certa(monkeypatch, tmp_path):
    monkeypatch.setattr(agenda, "ARQUIVO", tmp_path / "agenda.jsonl")
    agenda.agendar("instagram", "1", "follow_up", "oi", 0)
    agenda.agendar("instagram", "1", "pix", "link {link}", 600, dado="https://mp.test/x")

    assert [i["tipo"] for i in agenda.pendentes()] == ["follow_up"]
    item = agenda.pendentes()[0]
    agenda.marcar_feito(item)
    assert agenda.pendentes() == []


def test_agenda_nao_duplica_o_mesmo_lembrete(monkeypatch, tmp_path):
    monkeypatch.setattr(agenda, "ARQUIVO", tmp_path / "agenda.jsonl")
    agenda.agendar("instagram", "1", "follow_up", "primeiro", 0)
    agenda.agendar("instagram", "1", "follow_up", "segundo", 0)
    assert [i["texto"] for i in agenda.pendentes()] == ["segundo"]


def test_agenda_cancela_quando_a_pessoa_compra(monkeypatch, tmp_path):
    monkeypatch.setattr(agenda, "ARQUIVO", tmp_path / "agenda.jsonl")
    agenda.agendar("instagram", "1", "follow_up", "oi", 0)
    agenda.agendar("instagram", "1", "pix", "link", 0)
    agenda.cancelar("instagram", "1")
    assert agenda.pendentes() == []


def test_banco_sem_supabase_grava_no_arquivo(tmp_path, monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    arquivo = tmp_path / "leads.jsonl"
    assert banco.inserir("leads", {"contato": "1"}, arquivo) is False
    assert json.loads(arquivo.read_text().strip())["contato"] == "1"
    assert banco.listar("leads") is None


def test_lead_fica_guardado(client, graph_calls, monkeypatch):
    monkeypatch.setenv("KIT_PRECO_VALOR", "49,99")
    client.post("/webhook", json=dm_payload(mid="mid.lead", text="quanto custa o manual?"))

    leads = [json.loads(l) for l in vendas.LEADS.read_text().splitlines()]
    assert leads and leads[0]["motivo"] == "intencao_compra"
    assert "whatsapp" in leads[0]


def test_oferta_manda_capa_botao_e_pede_whatsapp(client, graph_calls, monkeypatch):
    monkeypatch.setenv("KIT_PRECO_VALOR", "49,99")
    monkeypatch.setenv("MP_ACCESS_TOKEN", "token")
    monkeypatch.setattr(pagamento, "criar_link", lambda plataforma, pessoa: "https://mp.test/pagar")

    client.post("/webhook", json=dm_payload(mid="mid.oferta", text="quanto custa o manual?"))

    corpos = [json.loads(call.content) for call in graph_calls]
    imagem = [c for c in corpos if c["message"].get("attachment", {}).get("type") == "image"]
    botoes = [c for c in corpos if c["message"].get("attachment", {}).get("type") == "template"]
    assert imagem and imagem[0]["message"]["attachment"]["payload"]["url"] == "https://exemplo.test/capa.png"
    assert botoes and botoes[0]["message"]["attachment"]["payload"]["buttons"][0]["url"] == "https://mp.test/pagar"
    assert any(app_module.ZAP_PEDIDO in (c["message"].get("text") or "") for c in corpos)

    assert agenda._ler() == []  # o bot não puxa assunto sozinho


def test_whatsapp_informado_vira_lead(client, graph_calls, monkeypatch):
    monkeypatch.setenv("KIT_PRECO_VALOR", "49,99")
    monkeypatch.setenv("MP_ACCESS_TOKEN", "token")
    monkeypatch.setattr(pagamento, "criar_link", lambda plataforma, pessoa: "https://mp.test/pagar")

    client.post("/webhook", json=dm_payload(mid="mid.1", text="quanto custa o manual?"))
    client.post("/webhook", json=dm_payload(mid="mid.2", text="meu zap é (48) 99999-8888"))

    leads = [json.loads(l) for l in vendas.LEADS.read_text().splitlines()]
    assert any(lead.get("whatsapp") == "48999998888" for lead in leads)
    assert "987654321" not in app_module._esperando_zap


def test_resposta_de_story_e_respondida(client, graph_calls):
    payload = dm_payload(mid="mid.story", text="gostei disso")
    payload["entry"][0]["messaging"][0]["message"]["reply_to"] = {"story": {"url": "https://cdn.test/x.jpg", "id": "1"}}
    client.post("/webhook", json=payload)
    assert len(graph_calls) == 1


def test_menu_do_direct_abre_o_fluxo(client, graph_calls):
    payload = {
        "object": "instagram",
        "entry": [
            {
                "id": "17841400000000000",
                "messaging": [
                    {
                        "sender": {"id": "987654321"},
                        "recipient": {"id": "17841400000000000"},
                        "timestamp": 1700000000,
                        "postback": {"mid": "mid.menu", "payload": "MENU_METODO", "title": "Ver o manual"},
                    }
                ],
            }
        ],
    }
    client.post("/webhook", json=payload)
    assert len(graph_calls) == 1


def test_capa_e_politica_estao_no_ar(client):
    capa = client.get("/capa.png")
    assert capa.status_code == 200 and capa.headers["content-type"] == "image/png"
    politica = client.get("/privacidade")
    assert politica.status_code == 200 and "Política de Privacidade" in politica.text


def test_entrega_manda_anexo_e_oferece_auditoria(client, monkeypatch):
    enviados = []

    async def sem_anexo(platform, sender, url):
        return False

    async def fake_send(account_id, igsid, text):
        enviados.append(text)
        return None

    monkeypatch.setattr(app_module, "enviar_arquivo", sem_anexo)
    monkeypatch.setattr(app_module, "send_dm", fake_send)
    monkeypatch.setenv("MP_WEBHOOK_SECRET", "segredo")
    monkeypatch.setenv("OFFER_AUDITORIA_PRECO", "R$ 497")
    monkeypatch.setattr(
        pagamento,
        "buscar_pagamento",
        lambda pid: {"status": "approved", "external_reference": "instagram:987", "transaction_amount": 49.99},
    )
    import hashlib
    import hmac
    import time

    ts = str(int(time.time()))
    manifesto = f"id:77;request-id:req-1;ts:{ts};"
    v1 = hmac.new(b"segredo", manifesto.encode(), hashlib.sha256).hexdigest()
    cabecalhos = {"x-signature": f"ts={ts},v1={v1}", "x-request-id": "req-1"}

    client.post("/mp/webhook?data.id=77", json={"type": "payment", "data": {"id": "77"}}, headers=cabecalhos)

    assert any("manual analítico" in texto for texto in enviados)
    assert any("R$ 497" in texto for texto in enviados)
    assert agenda.pendentes() == []


def test_painel_sem_iframe_e_com_abas(client):
    html = client.get("/painel?chave=tok").text
    assert "<iframe" not in html
    assert "data-aba=\"laboratorio\"" in html
    assert "pracinha-lab.vercel.app" in html


def test_painel_dados_exige_chave(client):
    assert client.get("/painel/dados").status_code == 403
    assert client.get("/painel/dados?chave=tok&tipo=resumo").status_code == 200
    assert client.get("/painel/dados?chave=tok&tipo=conversas").status_code == 200


def test_pausar_e_retomar_o_bot(client, graph_calls, monkeypatch, tmp_path):
    monkeypatch.setattr(painel_mod, "ESTADO", tmp_path / "estado.json")
    assert client.post("/painel/pausar?chave=tok").json() == {"pausado": True}

    client.post("/webhook", json=dm_payload(mid="mid.pausa", text="oi, tudo bem?"))
    assert graph_calls == []

    assert client.post("/painel/pausar?chave=tok").json() == {"pausado": False}
    client.post("/webhook", json=dm_payload(mid="mid.volta", text="oi, tudo bem?"))
    assert len(graph_calls) == 1


def test_login_por_senha_abre_o_painel(client):
    assert "senha" in client.get("/painel").text
    errado = client.post("/entrar", data={"senha": "chute"})
    assert "Senha errada" in errado.text
    certo = client.post("/entrar", data={"senha": "tok"})
    assert certo.status_code == 200 and "data-aba" in certo.text


def test_sair_fecha_o_painel(client):
    client.post("/entrar", data={"senha": "tok"})
    client.get("/sair")
    assert "senha" in client.get("/painel").text


def test_responder_na_mao_manda_pelo_direct(client, monkeypatch):
    enviados = []

    async def fake_send(account_id, igsid, texto):
        enviados.append((igsid, texto))
        return httpx.Response(200, json={"message_id": "z"})

    async def contato(pessoa):
        return {"contato": "555", "plataforma": "instagram"}

    leads = []

    monkeypatch.setattr(app_module, "send_dm", fake_send)
    monkeypatch.setattr(painel_mod, "contato_de", contato)
    monkeypatch.setattr(app_module.vendas, "registrar_lead", lambda *a, **k: leads.append(a))

    resposta = client.post(
        "/painel/responder?chave=tok", json={"pessoa": "abc", "texto": "oi, aqui é o Dr. John"}
    )
    assert resposta.json() == {"ok": True}
    assert enviados == [("555", "oi, aqui é o Dr. John")]
    assert leads and leads[0][3] == "atendido"


def test_responder_em_conversa_sem_contato_avisa(client, monkeypatch):
    async def contato(pessoa):
        return None

    monkeypatch.setattr(painel_mod, "contato_de", contato)
    resposta = client.post("/painel/responder?chave=tok", json={"pessoa": "abc", "texto": "oi"})
    assert resposta.json()["ok"] is False
    assert "contato" in resposta.json()["erro"]


def test_responder_exige_autorizacao(client):
    assert client.post("/painel/responder", json={"pessoa": "abc", "texto": "oi"}).status_code == 403


def test_estado_do_whatsapp_sobrevive_ao_reinicio(client, monkeypatch, tmp_path):
    monkeypatch.setattr(app_module, "ESPERANDO_ARQUIVO", tmp_path / "esperando.json")
    app_module._esperar_zap("987", "instagram")

    monkeypatch.setattr(app_module, "_esperando_zap", {})
    assert app_module._ler_zap() == {"987": "instagram"}

    app_module._esperando_zap.update(app_module._ler_zap())
    app_module._parar_de_esperar("987")
    assert app_module._ler_zap() == {}


def test_intencao_de_compra_proibe_curso_gratis(client, monkeypatch):
    capturado = {}

    async def fake_reply(texto, channel="instagram", history=None, recent=None, extra=""):
        capturado["extra"] = extra
        return "O manual sai por R$ 49,99."

    monkeypatch.setattr(app_module, "generate_reply", fake_reply)
    monkeypatch.setenv("KIT_PRECO_VALOR", "49,99")
    client.post("/webhook", json=dm_payload(mid="mid.regra", text="quero saber do manual"))

    assert "curso grátis" in capturado["extra"]
    assert "R$ 49,99" in capturado["extra"]


def test_pedido_do_manual_nao_abre_o_curso_gratis(client, monkeypatch):
    fluxos = []

    async def fake_abrir(platform, sender, fluxo):
        fluxos.append(fluxo)

    async def fake_reply(texto, channel="instagram", history=None, recent=None, extra=""):
        return "O manual sai por R$ 49,99."

    monkeypatch.setattr(app_module, "_abrir_fluxo", fake_abrir)
    monkeypatch.setattr(app_module, "generate_reply", fake_reply)
    client.post("/webhook", json=dm_payload(mid="mid.manual", text="quero saber do manual"))

    assert fluxos == []


def test_comentario_quero_ainda_recebe_o_curso(client, monkeypatch):
    respondidos = []

    async def fake_reply_comment(comment_id, texto):
        respondidos.append(texto)

    async def fake_private(comment_id, texto):
        respondidos.append(texto)

    monkeypatch.setattr(app_module, "reply_to_comment", fake_reply_comment)
    monkeypatch.setattr(app_module, "send_private_reply", fake_private)
    payload = {
        "object": "instagram",
        "entry": [
            {
                "id": "17841400000000000",
                "changes": [{"field": "comments", "value": {"id": "c9", "text": "quero"}}],
            }
        ],
    }
    assert client.post("/webhook", json=payload).status_code == 200

    assert respondidos and "curso" in respondidos[0].lower()


def test_falha_inesperada_avisa_no_whatsapp(monkeypatch):
    avisos = []

    async def fake_mandar(titulo, detalhe="", chave="geral", dica=""):
        avisos.append((titulo, detalhe))
        return True

    async def explode(*args, **kwargs):
        raise RuntimeError("supabase fora do ar")

    monkeypatch.setattr(alerta, "mandar", fake_mandar)
    monkeypatch.setattr(app_module.painel, "resumo", explode)

    monkeypatch.setenv("META_VERIFY_TOKEN", "tok")
    cliente = TestClient(app_module.app, raise_server_exceptions=False)
    resposta = cliente.get("/painel/dados?chave=tok")
    assert resposta.status_code == 500
    assert avisos and "supabase fora do ar" in avisos[0][1]


def test_botao_de_testar_aviso(client, monkeypatch):
    async def fake_mandar(titulo, detalhe="", chave="geral", dica=""):
        return True

    monkeypatch.setattr(alerta, "mandar", fake_mandar)
    assert client.post("/painel/testar-alerta?chave=tok").json() == {"ok": True}
    assert client.post("/painel/testar-alerta").status_code == 403


def test_aviso_chama_o_dono_de_doutor_e_explica_o_erro():
    texto = alerta._texto(
        "A Meta recusou um recado meu no direct.",
        "contato 123: 400 outside of allowed window",
        "Costuma ser token vencido.",
    )
    assert texto.startswith("Doutor, aqui é o Pracinha.")
    assert "400 outside of allowed window" in texto
    assert texto.rstrip().endswith("Costuma ser token vencido.")


def test_pedido_de_falar_com_o_doutor_avisa_no_whatsapp(client, monkeypatch):
    avisos = []

    async def fake_mandar(titulo, detalhe="", chave="geral", dica=""):
        avisos.append({"titulo": titulo, "detalhe": detalhe, "dica": dica})
        return True

    async def fake_send(platform, sender, texto, botoes, postback=False):
        return None

    async def fake_perfil(platform, sender):
        return "Maria Silva (@maria.silva)"

    async def fake_dm(account_id, igsid, texto):
        return httpx.Response(200, json={"message_id": "z"})

    async def fake_lead(*a, **k):
        return None

    monkeypatch.setattr(alerta, "mandar", fake_mandar)
    monkeypatch.setattr(app_module, "_perfil", fake_perfil)
    monkeypatch.setattr(app_module, "send_botao", fake_send)
    monkeypatch.setattr(app_module, "send_dm", fake_dm)
    monkeypatch.setattr(app_module, "avisar_lead", fake_lead)

    payload = {
        "object": "instagram",
        "entry": [
            {
                "id": "17841400000000000",
                "messaging": [
                    {
                        "sender": {"id": "987654321"},
                        "recipient": {"id": "17841400000000000"},
                        "timestamp": 1,
                        "message": {"mid": "mid.doutor", "text": "quero falar com o Dr. John"},
                    }
                ],
            }
        ],
    }
    assert client.post("/webhook", json=payload).status_code == 200
    for mid, texto in (
        ("mid.doutor2", "1"),
        ("mid.doutor3", "Maria Silva"),
        ("mid.doutor4", "48 99880000"),
        ("mid.doutor5", "Conversar sobre o Método Pracinha"),
    ):
        assert client.post("/webhook", json=dm_payload(mid=mid, text=texto)).status_code == 200

    assert avisos
    aviso = avisos[0]
    assert aviso["titulo"].startswith("NOVO AGENDAMENTO")
    assert "Maria Silva" in aviso["detalhe"]


def test_whatsapp_deixado_chega_com_o_numero(client, monkeypatch):
    avisos = []

    async def fake_mandar(titulo, detalhe="", chave="geral", dica=""):
        avisos.append(detalhe)
        return True

    async def fake_send(platform, sender, texto, botoes, postback=False):
        return None

    async def fake_perfil(platform, sender):
        return "João"

    monkeypatch.setattr(alerta, "mandar", fake_mandar)
    monkeypatch.setattr(app_module, "_perfil", fake_perfil)
    monkeypatch.setattr(app_module, "send_botao", fake_send)
    app_module._esperar_zap("555000111", "instagram")

    payload = {
        "object": "instagram",
        "entry": [
            {
                "id": "17841400000000000",
                "messaging": [
                    {
                        "sender": {"id": "555000111"},
                        "recipient": {"id": "17841400000000000"},
                        "timestamp": 2,
                        "message": {"mid": "mid.zap", "text": "48 99999-8888"},
                    }
                ],
            }
        ],
    }
    assert client.post("/webhook", json=payload).status_code == 200

    assert avisos and "48999998888" in avisos[0]
    assert "deixou o WhatsApp" in avisos[0]


def test_fila_do_painel_respeita_ordem_de_chegada(monkeypatch):
    linhas = [
        {"contato": "111", "plataforma": "instagram", "motivo": "quer_falar", "texto": "quero falar", "quando": "2026-12-15T10:00:00+00:00"},
        {"contato": "222", "plataforma": "instagram", "motivo": "quer_falar", "texto": "", "quando": "2026-12-15T09:00:00+00:00"},
        {"contato": "333", "plataforma": "messenger", "motivo": "quer_falar", "texto": "", "quando": "2026-12-15T08:00:00+00:00"},
        {"contato": "333", "plataforma": "messenger", "motivo": "atendido", "texto": "", "quando": "2026-12-15T08:30:00+00:00"},
    ]

    async def fake_linhas(tabela, params):
        return linhas if tabela == "leads" else []

    monkeypatch.setattr(painel_mod, "_linhas", fake_linhas)

    fila = asyncio.run(painel_mod.fila_de_gente())
    assert [item["contato"] for item in fila] == ["222", "111"]
    assert [item["posicao"] for item in fila] == [1, 2]


def test_marcar_atendido_tira_da_fila(client, monkeypatch):
    marcados = []

    async def contato(pessoa):
        return {"contato": "777", "plataforma": "instagram"}

    monkeypatch.setattr(painel_mod, "contato_de", contato)
    monkeypatch.setattr(app_module.vendas, "registrar_lead", lambda *a, **k: marcados.append(a))

    assert client.post("/painel/atender?chave=tok", json={"pessoa": "abc"}).json() == {"ok": True}
    assert marcados[0][3] == "atendido"
    assert client.post("/painel/atender", json={"pessoa": "abc"}).status_code == 403


def test_pedido_de_gente_nao_vira_oferta_de_venda(client, monkeypatch):
    enviados = []

    async def fake_send(account_id, igsid, texto):
        enviados.append(texto)
        return httpx.Response(200, json={"message_id": "z"})

    async def fake_reply(*a, **k):
        return "Já avisei o Dr. John, companheiro."

    async def fake_lead(*a, **k):
        return None

    async def fake_mandar(*a, **k):
        return True

    monkeypatch.setattr(app_module, "send_dm", fake_send)
    monkeypatch.setattr(app_module, "generate_reply", fake_reply)
    monkeypatch.setattr(app_module, "avisar_lead", fake_lead)
    monkeypatch.setattr(alerta, "mandar", fake_mandar)
    monkeypatch.setattr(app_module.pagamento, "configurado", lambda: True)

    client.post("/webhook", json=dm_payload(mid="mid.gente", text="quero falar com o Dr. John"))

    assert enviados and all("R$" not in t for t in enviados)


def test_pedido_de_gente_responde_sem_pitch_do_manual(client, monkeypatch):
    enviados = []

    async def fake_send(account_id, igsid, texto):
        enviados.append(texto)
        return httpx.Response(200, json={"message_id": "z"})

    async def fake_lead(*a, **k):
        return None

    monkeypatch.setattr(app_module, "send_dm", fake_send)
    monkeypatch.setattr(app_module, "avisar_lead", fake_lead)
    monkeypatch.setattr(app_module.pagamento, "configurado", lambda: True)

    client.post("/webhook", json=dm_payload(mid="mid.gente2", text="quero falar com o Dr. John"))

    assert enviados and "horários livres" in enviados[0]
    assert "R$" not in enviados[0] and "manual" not in enviados[0].lower()


def test_painel_tem_card_para_ver_os_outros(client):
    html = client.get("/painel?chave=tok").text
    assert 'data-aba="mais"' in html
    assert "Ver os outros" in html
    assert 'href="#mais"' in html
