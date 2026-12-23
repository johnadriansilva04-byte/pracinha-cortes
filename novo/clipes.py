"""Pedaços curtos do filme: o que o Muse confere antes de mandar editar.

O Muse não recebe o filme inteiro nem o corte de 45s. Recebe vários
clipes de 3 a 5 segundos, de partes diferentes do mesmo material, e
escolhe quais entram. O trabalho pesado (baixar, cortar, codificar)
fica na máquina do cliente; o Muse só lê os pedaços e decide.
"""

import shutil
import subprocess
from pathlib import Path

LARGURA, ALTURA, FPS = 720, 1280, 30
TAMANHO_PADRAO = 4.0
MAXIMO_PADRAO = 12


def _ffmpeg() -> str:
    return shutil.which("ffmpeg") or "ffmpeg"


def _rodar(argumentos: list[str], teto: float = 180) -> None:
    try:
        resultado = subprocess.run(
            [_ffmpeg(), "-y", "-v", "error", *argumentos],
            capture_output=True, text=True, timeout=teto,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("clipes: ffmpeg demorou demais") from exc
    if resultado.returncode != 0:
        raise RuntimeError(f"clipes: ffmpeg falhou: {resultado.stderr[-300:]}")


def cortar(
    filme: dict,
    trechos: list[dict],
    destino_dir: Path,
    tamanho: float = TAMANHO_PADRAO,
    maximo: int = MAXIMO_PADRAO,
    teto: float = 180,
) -> list[dict]:
    """Corta cada trecho aprovado em clipes de `tamanho` segundos, em 9:16.

    A ordem é a ordem dos trechos escolhidos por `melhores.selecionar`.
    Nada de clipe menor que 2s: pisca e não dá para conferir.
    """
    arquivo = Path(str(filme.get("arquivo") or ""))
    if not arquivo.exists():
        raise RuntimeError("clipes: filme não está no disco")
    destino_dir.mkdir(parents=True, exist_ok=True)
    total_filme = float(filme.get("duracao_s") or 0)
    clipes: list[dict] = []
    for trecho in trechos or []:
        inicio = max(0.0, float(trecho.get("inicio_s") or 0))
        duracao = float(trecho.get("duracao_s") or tamanho)
        if total_filme:
            duracao = min(duracao, max(0.0, total_filme - inicio))
        posicao = 0.0
        while posicao < duracao - 0.5 and len(clipes) < maximo:
            pedaco = min(tamanho, duracao - posicao)
            if pedaco < 2.0:
                break
            indice = len(clipes) + 1
            destino = destino_dir / f"clipe-{indice:02d}.mp4"
            _rodar(
                [
                    "-ss", f"{inicio + posicao:.2f}", "-t", f"{pedaco:.2f}",
                    "-i", str(arquivo),
                    "-vf",
                    (
                        f"scale={LARGURA}:{ALTURA}:force_original_aspect_ratio=increase,"
                        f"crop={LARGURA}:{ALTURA},fps={FPS},"
                        "eq=brightness=0.10:contrast=1.08,setsar=1"
                    ),
                    "-an", "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", "20", "-threads", "2", str(destino),
                ],
                teto=teto,
            )
            clipes.append(
                {
                    "indice": indice,
                    "arquivo": str(destino),
                    "inicio_s": round(inicio + posicao, 2),
                    "duracao_s": round(pedaco, 2),
                    "visual": trecho.get("visual") or "acao",
                    "nota": trecho.get("nota"),
                }
            )
            posicao += pedaco
        if len(clipes) >= maximo:
            break
    if not clipes:
        raise RuntimeError("clipes: nenhum pedaço aproveitável")
    return clipes


LARGURA16, ALTURA16 = 1280, 720


def cortar_janela(filme: dict, inicio_s: float, duracao_s: float,
                  destino: Path, teto: float = 300) -> str:
    """Um trecho contínuo em 16:9, para o formato longo do YouTube.

    O clipe de 3-5s é 9:16 (Reels); a história é paisagem, porque a
    tela do YouTube é deitada e as fontes também são.
    """
    arquivo = Path(str(filme.get("arquivo") or ""))
    if not arquivo.exists():
        raise RuntimeError("clipes: filme não está no disco")
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    _rodar(
        [
            "-ss", f"{float(inicio_s):.2f}", "-t", f"{float(duracao_s):.2f}",
            "-i", str(arquivo),
            "-vf",
            (
                f"scale={LARGURA16}:{ALTURA16}:force_original_aspect_ratio=increase,"
                f"crop={LARGURA16}:{ALTURA16},fps=30,"
                "eq=brightness=0.06:contrast=1.06,setsar=1"
            ),
            "-an", "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "20", "-threads", "2", str(destino),
        ],
        teto=teto,
    )
    if not destino.exists() or destino.stat().st_size == 0:
        raise RuntimeError("clipes: janela não gerou arquivo")
    return str(destino)


def juntar(clipes: list[dict], destino: Path, teto: float = 180) -> Path:
    """Junta os clipes escolhidos na ordem dada, sem recodificar."""
    if not clipes:
        raise RuntimeError("clipes: nada escolhido para juntar")
    destino.parent.mkdir(parents=True, exist_ok=True)
    lista = destino.parent / f"{destino.stem}-lista.txt"
    lista.write_text(
        "".join(f"file '{c['arquivo']}'\n" for c in clipes), encoding="utf-8"
    )
    _rodar(
        ["-f", "concat", "-safe", "0", "-i", str(lista), "-c", "copy", str(destino)],
        teto=teto,
    )
    lista.unlink(missing_ok=True)
    if not destino.exists() or destino.stat().st_size == 0:
        raise RuntimeError("clipes: juntar não gerou arquivo")
    return destino
