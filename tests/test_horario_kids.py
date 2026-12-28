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
