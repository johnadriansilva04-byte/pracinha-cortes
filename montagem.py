"""Montagem do corte: capa na frente, narração por cima.

Todo corte abre com a capa e fecha com a chamada da vitrine. O texto vem do
`vitrine.roteiro`, que já sabe a palavra e a loja.
"""

import subprocess
import tempfile
from pathlib import Path

import imageio_ffmpeg

import narracao
import vitrine

LARGURA, ALTURA, FPS = 720, 1280, 30
SEGUNDOS_DE_CAPA = 1.2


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


def com_capa(video: Path, capa_png: Path, destino: Path) -> Path:
    """Põe a capa como primeiros quadros, sem tarja e sem perder o áudio."""
    _rodar(
        [
            "-loop", "1", "-t", str(SEGUNDOS_DE_CAPA), "-i", str(capa_png),
            "-i", str(video),
            "-filter_complex",
            f"[0:v]scale={LARGURA}:{ALTURA},fps={FPS},format=yuv420p[capa];"
            f"[1:v]scale={LARGURA}:{ALTURA},fps={FPS},format=yuv420p[corpo];"
            # a capa entrega o corpo com um corte suave: concat seco piscava na virada
            f"[capa][corpo]xfade=transition=fade:duration=0.35:offset={SEGUNDOS_DE_CAPA - 0.35:.2f}[v]",
            "-map", "[v]", "-map", "1:a?",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "26",
            "-c:a", "aac", "-movflags", "+faststart", str(destino),
        ]
    )
    return destino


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
    """Corte completo: foto de capa, corpo e chamada falada."""
    with tempfile.TemporaryDirectory() as pasta:
        cartao = Path(capa) if capa is not None and Path(capa).exists() else Path(pasta) / "capa.png"
        if cartao.parent == Path(pasta):
            # capa é foto ou quadro bom do próprio vídeo, nunca arte escrita
            _rodar(["-ss", "1", "-i", str(video), "-frames:v", "1",
                    "-vf", f"scale={LARGURA}:{ALTURA}:force_original_aspect_ratio=increase,crop={LARGURA}:{ALTURA}",
                    str(cartao)])
        com_capa(video, cartao, Path(pasta) / "com-capa.mp4")
        texto = vitrine.roteiro(segundos, indice, categoria, ideia, venda)
        final = com_narracao(Path(pasta) / "com-capa.mp4", texto, destino)
        if final != destino:
            Path(final).replace(destino)
    return destino
