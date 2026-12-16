import pytest

import eugenia
import grade
import posts
import series
import temporada
import votos


def test_cinco_publicacoes_por_dia():
    itens = grade.do_dia()
    assert len(itens) == grade.POSTS_POR_DIA == 5
    assert [i["hora"] for i in itens] == ["09:00", "12:00", "15:00", "18:00", "21:00"]


def test_um_comercial_so_e_em_horario_bom():
    comerciais = [i for i in grade.do_dia() if i["serie"] == "comercial"]
    assert len(comerciais) == 1
    assert comerciais[0]["hora"] == "12:00"


def test_estudo_de_caso_fecha_o_dia_e_fica_dez_horas_no_ar():
    ultimo = grade.do_dia()[-1]
    assert ultimo["serie"] == eugenia.SERIE
    assert ultimo["hora"] == "21:00"


def test_tres_series_de_tema_sem_repetir():
    de_tema = [i["serie"] for i in grade.do_dia() if i["serie"] not in ("comercial", eugenia.SERIE)]
    assert len(de_tema) == 3
    assert len(set(de_tema)) == 3
    assert eugenia.SERIE not in de_tema


def test_serie_que_acabou_sai_e_outra_entra(monkeypatch):
    monkeypatch.setattr(temporada, "total", lambda nome: 10)
    monkeypatch.setattr(temporada, "acabou", lambda nome: nome == "cinema")
    assert "cinema" not in grade.series_do_dia()
    assert len(grade.series_do_dia()) == 3


def test_voto_do_publico_puxa_a_serie_para_a_grade(monkeypatch):
    monkeypatch.setattr(temporada, "total", lambda nome: 0)
    monkeypatch.setattr(temporada, "acabou", lambda nome: False)
    monkeypatch.setattr(
        votos, "placar", lambda: [{"serie": "reversa", "votos": 90}, {"serie": "social", "votos": 40}]
    )
    escolhidas = grade.series_do_dia()
    assert escolhidas[0] == "reversa"
    assert "social" in escolhidas


def test_grade_nao_acha_problema():
    assert grade.confere() == []


def test_toda_legenda_leva_tres_etiquetas():
    for nome in series.ORDEM:
        legenda = posts._com_rodape("corpo do episódio", nome)
        etiquetas = [p for p in legenda.split() if p.startswith("#")]
        assert len(etiquetas) == 3, nome
        assert etiquetas == list(series.hashtags(nome))


def test_toda_legenda_puxa_o_leitor_para_o_estudo_de_caso():
    comum = posts._com_rodape("corpo", "questao")
    assert "qual foi o documento que faltou" in comum
    do_estudo = posts._com_rodape("corpo", "eugenia")
    assert "por que o documento só aparece quando alguém cobra" in do_estudo


def test_fecho_do_dia_liga_o_que_passou_ao_caso(monkeypatch):
    from datetime import datetime
    from zoneinfo import ZoneInfo

    hoje = datetime.now(ZoneInfo("America/Sao_Paulo")).date().isoformat()
    monkeypatch.setattr(
        posts,
        "publicados",
        lambda: [
            {"serie": "cinema", "legenda": "O arquivo de 1937.", "publicado_em": f"{hoje}T09:00:00-03:00"},
            {"serie": "guerra", "legenda": "A trincheira de hoje.", "publicado_em": f"{hoje}T18:00:00-03:00"},
        ],
    )
    fio = eugenia._fio_do_dia()
    assert "O que passou na grade hoje" in fio
    assert "cinema de arquivo" in fio and "história da guerra" in fio
    assert "um documento que falta" in fio


def test_fecho_do_dia_sem_publicacao_nao_inventa(monkeypatch):
    monkeypatch.setattr(posts, "publicados", lambda: [])
    assert eugenia._fio_do_dia() == ""
