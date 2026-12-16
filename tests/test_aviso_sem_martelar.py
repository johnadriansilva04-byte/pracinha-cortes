"""O aviso do zap não pode martelar o canal quando ele está fora do ar."""

import asyncio

import presenca


def _estado(**ciclo):
    return {"estado": presenca.PENDENTE, "ciclo": ciclo, "config": {}, "historico": []}


def test_lembrete_nao_repete_dentro_da_espera(monkeypatch):
    gravado = _estado(tentativas=0, ultimo_envio=None)
    monkeypatch.setattr(presenca, "_ler", lambda: gravado)
    monkeypatch.setattr(presenca, "_gravar", lambda dados: gravado.update(dados))
    enviados = []

    async def enviar(texto, chave):
        enviados.append(chave)
        return False

    asyncio.run(presenca.lembrar(enviar))
    asyncio.run(presenca.lembrar(enviar))

    assert enviados == ["presenca:lembrete"]


def test_apos_cinco_falhas_o_lembrete_para_de_tentar(monkeypatch):
    gravado = _estado(tentativas=0, falhas=presenca.LIMITE_DE_FALHAS)
    monkeypatch.setattr(presenca, "_ler", lambda: gravado)
    monkeypatch.setattr(presenca, "_gravar", lambda dados: gravado.update(dados))
    enviados = []

    async def enviar(texto, chave):
        enviados.append(chave)
        return False

    asyncio.run(presenca.lembrar(enviar))

    assert enviados == []


def test_falha_conta_e_guarda_a_hora(monkeypatch):
    gravado = _estado(tentativas=0, falhas=0)
    monkeypatch.setattr(presenca, "_ler", lambda: gravado)
    monkeypatch.setattr(presenca, "_gravar", lambda dados: gravado.update(dados))

    async def enviar(texto, chave):
        return False

    asyncio.run(presenca.lembrar(enviar))

    assert gravado["ciclo"]["falhas"] == 1
    assert gravado["ciclo"]["ultima_falha"]


def test_callmebot_com_chave_invalida_nao_vale_como_entregue(monkeypatch):
    """O CallMeBot responde 200 com 'APIKey is invalid.' e o aviso não sai."""
    import asyncio

    import alerta

    class Resposta:
        status_code = 200
        text = "<p><b>APIKey is invalid.</b> Please create a new one.</p>"

    class Cliente:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, *args, **kwargs):
            return Resposta()

    monkeypatch.setenv("CALLMEBOT_KEY", "8636736")
    monkeypatch.setattr(alerta.httpx, "AsyncClient", lambda *a, **k: Cliente())

    assert asyncio.run(alerta._pelo_callmebot("teste")) is False


def test_callmebot_entregue_quando_diz_que_enfileirou(monkeypatch):
    import asyncio

    import alerta

    class Resposta:
        status_code = 200
        text = "<b>Message queued.</b> You will receive it in a few seconds."

    class Cliente:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, *args, **kwargs):
            return Resposta()

    monkeypatch.setenv("CALLMEBOT_KEY", "8636736")
    monkeypatch.setattr(alerta.httpx, "AsyncClient", lambda *a, **k: Cliente())

    assert asyncio.run(alerta._pelo_callmebot("teste")) is True


def test_aviso_repetido_nao_conta_como_falha(monkeypatch):
    """Dentro da espera o aviso é silenciado: não saiu, mas também não é falha."""
    import asyncio

    import alerta

    class Cliente:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, *args, **kwargs):
            class Ok:
                status_code = 200
                text = "<b>Message queued.</b>"

            return Ok()

    monkeypatch.setenv("CALLMEBOT_KEY", "8636736")
    monkeypatch.setattr(alerta.httpx, "AsyncClient", lambda *a, **k: Cliente())
    alerta._ultimo.clear()

    assert asyncio.run(alerta.mandar("teste", "corpo", chave="repetido")) == "callmebot"
    assert asyncio.run(alerta.mandar("teste", "corpo", chave="repetido")) == alerta.SILENCIADO


def test_numero_do_doutor_tem_o_formato_da_chave_do_callmebot(monkeypatch):
    import alerta

    monkeypatch.delenv("ALERTA_WHATSAPP", raising=False)
    assert alerta.numero() == alerta.NUMERO_PADRAO
    assert 12 <= len(alerta.numero()) <= 13
