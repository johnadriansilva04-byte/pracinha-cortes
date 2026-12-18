"""Montagem do corte: filme em movimento de cara, narração por cima.

Nada de capa parada na frente atrasando o gancho: o corte abre no corpo,
com a chamada falada. A capa é do post, fora do vídeo. O texto vem do
`vitrine.roteiro`, que já sabe a palavra e a loja.
"""

import subprocess
import tempfile
from pathlib import Path

import imageio_ffmpeg

import narracao
import vitrine

LARGURA, ALTURA, FPS = 720, 1280, 30


def _ffmpeg() -> str:
    return imageio_ffmpeg.get_ffmpeg_exe()


def _rodar(argumentos: list[str]) -> None:
    try:
        resultado = subprocess.run(
            [_ffmpeg(), "-y", *argumentos], capture_output=True, text=True, timeout=180
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("ffmpeg demorou demais e foi interrompido") from exc
    if resultado.returncode != 0:
        raise RuntimeError(resultado.stderr[-400:] or "ffmpeg falhou")


def com_narracao(video: Path, texto: str, destino: Path) -> Path:
    """Fala o roteiro e mistura com o som que já existe no corte."""
    with tempfile.TemporaryDirectory() as pasta:
        voz = Path(pasta) / "voz.mp3"
        if not narracao.falar_sincrono(texto, voz):
            return video
        return narracao.misturar(video, voz, destino)


def montar_corte(
    video: Path,
    categoria: str,
    segundos: int,
    destino: Path,
    ideia: str = "",
    indice: int = 0,
    venda: bool = False,
    capa: Path | None = None,
) -> Path:
    """Corte completo: corpo em movimento e chamada falada.

    Sem capa na frente e sem arte gerada: a capa do post é foto da
    caixa ou quadro bom do vídeo, entregue fora do corpo.
    """
    with tempfile.TemporaryDirectory() as pasta:
        texto = vitrine.roteiro(segundos, indice, categoria, ideia, venda)
        final = com_narracao(video, texto, destino)
        if final != destino:
            Path(final).replace(destino)
    return destino
