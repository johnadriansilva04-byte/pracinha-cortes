"""Os dois motores do Pracinha, em sequência, num serviço só.

1. Coleta (`coleta.py`): baixa o material que já existe — filme, vídeo ou
   foto — e corta em 9:16. Não edita: nada de narração nem legenda.
2. Edição (`editor.py`): recebe o corte bruto conferido e monta o final por
   cima dele — roteiro, voz, legenda e trilha, sem capa colorida. Não cria
   imagem do nada nem baixa material.

O editor só começa depois do OK da coleta. Um render por vez: a máquina é
free e dois ffmpeg juntos estouram a memória.
"""

import asyncio
import os
import shutil
import subprocess
import tempfile
import threading
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request

import cinema
import cofre
import coleta
import cortes
import editor
import entrega
import series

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


def _subir_capa(capa) -> str:
    """Capa entregue é só foto da caixa ou quadro bom do vídeo.

    Quem decide é `coleta.capa_para`; aqui só sobe esse arquivo, do
    jeito que ele é. Arte colorida gerada não é capa e não sobe.
    """
    if capa is None:
        return ""
    try:
        return entrega.subir(Path(capa).read_bytes(), "jpg", "image/jpeg")
    except Exception as exc:
        print(f"[capa] foto/quadro não subiu: {exc}", flush=True)
        return ""


def _processar_dono(pedido: dict) -> dict:
    """Caixa do dono: coleta corta os blocos, editor monta, entrega sobe."""
    import baixar
    import posts

    serie = str(pedido.get("serie") or "")
    with tempfile.TemporaryDirectory() as pasta:
        raiz = Path(pasta)
        if pedido.get("link"):
            bruto = baixar.de_url(str(pedido["link"]), raiz / "bruto.mp4")
        else:
            dados = posts.baixar_bytes(str(pedido.get("arquivo") or ""))
            if not dados:
                raise RuntimeError("não consegui trazer o bruto do cofre")
            bruto = raiz / "bruto.mp4"; bruto.write_bytes(dados)
        blocos = coleta.cortar_blocos(bruto, raiz / "cortes")
        if not blocos:
            raise RuntimeError("o corte não produziu nenhum bloco")
        capa = coleta.capa_para(serie, raiz, bruto)
        capa_url = _subir_capa(capa)
        prontos = []
        for bloco in blocos:
            final = editor.finalizar_dono(bloco, str(pedido.get("roteiro") or ""), serie, capa=capa)
            url = entrega.subir(final.read_bytes(), "mp4", "video/mp4")
            prontos.append({"arquivo": url.rsplit("/", 1)[-1], "link": url, "capa": capa_url})
    cortes.concluir_dono(pedido["id"], prontos)
    return {"ok": True, "corte": pedido["id"], "blocos": len(prontos),
            "video": prontos[0]["link"], "capa": capa_url}


def _processar(pedido: dict) -> dict:
    if pedido.get("tipo") == "dono":
        return _processar_dono(pedido)
    serie, _, filme_id = (pedido.get("fonte") or "").partition(":")
    filme = cinema.filme_por_id(serie, filme_id)
    if filme is None:
        raise RuntimeError(f"fonte desconhecida: {pedido['fonte']}")
    episodio = int(pedido.get("episodio") or 1)
    with tempfile.TemporaryDirectory() as pasta:
        pasta = Path(pasta)
        segundos = int(pedido.get("duracao") or 45)
        bruto = coleta.corte_do_filme(filme, pasta, segundos)
        coleta.conferir(bruto)
        capa = coleta.capa_para(serie, pasta, bruto)
        final = editor.finalizar_corte(
            filme, bruto, pasta, segundos, serie,
            fio=cinema.fio(serie, episodio), fecho=cinema.fecho(serie),
            dossie=cinema.dossie(filme, serie), capa=capa,
        )
        url = entrega.subir(final.read_bytes(), "mp4", "video/mp4")
        capa_url = _subir_capa(capa)
    fio = cinema.fio(serie, episodio)
    cortes.concluir(
        pedido["id"],
        url,
        cinema.legenda(filme, episodio, series.dados(serie)["cta"], fio),
        capa=capa_url,
    )
    cinema.marcar_episodio(episodio, serie)
    return {"ok": True, "corte": pedido["id"], "episodio": episodio, "video": url, "capa": capa_url}


# Deadline total do render: menor que os 30 min que o bot espera, para o
# erro chegar claro e a trava soltar — antes um render lento/travado
# enfileirava todos os próximos atrás dele e a esteira morria em silêncio.
TETO_RENDER_SEG = float(os.environ.get("PRACINHA_TETO_RENDER_SEG") or 1500)


async def _renderizar(funcao, *argumentos):
    """Um render por vez, venha ele de qual motor vier — com teto total."""
    async with _TRAVA_RENDER:
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(funcao, *argumentos), timeout=TETO_RENDER_SEG
            )
        except (asyncio.TimeoutError, TimeoutError) as exc:
            # a thread órfã termina sozinha pelos tetos internos (voz,
            # candidato, cena); a trava solta já para o próximo trabalho
            raise RuntimeError(
                f"render estourou o teto de {TETO_RENDER_SEG:.0f}s e foi abandonado"
            ) from exc


@app.get("/")
def raiz() -> dict:
    return {"ok": True, "servico": "pracinha-cortes"}


@app.get("/saude")
def saude() -> dict:
    # ocupado de verdade: /saude respondia ok renderizando, e o vigia
    # achava o motor livre e derrubava o render no deploy
    # trabalho vencido não é render vivo: senão o vigia acha o motor
    # ocupado para sempre e nunca aplica deploy novo
    ocupado = _TRAVA_RENDER.locked() or any(
        not _terminal(t).get("pronto") for t in _TRABALHOS.values()
    )
    return {
        "ok": True,
        "ocupado": ocupado,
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


def _montar_reel(texto: dict, pedido: dict) -> dict:
    """O editor monta o reel sobre fotos e trechos existentes, aqui no motor.

    Devolve vídeo e capa: a capa é foto da caixa ou, sem foto, quadro
    bom do próprio reel — nunca arte colorida gerada.
    """
    import video

    if video._memoria_livre_mb() < 280:
        raise RuntimeError("memória curta no motor agora")
    serie = str(pedido.get("serie") or "")
    with tempfile.TemporaryDirectory() as pasta:
        capa = coleta.capa_para(serie, Path(pasta))
        final = editor.montar_reel(texto, pedido, Path(pasta), capa=capa)
        if capa is None:
            capa = coleta.capa_para(serie, Path(pasta), final)
        return {
            "video": entrega.subir(final.read_bytes(), "mp4", "video/mp4"),
            "capa": _subir_capa(capa),
        }


_TRABALHOS: dict[str, dict] = {}

# Render órfão: _TRABALHOS é memória e some no restart; se o render passar
# da espera do bot, a URL se perdia. O estado mínimo mora no cofre (bucket
# docs, padrão do repo) e /reel/{id} reconsulta lá. Sem nuvem, segue memória.
_COFRE_TRABALHOS, _OBJETO_TRABALHOS = "docs", "trabalhos-reel.json"
_TRAVA_PERSISTIR = threading.Lock()  # ler-alterar-gravar sem um apagar o outro


def _registrar_trabalho(trabalho_id: str, estado: dict) -> None:
    """Grava na memória e persiste no cofre (últimos 50). Nunca levanta."""
    estado = {**estado, "quando": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    _TRABALHOS[trabalho_id] = estado
    try:
        with _TRAVA_PERSISTIR:
            salvos = cofre.ler(_COFRE_TRABALHOS, _OBJETO_TRABALHOS, dict)
            salvos.pop(trabalho_id, None)
            salvos[trabalho_id] = estado
            cofre.gravar(_COFRE_TRABALHOS, _OBJETO_TRABALHOS, dict(list(salvos.items())[-50:]))
    except Exception as exc:
        print(f"[reel] trabalho não persistiu no cofre: {exc}", flush=True)


def _trabalho_persistido(trabalho_id: str) -> dict | None:
    try:
        estado = cofre.ler(_COFRE_TRABALHOS, _OBJETO_TRABALHOS, dict).get(trabalho_id)
    except Exception:
        return None
    return estado if isinstance(estado, dict) else None


# Deadline do trabalho inteiro, contando a espera na trava de render:
# sem ele, trabalho atrás de render lento ficava "pronto: False" para
# sempre e o bot fazia polling até desistir sem erro claro.
TETO_TRABALHO_SEG = float(os.environ.get("PRACINHA_TETO_TRABALHO_SEG") or 1800)


async def _trabalho(trabalho_id: str, texto, dados: dict) -> None:
    """Renderiza em segundo plano: a requisição não segura a conexão aberta.

    Conexão longa pelo Cloudflare cai em ~140s e o endereço do vídeo se
    perdia no meio. Agora o bot pergunta de tempos em tempos se ficou pronto.
    """
    try:
        if isinstance(texto, dict):
            print(f"[reel] roteiro: {texto.get('pergunta') or ''} | "
                  f"{str(texto.get('historia') or texto.get('fato') or '')[:160]}", flush=True)
        resultado = await asyncio.wait_for(
            _renderizar(_montar_reel, texto, dados), timeout=TETO_TRABALHO_SEG
        )
        await asyncio.to_thread(_registrar_trabalho, trabalho_id,
                                {"pronto": True, "ok": True,
                                 "video": resultado["video"], "capa": resultado.get("capa", "")})
        print(f"[reel] pronto: {resultado['video']}", flush=True)
    except (asyncio.TimeoutError, TimeoutError):
        erro = f"trabalho estourou o teto de {TETO_TRABALHO_SEG:.0f}s (fila + render)"
        _anotar("reel", erro)
        await asyncio.to_thread(_registrar_trabalho, trabalho_id,
                                {"pronto": True, "ok": False, "erro": erro})
        print(f"[reel] falhou: {erro}", flush=True)
    except Exception as exc:
        _anotar("reel", exc)
        await asyncio.to_thread(_registrar_trabalho, trabalho_id,
                                {"pronto": True, "ok": False, "erro": str(exc)[:300]})
        print(f"[reel] falhou: {exc}", flush=True)


def _terminal(estado: dict | None) -> dict:
    """Estado que o bot pode encerrar: pronto sempre que não há render vivo.

    Desconhecido e "pronto: False" vencido (restart no meio, deadline
    estourado) viram erro terminal — antes voltavam pronto: False e o
    bot fazia polling eterno esperando um render que não existia mais.
    Contrato do bot intacto: ele espera pronto e lê ok/video/erro.
    """
    if estado is None:
        return {"pronto": True, "ok": False, "erro": "trabalho desconhecido"}
    if not estado.get("pronto"):
        try:
            quando = datetime.fromisoformat(str(estado.get("quando") or ""))
            idade = (datetime.now(timezone.utc) - quando).total_seconds()
        except ValueError:
            idade = None
        if idade is not None and idade > TETO_TRABALHO_SEG + 300:
            return {"pronto": True, "ok": False,
                    "erro": "trabalho vencido sem concluir (motor reiniciou ou estourou o teto)"}
    return estado


@app.get("/reel/{trabalho_id}")
async def reel_estado(trabalho_id: str) -> dict:
    """O bot pergunta aqui, rapidinho, se o vídeo já nasceu.

    Memória primeiro; depois do restart (ou da espera estourada), o cofre
    ainda sabe o estado — a URL do render órfão não se perde mais.
    """
    estado = _TRABALHOS.get(trabalho_id)
    if estado is None:
        estado = await asyncio.to_thread(_trabalho_persistido, trabalho_id)
        if estado is not None:
            _TRABALHOS[trabalho_id] = estado
    return _terminal(estado)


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
    if dados.get("assincrono"):
        import asyncio
        import uuid

        trabalho_id = uuid.uuid4().hex[:16]
        await asyncio.to_thread(_registrar_trabalho, trabalho_id, {"pronto": False})
        asyncio.create_task(_trabalho(trabalho_id, texto, dados))
        return {"ok": True, "trabalho": trabalho_id}
    try:
        resultado = await _renderizar(_montar_reel, texto, dados)
    except Exception as exc:
        _anotar("reel", exc)
        print(f"[reel] falhou: {exc}", flush=True)
        return {"ok": False, "erro": str(exc)[:300]}
    print(f"[reel] pronto: {resultado['video']}", flush=True)
    return {"ok": True, "video": resultado["video"], "capa": resultado.get("capa", "")}


def _cortar_vitrine(url: str, categoria: str, dados: dict) -> dict:
    """Baixa o vídeo de fora e devolve os cortes com capa foto/quadro e chamada."""
    import inventario
    import vitrine

    ideia = str(dados.get("ideia") or "").strip()
    with tempfile.TemporaryDirectory() as pasta:
        fonte = coleta.fonte_de_url(url, Path(pasta))
        duracao = coleta.duracao(fonte)
        plano = vitrine.plano(duracao, tuple(int(t) for t in dados.get("tamanhos") or (30, 15)))
        limite = int(dados.get("limite") or 0)
        if limite > 0:
            plano = plano[:limite]
        capa = coleta.capa_para(categoria, Path(pasta), fonte)
        capa_url = _subir_capa(capa)
        pecas = []
        for numero, corte in enumerate(plano, 1):
            bruto = coleta.cortar_em_vertical(
                fonte, Path(pasta) / f"bruto-{numero}.mp4", corte["segundos"], corte["inicio"], com_som=True
            )
            coleta.conferir(bruto)
            ultimo = numero == len(plano)
            final = editor.finalizar_vitrine(
                bruto,
                categoria,
                corte["segundos"],
                Path(pasta) / f"corte-{numero}.mp4",
                ideia,
                numero - 1,
                ultimo,
                capa=capa,
            )
            endereco = entrega.subir(final.read_bytes(), "mp4", "video/mp4")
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
