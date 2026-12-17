"""Narração por cima: entende o que o vídeo mostra, escreve a fala e abaixa o som original.

O filme de arquivo é mudo, então a narração é a história. Quando o vídeo tem fala,
a voz original fica baixa e entra a narração nova por cima.
"""

import os
import asyncio
import re
import subprocess
import tempfile
from pathlib import Path

import imageio_ffmpeg

import cinema

VOZ_PADRAO = "pt-BR-AntonioNeural"
# locutor de rádio: um pouco mais rápido e um tom acima, senão o Antônio sai arrastado
VOZ_RITMO = os.environ.get("VOZ_RATE") or "+12%"
VOZ_TOM = os.environ.get("VOZ_PITCH") or "+4Hz"
VOLUME_ORIGINAL = 0.22


def _ffmpeg() -> str:
    return imageio_ffmpeg.get_ffmpeg_exe()


def _rodar(argumentos: list[str]) -> None:
    resultado = subprocess.run([_ffmpeg(), "-y", *argumentos], capture_output=True, text=True)
    if resultado.returncode != 0:
        raise RuntimeError(resultado.stderr[-400:] or "ffmpeg falhou")


def _sem_repeticao(texto: str) -> str:
    """O mesmo trecho dito duas vezes na abertura era o defeito mais ouvido."""
    vistas: set[str] = set()
    unicas: list[str] = []
    for frase in re.split(r"(?<=[.!?])\s+", texto):
        chave = re.sub(r"\W+", "", frase.lower())
        if chave and chave in vistas:
            continue
        vistas.add(chave)
        unicas.append(frase)
    return " ".join(unicas)


def roteiro(filme: dict, segundos: int = 45, fio: str = "", fecho: str = "") -> str:
    """Fala do corte: o fio da temporada, o que o filme é e por que aquilo importa."""
    partes = [
        fio,
        filme["gancho"],
        f"{filme['titulo']}, {filme['ano']}, acervo {filme['acervo']}.",
        filme["fato"],
        filme["dica"],
        fecho or cinema.fecho("cinema"),
    ]
    texto = " ".join(parte for parte in partes if parte)
    texto = _sem_repeticao(texto)
    limite = int(segundos * 13)
    return texto if len(texto) <= limite else texto[: limite - 1].rsplit(" ", 1)[0] + "."


async def falar(texto: str, destino: Path) -> bool:
    try:
        import edge_tts

        await edge_tts.Communicate(texto, VOZ_PADRAO, rate=VOZ_RITMO, pitch=VOZ_TOM).save(str(destino))
        return destino.exists() and destino.stat().st_size > 1000
    except Exception as exc:
        print(f"[narracao] voz não saiu: {exc}", flush=True)
        return False


def falar_sincrono(texto: str, destino: Path) -> bool:
    """O edge_tts é assíncrono; quem monta vídeo trabalha em série e em outra thread."""
    import concurrent.futures

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return bool(pool.submit(asyncio.run, falar(texto, destino)).result())


def duracao(arquivo: Path) -> float:
    """Segundos do arquivo, lidos do próprio ffmpeg."""
    saida = subprocess.run([_ffmpeg(), "-i", str(arquivo)], capture_output=True, text=True)
    achado = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", saida.stderr)
    if not achado:
        return 0.0
    return int(achado.group(1)) * 3600 + int(achado.group(2)) * 60 + float(achado.group(3))


def tem_som(arquivo: Path) -> bool:
    resultado = subprocess.run([_ffmpeg(), "-i", str(arquivo)], capture_output=True, text=True)
    return "Audio:" in resultado.stderr


def misturar(video: Path, voz: Path, destino: Path) -> Path:
    """Voz no lugar do som do vídeo: duas falas no mesmo canal viram ruído.

    Se a fala passar da imagem, o último quadro se estica — cortar o fim comeria
    justamente o fecho, que é onde está a palavra da série.
    """
    folga = duracao(video) - duracao(voz)
    sobra = -folga
    # fala curta demais: estica de leve em vez de deixar o fim mudo
    if folga > 0.8:
        alvo = max(0.88, duracao(voz) / duracao(video))
        esticada = destino.with_name(destino.stem + "-lenta.mp3")
        _rodar(["-i", str(voz), "-filter:a", f"atempo={alvo:.3f}", "-c:a", "libmp3lame", "-q:a", "4", str(esticada)])
        voz = esticada
        sobra = duracao(voz) - duracao(video)
    if sobra > 0.1:
        _rodar(
            [
                "-i", str(video), "-i", str(voz),
                "-filter_complex",
                f"[0:v]tpad=stop_mode=clone:stop_duration={sobra + 0.3:.2f},setsar=1[v];[1:a]apad[a]",
                "-map", "[v]", "-map", "[a]",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "128k", "-shortest", str(destino),
            ]
        )
        return destino
    # silêncio até o fim para o áudio não morrer antes da imagem
    _rodar(
        [
            "-i", str(video), "-i", str(voz),
            "-filter_complex", "[1:a]apad[voz]",
            "-map", "0:v", "-map", "[voz]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-shortest", str(destino),
        ]
    )
    return destino


def narrar(
    filme: dict, corte: Path, destino: Path | None = None, segundos: int = 45, fio: str = "", fecho: str = ""
) -> Path:
    """Corta, fala e entrega o vídeo com a narração do Pracinha por cima."""
    destino = destino or corte.with_name(corte.stem + "-narrado.mp4")
    with tempfile.TemporaryDirectory() as pasta:
        voz = Path(pasta) / "voz.mp3"
        texto = roteiro(filme, segundos, fio, fecho)
        if not asyncio.run(falar(texto, voz)):
            return corte
        return misturar(corte, voz, destino)


def transcrever(video: Path) -> str:
    """Entende a fala do vídeo original, quando a máquina tem Whisper instalado."""
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        return ""
    modelo = WhisperModel("small", device="cpu", compute_type="int8")
    trechos, _ = modelo.transcribe(str(video), language="pt", vad_filter=True)
    return " ".join(t.text.strip() for t in trechos).strip()


def da_filme(filme_id: str) -> dict | None:
    return next((f for f in cinema.FILMES if f["id"] == filme_id), None)
