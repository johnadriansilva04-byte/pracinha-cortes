"""Trava da voz local: edge falhou/estourou, o piper é chamado — mudo nunca é ok."""

import asyncio
import sys
import types
from pathlib import Path

import narracao
import video
import voz_local


def _edge_quebrado(monkeypatch):
    falso = types.ModuleType("edge_tts")

    class Comunicacao:
        def __init__(self, *a, **k):
            pass

        async def save(self, destino):
            raise RuntimeError("handshake quebrado")

        def stream(self):
            raise RuntimeError("handshake quebrado")

    falso.Communicate = Comunicacao
    monkeypatch.setitem(sys.modules, "edge_tts", falso)


def test_sem_modelo_configurado_devolve_false(monkeypatch, tmp_path):
    monkeypatch.delenv("PIPER_MODEL", raising=False)
    assert voz_local.disponivel() is False
    assert voz_local.falar("gancho forte", tmp_path / "voz.mp3") is False


def test_video_chama_piper_quando_edge_falha(monkeypatch, tmp_path):
    _edge_quebrado(monkeypatch)
    chamadas = []

    def piper(texto, destino, teto_seg=None):
        chamadas.append(texto)
        Path(destino).write_bytes(b"x" * 2048)
        return True

    monkeypatch.setattr(video.voz_local, "falar", piper)
    assert asyncio.run(video._voz("gancho forte", tmp_path / "voz.mp3")) is True
    assert chamadas == ["gancho forte"]


def test_video_chama_piper_quando_edge_estoura_o_teto(monkeypatch, tmp_path):
    falso = types.ModuleType("edge_tts")

    class Comunicacao:
        def __init__(self, *a, **k):
            pass

        async def save(self, destino):
            await asyncio.sleep(30)  # stream que nunca entrega

    falso.Communicate = Comunicacao
    monkeypatch.setitem(sys.modules, "edge_tts", falso)
    monkeypatch.setattr(video, "TETO_VOZ_SEG", 0.2)
    chamadas = []
    monkeypatch.setattr(
        video.voz_local, "falar",
        lambda texto, destino, teto_seg=None: chamadas.append(texto) or True,
    )
    assert asyncio.run(video._voz("gancho forte", tmp_path / "voz.mp3")) is True
    assert chamadas == ["gancho forte"]


def test_narracao_chama_piper_quando_edge_falha(monkeypatch, tmp_path):
    _edge_quebrado(monkeypatch)
    chamadas = []

    def piper(texto, destino, teto_seg=None):
        chamadas.append(texto)
        Path(destino).write_bytes(b"x" * 2048)
        return True

    monkeypatch.setattr(narracao.voz_local, "falar", piper)
    destino = tmp_path / "voz.mp3"
    destino.with_suffix(".marcas.json").write_text("[]", encoding="utf-8")
    assert asyncio.run(narracao.falar("história do filme", destino)) is True
    assert chamadas == ["história do filme"]
    # piper não tem marca de palavra: marca velha do edge não pode ficar
    assert not destino.with_suffix(".marcas.json").exists()
