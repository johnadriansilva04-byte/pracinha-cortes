"""Traiva do travamento eterno: voz/candidato/render sem teto matavam o motor.

19/12: coleta rodava (filmes-usados.json atualizando) mas nenhum mp4 subia
desde a véspera — um caminho sem teto segurava _TRAVA_RENDER e todos os
trabalhos seguintes enfileiravam atrás, em silêncio.
"""

import asyncio
import sys
import time
import types

import pytest

import coleta
import video
import worker_cortes


def test_voz_travada_vira_sem_audio_rapido(monkeypatch, tmp_path):
    """video._voz chamava edge_tts...save() sem teto (o conserto anterior
    pôs teto só em narracao.falar_sincrono): stream engasgado = motor morto."""
    falso = types.ModuleType("edge_tts")

    class Comunicacao:
        def __init__(self, *a, **k):
            pass

        async def save(self, destino):
            await asyncio.sleep(30)  # stream que nunca entrega

    falso.Communicate = Comunicacao
    monkeypatch.setitem(sys.modules, "edge_tts", falso)
    monkeypatch.setattr(video, "TETO_VOZ_SEG", 0.2)
    inicio = time.monotonic()
    assert asyncio.run(video._voz("gancho forte", tmp_path / "voz.mp3")) is False
    assert time.monotonic() - inicio < 5


def test_candidato_remoto_tem_teto_curto(monkeypatch, tmp_path):
    """Cada candidato tinha ffmpeg timeout=600s com input remoto instável."""
    visto = {}

    def cortar(origem, destino, segundos, inicio, com_som=True, teto=600):
        visto["teto"] = teto
        raise RuntimeError("fonte lenta")

    monkeypatch.setattr(coleta, "cortar_em_vertical", cortar)
    item = {"url": "https://exemplo.test/filme.mp4", "titulo": "lento"}
    assert coleta._cortar_candidato(item, tmp_path, 1, 6.0, coleta.random.Random(1)) is None
    assert visto["teto"] <= 90


def test_cena_respeita_deadline_e_nao_soma_candidatos(monkeypatch, tmp_path):
    """Cena somava 4+3+4 tentativas: com deadline, candidato lento não
    segura a cena (nem o render) além do teto."""
    import cinema
    import material_livre
    import tema

    tentativas = []

    def candidato_lento(item, pasta, indice, segundos, sorte, teto=75):
        tentativas.append(teto)
        time.sleep(0.12)
        return None

    filmes = [{"id": f"f{i}", "titulo": f"Filme {i}"} for i in range(6)]
    monkeypatch.setattr(coleta, "_usados_persistidos", lambda: set())
    monkeypatch.setattr(coleta, "_cortar_candidato", candidato_lento)
    monkeypatch.setattr(coleta, "_buscar_tematico", lambda termo: [])
    monkeypatch.setattr(cinema, "filmes", lambda serie: filmes)
    monkeypatch.setattr(tema, "escolher", lambda itens, *a, **k: list(itens))
    monkeypatch.setattr(tema, "termos_de_busca", lambda *a, **k: ["guerra"])
    monkeypatch.setattr(material_livre, "buscar_fotos", lambda termo: [])
    inicio = time.monotonic()
    saida = coleta.trecho_de_fundo(
        tmp_path, 1, 6.0, 7, serie="cinema", tema_texto="guerra", teto_seg=0.3
    )
    assert saida is None
    assert time.monotonic() - inicio < 2
    assert len(tentativas) <= 3  # parou no deadline, não tentou o catálogo todo
    assert all(t <= 0.3 for t in tentativas)  # teto do candidato cabe no restante


def test_render_estoura_teto_e_solta_a_trava(monkeypatch):
    """Deadline total: erro claro e o próximo trabalho entra, sem fila morta."""
    monkeypatch.setattr(worker_cortes, "TETO_RENDER_SEG", 0.2)
    with pytest.raises(RuntimeError, match="teto"):
        asyncio.run(worker_cortes._renderizar(time.sleep, 2))
    assert not worker_cortes._TRAVA_RENDER.locked()
    assert asyncio.run(worker_cortes._renderizar(lambda: "ok")) == "ok"


def test_narrar_usa_voz_com_teto(monkeypatch, tmp_path):
    """narracao.narrar chamava asyncio.run(falar(...)) sem teto, duas vezes."""
    import narracao

    chamadas = []
    monkeypatch.setattr(narracao, "roteiro", lambda *a, **k: "texto")
    monkeypatch.setattr(
        narracao, "falar_sincrono", lambda texto, voz: chamadas.append(texto) or False
    )
    corte = tmp_path / "corte.mp4"
    corte.write_bytes(b"x")
    assert narracao.narrar({}, corte, tmp_path / "saida.mp4", 45) == corte
    assert chamadas == ["texto"]
