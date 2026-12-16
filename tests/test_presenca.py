"""Protocolo de presença e ausência: os cenários de aceitação, sem rede."""

import asyncio
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

import presenca

FUSO = ZoneInfo("America/Sao_Paulo")


@pytest.fixture
def protocolo(monkeypatch, tmp_path):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_KEY", raising=False)
    monkeypatch.setenv("ALERTA_WHATSAPP", "554899880030")
    monkeypatch.setattr(presenca, "ARQUIVO", str(tmp_path / "presenca.json"))
    relogio = {"agora": datetime(2026, 12, 15, 10, 0, tzinfo=FUSO)}
    monkeypatch.setattr(presenca, "agora", lambda: relogio["agora"])

    enviados = []

    async def enviar(texto, chave):
        enviados.append(texto)
        return True

    return {"relogio": relogio, "enviados": enviados, "enviar": enviar}


def test_verificacao_sai_pelo_whatsapp(protocolo):
    estado = asyncio.run(presenca.verificar(enviar=protocolo["enviar"]))
    assert protocolo["enviados"] and "Conferência semanal de presença" in protocolo["enviados"][0]
    assert "Força Expedicionária Brasileira" in protocolo["enviados"][0]
    assert "24 horas" in protocolo["enviados"][0]
    assert estado["estado"] == presenca.PENDENTE
    assert estado["historico"][0]["tipo"] == "envio"


def test_sim_confirma_presenca(protocolo):
    asyncio.run(presenca.verificar(enviar=protocolo["enviar"]))
    resultado = presenca.registrar_resposta("SIM", "554899880030")
    assert resultado["autorizado"] is True
    assert resultado["estado"] == presenca.PRESENTE
    assert presenca.estado()["ultima_confirmacao"].startswith("2026-12-15")


def test_nao_registra_pedido_de_atencao(protocolo):
    asyncio.run(presenca.verificar(enviar=protocolo["enviar"]))
    resultado = presenca.registrar_resposta("NÃO, preciso de atenção", "554899880030")
    assert resultado["estado"] == presenca.ATENCAO
    assert "atenção" in resultado["resposta"]


def test_sem_resposta_recebe_lembrete(protocolo):
    presenca.configurar(tentativas=3)
    asyncio.run(presenca.verificar(enviar=protocolo["enviar"]))
    protocolo["relogio"]["agora"] += timedelta(hours=25)
    estado = asyncio.run(presenca.lembrar(enviar=protocolo["enviar"]))
    assert estado["estado"] == presenca.SEM_RESPOSTA
    assert estado["ciclo"]["tentativas"] == 2
    assert "Ainda não recebi sua resposta" in protocolo["enviados"][-1]


def test_limite_de_tentativas_ativa_ausencia(protocolo):
    presenca.configurar(tentativas=1)
    asyncio.run(presenca.verificar(enviar=protocolo["enviar"]))
    for _ in range(3):
        protocolo["relogio"]["agora"] += timedelta(hours=25)
        asyncio.run(presenca.lembrar(enviar=protocolo["enviar"]))
    estado = presenca.estado()
    assert estado["estado"] == presenca.AUSENTE
    assert estado["ausente_desde"]
    assert estado["aviso_publico"]["publicado"] is False


def test_comunicado_separa_fato_de_hipotese(protocolo):
    presenca.configurar(tentativas=1)
    asyncio.run(presenca.verificar(enviar=protocolo["enviar"]))
    for _ in range(3):
        protocolo["relogio"]["agora"] += timedelta(hours=25)
        asyncio.run(presenca.lembrar(enviar=protocolo["enviar"]))
    texto = presenca.estado()["aviso_publico"]["texto"]
    assert "O que está registrado" in texto
    assert "hipótese não verificada" in texto
    assert "não prova prisão" in texto
    assert "foi preso" not in texto


def test_numero_nao_autorizado_nao_encerra(protocolo):
    asyncio.run(presenca.verificar(enviar=protocolo["enviar"]))
    resultado = presenca.registrar_resposta("SIM", "5511999999999")
    assert resultado["autorizado"] is False
    assert presenca.estado()["estado"] == presenca.PENDENTE
    assert any(h["tipo"] == "terceiro" for h in presenca.estado()["historico"])


def test_retorno_pelo_whatsapp_preserva_historico(protocolo):
    presenca.configurar(tentativas=1)
    asyncio.run(presenca.verificar(enviar=protocolo["enviar"]))
    for _ in range(3):
        protocolo["relogio"]["agora"] += timedelta(hours=25)
        asyncio.run(presenca.lembrar(enviar=protocolo["enviar"]))
    antes = len(presenca.estado()["historico"])
    resultado = presenca.registrar_resposta("sim, estou bem", "554899880030")
    estado = presenca.estado()
    assert resultado["estado"] == presenca.PRESENTE
    assert estado["ausente_desde"] is None
    assert len(estado["historico"]) > antes


def test_falha_do_whatsapp_nao_ativa_ausencia(protocolo):
    async def cai(texto, chave):
        return False

    asyncio.run(presenca.verificar(enviar=cai))
    estado = presenca.estado()
    assert estado["estado"] == presenca.PENDENTE
    assert estado["ciclo"] == {}
    assert any(h["tipo"] == "falha" for h in estado["historico"])


def test_verificacao_nao_duplica_no_mesmo_dia(protocolo):
    asyncio.run(presenca.verificar(enviar=protocolo["enviar"]))
    protocolo["relogio"]["agora"] += timedelta(hours=2)
    assert asyncio.run(presenca.verificar(enviar=protocolo["enviar"])) is None
    assert len(protocolo["enviados"]) == 1


def test_configuracao_limita_valores(protocolo):
    conf = presenca.configurar(frequencia_dias=0, tentativas=99, hora="11:30")
    assert conf["frequencia_dias"] == 1
    assert conf["tentativas"] == 10
    assert conf["hora"] == "11:30"


def test_devido_respeita_hora_e_frequencia(protocolo):
    presenca.configurar(frequencia_dias=1, hora="09:00")
    presenca.registrar_resposta("SIM", "554899880030")
    assert presenca.devido() is False
    protocolo["relogio"]["agora"] += timedelta(days=2)
    assert presenca.devido() is True
    protocolo["relogio"]["agora"] = datetime(2026, 12, 17, 7, 0, tzinfo=FUSO)
    assert presenca.devido() is False


def test_encerrar_mantem_os_registros(protocolo):
    asyncio.run(presenca.verificar(enviar=protocolo["enviar"]))
    presenca.encerrar("teste")
    estado = presenca.estado()
    assert estado["estado"] == presenca.ENCERRADO
    assert any(h["tipo"] == "envio" for h in estado["historico"])
    assert asyncio.run(presenca.verificar(enviar=protocolo["enviar"])) is None


def test_conferencia_comeca_na_data_marcada(protocolo):
    presenca.configurar(inicio="2026-12-16T10:00:00-03:00")
    assert presenca.devido() is False  # hoje é 15/12
    protocolo["relogio"]["agora"] = datetime(2026, 12, 16, 10, 1, tzinfo=FUSO)
    assert presenca.devido() is True


def test_comunicado_cita_os_autos_quando_existem(protocolo, monkeypatch):
    import caso

    monkeypatch.setattr(caso, "resumo_publico", lambda: "O que está documentado no arquivo do autor:\n- teste")
    presenca.configurar(tentativas=1)
    asyncio.run(presenca.verificar(enviar=protocolo["enviar"]))
    protocolo["relogio"]["agora"] += timedelta(hours=25)
    asyncio.run(presenca.lembrar(enviar=protocolo["enviar"]))
    texto = presenca.estado()["aviso_publico"]["texto"]
    assert "arquivo do autor" in texto
    assert "não prova prisão" in texto
