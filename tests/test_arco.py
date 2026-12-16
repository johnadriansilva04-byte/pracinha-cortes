"""O arco do dia: cinco publicações, um fio só, uma área por dia e o fecho no fim."""

from datetime import date

import arco


def test_cinco_horarios_por_dia():
    itens = arco.plano()
    assert len(itens) == 5
    assert [i["hora"] for i in itens] == ["09:00", "12:00", "15:00", "18:00", "21:00"]


def test_abre_as_nove_e_fecha_no_fecho():
    itens = arco.plano()
    assert itens[0]["papel"] == "a abertura"
    assert itens[-1]["papel"] == "o fecho"
    assert [i["hora"] for i in itens if i["funil"]] == ["21:00"]


def test_uma_area_por_dia_e_rotacao_semanal():
    segunda = arco.plano(date(2026, 12, 14))
    terca = arco.plano(date(2026, 12, 15))
    assert len({i["area"] for i in segunda}) == 1
    assert segunda[0]["area"] == "matemática"
    assert terca[0]["area"] == "filosofia"


def test_contexto_retoma_o_fio_do_slot_anterior():
    texto = arco.contexto("15:00")
    assert "peça 3 de 5" in texto
    assert "continua a peça das 12:00" in texto
    assert "história" in texto or "filosofia" in texto or "matemática" in texto


def test_abertura_nao_retoma_nada():
    assert "nada de retomar" in arco.contexto("09:00")


def test_fecho_so_aparece_no_ultimo_horario():
    assert "Fecha o dia chamando para o manual" in arco.contexto("21:00")
    assert "Fecha o dia chamando para o manual" not in arco.contexto("18:00")


def test_confere_nao_acha_problema():
    assert arco.confere() == []


def test_slots_dao_cinco_publicacoes_com_serie_por_horario():
    itens = arco.slots()
    assert len(itens) == 5
    assert len({i["hora"] for i in itens}) == len(itens)
    assert all(i["serie"] for i in itens)


def test_cada_serie_anda_um_episodio_por_dia():
    import series
    from datetime import date

    hoje = date(2026, 12, 16)
    for passo in range(series.EPISODIOS):
        assert series.episodio_do_dia("cinema", date(2026, 12, 16 + passo)) == passo + 1


def test_cada_dia_tem_uma_area_so_e_ela_nao_muda_no_dia():
    import arco
    from datetime import date

    for dia in range(7):
        data = date(2026, 12, 14 + dia)
        areas = {item["area"] for item in arco.plano(data)}
        assert len(areas) == 1
        assert areas == {arco.area_do_dia(data)[0]}


def test_a_mesma_area_entra_de_jeitos_diferentes_ao_longo_do_fio():
    import arco
    from datetime import date

    itens = arco.plano(date(2026, 12, 15))
    jeitos = [item["como_ensinar"] for item in itens]
    assert len(set(jeitos)) == 3
    assert jeitos[0] != jeitos[1] != jeitos[2]


def test_semana_troca_de_area_a_cada_dia():
    import arco
    from datetime import date

    areas = [arco.area_do_dia(date(2026, 12, 14 + dia))[0] for dia in range(7)]
    assert len(set(areas)) == 7
    assert areas[0] == "matemática"
    assert areas[1] == "filosofia"


def test_o_prompt_do_slot_leva_a_area_e_a_tese():
    import arco

    texto = arco.contexto("12:00")
    assert "Área de estudo de hoje" in texto
    assert "triagem burocrática" in texto
    assert "sem citar outra área" in texto


def test_madrugada_ainda_e_o_arco_do_dia_anterior(monkeypatch):
    import arco
    from datetime import datetime

    monkeypatch.setattr(arco, "agora", lambda: datetime(2026, 12, 16, 1, 30, tzinfo=arco.FUSO))
    assert arco._dia().isoformat() == "2026-12-15"
    assert arco.area_do_dia()[0] == "filosofia"


def test_de_manha_o_arco_ja_e_do_dia_novo(monkeypatch):
    import arco
    from datetime import datetime

    monkeypatch.setattr(arco, "agora", lambda: datetime(2026, 12, 16, 7, 5, tzinfo=arco.FUSO))
    assert arco._dia().isoformat() == "2026-12-16"
    assert arco.area_do_dia()[0] == "história"
