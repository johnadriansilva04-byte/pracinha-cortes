"""Motor de coleta: baixa o material que já existe e corta. Só isso.

Filme, vídeo de fora, foto ou trecho de arquivo entram aqui e saem como
corte bruto em 9:16. Este motor não narra, não legenda, não põe vinheta
nem trilha: quem edita é o `editor`, e só depois que o corte bruto existe
e confere (arquivo no disco, duração maior que zero).
"""

import random
import shutil
import subprocess
from pathlib import Path

import baixar
import cinema

LARGURA, ALTURA = 720, 1280


def _rodar(comando: list[str]) -> None:
    try:
        resultado = subprocess.run(comando, capture_output=True, text=True, timeout=600)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("ffmpeg demorou demais e foi interrompido") from exc
    if resultado.returncode != 0:
        raise RuntimeError(resultado.stderr[-400:] or "ffmpeg falhou")


def duracao(arquivo: Path) -> float:
    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        try:
            resultado = subprocess.run(
                [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(arquivo)],
                capture_output=True,
                text=True,
                timeout=60,
            )
            return float(resultado.stdout.strip())
        except (ValueError, subprocess.TimeoutExpired):
            pass
    return 0.0


def conferir(bruto: Path) -> Path:
    """O OK da coleta: sem arquivo válido, o editor nem começa."""
    if not bruto.exists() or bruto.stat().st_size == 0:
        raise RuntimeError("a coleta não entregou corte bruto")
    return bruto


def cortar_em_vertical(
    origem: Path | str,
    destino: Path,
    segundos: float = 45,
    inicio: float | None = None,
    com_som: bool = True,
) -> Path:
    """Tira um pedaço do material existente e entrega em 9:16, sem editar."""
    if inicio is None:
        total = duracao(origem) if isinstance(origem, Path) else 0.0
        if total < segundos + 5:
            raise RuntimeError("material curto demais para cortar")
        inicio = max(5.0, total * 0.35)
    filtro = (
        f"scale={LARGURA}:{ALTURA}:force_original_aspect_ratio=increase,"
        f"crop={LARGURA}:{ALTURA},fps=30,format=yuv420p"
    )
    _rodar(
        [
            "ffmpeg", "-y", "-ss", f"{inicio:.1f}", "-i", str(origem), "-t", str(segundos),
            "-vf", filtro, "-c:v", "libx264", "-preset", "veryfast", "-crf", "26",
            * (["-c:a", "aac", "-b:a", "96k"] if com_som else ["-an"]),
            "-movflags", "+faststart", str(destino),
        ]
    )
    return conferir(destino)


def corte_do_filme(filme: dict, pasta: Path, segundos: int) -> Path:
    """Baixa (ou busca o trecho) e corta: entrega o bruto para o editor."""
    url_filme, total = cinema.dados_do_arquivo(filme)
    inicio = max(5.0, total * 0.35) if total > segundos + 5 else None
    try:
        return cortar_em_vertical(url_filme, pasta / "corte.mp4", segundos, inicio)
    except RuntimeError:
        origem = pasta / "filme.mp4"
        cinema.baixar(filme, origem)
        return cortar_em_vertical(origem, pasta / "corte.mp4", segundos)


def fonte_de_url(url: str, pasta: Path) -> Path:
    """Baixa o vídeo de fora e confere se ele serve para cortar."""
    fonte = baixar.de_url(url, pasta / "fonte.mp4")
    if duracao(fonte) < 20:
        raise RuntimeError("vídeo curto demais para cortar")
    return fonte


def trecho_de_fundo(pasta: Path, indice: int, segundos: float, semente: int, serie: str = "") -> Path | None:
    """Trecho curto de filme real do catálogo, para o editor pôr texto por cima."""
    try:
        catalogo = cinema.filmes(serie or "cinema") or list(cinema.FILMES)
    except Exception:
        catalogo = list(cinema.FILMES)
    if not catalogo:
        return None
    sorte = random.Random(semente)
    ordem = list(range(len(catalogo)))
    sorte.shuffle(ordem)
    for posicao in ordem[:4]:
        filme = catalogo[posicao]
        try:
            endereco, total = cinema.dados_do_arquivo(filme)
        except Exception as exc:
            print(f"[coleta] sem filme para o fundo ({filme.get('id')}): {exc}", flush=True)
            continue
        if not total or total < segundos + 10:
            continue
        inicio = sorte.uniform(5.0, max(6.0, total - segundos - 5.0))
        saida = pasta / f"bruto{indice}.mp4"
        try:
            cortar_em_vertical(endereco, saida, segundos, inicio, com_som=False)
        except Exception as exc:
            print(f"[coleta] trecho de filme falhou ({filme.get('id')}): {exc}", flush=True)
            continue
        return saida
    return None
