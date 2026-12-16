import asyncio
import threading
from datetime import date, datetime, timedelta

import pytest

import alerta
import reunioes
from test_automacao import client  # noqa: F401  (fixture compartilhada)


@pytest.fixture(autouse=True)
def agenda_limpa(tmp_path, monkeypatch):
    monkeypatch.setattr(reunioes, "LOCAL", tmp_path / "reunioes.json")
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_KEY", raising=False)
    reunioes._ESTADO.clear()
    reunioes._MEMORIA.clear()
    yield
    reunioes._ESTADO.clear()
    reunioes._MEMORIA.clear()


def _proximo_dia_util() -> date:
    hoje = datetime.now(reunioes.FUSO).date()
    for adianta in range(1, 15):
        dia = hoje + timedelta(days=adianta)
        if reunioes.dia_util(dia):
            return dia
    raise AssertionError("nenhum dia útil na agenda")


def test_so_atende_terca_quarta_e_quinta():
    hoje = datetime.now(reunioes.FUSO).date()
    for adianta in range(0, 21):
        dia = hoje + timedelta(days=adianta)
        assert reunioes.dia_util(dia) is (dia.weekday() in (1, 2, 3))


def test_horarios_ficam_na_janela_e_preferidos_na_frente(monkeypatch):
    # às 8 da manhã nenhum horário do dia está a menos de uma hora: o teste não depende da hora real
    class _AgoraFixa(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.now(reunioes.FUSO).replace(hour=8, minute=0, second=0, microsecond=0)

    monkeypatch.setattr(reunioes, "datetime", _AgoraFixa)
    dia = _proximo_dia_util()
    opcoes = reunioes.proximos_livres(3, a_partir=dia)

    assert len(opcoes) == 3
    assert opcoes[0]["dia"] == dia.isoformat()
    assert opcoes[0]["hora"] in reunioes.config()["preferidos"]
    for opcao in opcoes:
        assert "12:00" <= opcao["hora"] < "18:00"


def test_duas_pessoas_no_mesmo_horario_so_uma_passa():
    dia = _proximo_dia_util().isoformat()
    hora = reunioes.livres(date.fromisoformat(dia))[0]
    resultados: list[str] = []

    def tentar(nome: str) -> None:
        try:
            reunioes.marcar(nome, "@" + nome, "conversa", dia, hora)
            resultados.append("ok")
        except reunioes.Conflito:
            resultados.append("conflito")

    fios = [threading.Thread(target=tentar, args=(f"pessoa{n}",)) for n in range(2)]
    for fio in fios:
        fio.start()
    for fio in fios:
        fio.join()

    assert sorted(resultados) == ["conflito", "ok"]
    assert len(reunioes.listar(dia=dia)) == 1


def test_horario_ocupado_oferece_outra_opcao():
    dia = _proximo_dia_util().isoformat()
    hora = reunioes.livres(date.fromisoformat(dia))[0]
    reunioes.marcar("Ana", "@ana", "método", dia, hora)

    with pytest.raises(reunioes.Conflito):
        reunioes.marcar("Beto", "@beto", "método", dia, hora)

    opcoes = reunioes.proximos_livres(3)
    assert opcoes and all(o["hora"] != hora or o["dia"] != dia for o in opcoes)


def test_conversa_completa_marca_e_avisa(monkeypatch):
    enviados: list[str] = []

    async def falso(titulo, detalhe="", chave="geral", dica=""):
        enviados.append(detalhe)
        return True

    monkeypatch.setattr(alerta, "mandar", falso)

    abertura = reunioes.comecar("pessoa1", "instagram")
    assert "horários livres" in abertura
    resposta, _ = asyncio.run(reunioes.responder("pessoa1", "1"))
    assert "Como você se chama" in resposta
    resposta, _ = asyncio.run(reunioes.responder("pessoa1", "João Batista"))
    assert "contato" in resposta
    resposta, _ = asyncio.run(reunioes.responder("pessoa1", "48 99880000"))
    assert "assunto" in resposta
    resposta, reuniao = asyncio.run(reunioes.responder("pessoa1", "Conversar sobre o Método Pracinha"))

    assert reuniao is not None
    assert "Confirmado" in resposta
    assert reuniao["contact_name"] == "João Batista"
    assert reuniao["timezone"] == "America/Sao_Paulo"
    assert enviados and "João Batista" in enviados[0]
    assert reunioes.ativo("pessoa1") is False


def test_aviso_que_falha_nao_perde_a_reuniao(monkeypatch):
    dia = _proximo_dia_util().isoformat()
    hora = reunioes.livres(date.fromisoformat(dia))[0]
    reuniao = reunioes.marcar("Carla", "@carla", "método", dia, hora)

    async def fora_do_ar(titulo, detalhe="", chave="geral", dica=""):
        return False

    monkeypatch.setattr(alerta, "mandar", fora_do_ar)
    assert asyncio.run(reunioes.avisar(reuniao)) is False
    guardada = reunioes.listar(dia=dia)[0]
    assert guardada["status"] == "confirmed"
    assert not guardada.get("notified_at")
    assert [r["id"] for r in reunioes.sem_aviso()] == [reuniao["id"]]


def test_aviso_nao_repete(monkeypatch):
    dia = _proximo_dia_util().isoformat()
    hora = reunioes.livres(date.fromisoformat(dia))[0]
    reuniao = reunioes.marcar("Dora", "@dora", "método", dia, hora)
    chamadas: list[str] = []

    async def conta(titulo, detalhe="", chave="geral", dica=""):
        chamadas.append(chave)
        return True

    monkeypatch.setattr(alerta, "mandar", conta)
    assert asyncio.run(reunioes.avisar(reuniao)) is True
    assert asyncio.run(reunioes.avisar(reuniao)) is True
    assert len(chamadas) == 1
    assert not reunioes.sem_aviso()


def test_painel_mostra_agenda_e_cancela(client):
    dia = _proximo_dia_util().isoformat()
    hora = reunioes.livres(date.fromisoformat(dia))[0]
    reuniao = reunioes.marcar("Elis", "@elis", "método", dia, hora)

    dados = client.get("/painel/dados?chave=tok&tipo=agenda").json()
    assert dados["config"]["duracao"] == 30
    assert any(r["id"] == reuniao["id"] for r in dados["reunioes"])
    assert dados["tabela_pronta"] is False

    resposta = client.post("/painel/agenda?chave=tok", json={"acao": "cancelar", "id": reuniao["id"]}).json()
    assert resposta["ok"] is True
    assert reunioes.listar(dia=dia)[0]["status"] == "cancelled"


def test_painel_configura_disponibilidade_e_bloqueia_dia(client):
    resposta = client.post(
        "/painel/agenda?chave=tok",
        json={"acao": "config", "dias": [1, 2], "inicio": "13:00", "fim": "17:00", "duracao": 45, "intervalo": 15},
    ).json()
    assert resposta["ok"] is True
    conf = reunioes.config()
    assert conf["dias"] == [1, 2] and conf["inicio"] == "13:00" and conf["duracao"] == 45

    dia = _proximo_dia_util()
    if dia.weekday() == 3:
        dia = dia + timedelta(days=7)
    assert reunioes.dia_util(dia) is False or dia.weekday() in (1, 2)
    client.post("/painel/agenda?chave=tok", json={"acao": "bloquear", "dia": dia.isoformat(), "motivo": "viagem"})
    assert reunioes.dia_util(dia) is False
    assert reunioes.livres(dia) == []


def test_pedido_de_reuniao_e_reconhecido():
    assert reunioes.quer_reuniao("quero falar com o autor")
    assert reunioes.quer_reuniao("dá pra marcar uma reunião com o doutor?")
    assert reunioes.quer_reuniao("gostaria de conversar com o John")
    assert not reunioes.quer_reuniao("quanto custa o manual?")
