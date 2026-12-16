"""Ausência: pedido de ajuda, rodapé em toda publicação e arquivo que não perde nada."""

import pytest

import ausencia


@pytest.fixture
def arquivo(monkeypatch, tmp_path):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_KEY", raising=False)
    monkeypatch.setattr(ausencia, "ARQUIVO", str(tmp_path / "relatos.jsonl"))
    monkeypatch.setattr(ausencia, "ARQUIVO_EVENTOS", str(tmp_path / "eventos.jsonl"))
    monkeypatch.setattr(ausencia, "ativa", lambda: True)
    monkeypatch.setattr(ausencia, "ARQUIVO_MEMORIA", str(tmp_path / "angulo.json"))

    import tese

    monkeypatch.setattr(tese, "ARQUIVO", str(tmp_path / "tese.json"))
    return tmp_path


def test_pedido_de_ajuda_pede_informacao():
    texto = ausencia.pedido_de_ajuda()
    assert "comenta aqui" in texto.lower()
    assert "quando, onde e como" in texto


def test_o_pedido_de_noticia_fica_na_serie_de_ausencia(arquivo):
    """O texto do sumiço é do aviso de ausência: grudado num post comum vira frase solta."""
    import posts

    assert "Comenta aqui se você sabe dele" in ausencia.rodape()

    legenda = posts._com_rodape("conteúdo da série", "cinema")
    assert ausencia.rodape() not in legenda


def test_aviso_de_emergencia_nao_recebe_rodape(arquivo):
    import posts

    texto = "aviso de emergência"
    assert posts._com_rodape(texto, "emergencia") == texto


def test_comentario_fica_arquivado_mesmo_sem_noticia(arquivo):
    ausencia.anotar_comentario("força, doutor", "seguidor1")
    eventos = ausencia.eventos()
    assert eventos and eventos[0]["tipo"] == "comentario"
    assert eventos[0]["texto"] == "força, doutor"


def test_comentario_com_noticia_vira_relato(arquivo):
    ausencia.anotar_comentario("falei com ele ontem no centro", "seguidor2")
    relatos = ausencia.listar()
    assert relatos and "ontem" in relatos[0]["relato"]
    assert relatos[0]["ultima_vez"] == "ontem"


def test_resumo_junta_relatos_e_arquivo(arquivo):
    ausencia.anotar_mensagem("soube que ele está na delegacia", "123")
    resumo = ausencia.resumo()
    assert resumo["total"] >= 1
    assert resumo["com_noticia"]
    assert resumo["eventos"]


def test_sem_ausencia_nada_e_arquivado(monkeypatch, tmp_path):
    monkeypatch.setattr(ausencia, "ativa", lambda: False)
    monkeypatch.setattr(ausencia, "ARQUIVO_EVENTOS", str(tmp_path / "e.jsonl"))
    assert ausencia.anotar_comentario("oi", "x") is None


def test_slots_viram_pedido_de_informacao(arquivo, monkeypatch):
    monkeypatch.setattr(ausencia, "ARQUIVO_MEMORIA", str(arquivo / "angulo.json"))
    primeiro = ausencia.post_do_slot()
    segundo = ausencia.post_do_slot()
    import tese

    assert (primeiro["titulo"], primeiro["pergunta"]) != (segundo["titulo"], segundo["pergunta"])
    assert primeiro["titulo"] in [categoria["nome"] for categoria in tese.CATEGORIAS]
    assert ausencia.rodape() in primeiro["legenda"]


def test_angulos_giram_e_voltam_ao_comeco(arquivo, monkeypatch):
    monkeypatch.setattr(ausencia, "ARQUIVO_MEMORIA", str(arquivo / "angulo.json"))
    vistos = [ausencia.post_do_slot()["angulo"] for _ in range(len(ausencia.PAUTAS) + 1)]
    assert vistos[: len(ausencia.PAUTAS)] == list(range(len(ausencia.PAUTAS)))
    assert vistos[-1] == 0


def test_publicar_slot_so_com_ausencia(monkeypatch):
    monkeypatch.setattr(ausencia, "ativa", lambda: False)
    assert ausencia.publicar_slot() is None


def test_post_cita_o_documento_do_arquivo(arquivo):
    peca = ausencia.post_do_slot()
    assert "Documento no arquivo:" in peca["legenda"]
    assert "não está confirmado" in peca["legenda"]


def test_fala_do_pracinha_como_gente_da_gente(arquivo):
    peca = ausencia.post_do_slot()
    assert "Sou gente da gente" in peca["legenda"]
    assert "Força Expedicionária Brasileira" in peca["legenda"]


def test_sem_documento_o_fato_sai_sem_fonte(arquivo, monkeypatch):
    import caso

    monkeypatch.setattr(caso, "documentos", lambda: [])
    peca = ausencia.post_do_slot()
    assert "Documento no arquivo:" not in peca["legenda"]


def test_whatsapp_de_terceiro_entra_no_arquivo(monkeypatch, tmp_path):
    import asyncio

    import app as app_module
    import alerta

    gravados = []
    monkeypatch.setattr(ausencia, "anotar_mensagem",
                        lambda texto, autor="", canal="": gravados.append((texto, autor, canal)))
    monkeypatch.setattr(app_module.presenca, "registrar_resposta",
                        lambda texto, numero: {"autorizado": False})
    monkeypatch.setattr(alerta, "mandar", lambda *a, **k: None)
    asyncio.run(app_module._tratar_whatsapp("vi ele na rodoviária ontem", "5548999990000"))
    assert gravados == [("vi ele na rodoviária ontem", "5548999990000", "whatsapp")]
