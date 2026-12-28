"""Horário Kids (ordem do dono 28/12/2026): desenho antigo já vem
com fala — corte 9:16 com áudio original e legenda, sem narração
por cima, sem voz do Pracinha e sem música sobre o desenho.
"""
from pathlib import Path

from novo import midia


def test_legenda_kids_tem_selo_tema_e_cta(tmp_path):
    leg = midia.legenda_kids(
        {"tema": "Steamboat Willie, 1928", "cta": "KIDS"},
        40.0, "HORÁRIO KIDS", tmp_path / "legenda.ass")
    texto = Path(leg["arquivo"]).read_text(encoding="utf-8")
    assert "HORÁRIO KIDS" in texto
    assert "Steamboat Willie, 1928" in texto
    assert "Comenta a palavra KIDS" in texto
    assert leg["aprovado"]


def test_corte_kids_leva_audio_original():
    import inspect
    fonte = inspect.getsource(midia.cortar)
    assert "audio_original" in fonte
    assert "concat=n={n}:v=1:a=1" in fonte


def test_montar_kids_sem_voz_nem_musica():
    import inspect
    fonte = inspect.getsource(midia.montar_kids)
    assert "loudnorm=I=-14" in fonte
    assert "narrar" not in fonte
    assert "_trilha" not in fonte


def test_montar_kids_loudnorm_medida_e_correcao():
    # Betty Boop 28/12 reprovou audio_lufs_-14_aprox com loudnorm
    # de passada única em desenho antigo quieto com pico alto.
    import inspect
    fonte = inspect.getsource(midia.montar_kids)
    assert "measured_I=" in fonte
    assert "linear=true" in fonte
    assert "acompressor" in fonte


def test_legenda_kids_fecho_pergunta_e_cta(tmp_path):
    leg = midia.legenda_kids(
        {"tema": "Você sabe o nome desse desenho de 1930?",
         "cta": "KIDS",
         "roteiro": "Você sabe o nome? Qual cena ficou na tua cabeça? "
                    "Comenta a palavra KIDS."},
        40.0, "HORÁRIO KIDS", tmp_path / "legenda.ass")
    texto = Path(leg["arquivo"]).read_text(encoding="utf-8")
    assert "Você sabe o nome desse desenho de 1930?" in texto
    assert "Qual cena ficou na tua cabeça?" in texto
    assert "Comenta a palavra KIDS" in texto
