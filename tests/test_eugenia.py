import pytest

import arco
import eugenia
import presenca
import series


@pytest.fixture(autouse=True)
def estado_em_temporario(tmp_path, monkeypatch):
    monkeypatch.setattr(eugenia, "ARQUIVO", tmp_path / "eugenia.json")


@pytest.fixture
def acervo(monkeypatch):
    itens = [
        {
            "nome": "_decisao_ocr.txt",
            "data": "2026-11-11",
            "texto": "A decisao declarou rescindido o acordo de nao persecucao penal firmado com o MPF. "
            "O juizo registrou que a execucao andou mais de um ano antes da rescisao.",
        },
        {
            "nome": "_oficio_txt.txt",
            "data": "2026-10-06",
            "texto": "A Defensoria Publica da Uniao requereu a intimacao urgente sobre a rescisao do acordo, "
            "com pedido de documentos e prazo para manifestacao.",
        },
    ]
    monkeypatch.setattr(eugenia, "_documentos", lambda: itens)
    return itens


def test_serie_fecha_o_dia_e_fica_dez_horas_no_ar():
    assert "eugenia" in series.ORDEM
    assert series.dados("eugenia")["horario"] == eugenia.HORARIO == "21:00"
    grade = arco.slots()
    ultimo = grade[-1]
    assert ultimo["serie"] == "eugenia"
    assert ultimo["hora"] == "21:00"  # até as 9 da manhã: dez horas no ar


def test_na_ausencia_a_serie_assume_a_grade(monkeypatch):
    monkeypatch.setattr(presenca, "estado", lambda: {"estado": presenca.AUSENTE})
    grade = arco.slots()
    assert {s["serie"] for s in grade} == {"eugenia"}
    assert len(grade) == len(eugenia.HORARIOS_DE_AUSENCIA)
    assert len(grade) >= 4


def test_quando_o_doutor_retorna_a_grade_volta(monkeypatch):
    monkeypatch.setattr(presenca, "estado", lambda: {"estado": presenca.AUSENTE})
    assert {s["serie"] for s in arco.slots()} == {"eugenia"}

    monkeypatch.setattr(presenca, "estado", lambda: {"estado": presenca.PRESENTE})
    grade = arco.slots()
    series_na_grade = [s["serie"] for s in grade]
    assert "eugenia" in series_na_grade and "comercial" in series_na_grade
    de_tema = [n for n in series_na_grade if n not in ("eugenia", "comercial")]
    assert len(de_tema) == 3 and len(set(de_tema)) == 3


def test_episodio_cita_documento_e_data(acervo):
    peca = eugenia.post_do_slot()
    assert peca["documentos"]
    assert peca["documentos"][0] in peca["legenda"]
    assert "11/11/2026" in peca["legenda"] or "06/10/2026" in peca["legenda"]
    assert "Temporada 1, episódio 1" in peca["legenda"]


def test_sem_documento_nao_afirma_fato(monkeypatch):
    monkeypatch.setattr(eugenia, "_documentos", lambda: [])
    peca = eugenia.post_do_slot()
    assert peca["documentos"] == []
    assert "não está disponível" in peca["legenda"]
    assert "“" not in peca["legenda"]


def test_legenda_nunca_passa_do_limite(acervo):
    peca = eugenia.post_do_slot()
    assert len(peca["legenda"]) <= eugenia.LIMITE_DO_TEXTO
    assert "Pergunta do episódio" in peca["legenda"]


def test_temporada_1_vira_temporada_2_no_fim(acervo):
    dados = eugenia.estado()
    dados["temporada"] = 1
    dados["episodio"] = len(eugenia.ETAPAS_DA_HISTORIA)
    eugenia._gravar(dados)
    proximo = eugenia.proximo_episodio()
    assert proximo["temporada"] == 2
    assert proximo["episodio"] == 1


def test_temporada_2_vira_temporada_3_no_fim(acervo):
    dados = eugenia.estado()
    dados["temporada"] = 2
    dados["episodio"] = len(eugenia.EIXOS_DA_AUDITORIA)
    eugenia._gravar(dados)
    proximo = eugenia.proximo_episodio()
    assert proximo["temporada"] == 3
    assert proximo["episodio"] == 1


def test_publicar_slot_guarda_historico_e_nao_repete_o_horario(acervo, monkeypatch):
    import questao

    monkeypatch.setattr(questao, "_card", lambda *a, **k: b"png")
    monkeypatch.setattr(questao, "_subir", lambda png: "https://exemplo.supabase.co/manual/eugenia.png")

    primeiro = eugenia.publicar_slot("13:00")
    assert primeiro and primeiro["episodio"] == 1
    assert eugenia.publicar_slot("13:00") is None

    dados = eugenia.estado()
    assert dados["episodio"] == 1
    assert dados["historico"][-1]["documentos"] == primeiro["documentos"]
    assert dados["historico"][-1]["quando"]
    assert dados["usados"]


def test_relato_do_publico_entra_como_nao_verificado():
    item = eugenia.registrar_relato("vi o processo no diário oficial", autor="pesquisador")
    assert item["verificado"] is False
    assert eugenia.resumo()["relatos"] == 1


def test_resumo_mostra_onde_a_investigacao_esta(acervo):
    r = eugenia.resumo()
    assert r["serie"] == "eugenia"
    assert r["temporada"] == 1
    assert r["proximo"]["episodio"] == 1
    assert r["documentos_no_acervo"] == 2


def test_legenda_termina_pedindo_a_palavra(acervo):
    import posts

    peca = eugenia.post_do_slot()
    final = posts._com_rodape(peca["legenda"], "eugenia")
    assert "EUGENIA" in final


def test_comentario_com_informacao_vira_citacao_no_proximo_episodio(acervo):
    eugenia.anotar_do_publico(
        "no processo 9000673-60.2025.4.04.7000 a decisão saiu antes da intimação da DPU", autor="maria"
    )
    peca = eugenia.post_do_slot()
    assert "O público trouxe" in peca["legenda"]
    assert "maria" in peca["legenda"]
    assert "informação não verificada" in peca["legenda"]
    assert peca["citados"] == ["maria"]


def test_comentario_sem_informacao_nao_entra(acervo):
    assert eugenia.anotar_do_publico("que legal, parabéns!", autor="fulano") is None
    assert eugenia.citacoes_do_publico() == []


def test_o_mesmo_comentario_nao_entra_duas_vezes(acervo):
    texto = "o laudo da perícia saiu em 2026 e ninguém foi intimado"
    primeiro = eugenia.anotar_do_publico(texto, autor="joao")
    segundo = eugenia.anotar_do_publico(texto, autor="joao")
    assert primeiro["quando"] == segundo["quando"]
    assert len(eugenia.estado()["relatos"]) == 1


def test_citacao_do_publico_sai_uma_vez_so(acervo, monkeypatch):
    import questao

    eugenia.anotar_do_publico("a rescisão do acordo saiu sem intimação da DPU em 2026", autor="ana")
    monkeypatch.setattr(questao, "_card", lambda *a, **k: b"png")
    monkeypatch.setattr(questao, "_subir", lambda png: "https://exemplo/x.png")
    primeiro = eugenia.publicar_slot("21:00")
    assert primeiro["citados"] == ["ana"]
    assert eugenia.citacoes_do_publico() == []


def test_aviso_de_ausencia_diz_que_esta_registrando_e_pede_noticia():
    import ausencia

    pedido = ausencia.pedido_de_ajuda()
    assert "registrado aqui no canal" in pedido
    assert "não respondeu à conferência de presença" in pedido
    assert "que ele está bem" in pedido
    assert "registrado no canal" in ausencia.rodape()


def test_proxima_verificacao_cai_na_frequencia_configurada():
    import presenca
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo

    fuso = ZoneInfo("America/Sao_Paulo")
    ultima = datetime(2026, 12, 15, 10, 0, tzinfo=fuso)
    dados = {
        "estado": presenca.PRESENTE,
        "ultima_confirmacao": ultima.isoformat(timespec="seconds"),
        "config": {**presenca.CONFIG_PADRAO, "frequencia_dias": 7, "hora": "10:00", "inicio": ""},
    }
    presenca._gravar(dados)
    proxima = presenca.proxima_verificacao(datetime(2026, 12, 16, 9, 0, tzinfo=fuso))
    assert proxima.date() == (ultima + timedelta(days=7)).date()
    assert proxima.strftime("%H:%M") == "10:00"


def test_proxima_verificacao_vencida_sai_na_proxima_batida():
    import presenca
    from datetime import datetime
    from zoneinfo import ZoneInfo

    fuso = ZoneInfo("America/Sao_Paulo")
    presenca._gravar({
        "estado": presenca.PRESENTE,
        "ultima_confirmacao": "2026-11-01T10:00:00-03:00",
        "config": {**presenca.CONFIG_PADRAO, "frequencia_dias": 7, "hora": "10:00", "inicio": ""},
    })
    agora = datetime(2026, 12, 16, 9, 0, tzinfo=fuso)
    assert presenca.proxima_verificacao(agora) == agora


def test_historia_do_caso_tem_documento_em_cada_fato():
    fatos = eugenia.historia()
    assert len(fatos) >= 10
    for fato in fatos:
        assert fato["quando"] and fato["fato"] and fato["documento"]


def test_fato_do_dia_roda_e_vem_dos_autos():
    fato = eugenia.fato_do_dia()
    assert fato["fato"] in [f["fato"] for f in eugenia.historia()]


def test_bloco_de_contato_tem_processo_e_primeiro_nome():
    bloco = eugenia.bloco_de_contato()
    assert "9000673-60.2025.4.04.7000" in bloco
    assert "5020980-06.2025.4.04.7000" in bloco
    assert "Cíntia" in bloco and "Rita Cristina" in bloco
    assert "canal oficial" in bloco


def test_aviso_de_emergencia_so_mostra_contato_quando_o_alarme_liga():
    import emergencia

    texto = emergencia.texto_emergencia()
    assert "9000673-60.2025.4.04.7000" in texto
    assert "Cíntia" in texto


def test_post_de_serie_de_tema_leva_o_acervo_publico():
    import posts

    legenda = posts._com_rodape("corpo do post", "brasil")
    assert "doi.org/10.5281/zenodo.24755871" in legenda


def test_prazo_conta_de_fevereiro_e_nao_de_agosto():
    fato = next(f for f in eugenia.historia() if f["quando"] == "22/08/2025")
    assert "fevereiro de 2026" in fato["fato"]
    assert "é de fevereiro que o prazo conta" in fato["fato"]


def test_as_360_horas_nao_foram_trocadas_e_isso_esta_escrito():
    fato = next(f for f in eugenia.historia() if f["quando"] == "seq. 17")
    assert "garante que cumpre as 360 horas" in fato["fato"]
    assert "não é troca condicionada" in fato["fato"]


def test_carta_de_maio_e_manifesto_e_a_peca_esta_citada():
    fato = next(f for f in eugenia.historia() if f["quando"] == "12/05/2026")
    assert "manifesto político" in fato["fato"]
    assert "nome de guerra" in fato["fato"]
    assert "não requer a rescisão" in fato["fato"]
    assert fato["link"].startswith("https://doi.org/10.5281/zenodo.")
    assert "seq. 63.6" in eugenia.citacao(fato)


def test_nenhum_fato_fala_em_leitura_do_autor():
    """A carta fala por si: o fato não pode virar opinião de quem escreveu."""
    for fato in eugenia.historia():
        assert "leitura do autor" not in fato["fato"]
        assert "relato do titular" not in fato["fato"].lower()


def test_as_fontes_saem_com_link_publico():
    fontes = eugenia.fontes()
    assert fontes
    assert all(item["link"].startswith("http") for item in fontes)


def test_o_convite_de_auditoria_varia_e_leva_o_link():
    vistos = set()
    for _ in range(len(eugenia.CONVITES)):
        texto = eugenia.pedido_de_auditoria()
        assert "doi.org/10.5281/zenodo.24755871" in texto
        vistos.add(texto)
    assert len(vistos) >= 2


def test_convite_nao_repete_o_que_ja_saiu():
    primeiro = eugenia.pedido_de_auditoria()
    segundo = eugenia.pedido_de_auditoria(usados=primeiro)
    assert segundo != primeiro
