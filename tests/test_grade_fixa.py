"""A grade não deixa hora torta nem horário vazio."""

from datetime import datetime, timedelta

import pytest

import grade
import posts


@pytest.fixture
def fila(tmp_path, monkeypatch):
    monkeypatch.setattr(posts, "ARQUIVO", tmp_path / "posts.jsonl")
    monkeypatch.setattr(posts, "PUBLICADOS", tmp_path / "publicados.jsonl")
    return tmp_path


def _entra(quando: str, serie: str = "questao") -> dict:
    return posts.agendar(f"https://x.test/{quando}-{serie}.png", f"texto {quando} {serie}", quando, serie=serie)


def test_arrumar_poe_tudo_nos_horarios_fixos(fila):
    agora = grade._agora()
    _entra((agora + timedelta(days=1)).replace(hour=3, minute=40, second=0, microsecond=0).isoformat(), "questao")
    _entra((agora + timedelta(days=1)).replace(hour=10, minute=45, second=0, microsecond=0).isoformat(), "social")
    _entra((agora + timedelta(days=2)).replace(hour=16, minute=12, second=0, microsecond=0).isoformat(), "reversa")

    resumo = grade.arrumar(3)

    horas = [(i["quando"] or "")[11:16] for i in posts.fila()]
    assert set(horas) <= set(grade.HORARIOS)
    assert len(horas) == len(set(horas)) == 3
    assert resumo["sobrando"] == 0


def test_arrumar_nao_mexe_no_top_das_duas_e_meia(fila):
    quando = (grade._agora() + timedelta(days=1)).replace(hour=2, minute=30, second=0, microsecond=0)
    _entra(quando.isoformat(), "eugenia")
    _entra((grade._agora() + timedelta(days=1)).replace(hour=4, minute=10, second=0, microsecond=0).isoformat(), "social")

    grade.arrumar(3)

    horas = [(i["quando"] or "")[11:16] for i in posts.fila()]
    assert "02:30" in horas


def test_buracos_aponta_o_slot_sem_post(fila):
    faltando = grade.buracos(1)
    assert faltando
    assert all(len(item.split()) == 2 for item in faltando)


def test_a_grade_de_hoje_tem_cinco_horarios():
    plano = grade.do_dia()
    assert [i["hora"] for i in plano] == list(grade.HORARIOS)
    assert len({i["serie"] for i in plano}) == 5


def test_o_tique_nao_monta_post_por_cima_do_horario_cheio(fila, monkeypatch):
    import asyncio

    import app as app_module

    agora = posts._agora().replace(hour=8, minute=0, second=0, microsecond=0)
    monkeypatch.setattr(posts, "_agora", lambda: agora)
    cheio = agora.replace(hour=9, minute=0)
    _entra(cheio.isoformat(), "cinema")
    monkeypatch.setattr(app_module.arco, "slots", lambda: [{"hora": cheio.strftime("%H:%M"), "serie": "cinema"}])
    monkeypatch.setattr(app_module.arco, "na_janela", lambda hora, agora=None: True)
    feito = {}

    async def nao_devia(serie, hora):
        feito["chamou"] = True

    async def nada():
        return None

    monkeypatch.setattr(app_module, "_questao_do_dia", nao_devia)
    monkeypatch.setattr(app_module.presenca, "checar", nada)
    monkeypatch.setattr(app_module, "_acordar_cortes", nada)
    monkeypatch.setattr(app_module, "_processar_posts", nada)
    monkeypatch.setattr(app_module.emergencia, "deve_publicar", lambda: False)

    asyncio.run(app_module._tique())

    assert not feito
