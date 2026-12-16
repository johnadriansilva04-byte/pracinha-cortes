"""Serviço de corte: roda em outro Render, com ffmpeg e memória para renderizar.

O app principal só enfileira o pedido (`cortes.enfileirar`) e chama `POST /cortar`.
Aqui o vídeo é baixado, cortado em 9:16, subido para o Storage e devolvido à fila.
"""

import asyncio
import os
import subprocess
import tempfile
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request

import cinema
import cortes
import narracao
import posts
import questao
import series
import vinheta

app = FastAPI(title="Pracinha — cortes")

LARGURA, ALTURA = 720, 1280


def _chave_ok(pedida: str) -> bool:
    esperada = (os.environ.get("CORTES_CHAVE") or os.environ.get("PAINEL_SENHA") or "").strip()
    return bool(esperada) and pedida == esperada


def _rodar(comando: list[str]) -> None:
    resultado = subprocess.run(comando, capture_output=True, text=True)
    if resultado.returncode != 0:
        raise RuntimeError(resultado.stderr[-400:] or "ffmpeg falhou")


def _duracao(arquivo: Path) -> float:
    resultado = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(arquivo)],
        capture_output=True,
        text=True,
    )
    try:
        return float(resultado.stdout.strip())
    except ValueError:
        return 0.0


def cortar_em_vertical(origem: Path, destino: Path, segundos: int = 45) -> Path:
    """Tira um pedaço do meio do filme e entrega em 9:16, sem tarja preta."""
    total = _duracao(origem)
    if total < segundos + 5:
        raise RuntimeError("filme curto demais para cortar")
    inicio = max(5.0, total * 0.35)
    filtro = (
        f"scale={LARGURA}:{ALTURA}:force_original_aspect_ratio=increase,"
        f"crop={LARGURA}:{ALTURA},fps=30,format=yuv420p"
    )
    _rodar(
        [
            "ffmpeg", "-y", "-ss", f"{inicio:.1f}", "-i", str(origem), "-t", str(segundos),
            "-vf", filtro, "-c:v", "libx264", "-preset", "veryfast", "-crf", "26",
            "-an", "-movflags", "+faststart", str(destino),
        ]
    )
    return destino


def _processar(pedido: dict) -> dict:
    serie, _, filme_id = (pedido.get("fonte") or "").partition(":")
    filme = cinema.filme_por_id(serie, filme_id)
    if filme is None:
        raise RuntimeError(f"fonte desconhecida: {pedido['fonte']}")
    episodio = int(pedido.get("episodio") or 1)
    with tempfile.TemporaryDirectory() as pasta:
        origem = Path(pasta) / "filme.mp4"
        cinema.baixar(filme, origem)
        segundos = int(pedido.get("duracao") or 45)
        corte = cortar_em_vertical(origem, Path(pasta) / "corte.mp4", segundos)
        narrado = narracao.narrar(
            filme, corte, Path(pasta) / "corte-narrado.mp4", segundos,
            fio=cinema.fio(serie, episodio), fecho=cinema.fecho(serie),
        )
        final = vinheta.aplicar(narrado, serie, Path(pasta) / "corte-com-vinheta.mp4")
        url = questao._subir(final.read_bytes(), "mp4", "video/mp4")
    fio = cinema.fio(serie, episodio)
    cortes.concluir(pedido["id"], url, cinema.legenda(filme, episodio, series.dados(serie)["cta"], fio))
    cinema.marcar_episodio(episodio, serie)
    return {"ok": True, "corte": pedido["id"], "episodio": episodio, "video": url}


@app.get("/")
def raiz() -> dict:
    return {"ok": True, "servico": "pracinha-cortes"}


@app.get("/saude")
def saude() -> dict:
    return {"ok": True, "filmes": len(cinema.FILMES)}


@app.post("/cortar")
async def cortar(request: Request) -> dict:
    dados = await request.json()
    if not _chave_ok(str(dados.get("chave") or "")):
        raise HTTPException(status_code=403, detail="chave invalida")
    pedido = cortes.reservar(dados.get("id") or "")
    if pedido is None:
        return {"ok": False, "erro": "pedido não está mais na fila"}
    try:
        resultado = await asyncio.to_thread(_processar, pedido)
    except Exception as exc:
        cortes.falhar(pedido["id"], str(exc))
        print(f"[cortes] {pedido['id']} falhou: {exc}", flush=True)
        return {"ok": False, "erro": str(exc)}
    print(f"[cortes] {pedido['id']} pronto: {resultado['video']}", flush=True)
    return resultado


@app.post("/trabalhar")
async def trabalhar(request: Request) -> dict:
    """Pega o pedido mais antigo da fila: serve para o cron acordar o serviço."""
    corpo = await request.body()
    dados = await request.json() if corpo else {}
    if not _chave_ok(str(dados.get("chave") or "")):
        raise HTTPException(status_code=403, detail="chave invalida")
    fila = cortes.pendentes()
    if not fila:
        return {"ok": True, "recado": "nada na fila"}
    pedido = cortes.reservar(fila[0]["id"])
    if pedido is None:
        return {"ok": False, "erro": "pedido sumiu da fila"}
    try:
        return await asyncio.to_thread(_processar, pedido)
    except Exception as exc:
        cortes.falhar(pedido["id"], str(exc))
        return {"ok": False, "erro": str(exc)}
