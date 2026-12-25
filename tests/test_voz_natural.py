"""Voz fluida: sem atempo pra baixo e sem chiado de fundo."""
import json
import pathlib

import narracao
import voz_kokoro


def test_ritmo_natural_nao_arrasta():
    assert 1.0 <= voz_kokoro.SPEED <= 1.12
    assert max(voz_kokoro.PAUSAS.values()) <= 0.35


def test_colagem_limpa_o_piso_da_voz():
    codigo = pathlib.Path(voz_kokoro.__file__).read_text(encoding="utf-8")
    assert "afftdn" in codigo
    assert "agate" in codigo
    assert "speed=0.95" not in codigo


def _misturar(monkeypatch, d_video, d_voz):
    chamadas = []
    monkeypatch.setattr(narracao, "duracao",
                        lambda a: d_voz if "voz" in str(a) else d_video)
    monkeypatch.setattr(narracao, "_rodar",
                        lambda cmd, *a, **k: chamadas.append([str(c) for c in cmd]))
    narracao.misturar(pathlib.Path("video.mp4"), pathlib.Path("voz.mp3"),
                      pathlib.Path("saida.mp4"))
    return chamadas


def test_fala_curta_encurta_a_imagem_em_vez_de_desacelerar(monkeypatch):
    chamadas = _misturar(monkeypatch, d_video=40.0, d_voz=30.0)
    texto = json.dumps(chamadas)
    assert "atempo" not in texto, "voz não pode ser esticada pra baixo"
    assert "lenta" not in texto
