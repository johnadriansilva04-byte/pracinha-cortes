"""Os dois motores do Pracinha, num serviço só com ffmpeg e memória.

Motor audiovisual (`/cortar`, `/trabalhar`, `/vitrine`): baixa o filme ou vídeo,
corta em 9:16, narra por cima com legenda e devolve o corte pronto.
Motor de vídeo (`/reel`): edita o episódio do zero a partir do texto — cenas,
voz, vinheta e trilha — sem filme de origem.

O app principal só pede e recebe o endereço do vídeo pronto no Storage.
Um render por vez: a máquina é free e dois ffmpeg juntos estouram a memória.
"""

import asyncio
import os
import shutil
import subprocess
import tempfile
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request

import cinema
import cortes
import narracao
import questao
import series
import vinheta

app = FastAPI(title="Pracinha — cortes")

# O log do Render free some rápido: guardar as últimas falhas aqui é o que permite
# saber por que o reel não saiu, sem precisar de painel.
_FALHAS: deque = deque(maxlen=20)


def _anotar(tipo: str, texto: str) -> None:
    _FALHAS.append(
        {"quando": datetime.now(timezone.utc).isoformat(timespec="seconds"), "tipo": tipo, "texto": str(texto)[:400]}
    )

LARGURA, ALTURA = 720, 1280

_TRAVA_RENDER = asyncio.Lock()


def _avisar_chave_repetida() -> None:
    """Painel e motor de vídeo com a mesma senha: um vazamento abre os dois."""
    painel = (os.environ.get("PAINEL_SENHA") or "").strip()
    motor = (os.environ.get("CORTES_CHAVE") or "").strip()
    if painel and motor and painel == motor:
        print("[cortes] PAINEL_SENHA e CORTES_CHAVE são a mesma chave: separe as duas", flush=True)


_avisar_chave_repetida()


def _chave_ok(pedida: str) -> bool:
    esperada = (os.environ.get("CORTES_CHAVE") or os.environ.get("PAINEL_SENHA") or "").strip()
    return bool(esperada) and pedida == esperada


def _rodar(comando: list[str]) -> None:
    try:
        resultado = subprocess.run(comando, capture_output=True, text=True, timeout=600)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("ffmpeg demorou demais e foi interrompido") from exc
    if resultado.returncode != 0:
        raise RuntimeError(resultado.stderr[-400:] or "ffmpeg falhou")


def _duracao(arquivo: Path) -> float:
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
    # imagem sem ffprobe no PATH: a duração sai do stderr do próprio ffmpeg
    try:
        return narracao.duracao(arquivo)
    except Exception:
        return 0.0


def cortar_em_vertical(
    origem: Path | str,
    destino: Path,
    segundos: int = 45,
    inicio: float | None = None,
    com_som: bool = True,
) -> Path:
    """Tira um pedaço do meio do filme e entrega em 9:16, sem tarja preta.

    Aceita URL: o ffmpeg busca só o trecho, sem baixar o filme inteiro.
    """
    if inicio is None:
        total = _duracao(origem) if isinstance(origem, Path) else 0.0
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
            *(["-c:a", "aac", "-b:a", "96k"] if com_som else ["-an"]),
            "-movflags", "+faststart", str(destino),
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
        segundos = int(pedido.get("duracao") or 45)
        url_filme, duracao = cinema.dados_do_arquivo(filme)
        inicio = max(5.0, duracao * 0.35) if duracao > segundos + 5 else None
        try:
            corte = cortar_em_vertical(url_filme, Path(pasta) / "corte.mp4", segundos, inicio)
        except RuntimeError:
            origem = Path(pasta) / "filme.mp4"
            cinema.baixar(filme, origem)
            corte = cortar_em_vertical(origem, Path(pasta) / "corte.mp4", segundos)
        narrado = narracao.narrar(
            filme, corte, Path(pasta) / "corte-narrado.mp4", segundos,
            fio=cinema.fio(serie, episodio), fecho=cinema.fecho(serie),
            dossie=cinema.dossie(filme, serie),
        )
        final = vinheta.aplicar(
            narrado, serie, Path(pasta) / "corte-com-vinheta.mp4",
            titulo=str(filme.get("titulo") or ""),
        )
        url = questao._subir(final.read_bytes(), "mp4", "video/mp4")
    fio = cinema.fio(serie, episodio)
    cortes.concluir(
        pedido["id"],
        url,
        cinema.legenda(filme, episodio, series.dados(serie)["cta"], fio, series.pedido_de_voto(episodio)),
    )
    cinema.marcar_episodio(episodio, serie)
    return {"ok": True, "corte": pedido["id"], "episodio": episodio, "video": url}


async def _renderizar(funcao, *argumentos):
    """Um render por vez, venha ele de qual motor vier."""
    async with _TRAVA_RENDER:
        return await asyncio.to_thread(funcao, *argumentos)


@app.get("/")
def raiz() -> dict:
    return {"ok": True, "servico": "pracinha-cortes"}


@app.get("/saude")
def saude() -> dict:
    return {
        "ok": True,
        "filmes": len(cinema.FILMES),
        "commit": (os.environ.get("RENDER_GIT_COMMIT") or "")[:7],
        "rotas": sorted(r.path for r in app.routes if getattr(r, "path", "").startswith("/")),
    }


@app.get("/diagnostico")
def diagnostico(serie: str = "cinema") -> dict:
    """O que o motor tem na mão agora: memória, ffmpeg, chaves e as últimas falhas."""
    import sys

    import imageio_ffmpeg

    livre_mb = None
    try:
        import video as _video

        livre_mb = round(_video._memoria_livre_mb())
    except Exception as exc:
        _anotar("memoria", exc)
    _, _, livre = shutil.disk_usage("/tmp")
    filmes = len(cinema.FILMES)
    try:
        filmes = len(cinema.filmes(serie))
    except Exception as exc:
        _anotar("catalogo", exc)
    return {
        "ok": True,
        "commit": (os.environ.get("RENDER_GIT_COMMIT") or "")[:7],
        "python": sys.version.split()[0],
        "memoria_livre_mb": livre_mb,
        "disco_tmp_livre_mb": round(livre / 1e6),
        "ffmpeg_do_path": shutil.which("ffmpeg") or "",
        "ffprobe_do_path": shutil.which("ffprobe") or "",
        "ffmpeg_do_pacote": imageio_ffmpeg.get_ffmpeg_exe(),
        "chave_do_motor": bool((os.environ.get("CORTES_CHAVE") or "").strip()),
        "chave_do_painel": bool((os.environ.get("PAINEL_SENHA") or "").strip()),
        "supabase": bool((os.environ.get("SUPABASE_URL") or "").strip()),
        "serie": serie,
        "filmes": filmes,
        "falhas": list(_FALHAS)[-10:],
    }


@app.post("/cortar")
async def cortar(request: Request) -> dict:
    dados = await request.json()
    if not _chave_ok(str(dados.get("chave") or "")):
        raise HTTPException(status_code=403, detail="chave invalida")
    pedido = cortes.reservar(dados.get("id") or "")
    if pedido is None:
        return {"ok": False, "erro": "pedido não está mais na fila"}
    try:
        resultado = await _renderizar(_processar, pedido)
    except Exception as exc:
        cortes.falhar(pedido["id"], str(exc))
        _anotar("cortar", exc)
        print(f"[cortes] {pedido['id']} falhou: {exc}", flush=True)
        return {"ok": False, "erro": str(exc)}
    print(f"[cortes] {pedido['id']} pronto: {resultado['video']}", flush=True)
    return resultado


def _montar_reel(texto: dict, pedido: dict) -> str:
    """Grava o reel aqui: o Render do bot não tem memória para isso."""
    import musica
    import video
    import vinheta

    if video._memoria_livre_mb() < 280:
        raise RuntimeError("memória curta no motor agora")
    with tempfile.TemporaryDirectory() as pasta:
        arquivo = Path(pasta) / "reel.mp4"
        if pedido.get("replica"):
            video.montar_replica(
                pedido.get("dados") or {}, arquivo, bool(pedido.get("voz", True)), int(pedido.get("estilo") or 0), 1
            )
            return questao._subir(arquivo.read_bytes(), "mp4", "video/mp4")
        if pedido.get("piloto"):
            video.montar_piloto(
                str(pedido.get("serie") or ""), arquivo, bool(pedido.get("voz", True)), int(pedido.get("estilo") or 0)
            )
            return questao._subir(arquivo.read_bytes(), "mp4", "video/mp4")
        video.montar(
            texto,
            arquivo,
            bool(pedido.get("voz", True)),
            int(pedido.get("estilo") or 0),
            int(pedido.get("edicao") or 1),
            str(pedido.get("kicker") or ""),
            str(pedido.get("bordao") or ""),
            str(pedido.get("serie") or ""),
            bool(pedido.get("final")),
        )
        com_musica = Path(pasta) / "reel-musica.mp4"
        try:
            final = musica.trilha(arquivo, com_musica, abertura=vinheta.DURACAO) or arquivo
        except Exception as exc:
            print(f"[reel] trilha não entrou: {exc}", flush=True)
            final = arquivo
        return questao._subir(final.read_bytes(), "mp4", "video/mp4")


@app.post("/reel")
async def reel(request: Request) -> dict:
    """Recebe o texto do episódio e devolve o endereço do reel pronto."""
    dados = await request.json()
    if not _chave_ok(str(dados.get("chave") or "")):
        raise HTTPException(status_code=403, detail="chave invalida")
    texto = dados.get("texto")
    if not dados.get("piloto"):
        if not isinstance(texto, dict) or not str(texto.get("pergunta") or "").strip():
            raise HTTPException(status_code=422, detail="sem pergunta para gravar")
    try:
        endereco = await _renderizar(_montar_reel, texto, dados)
    except Exception as exc:
        _anotar("reel", exc)
        print(f"[reel] falhou: {exc}", flush=True)
        return {"ok": False, "erro": str(exc)[:300]}
    print(f"[reel] pronto: {endereco}", flush=True)
    return {"ok": True, "video": endereco}


def _cortar_vitrine(url: str, categoria: str, dados: dict) -> dict:
    """Baixa o vídeo de fora e devolve os cortes com capa e chamada."""
    import baixar
    import inventario
    import montagem
    import vitrine

    ideia = str(dados.get("ideia") or "").strip()
    with tempfile.TemporaryDirectory() as pasta:
        fonte = baixar.de_url(url, Path(pasta) / "fonte.mp4")
        duracao = _duracao(fonte)
        if duracao < 20:
            raise RuntimeError("vídeo curto demais para cortar")
        plano = vitrine.plano(duracao, tuple(int(t) for t in dados.get("tamanhos") or (30, 15)))
        limite = int(dados.get("limite") or 0)
        if limite > 0:
            plano = plano[:limite]
        capa_url = ""
        try:
            capa_url = questao._subir(vitrine.capa("", categoria), "png", "image/png")
        except Exception as exc:
            print(f"[vitrine] capa não subiu: {exc}", flush=True)
        pecas = []
        for numero, corte in enumerate(plano, 1):
            bruto = cortar_em_vertical(
                fonte, Path(pasta) / f"bruto-{numero}.mp4", corte["segundos"], corte["inicio"], com_som=True
            )
            ultimo = numero == len(plano)
            final = montagem.montar_corte(
                bruto,
                categoria,
                corte["segundos"],
                Path(pasta) / f"corte-{numero}.mp4",
                ideia,
                numero - 1,
                ultimo,
            )
            endereco = questao._subir(final.read_bytes(), "mp4", "video/mp4")
            peca = inventario.registrar("presente", f"{url}#{numero}", endereco, corte["segundos"])
            inventario.marcar(peca["numero"], "cortado")
            pecas.append(
                {
                    "numero": peca["numero"],
                    "video": endereco,
                    "segundos": corte["segundos"],
                    "legenda": vitrine.legenda(categoria, ideia, numero - 1, ultimo),
                    "capa": capa_url,
                }
            )
            print(f"[vitrine] {peca['numero']} pronto: {endereco}", flush=True)
        return {"ok": True, "total": len(pecas), "cortes": pecas}


@app.post("/vitrine")
async def vitrine_do_video(request: Request) -> dict:
    """Recebe o endereço do vídeo longo e devolve os cortes numerados."""
    dados = await request.json()
    if not _chave_ok(str(dados.get("chave") or "")):
        raise HTTPException(status_code=403, detail="chave invalida")
    url = str(dados.get("url") or "").strip()
    if not url.startswith("http"):
        raise HTTPException(status_code=422, detail="sem endereço do vídeo")
    try:
        return await _renderizar(_cortar_vitrine, url, str(dados.get("categoria") or ""), dados)
    except Exception as exc:
        _anotar("vitrine", exc)
        print(f"[vitrine] falhou: {exc}", flush=True)
        return {"ok": False, "erro": str(exc)[:300]}


@app.get("/trabalhar")
@app.post("/trabalhar")
async def trabalhar(request: Request) -> dict:
    """Pega o pedido mais antigo da fila: serve para o cron acordar o serviço."""
    corpo = await request.body()
    dados = await request.json() if corpo else {}
    chave = dados.get("chave") or request.query_params.get("chave") or request.headers.get("X-Cortes-Chave")
    if not _chave_ok(str(chave or "")):
        raise HTTPException(status_code=403, detail="chave invalida")
    fila = cortes.pendentes()
    if not fila:
        return {"ok": True, "recado": "nada na fila"}
    pedido = cortes.reservar(fila[0]["id"])
    if pedido is None:
        return {"ok": False, "erro": "pedido sumiu da fila"}
    try:
        return await _renderizar(_processar, pedido)
    except Exception as exc:
        cortes.falhar(pedido["id"], str(exc))
        return {"ok": False, "erro": str(exc)}
