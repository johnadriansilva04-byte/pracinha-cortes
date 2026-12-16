"""Um trecho do acervo rende vários cortes: a voz conta a pesquisa, a imagem só ilustra.

A regra é a do doutor: a história é uma só, a que a pesquisa achou. O filme empresta
a imagem, nunca conta outra história por cima.
"""

import math
import re
import subprocess
import tempfile
from pathlib import Path

import imageio_ffmpeg

import cinema
import narracao
import worker_cortes

JANELA = 300  # cinco minutos de filme rendem a leva inteira
MIN_SEG, MAX_SEG = 14, 40


def _duracao(arquivo: Path) -> float:
    resultado = subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-i", str(arquivo)], capture_output=True, text=True
    )
    achado = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", resultado.stderr)
    if not achado:
        return 0.0
    horas, minutos, segundos = achado.groups()
    return int(horas) * 3600 + int(minutos) * 60 + float(segundos)


def beats(texto: str, quantos: int = 3) -> list[str]:
    """Quebra a pesquisa em falas inteiras: cada corte tem começo, meio e fim."""
    frases = [f.strip() for f in re.split(r"(?<=[.!?])\s+", (texto or "").strip()) if f.strip()]
    if not frases:
        return []
    quantos = max(1, min(quantos, len(frases)))
    alvo = len(" ".join(frases)) / quantos
    blocos: list[str] = []
    atual = ""
    for frase in frases:
        if atual and len(atual) + len(frase) > alvo and len(blocos) < quantos - 1:
            blocos.append(atual.strip())
            atual = frase
        else:
            atual = f"{atual} {frase}".strip()
    if atual:
        blocos.append(atual.strip())
    return blocos


def clipes(
    url: str,
    destino: Path,
    inicio: float,
    quantos: int = 6,
    segundos: int = 3,
    janela: float = 120.0,
    pasta: Path | None = None,
) -> Path:
    """Corta a cada três segundos e junta: uma imagem parada não segura ninguém."""
    pasta = Path(pasta or destino.parent)
    pasta.mkdir(parents=True, exist_ok=True)
    passo = janela / max(1, quantos)
    pedacos: list[Path] = []
    for indice in range(quantos):
        pedaco = pasta / f"pedaco-{indice:02d}.mp4"
        worker_cortes.cortar_em_vertical(url, pedaco, segundos, inicio + indice * passo)
        pedacos.append(pedaco)
    lista = pasta / "lista.txt"
    lista.write_text("".join(f"file '{p.name}'\n" for p in pedacos), encoding="utf-8")
    subprocess.run(
        [
            imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-f", "concat", "-safe", "0",
            "-i", str(lista), "-c", "copy", str(destino),
        ],
        capture_output=True,
        check=True,
    )
    return destino


def montar(
    filme: dict, texto: str, quantos: int = 3, pasta: Path | None = None
) -> list[dict]:
    """Devolve os cortes prontos, cada um com a sua fala da pesquisa por cima."""
    url, duracao = cinema.dados_do_arquivo(filme)
    inicio_da_janela = max(5.0, duracao * 0.35)
    passo = JANELA / max(1, quantos)

    trabalhar = Path(pasta) if pasta else Path(tempfile.mkdtemp(prefix="montagem-"))
    trabalhar.mkdir(parents=True, exist_ok=True)

    cortes: list[dict] = []
    for indice, fala in enumerate(beats(texto, quantos)):
        voz = trabalhar / f"voz-{indice}.mp3"
        if not narracao.falar_sincrono(fala, voz):
            print(f"[montagem] a voz do corte {indice} não saiu", flush=True)
            continue
        segundos = min(MAX_SEG, max(MIN_SEG, math.ceil(_duracao(voz)) + 1))
        inicio = inicio_da_janela + indice * passo
        quantos = max(3, math.ceil(segundos / 3))
        corte = clipes(
            url,
            trabalhar / f"corte-{indice}.mp4",
            inicio,
            quantos=quantos,
            segundos=3,
            janela=passo,
            pasta=trabalhar / f"pedacos-{indice}",
        )
        pronto = narracao.misturar(corte, voz, trabalhar / f"pronto-{indice}.mp4")
        cortes.append(
            {
                "serie": filme.get("serie") or "cinema",
                "video": str(pronto),
                "fala": fala,
                "legenda": fala,
                "inicio": inicio,
                "segundos": segundos,
            }
        )
    return cortes
