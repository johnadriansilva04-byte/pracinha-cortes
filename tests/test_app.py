import asyncio
import json

import httpx
import pytest
from fastapi.testclient import TestClient

import app as app_module
import brain


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("META_VERIFY_TOKEN", "tok")
    monkeypatch.setenv("IG_ACCESS_TOKEN", "ig-token")
    monkeypatch.setenv("IG_ID", "17841400000000000")
    monkeypatch.delenv("MODEL_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("FALLBACK_REPLY", raising=False)
    monkeypatch.setenv("APP_SECRET", "segredo-de-teste-1234567890")
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_KEY", raising=False)
    monkeypatch.setattr(app_module, "_seen_mids", type(app_module._seen_mids)())
    monkeypatch.setattr(app_module, "_history", {})
    monkeypatch.setattr(app_module, "_rate", {})
    monkeypatch.setattr(app_module, "_recent", {})
    monkeypatch.setattr(app_module, "_muted", {})
    return TestClient(app_module.app)


@pytest.fixture
def graph_calls(monkeypatch, client):
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json={"recipient_id": "x", "message_id": "y"})

    monkeypatch.setattr(app_module, "_http", httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    return calls


def dm_payload(mid="mid.1", text="Oi, voces entregam hoje?", **message_extra):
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
                        "message": {"mid": mid, "text": text, **message_extra},
                    }
                ],
            }
        ],
    }


def test_verify_accepts_matching_token(client):
    r = client.get("/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "tok", "hub.challenge": "42"})
    assert r.status_code == 200
    assert r.text == "42"


def test_verify_rejects_wrong_token(client):
    r = client.get("/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "nope", "hub.challenge": "42"})
    assert r.status_code == 403


def test_dm_gets_answered(client, graph_calls):
    assert client.post("/webhook", json=dm_payload()).status_code == 200

    assert len(graph_calls) == 1
    sent = graph_calls[0]
    assert str(sent.url) == "https://graph.facebook.com/v27.0/17841400000000000/messages"
    assert sent.headers["authorization"] == "Bearer ig-token"
    body = json.loads(sent.content)
    assert body["recipient"] == {"id": "987654321"}
    assert body["message"]["text"] in brain.FALLBACKS["instagram"]


def test_echo_of_our_own_message_is_ignored(client, graph_calls):
    assert client.post("/webhook", json=dm_payload(mid="mid.echo", is_echo=True)).status_code == 200
    assert graph_calls == []


def test_duplicate_delivery_is_answered_once(client, graph_calls):
    for _ in range(3):
        assert client.post("/webhook", json=dm_payload(mid="mid.same")).status_code == 200
    assert len(graph_calls) == 1


def test_media_only_message_is_ignored(client, graph_calls):
    payload = dm_payload(mid="mid.media")
    payload["entry"][0]["messaging"][0]["message"].pop("text")
    payload["entry"][0]["messaging"][0]["message"]["attachments"] = [{"type": "image"}]
    assert client.post("/webhook", json=payload).status_code == 200
    assert graph_calls == []


def test_comment_gets_replied(client, graph_calls):
    payload = {
        "object": "instagram",
        "entry": [{"id": "17841400000000000", "changes": [{"field": "comments", "value": {"id": "c-99", "text": "quanto custa?"}}]}],
    }
    assert client.post("/webhook", json=payload).status_code == 200

    assert len(graph_calls) == 1
    sent = graph_calls[0]
    assert str(sent.url) == "https://graph.facebook.com/v27.0/c-99/replies"
    assert sent.content.decode().startswith("message=")


def test_oauth_callback_stores_token(client, graph_calls, monkeypatch, tmp_path):
    monkeypatch.setenv("APP_ID", "app-id")
    monkeypatch.setenv("APP_SECRET", "app-secret")
    token_file = tmp_path / ".token"
    monkeypatch.setenv("TOKEN_FILE", str(token_file))

    def handler(request):
        return httpx.Response(200, json={"access_token": "tok-from-meta"})

    monkeypatch.setattr(app_module, "_http", httpx.AsyncClient(transport=httpx.MockTransport(handler)))

    monkeypatch.setenv("OAUTH_STATE", "state-do-doutor")
    r = client.get("/auth/callback", params={"code": "abc", "state": "state-do-doutor"})
    assert r.status_code == 200
    assert token_file.read_text() == "tok-from-meta"


def test_oauth_callback_sem_sessao_e_sem_state_e_recusado(client, monkeypatch):
    monkeypatch.delenv("OAUTH_STATE", raising=False)
    assert client.get("/auth/callback", params={"code": "abc"}).status_code == 403


def test_oauth_callback_without_code_fails(client, monkeypatch):
    monkeypatch.setenv("OAUTH_STATE", "state-do-doutor")
    assert client.get("/auth/callback", params={"state": "state-do-doutor"}).status_code == 400


def test_generate_reply_falls_back_without_key(monkeypatch):
    monkeypatch.delenv("MODEL_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("FALLBACK_REPLY", raising=False)
    monkeypatch.setattr(brain, "_client", lambda: None)
    assert asyncio.run(brain.generate_reply("oi", channel="instagram")) in brain.FALLBACKS["instagram"]


def test_generate_reply_uses_custom_fallback(monkeypatch):
    monkeypatch.setattr(brain, "_client", lambda: None)
    monkeypatch.setenv("FALLBACK_REPLY", "Aqui é o Pracinha")
    respostas = {asyncio.run(brain.generate_reply("oi")) for _ in range(40)}
    assert "Aqui é o Pracinha" in respostas
    assert len(respostas) > 1


def messenger_payload(mid="m.1", text="Oi, tudo bem?"):
    return {
        "object": "page",
        "entry": [
            {
                "id": "PAGE-ID",
                "messaging": [
                    {
                        "sender": {"id": "555"},
                        "recipient": {"id": "PAGE-ID"},
                        "message": {"mid": mid, "text": text},
                    }
                ],
            }
        ],
    }


def test_messenger_dm_gets_answered(client, graph_calls, monkeypatch):
    monkeypatch.setenv("PAGE_ACCESS_TOKEN", "page-token")
    assert client.post("/webhook", json=messenger_payload()).status_code == 200

    assert len(graph_calls) == 1
    sent = graph_calls[0]
    assert str(sent.url) == "https://graph.facebook.com/v27.0/PAGE-ID/messages"
    assert sent.headers["authorization"] == "Bearer page-token"
    assert json.loads(sent.content)["recipient"] == {"id": "555"}


def test_messenger_echo_is_ignored(client, graph_calls, monkeypatch):
    monkeypatch.setenv("PAGE_ACCESS_TOKEN", "page-token")
    payload = messenger_payload(mid="m.echo")
    payload["entry"][0]["messaging"][0]["message"]["is_echo"] = True
    assert client.post("/webhook", json=payload).status_code == 200
    assert graph_calls == []


def fake_brain(monkeypatch, replies):
    """Troca o modelo por respostas prontas; o resto do webhook roda de verdade."""
    calls = iter(replies)

    async def generate_reply(text, channel="instagram", history=None, recent=None, extra=""):
        fake_brain.ultimo_extra = extra
        return next(calls, replies[-1])

    monkeypatch.setattr(app_module, "generate_reply", generate_reply)


def test_repeated_reply_is_not_sent_twice(client, graph_calls, monkeypatch):
    fake_brain(monkeypatch, ["mesma frase", "mesma frase"])
    for mid in ("mid.a", "mid.b"):
        assert client.post("/webhook", json=dm_payload(mid=mid, text=f"msg {mid}")).status_code == 200
    assert len(graph_calls) == 1


def test_rate_limit_stops_answering(client, graph_calls, monkeypatch):
    fake_brain(monkeypatch, [f"resposta {i}" for i in range(app_module.MAX_PER_MINUTE + 2)])
    for i in range(app_module.MAX_PER_MINUTE + 2):
        client.post("/webhook", json=dm_payload(mid=f"mid.{i}", text=f"oi {i}"))
    assert len(graph_calls) == app_module.MAX_PER_MINUTE


def test_stop_word_mutes_the_sender(client, graph_calls):
    assert client.post("/webhook", json=dm_payload(mid="mid.pare", text="pare")).status_code == 200
    assert len(graph_calls) == 1
    assert "Não te escrevo mais" in json.loads(graph_calls[0].content)["message"]["text"]

    assert client.post("/webhook", json=dm_payload(mid="mid.depois", text="oi de novo")).status_code == 200
    assert len(graph_calls) == 1


def test_pergunta_de_preco_recebe_orientacao_de_venda(client, graph_calls, monkeypatch):
    fake_brain(monkeypatch, ["O Dr. John passa os valores."])
    client.post("/webhook", json=dm_payload(mid="mid.preco", text="quanto custa o kit?"))
    assert len(graph_calls) == 1
    assert "quer comprar" in fake_brain.ultimo_extra
    assert "Manual analítico" in fake_brain.ultimo_extra


def test_botao_manda_template_com_url(client, monkeypatch):
    monkeypatch.setenv("IG_ACCESS_TOKEN", "ig-token")
    chamadas = []

    def handler(request: httpx.Request) -> httpx.Response:
        chamadas.append(request)
        return httpx.Response(200, json={"message_id": "1"})

    monkeypatch.setattr(app_module, "_http", httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    asyncio.run(app_module.send_botao("instagram", "987", "Curso grátis do governo", [("Curso grátis", "https://x.test/curso")]))

    payload = json.loads(chamadas[0].content)["message"]["attachment"]["payload"]
    assert payload["template_type"] == "button"
    assert payload["buttons"] == [{"type": "web_url", "url": "https://x.test/curso", "title": "Curso grátis"}]


def test_botao_cai_para_texto_quando_o_canal_recusa(client, monkeypatch):
    monkeypatch.setenv("IG_ACCESS_TOKEN", "ig-token")
    chamadas = []

    def handler(request: httpx.Request) -> httpx.Response:
        chamadas.append(request)
        if "attachment" in json.loads(request.content).get("message", {}):
            return httpx.Response(400, json={"error": "template nao suportado"})
        return httpx.Response(200, json={"message_id": "2"})

    monkeypatch.setattr(app_module, "_http", httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    asyncio.run(app_module.send_botao("instagram", "987", "Olha o link", [("Abrir", "https://x.test/kit")]))

    assert len(chamadas) == 2
    assert json.loads(chamadas[1].content)["message"]["text"] == "Olha o link https://x.test/kit"


def test_titulo_do_botao_e_cortado_em_vinte_caracteres(client, monkeypatch):
    monkeypatch.setenv("IG_ACCESS_TOKEN", "ig-token")
    chamadas = []

    def handler(request: httpx.Request) -> httpx.Response:
        chamadas.append(request)
        return httpx.Response(200, json={"message_id": "3"})

    monkeypatch.setattr(app_module, "_http", httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    asyncio.run(app_module.send_botao("instagram", "987", "t", [("Um titulo absurdamente comprido", "https://x.test/a")]))
    assert json.loads(chamadas[0].content)["message"]["attachment"]["payload"]["buttons"][0]["title"] == "Um titulo absurdamen"


def test_pesquisa_online_exige_chave(client, monkeypatch, tmp_path):
    monkeypatch.setenv("META_VERIFY_TOKEN", "tok")
    monkeypatch.setattr(app_module.pesquisa, "REGISTRO", tmp_path / "pesquisa.jsonl")
    assert "senha" in client.get("/pesquisa").text
    assert client.get("/pesquisa", params={"chave": "errada"}).status_code == 403
    ok = client.get("/pesquisa", params={"chave": "tok"})
    assert ok.status_code == 200
    assert "Termômetro do cidadão" in ok.text


def test_comentario_com_brio_responde_e_chama_no_direct(client, monkeypatch):
    chamadas = []

    def handler(request: httpx.Request) -> httpx.Response:
        chamadas.append(request)
        return httpx.Response(200, json={"id": "x"})

    monkeypatch.setattr(app_module, "_http", httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    payload = {
        "object": "instagram",
        "entry": [
            {
                "id": "17841400000000000",
                "changes": [{"field": "comments", "value": {"id": "c1", "text": "BRIO TANTO FAZ"}}],
            }
        ],
    }
    assert client.post("/webhook", json=payload).status_code == 200

    def corpo_json(request):
        try:
            return json.loads(request.content)
        except json.JSONDecodeError:
            return {}

    publicos = [c for c in chamadas if c.url.path.endswith("/replies")]
    privados = [c for c in chamadas if corpo_json(c).get("recipient", {}).get("comment_id") == "c1"]
    assert publicos and "brio" in publicos[0].content.decode().lower()
    assert privados, "o comentario tem que virar conversa no direct"


def test_verificacao_aceita_barra_no_fim_e_espaco_no_token(client, monkeypatch):
    monkeypatch.setenv("META_VERIFY_TOKEN", "tok")
    params = {"hub.mode": "subscribe", "hub.challenge": "123", "hub.verify_token": " tok "}
    assert client.get("/webhook", params=params).text == "123"
    assert client.get("/webhook/", params=params).text == "123"


def test_webhook_recusa_quem_nao_tem_a_assinatura_da_meta(client, graph_calls, monkeypatch):
    import hashlib
    import hmac
    import json as jsonlib

    monkeypatch.setenv("APP_SECRET", "segredo-do-app")
    corpo = jsonlib.dumps(dm_payload()).encode()

    assert client.post("/webhook", content=corpo).status_code == 403
    assert graph_calls == []

    ruim = "sha256=" + hmac.new(b"outro", corpo, hashlib.sha256).hexdigest()
    assert client.post("/webhook", content=corpo, headers={"X-Hub-Signature-256": ruim}).status_code == 403

    bom = "sha256=" + hmac.new(b"segredo-do-app", corpo, hashlib.sha256).hexdigest()
    assert client.post("/webhook", content=corpo, headers={"X-Hub-Signature-256": bom}).status_code == 200
    assert len(graph_calls) == 1


def test_painel_exige_chave(client):
    assert "senha" in client.get("/painel").text
    assert client.get("/painel?chave=errada").status_code == 403
    resposta = client.get("/painel?chave=tok")
    assert resposta.status_code == 200
    assert "Painel do Pracinha" in resposta.text
    assert "pracinha-lab.vercel.app" in resposta.text


def test_tique_posts_fecha_quando_nao_tem_segredo(client, monkeypatch):
    for nome in ("POSTS_SEGREDO", "PAINEL_SENHA", "ADMIN_KEY", "META_VERIFY_TOKEN"):
        monkeypatch.delenv(nome, raising=False)
    resposta = client.get("/tique/posts")
    assert resposta.status_code == 503


def test_tique_posts_recusa_chave_errada(client, monkeypatch):
    monkeypatch.setenv("POSTS_SEGREDO", "s" * 24)
    assert client.get("/tique/posts?chave=errada").status_code == 403


def test_tique_posts_aceita_a_chave_no_cabecalho(client, monkeypatch):
    monkeypatch.setenv("POSTS_SEGREDO", "s" * 24)
    resposta = client.get("/tique/posts", headers={"X-Posts-Chave": "s" * 24})
    assert resposta.status_code == 200


def test_tique_posts_usa_a_senha_do_painel_quando_nao_tem_chave_propria(client, monkeypatch):
    monkeypatch.delenv("POSTS_SEGREDO", raising=False)
    monkeypatch.setenv("PAINEL_SENHA", "senha-do-painel-1234")
    resposta = client.get("/tique/posts", headers={"X-Posts-Chave": "senha-do-painel-1234"})
    assert resposta.status_code == 200


def test_o_relogio_do_github_manda_a_chave_do_tique():
    from pathlib import Path

    fluxo = Path(".github/workflows/despertar.yml").read_text()
    assert "X-Posts-Chave" in fluxo
    assert "secrets.POSTS_SEGREDO" in fluxo


def test_webhook_recusa_corpo_sem_assinatura(client, monkeypatch):
    monkeypatch.setenv("APP_SECRET", "a" * 40)
    resposta = client.post("/webhook", json={"entry": []},
                           headers={"X-Hub-Signature-256": "sha256=assinatura-errada"})
    assert resposta.status_code == 403


def test_webhook_fecha_quando_falta_app_secret(client, monkeypatch):
    monkeypatch.delenv("APP_SECRET", raising=False)
    resposta = client.post("/webhook", json={"entry": []})
    assert resposta.status_code == 503


def test_cookie_do_painel_nao_vale_sem_segredo(monkeypatch):
    import app as app_module

    for nome in ("APP_SECRET", "PAINEL_SENHA", "ADMIN_KEY", "META_VERIFY_TOKEN", "PAINEL_SEGREDO"):
        monkeypatch.delenv(nome, raising=False)
    assert app_module._segredo_cookie() == ""
    assert app_module._cookie_valido("9999999999.abc") is False


def test_upload_de_video_nao_aceita_travessia_de_caminho(client, tmp_path, monkeypatch):
    import app as app_module

    monkeypatch.chdir(tmp_path)
    (tmp_path / "videos_entrada").mkdir()
    destino = tmp_path / "invasor.txt"

    def falso_enviar(*a, **k):
        return {"ok": True}

    monkeypatch.setattr(app_module.autor, "enviar", falso_enviar)
    resposta = client.post(
        "/painel/videos?chave=tok",
        files={"video": ("../../invasor.txt", b"x", "text/plain")},
        data={"titulo": "teste"},
    )
    assert resposta.json()["ok"] is False
    assert not destino.exists()


def test_upload_de_imagem_recusa_o_que_nao_e_imagem(client):
    resposta = client.post(
        "/painel/posts/imagem?chave=tok",
        files={"arquivo": ("nota.txt", b"x", "text/plain")},
    )
    assert resposta.status_code == 415


def test_painel_aceita_a_chave_no_cabecalho(client):
    resposta = client.get("/painel/dados?tipo=posts", headers={"X-Painel-Chave": "tok"})
    assert resposta.status_code == 200


def test_painel_recusa_chave_errada_no_cabecalho(client):
    resposta = client.get("/painel/dados?tipo=posts", headers={"X-Painel-Chave": "errada"})
    assert resposta.status_code == 403


def test_o_painel_nao_bota_a_senha_na_url():
    import painel

    fonte = painel.HTML if hasattr(painel, "HTML") else painel.pagina()
    assert "?chave=" not in fonte
    assert "X-Painel-Chave" in fonte
    assert "history.replaceState" in fonte


def test_a_documentacao_do_site_fica_fechada(client):
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404


def test_as_respostas_levam_cabecalhos_de_seguranca(client):
    r = client.get("/healthz")
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["Referrer-Policy"] == "no-referrer"


def test_whatsapp_fecha_quando_falta_app_secret(client, monkeypatch):
    monkeypatch.delenv("APP_SECRET", raising=False)
    assert client.post("/whatsapp", json={"entry": []}).status_code == 503


def test_corpo_gigante_e_recusado_antes_de_processar(client):
    resposta = client.post(
        "/whatsapp",
        content=b"x" * 10,
        headers={"Content-Length": str(5 * 1024 * 1024), "X-Hub-Signature-256": "sha256=x"},
    )
    assert resposta.status_code == 413


def test_forca_bruta_no_painel_e_freada(client, monkeypatch):
    import app as app_module

    monkeypatch.setattr(app_module, "TENTATIVAS", {})
    codigos = [
        client.get("/painel/dados?tipo=posts", headers={"X-Painel-Chave": "errada"}).status_code
        for _ in range(6)
    ]
    assert codigos[:5] == [403] * 5
    assert codigos[5] == 429


def test_quem_ja_tem_cookie_nao_e_afetado_pelo_freio(client, monkeypatch):
    import app as app_module

    monkeypatch.setattr(app_module, "TENTATIVAS", {})
    for _ in range(6):
        client.get("/painel/dados?tipo=posts", headers={"X-Painel-Chave": "errada"})
    assert client.get("/painel/dados?tipo=posts", headers={"X-Painel-Chave": "tok"}).status_code == 200


def test_ip_usa_o_ultimo_salto_do_cabecalho():
    """O primeiro salto é escrito por quem chama: confiar nele fura o freio de força bruta."""
    from starlette.requests import Request

    import app as app_module

    pedido = Request(
        {
            "type": "http",
            "headers": [(b"x-forwarded-for", b"1.2.3.4, 5.6.7.8")],
            "client": ("9.9.9.9", 1234),
        }
    )
    assert app_module._ip(pedido) == "5.6.7.8"


def test_senha_certa_entra_mesmo_com_o_freio_estourado(client, monkeypatch):
    """Ataque não pode trancar o doutor para fora do próprio painel."""
    import time as _tempo

    import app as app_module

    monkeypatch.setenv("PAINEL_SENHA", "senha-de-teste")
    app_module.TENTATIVAS.clear()
    app_module.TENTATIVAS["9.9.9.9"] = [_tempo.time()] * (app_module.LIMITE_GLOBAL + 1)
    try:
        resposta = client.post("/entrar", data={"senha": "senha-de-teste"}, follow_redirects=False)
        assert resposta.status_code == 303
        assert resposta.headers["location"] == "/painel"
    finally:
        app_module.TENTATIVAS.clear()


def test_pedido_de_inscricao_recebe_o_formulario_sem_chamar_o_modelo(client, graph_calls, monkeypatch):
    fake_brain(monkeypatch, ["o modelo não devia ser chamado"])
    client.post("/webhook", json=dm_payload(mid="mid.insc", text="quero receber os posts todo dia"))
    assert len(graph_calls) == 1
    texto = json.loads(graph_calls[0].content)["message"]["text"]
    assert "WhatsApp com DDD" in texto


def test_inscricao_com_telefone_responde_que_entrou(client, graph_calls, monkeypatch, tmp_path):
    import vendas

    monkeypatch.setattr(vendas, "LEADS", tmp_path / "leads.jsonl")
    client.post("/webhook", json=dm_payload(mid="mid.insc2", text="me inscreve: Ana, 48 98888-1122"))
    assert len(graph_calls) == 1
    texto = json.loads(graph_calls[0].content)["message"]["text"]
    assert "entrou na lista" in texto
