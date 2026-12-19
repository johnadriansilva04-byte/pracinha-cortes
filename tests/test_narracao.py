"""Legenda queimada: cada palavra acende no tempo da voz, sem página de uma palavra só."""

import re

import narracao


def _marcas(texto: str, passo: float = 0.28) -> list[dict]:
    marcas, relogio = [], 0.0
    for palavra in texto.split():
        marcas.append({"palavra": palavra, "inicio": relogio, "fim": relogio + passo * 0.8})
        relogio += passo
    return marcas


def _dialogos(ass: str) -> list[tuple[float, float, str]]:
    linhas = []
    for linha in ass.splitlines():
        if not linha.startswith("Dialogue:"):
            continue
        partes = linha.split(",", 9)
        inicio = _segundos(partes[1])
        fim = _segundos(partes[2])
        linhas.append((inicio, fim, partes[9]))
    return linhas


def _segundos(marca: str) -> float:
    hora, minuto, resto = marca.strip().split(":")
    return int(hora) * 3600 + int(minuto) * 60 + float(resto)


def _sem_marcacao(texto: str) -> str:
    return re.sub(r"\{[^}]*\}", "", texto).replace("\\N", " ")


def test_marcas_dao_o_tempo_real_de_cada_palavra():
    texto = "O INCE levava filmes científicos às escolas por caminhão, sem som."
    marcas = _marcas(texto)
    dialogos = _dialogos(narracao.legendas(texto, marcas[-1]["fim"], marcas=marcas))

    assert dialogos
    assert dialogos[0][0] == 0.0
    for inicio, fim, corpo in dialogos:
        assert "{\\k" in corpo
        assert fim > inicio


def test_karaoke_cobre_exatamente_a_janela_da_legenda():
    texto = "O Brasil de 1938 aprendia ciência no cinema antes da televisão."
    marcas = _marcas(texto)
    for atraso in (0.0, 2.0):
        for inicio, fim, corpo in _dialogos(
            narracao.legendas(texto, marcas[-1]["fim"], marcas=marcas, atraso=atraso)
        ):
            passos = [int(p) for p in re.findall(r"\\k(\d+)", corpo)]
            assert abs(sum(passos) / 100 - (fim - inicio)) < 0.08


def test_atraso_empurra_a_legenda_sem_desalinhar_o_karaoke():
    texto = "Em 1938 o caminhão do INCE parava na porta da escola."
    marcas = _marcas(texto)

    sem = _dialogos(narracao.legendas(texto, marcas[-1]["fim"], marcas=marcas))
    com = _dialogos(narracao.legendas(texto, marcas[-1]["fim"], marcas=marcas, atraso=2.8))

    assert abs(com[0][0] - (sem[0][0] + 2.8)) < 0.02
    for (_, _, antes), (_, _, depois) in zip(sem, com):
        assert re.findall(r"\\k(\d+)", antes) == re.findall(r"\\k(\d+)", depois)


def test_nao_sobra_pagina_de_uma_palavra():
    texto = "O INCE levava filmes científicos às escolas por caminhão, sem som."
    marcas = _marcas(texto)
    dialogos = _dialogos(narracao.legendas(texto, marcas[-1]["fim"], marcas=marcas))

    for indice, (_, _, corpo) in enumerate(dialogos):
        palavras = _sem_marcacao(corpo).split()
        if indice:
            assert len(palavras) >= 3, corpo


def test_palavra_nao_atravessa_o_ponto_da_frase():
    blocos = [
        [{"palavra": "Terminou", "inicio": 0.0, "fim": 0.5}, {"palavra": "aqui.", "inicio": 0.5, "fim": 1.0}],
        [{"palavra": "Nova", "inicio": 1.2, "fim": 1.4}],
    ]
    narracao._sem_orfas(blocos)

    assert [m["palavra"] for m in blocos[1]] == ["Nova"]


def test_sem_marcas_a_legenda_ainda_sai():
    texto = "Em 1938 o INCE levava filmes às escolas. A criançada via a aranha na tela."
    ass = narracao.legendas(texto, 8.0)

    dialogos = _dialogos(ass)
    assert dialogos
    assert dialogos[0][0] == 0.0
    assert all("\\N" not in corpo or corpo.count("\\N") == 1 for _, _, corpo in dialogos)


def test_teto_total_do_falar_sincrono_inclui_o_piper(monkeypatch, tmp_path):
    """Edge estourou e o piper salvou depois do teto do edge: o total é a
    soma dos dois, senão o reserva nascia morto pelo relógio."""
    import asyncio
    import time

    async def falar_devagar(texto, destino):
        await asyncio.sleep(0.5)  # edge estourou, piper entregou
        return True

    monkeypatch.setattr(narracao, "falar", falar_devagar)
    monkeypatch.setattr(narracao, "TETO_VOZ_SEG", 0.2)
    monkeypatch.setattr(narracao.voz_local, "disponivel", lambda: True)
    monkeypatch.setattr(narracao.voz_local, "teto", lambda: 5.0)
    inicio = time.monotonic()
    assert narracao.falar_sincrono("texto", tmp_path / "voz.mp3") is True
    assert time.monotonic() - inicio < 5
