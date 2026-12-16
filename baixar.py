"""Trazer o vídeo de fora: YouTube, Drive, link direto.

O celular manda link, não arquivo. YouTube e afins precisam do yt-dlp; link direto
de mp4 vai por HTTP. O que chega é sempre um arquivo local, porque o ffmpeg corta
melhor em disco do que em fluxo de rede.
"""

import subprocess
import sys
from pathlib import Path

import httpx

SITES = (
    "youtube.com",
    "youtu.be",
    "vimeo.com",
    "facebook.com",
    "instagram.com",
    "tiktok.com",
)


def precisa_de_ytdlp(url: str) -> bool:
    baixo = (url or "").lower()
    return any(site in baixo for site in SITES)


def _ytdlp(url: str, destino: Path) -> Path:
    try:
        import yt_dlp
    except ImportError:
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "--quiet", "yt-dlp"], check=True
        )
        import yt_dlp

    opcoes = {
        "outtmpl": str(destino),
        "format": "bv*[height<=1080]+ba/b[height<=1080]/b",
        "merge_output_format": "mp4",
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
    }
    with yt_dlp.YoutubeDL(opcoes) as baixador:
        baixador.download([url])
    if not destino.exists():
        achados = sorted(destino.parent.glob(destino.stem + ".*"))
        if not achados:
            raise RuntimeError("o vídeo não chegou")
        return achados[0]
    return destino


def _direto(url: str, destino: Path) -> Path:
    with httpx.stream("GET", url, follow_redirects=True, timeout=120) as resposta:
        resposta.raise_for_status()
        with destino.open("wb") as arquivo:
            for pedaco in resposta.iter_bytes(1024 * 256):
                arquivo.write(pedaco)
    return destino


def de_url(url: str, destino: Path | str) -> Path:
    """Baixa o vídeo do endereço e devolve o arquivo local."""
    endereco = (url or "").strip()
    if not endereco.startswith("http"):
        raise ValueError("endereço inválido")
    arquivo = Path(destino)
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    if precisa_de_ytdlp(endereco):
        return _ytdlp(endereco, arquivo)
    return _direto(endereco, arquivo)
