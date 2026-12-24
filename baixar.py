"""Trazer o vídeo de fora: YouTube, Drive, link direto.

O celular manda link, não arquivo. YouTube e afins precisam do yt-dlp; link direto
de mp4 vai por HTTP. O que chega é sempre um arquivo local, porque o ffmpeg corta
melhor em disco do que em fluxo de rede.
"""

import os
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
    except ImportError as exc:
        raise RuntimeError("yt-dlp não instalado no motor") from exc

    # O YouTube recusa IP de servidor em um cliente e entrega em outro: vale tentar os três.
    tentativas = (
        {"format": "bv*[height<=1080]+ba/b[height<=1080]/b"},
        {"format": "b[height<=720]/b", "extractor_args": {"youtube": {"player_client": ["tv_simply", "android_vr"]}}},
        {"format": "b", "extractor_args": {"youtube": {"player_client": ["ios", "web_embedded"]}}},
    )
    erro = ""
    for extra in tentativas:
        opcoes = {
            "outtmpl": str(destino),
            "merge_output_format": "mp4",
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "socket_timeout": 20,
            "retries": 1,
            "fragment_retries": 1,
            "extractor_retries": 1,
            "max_filesize": 500 * 1024 * 1024,
            **extra,
        }
        try:
            with yt_dlp.YoutubeDL(opcoes) as baixador:
                baixador.download([url])
        except Exception as exc:
            erro = str(exc)[:200]
            print(f"[baixar] yt-dlp falhou, próxima configuração: {erro}", flush=True)
            continue
        if destino.exists() and destino.stat().st_size > 0:
            return destino
        achados = sorted(destino.parent.glob(destino.stem + ".*"))
        if achados and achados[0].stat().st_size > 0:
            return achados[0]
    if "403" in erro or "Forbidden" in erro:
        raise RuntimeError(
            "o YouTube bloqueou o download deste servidor (403). "
            "Sobe o arquivo .mp4 no painel, em Meus vídeos, ou manda um link direto do arquivo."
        )
    raise RuntimeError(erro or "o vídeo não chegou")


def _direto(url: str, destino: Path) -> Path:
    """Escreve em .part: download que morre no meio não deixa vídeo quebrado."""
    parcial = destino.with_name(destino.name + ".part")
    try:
        with httpx.stream("GET", url, follow_redirects=True, timeout=120) as resposta:
            resposta.raise_for_status()
            baixado = 0
            with parcial.open("wb") as arquivo:
                for pedaco in resposta.iter_bytes(1024 * 256):
                    baixado += len(pedaco)
                    if baixado > 500 * 1024 * 1024:
                        raise RuntimeError("vídeo grande demais para o motor free")
                    arquivo.write(pedaco)
        os.replace(parcial, destino)
    except BaseException:
        parcial.unlink(missing_ok=True)
        raise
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
