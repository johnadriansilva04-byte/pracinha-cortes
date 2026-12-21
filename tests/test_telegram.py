import telegram
import zap


def _memoria(monkeypatch):
    memoria: list[dict] = []
    monkeypatch.setattr(zap, "entradas", lambda: memoria)

    def gravar(itens):
        memoria[:] = [dict(item) for item in itens]

    monkeypatch.setattr(zap, "_gravar", gravar)
    monkeypatch.setattr(zap.posts, "subir_bytes", lambda nome, dados, tipo: nome)
    return memoria


def test_oi_abre_o_menu(monkeypatch):
    """No Telegram a opção mora no botão: o texto não repete a lista numerada."""
    monkeypatch.setenv("TELEGRAM_DONO", "42")
    zap.limpar_passo("42")
    recado = telegram.tratar_mensagem({"chat": {"id": 42}, "text": "oi"})
    assert "O que você quer" in recado
    assert "1 mandar vídeo ou foto" not in recado
    assert "1 " not in recado.split("O que você quer")[1]
    botoes = telegram.botoes_do_chat("42")
    assert [b["callback_data"] for linha in botoes for b in linha] == ["1", "2", "3", "4", "5", "6"]


def test_webhook_precisa_aceitar_botao(monkeypatch):
    """Sem callback_query em allowed_updates o Telegram não entrega o botão apertado."""
    monkeypatch.setattr(telegram, "token", lambda: "tok")
    enviados: list[dict] = []

    def falso_post(url, **kwargs):
        enviados.append(kwargs.get("json") or {})

        class R:
            def json(self):
                return {"ok": True}

        return R()

    monkeypatch.setattr(telegram.httpx, "post", falso_post)
    telegram.configurar("https://exemplo.test")
    assert "callback_query" in enviados[0]["allowed_updates"]
    assert enviados[0]["url"] == "https://exemplo.test/telegram"


def test_botao_do_menu_leva_a_proxima_pergunta(monkeypatch):
    """Aperta o botão e o fluxo anda: nada de repetir o mesmo menu."""
    monkeypatch.setenv("TELEGRAM_DONO", "42")
    zap.limpar_passo("42")
    telegram.tratar_mensagem({"chat": {"id": 42}, "text": "oi"})
    recado = telegram.tratar_mensagem({"chat": {"id": 42}, "text": "1"})
    assert "Vídeo ou foto" in recado
    assert "1 vídeo" not in recado
    botoes = telegram.botoes_do_chat("42")
    assert [b["callback_data"] for linha in botoes for b in linha] == ["1", "2"]


def test_video_do_dono_entra_na_fila(monkeypatch):
    memoria = _memoria(monkeypatch)
    monkeypatch.setenv("TELEGRAM_DONO", "42")
    monkeypatch.setattr(telegram, "baixar", lambda file_id: b"v" * 4096)

    zap.guardar_passo("42", "video", {"quando": "fila"})
    recado = telegram.tratar_mensagem(
        {"chat": {"id": 42}, "video": {"file_id": "abc"}, "caption": "da guerra"}
    )
    assert "legenda" in recado.lower()

    assert "série" in telegram.tratar_mensagem({"chat": {"id": 42}, "text": "2"}).lower()
    assert "nome" in telegram.tratar_mensagem({"chat": {"id": 42}, "text": "guerra"}).lower()
    fim = telegram.tratar_mensagem({"chat": {"id": 42}, "text": "A volta"})
    assert "guardado" in fim.lower()
    assert memoria[0]["nome"] == "A volta"
    assert memoria[0]["serie"] == "guerra"
    assert memoria[0]["roteiro"] == "pronto"
    assert memoria[0]["legenda"] == "da guerra"


def test_documento_de_video_tambem_vale(monkeypatch):
    memoria = _memoria(monkeypatch)
    monkeypatch.setenv("TELEGRAM_DONO", "7")
    monkeypatch.setattr(telegram, "baixar", lambda file_id: b"v" * 1024)
    recado = telegram.tratar_mensagem(
        {"chat": {"id": 7}, "document": {"file_id": "doc1", "mime_type": "video/mp4"}}
    )
    assert "legenda" in recado.lower()
    assert memoria == []


def test_chat_de_fora_nao_comanda(monkeypatch):
    """Quem não é dono nem tem a chave conversa como cliente, sem menu da cozinha."""
    monkeypatch.setenv("TELEGRAM_DONO", "42")
    monkeypatch.setenv("PAINEL_SENHA", "chave-do-painel")
    monkeypatch.setattr(telegram, "_admins", lambda: set())
    monkeypatch.setattr(telegram, "_conversa_de_usuario", lambda chat, texto: "quem é você?")
    recado = telegram.tratar_mensagem({"chat": {"id": 99}, "text": "oi"})
    assert recado == "quem é você?"


def test_sem_token_nao_responde(monkeypatch):
    monkeypatch.delenv("TELEGRAM_TOKEN", raising=False)
    assert telegram.enviar("42", "oi") is False


def test_update_repetido_do_telegram_nao_responde_duas_vezes(monkeypatch):
    guardados: list[dict] = []
    monkeypatch.setattr(telegram.posts, "_ler_de", lambda objeto, arquivo: list(guardados))
    monkeypatch.setattr(
        telegram.posts, "_gravar_em", lambda objeto, arquivo, itens: guardados.__setitem__(slice(None), itens)
    )
    assert telegram.primeira_vez(987654) is True
    assert telegram.primeira_vez(987654) is False
    assert telegram.primeira_vez(987655) is True
    assert len(guardados) == 2


def test_lista_de_vistos_nao_cresce_sem_fim(monkeypatch):
    guardados: list[dict] = []
    monkeypatch.setattr(telegram.posts, "_ler_de", lambda objeto, arquivo: list(guardados))
    monkeypatch.setattr(
        telegram.posts, "_gravar_em", lambda objeto, arquivo, itens: guardados.__setitem__(slice(None), itens)
    )
    for i in range(450):
        telegram.primeira_vez(i)
    assert len(guardados) <= 400


def test_menu_vem_com_botoes(monkeypatch):
    monkeypatch.setenv("TELEGRAM_DONO", "42")
    enviados: list[dict] = []

    def falso_envio(url, **kwargs):
        enviados.append(kwargs.get("json") or {})

        class R:
            status_code = 200
            text = "{}"

        return R()

    monkeypatch.setattr(telegram.httpx, "post", falso_envio)
    monkeypatch.setattr(telegram, "token", lambda: "tok")
    zap.guardar_passo("42", "menu", {})
    telegram.enviar("42", "menu", telegram.botoes_do_chat("42"))
    teclado = enviados[0]["reply_markup"]["inline_keyboard"]
    assert teclado[0][0]["callback_data"] == "1"
    assert any("fila" in b["text"] for linha in teclado for b in linha)


def test_botao_apertado_entra_no_fluxo(monkeypatch):
    monkeypatch.setattr(telegram, "token", lambda: "tok")
    monkeypatch.setattr(telegram, "tratar_mensagem", lambda m: "vídeo ou foto?")
    respondidos: list[str] = []
    monkeypatch.setattr(telegram, "enviar", lambda chat, texto, botoes=None: respondidos.append(texto) or True)
    telegram.responder_callback({"id": "cb1", "data": "1", "message": {"chat": {"id": 42}}})
    assert respondidos == ["vídeo ou foto?"]


def test_quem_nao_tem_a_chave_conversa_como_usuario(monkeypatch):
    monkeypatch.delenv("TELEGRAM_DONO", raising=False)
    monkeypatch.setenv("PAINEL_SENHA", "chave-do-painel")
    monkeypatch.setattr(telegram, "_admins", lambda: set())
    monkeypatch.setattr(telegram, "_conversa_de_usuario", lambda chat, texto: f"venda: {texto}")
    recado = telegram.tratar_mensagem({"chat": {"id": 999}, "text": "quanto custa?"})
    assert recado == "venda: quanto custa?"


def test_a_chave_do_painel_abre_o_comando(monkeypatch):
    monkeypatch.delenv("TELEGRAM_DONO", raising=False)
    monkeypatch.setenv("PAINEL_SENHA", "chave-do-painel")
    guardados: list[dict] = []
    monkeypatch.setattr(telegram, "_admins", lambda: {str(i.get("chat")) for i in guardados})
    monkeypatch.setattr(telegram.posts, "_ler_de", lambda objeto, arquivo: list(guardados))
    monkeypatch.setattr(
        telegram.posts, "_gravar_em", lambda objeto, arquivo, itens: guardados.__setitem__(slice(None), itens)
    )
    monkeypatch.setattr(telegram.zap, "tratar", lambda chat, texto, **kw: "menu do dono")
    recado = telegram.tratar_mensagem({"chat": {"id": 777}, "text": "chave-do-painel"})
    assert "administrador" in recado.lower()
    assert "menu do dono" in recado
    assert guardados[0]["chat"] == "777"


def test_pedido_de_entrada_nao_entrega_o_menu(monkeypatch):
    monkeypatch.delenv("TELEGRAM_DONO", raising=False)
    monkeypatch.setenv("PAINEL_SENHA", "chave-do-painel")
    monkeypatch.setattr(telegram, "_admins", lambda: set())
    recado = telegram.tratar_mensagem({"chat": {"id": 555}, "text": "/admin"})
    assert "palavra-chave" in recado.lower()


def test_maquina_de_trabalho_nao_rouba_o_webhook(monkeypatch):
    """Rodar o app aqui não pode apontar o bot para o host de desenvolvimento."""
    import app as app_module

    chamadas: list[str] = []
    monkeypatch.setattr(telegram, "token", lambda: "tok")
    monkeypatch.setattr(telegram, "configurar", lambda base: chamadas.append(base) or {"ok": True})
    monkeypatch.setenv("PUBLIC_URL", "https://work-1-exemplo.all-hands.dev")
    app_module._apontar_telegram()
    assert chamadas == []

    monkeypatch.setenv("PUBLIC_URL", "https://app.pracinha.online")
    app_module._apontar_telegram()
    assert chamadas == ["https://app.pracinha.online"]
