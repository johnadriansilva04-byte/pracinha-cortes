"""Instagram DM and Messenger auto-reply webhook.

Meta notifies this server when someone messages (or comments on) the Instagram
professional account, or messages the Facebook Page. The reply goes back
through the Instagram Messaging API or the Messenger Platform.
"""

import asyncio
import hashlib
import hmac
import json
import os
import time
from collections import deque
from datetime import datetime, timedelta
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import parse_qs

import httpx
from fastapi import FastAPI, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse

import agenda
import alerta
import nuvem
import banco
import brio
import capas
import conversas
import contato
import pagamento
import autonomia
import audios
import arco
import ausencia
import guarda
import inspecao
import mascote
import autor
import musica
import tese
import comercial
import emergencia
import eugenia
import metodo
import presenca
import desafios
import orientacoes
import painel
import pesquisador
import reunioes
import votos
import palavras
import posts
import questao
import series
import pesquisa
import seguranca
import assunto as assuntos
import inscricao
import vendas
from brain import generate_reply

# Unified Login tokens (SUAT) only work on the Facebook host; Instagram Login
# tokens (IGAA...) only work on graph.instagram.com.
GRAPH_URL = os.environ.get("IG_GRAPH_URL", "https://graph.facebook.com/v27.0")
FB_GRAPH_URL = "https://graph.facebook.com/v27.0"

_seen_mids: deque[str] = deque(maxlen=1000)
# Short per-sender memory so the bot can follow a conversation.
_history: dict[str, deque] = {}
# Guards against loops, spam and unwanted contact.
_rate: dict[str, deque] = {}
_recent: dict[str, deque] = {}
_muted: dict[str, float] = {}
# Quem recebeu o preço e ainda não mandou o WhatsApp.
_esperando_zap: dict[str, str] = {}
ESPERANDO_ARQUIVO = Path(os.environ.get("DATA_DIR", str(Path(__file__).parent))) / "esperando.json"


def _ler_zap() -> dict[str, str]:
    try:
        dados = json.loads(ESPERANDO_ARQUIVO.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return {chave: valor for chave, valor in dados.items() if isinstance(valor, str)}


def _gravar_zap() -> None:
    try:
        ESPERANDO_ARQUIVO.write_text(json.dumps(_esperando_zap), encoding="utf-8")
    except OSError as exc:
        print(f"[zap] não consegui gravar o estado: {exc}", flush=True)


def _esperar_zap(sender: str, plataforma: str) -> None:
    _esperando_zap[sender] = plataforma
    _gravar_zap()


def _parar_de_esperar(sender: str) -> None:
    if _esperando_zap.pop(sender, None) is not None:
        _gravar_zap()

MAX_PER_MINUTE = int(os.environ.get("MAX_REPLIES_PER_MINUTE", "6"))
MUTE_SECONDS = 24 * 3600
STOP_WORDS = {"pare", "para", "stop", "sair", "cancelar", "chega", "nao quero", "não quero"}

_http = httpx.AsyncClient(timeout=15)


@asynccontextmanager
async def lifespan(_: FastAPI):
    _esperando_zap.update(_ler_zap())
    tarefa = asyncio.create_task(_loop_agenda())
    relogio = None
    if (os.environ.get("TICK_LOCAL") or "0").strip() == "1":
        relogio = asyncio.create_task(_relogio_de_casa())
    await configurar_menu()
    yield
    tarefa.cancel()
    if relogio:
        relogio.cancel()
    await _http.aclose()


def _documentacao_aberta() -> bool:
    """A planta da casa só aparece em desenvolvimento, nunca no site público."""
    return (os.environ.get("DOCS_ABERTOS") or "").strip() == "1"


app = FastAPI(
    lifespan=lifespan,
    docs_url="/docs" if _documentacao_aberta() else None,
    redoc_url="/redoc" if _documentacao_aberta() else None,
    openapi_url="/openapi.json" if _documentacao_aberta() else None,
)


LIMITE_CORPO = 2 * 1024 * 1024
ROTAS_DE_ARQUIVO = ("/painel/videos", "/painel/posts/imagem")


@app.middleware("http")
async def _corpo_pequeno(request: Request, call_next):
    """Webhook não precisa de corpo grande: acima de 2 MB nem entra no processamento."""
    if request.method in {"POST", "PUT", "PATCH"} and not request.url.path.startswith(ROTAS_DE_ARQUIVO):
        tamanho = int(request.headers.get("content-length") or 0)
        if tamanho > LIMITE_CORPO:
            return Response("corpo grande demais", status_code=413)
    return await call_next(request)


@app.middleware("http")
async def _cabecalhos_de_seguranca(request: Request, call_next):
    resposta = await call_next(request)
    resposta.headers.setdefault("X-Content-Type-Options", "nosniff")
    resposta.headers.setdefault("X-Frame-Options", "DENY")
    resposta.headers.setdefault("Referrer-Policy", "no-referrer")
    resposta.headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
    if request.url.scheme == "https":
        resposta.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return resposta


def _access_token() -> str:
    token = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    if token:
        return token
    path = Path(os.environ.get("TOKEN_FILE", ".token"))
    if path.exists():
        return path.read_text().strip()
    raise HTTPException(status_code=500, detail="sem IG_ACCESS_TOKEN nem .token")


def _page_token() -> str:
    token = os.environ.get("PAGE_ACCESS_TOKEN", "").strip()
    if not token:
        raise HTTPException(status_code=500, detail="sem PAGE_ACCESS_TOKEN")
    return token


def _dry_run() -> bool:
    return os.environ.get("DRY_RUN", "").lower() in {"1", "true", "yes"}


def _verify(request: Request) -> Response:
    params = request.query_params
    esperado = (os.environ.get("META_VERIFY_TOKEN") or "").strip()
    recebido = (params.get("hub.verify_token") or "").strip()
    modo = (params.get("hub.mode") or "subscribe").lower()
    if esperado and modo == "subscribe" and recebido == esperado:
        return Response(params.get("hub.challenge", ""), media_type="text/plain")
    raise HTTPException(status_code=403, detail="verify token mismatch")


async def send_dm(account_id: str, igsid: str, text: str) -> httpx.Response | None:
    await conversas.anotar("instagram", igsid, "saida", text)
    if _dry_run():
        print(f"[DRY_RUN] DM -> {igsid}: {text}", flush=True)
        return None
    resposta = await _http.post(
        f"{GRAPH_URL}/{account_id}/messages",
        headers={"Authorization": f"Bearer {_access_token()}"},
        json={"recipient": {"id": igsid}, "message": {"text": text}},
    )
    if resposta is not None and resposta.status_code >= 300:
        print(f"[ig] falha ao enviar DM para {igsid}: {resposta.status_code} {resposta.text[:200]}", flush=True)
        await avisar_falha(
            "A Meta recusou um recado meu no direct.",
            f"contato {igsid}: {resposta.status_code} {resposta.text[:200]}",
            chave="dm",
            dica="Costuma ser token vencido ou a janela de 24h fechada: aí só dá pra responder quando a pessoa escrever de novo.",
        )
    return resposta


async def send_messenger(page_id: str, psid: str, text: str) -> httpx.Response | None:
    await conversas.anotar("messenger", psid, "saida", text)
    if _dry_run():
        print(f"[DRY_RUN] Messenger -> {psid}: {text}", flush=True)
        return None
    resposta = await _http.post(
        f"{GRAPH_URL}/{page_id}/messages",
        headers={"Authorization": f"Bearer {_page_token()}"},
        json={"recipient": {"id": psid}, "message": {"text": text}},
    )
    if resposta is not None and resposta.status_code >= 300:
        print(f"[fb] falha ao enviar Messenger para {psid}: {resposta.status_code} {resposta.text[:200]}", flush=True)
        await avisar_falha(
            "A página do Facebook recusou um recado meu.",
            f"contato {psid}: {resposta.status_code} {resposta.text[:200]}",
            chave="messenger",
            dica="Mesma história da janela de 24h: só respondo enquanto a conversa está aberta.",
        )
    return resposta


async def send_botao(
    platform: str, sender: str, text: str, botoes: list[tuple[str, str]], postback: bool = False
) -> httpx.Response | None:
    """Manda texto com até três botões. Se o canal recusar, cai para texto puro."""
    tipo = "postback" if postback else "web_url"
    validos = [(titulo[:20], destino) for titulo, destino in botoes[:3] if destino][:3]
    if not validos:
        return await (send_messenger if platform == "messenger" else send_dm)("", sender, text)
    conta, token = (
        (os.environ.get("PAGE_ID", ""), _page_token())
        if platform == "messenger"
        else (os.environ.get("IG_ID", "me"), _access_token())
    )
    corpo = {
        "recipient": {"id": sender},
        "message": {
            "attachment": {
                "type": "template",
                "payload": {
                    "template_type": "button",
                    "text": text,
                    "buttons": [
                        {"type": tipo, ("payload" if postback else "url"): destino, "title": titulo}
                        for titulo, destino in validos
                    ],
                },
            }
        },
    }
    await conversas.anotar(platform, sender, "saida", text)
    if _dry_run():
        print(f"[DRY_RUN] botao -> {sender}: {text} {validos}", flush=True)
        return None
    resposta = await _http.post(f"{GRAPH_URL}/{conta}/messages", headers={"Authorization": f"Bearer {token}"}, json=corpo)
    if resposta.is_success:
        return resposta
    print(f"[{platform}] botao recusado {resposta.status_code}: {resposta.text[:200]}", flush=True)
    link = validos[0][1]
    return await (send_messenger if platform == "messenger" else send_dm)(conta, sender, f"{text} {link}")


ZAP_PEDIDO = "Se preferir que o Dr. John te chame depois, me manda teu WhatsApp com DDD."
TEXTO_DOUTOR_CHAMADO = "Anotado, companheiro. Já avisei o Dr. John, ele te responde por aqui mesmo."


def _erro_passageiro(texto: str) -> bool:
    """Erro que costuma passar na segunda tentativa (mídia em processamento, rede, 502)."""
    baixo = (texto or "").lower()
    sinais = ("ainda estava processando", "not ready", "not available", "processing", "media id is not",
              "timeout", "timed out", "temporarily", "502", "503", "504", "connection", "tente de novo",
              "cancelled", "canceled", "timeouterror", "readtimeout")
    return any(sinal in baixo for sinal in sinais)


def _quando_bonito(iso: str) -> str:
    """Data do painel em português: 'hoje, 19:02'."""
    try:
        momento = datetime.fromisoformat((iso or "").replace("Z", "+00:00")).astimezone(posts.FUSO)
    except (TypeError, ValueError):
        return iso or "sem horário"
    hoje = posts._agora().date()
    if momento.date() == hoje:
        return f"hoje, {momento:%H:%M}"
    return f"{momento:%d/%m}, {momento:%H:%M}"


def _explicar_erro(texto: str) -> str:
    """Traduz o erro da Meta para o que o Dr. John precisa saber."""
    baixo = (texto or "").lower()
    if "ainda estava processando" in baixo or "not ready" in baixo:
        return "o Instagram demorou para processar o vídeo"
    if "recusou a mídia" in baixo:
        return "o Instagram recusou o arquivo"
    if "(#100)" in texto or "permission" in baixo or "permissão" in baixo:
        return "faltou permissão na conta da Meta"
    if "timeout" in baixo or "timed out" in baixo or "demorou" in baixo:
        return "a Meta demorou demais para responder"
    if " 502" in texto or " 503" in texto or " 504" in texto:
        return "o servidor da Meta estava fora do ar"
    if " 400" in texto:
        return "a Meta recusou o pedido"
    return (texto or "erro sem detalhe").splitlines()[0][:160]


def _resumo_da_falha(item: dict, erros: list[str]) -> str:
    canais = [e.split(":")[0].strip() for e in erros]
    onde = ", ".join(dict.fromkeys(canais)) or "rede social"
    motivo = _explicar_erro(erros[0].split(":", 1)[-1] if erros else "")
    tipo = "reel" if _eh_video(item.get("imagem", "")) else "post"
    return "\n".join(
        [
            f"Quando: {_quando_bonito(item.get('quando'))}",
            f"Onde: {onde}",
            f"O que era: {tipo} — {(item.get('legenda') or '').strip()[:70]}",
            f"Motivo: {motivo}",
        ]
    )


async def avisar_falha(titulo: str, detalhe: str = "", chave: str = "geral", dica: str = "") -> None:
    """Avisa o Dr. John no WhatsApp quando algo quebra, dizendo qual foi o erro."""
    await alerta.mandar(titulo, detalhe, chave=chave, dica=dica)


_nomes: dict[str, str] = {}


def _link_do_painel(sender: str) -> str:
    base = (os.environ.get("PUBLIC_URL") or "").strip().rstrip("/")
    if not base:
        return ""
    return f"{base}/painel#conversa/{conversas.codigo(sender)}"


async def _perfil(platform: str, sender: str) -> str:
    """Nome de quem escreveu, para o Dr. John saber quem procurou."""
    if sender in _nomes:
        return _nomes[sender]
    campos = "first_name,last_name" if platform == "messenger" else "name,username"
    nome = ""
    if _access_token():
        try:
            resposta = await _http.get(
                f"{GRAPH_URL}/{sender}", params={"fields": campos, "access_token": _access_token()}
            )
            dados = resposta.json() if resposta.status_code < 300 else {}
        except Exception as exc:
            print(f"[perfil] não peguei o nome de {sender}: {exc}", flush=True)
            dados = {}
        nome = " ".join(p for p in (dados.get("first_name"), dados.get("last_name")) if p) or (dados.get("name") or "")
        if dados.get("username"):
            nome = f"{nome} (@{dados['username']})" if nome else f"@{dados['username']}"
    _nomes[sender] = nome
    return nome


async def avisar_lead(platform: str, sender: str, motivo: str, texto: str = "", extra: str = "") -> None:
    """Manda no WhatsApp do Dr. John quem procurou gente de verdade."""
    nome = await _perfil(platform, sender)
    linhas = [f"Quem: {nome or 'perfil sem nome'}", f"Onde: {platform}", f"Assunto: {motivo}"]
    if texto:
        linhas.append(f'Ele escreveu: "{texto.strip()[:200]}"')
    if extra:
        linhas.append(extra)
    vendas.registrar_lead(platform, sender, texto, "quer_falar")
    await alerta.mandar(
        "Tem companheiro querendo falar com o senhor.",
        "\n".join(linhas),
        chave=f"lead:{sender}",
        dica=f"Abra a conversa: {_link_do_painel(sender)}",
    )


def _so_digitos(texto: str) -> str:
    """Devolve o telefone se a mensagem tiver de 10 a 13 dígitos; senão, vazio."""
    digitos = "".join(c for c in (texto or "") if c.isdigit())
    return digitos if 10 <= len(digitos) <= 13 else ""


def _capa_url() -> str:
    explicita = (os.environ.get("CAPA_URL") or "").strip()
    if explicita:
        return explicita
    base = (os.environ.get("PUBLIC_URL") or "").strip().rstrip("/")
    return f"{base}/capa.png" if base else ""


async def send_imagem(platform: str, sender: str, url: str) -> httpx.Response | None:
    conta, token = (
        (os.environ.get("PAGE_ID", ""), _page_token())
        if platform == "messenger"
        else (os.environ.get("IG_ID", "me"), _access_token())
    )
    if _dry_run():
        print(f"[DRY_RUN] imagem -> {sender}: {url}", flush=True)
        return None
    corpo = {"recipient": {"id": sender}, "message": {"attachment": {"type": "image", "payload": {"url": url}}}}
    resposta = await _http.post(f"{GRAPH_URL}/{conta}/messages", headers={"Authorization": f"Bearer {token}"}, json=corpo)
    if resposta.status_code >= 300:
        print(f"[{platform}] imagem recusada {resposta.status_code}: {resposta.text[:150]}", flush=True)
    return resposta


async def enviar_arquivo(platform: str, sender: str, url: str) -> bool:
    """Manda o PDF como anexo; se a Meta recusar, o chamador manda o link."""
    conta, token = (
        (os.environ.get("PAGE_ID", ""), _page_token())
        if platform == "messenger"
        else (os.environ.get("IG_ID", "me"), _access_token())
    )
    if _dry_run():
        print(f"[DRY_RUN] arquivo -> {sender}: {url}", flush=True)
        return False
    corpo = {"recipient": {"id": sender}, "message": {"attachment": {"type": "file", "payload": {"url": url}}}}
    try:
        resposta = await _http.post(
            f"{GRAPH_URL}/{conta}/messages", headers={"Authorization": f"Bearer {token}"}, json=corpo
        )
    except Exception as exc:
        print(f"[{platform}] anexo falhou: {exc}", flush=True)
        return False
    if resposta.is_success:
        return True
    print(f"[{platform}] anexo recusado {resposta.status_code}: {resposta.text[:150]}", flush=True)
    return False


async def _mandar_oferta(platform: str, sender: str, link: str) -> None:
    capa = _capa_url()
    if capa:
        await send_imagem(platform, sender, capa)
    await send_botao(platform, sender, "Aqui está o link do pagamento, companheiro.", [("Comprar o manual", link)])


async def _oferecer_auditoria(platform: str, sender: str) -> None:
    preco = (os.environ.get("OFFER_AUDITORIA_PRECO") or "").strip()
    if not preco:
        return
    nome = os.environ.get("OFFER_AUDITORIA_NOME") or "Auditoria documental"
    texto = (
        f"Se depois você quiser que eu organize o teu caso inteiro, tem a {nome}: {preco}. "
        "É só dizer aqui que eu te explico como funciona."
    )
    await (send_messenger if platform == "messenger" else send_dm)("", sender, texto)


def _eh_video(url: str) -> bool:
    return url.lower().split("?")[0].endswith((".mp4", ".mov", ".m4v"))


async def _esperar_container(container: str, cabecalhos: dict, segundos: int = 90) -> None:
    """O Instagram processa a mídia depois de criar o container; publicar cedo demais dá erro."""
    limite = time.time() + segundos
    while time.time() < limite:
        try:
            consulta = await _http.get(
                f"{GRAPH_URL}/{container}", headers=cabecalhos, params={"fields": "status_code,status"}, timeout=30
            )
            corpo = consulta.json() if consulta.status_code < 300 else {}
        except Exception:
            corpo = {}
        estado = (corpo.get("status_code") or "").upper()
        if estado == "FINISHED":
            return
        if estado in {"ERROR", "EXPIRED"}:
            detalhe = (corpo.get("status") or consulta.text)[:150]
            raise RuntimeError(f"o Instagram recusou a mídia do post ({detalhe})")
        await asyncio.sleep(4)
    raise RuntimeError(f"o Instagram ainda estava processando a mídia depois de {segundos}s")


_TOKEN_PAGINA = ""
PAGINA_PADRAO = "534749136388131"


async def _publicar_post(item: dict) -> str:
    """Publica um post no feed pelo Graph API. Devolve o id da mídia ou levanta erro."""
    conta = os.environ.get("IG_ID", "me")
    token = _access_token()
    cabecalhos = {"Authorization": f"Bearer {token}"}
    if _eh_video(item["imagem"]):
        dados = {
            "media_type": "REELS",
            "video_url": item["imagem"],
            "caption": item.get("legenda", "")[:2200],
            "share_to_feed": "true",
        }
        audio = audios.config_do_post(item.get("serie") or "")
        if audio:
            dados["audio_config"] = json.dumps(audio)
        try:
            dados["cover_url"] = capas.url(item.get("serie") or "", capas.variante_do_post(item))
        except Exception as exc:
            print(f"[capas] este post sai sem capa: {exc}", flush=True)
    else:
        dados = {"image_url": item["imagem"], "caption": item.get("legenda", "")[:2200]}
    criacao = await _http.post(f"{GRAPH_URL}/{conta}/media", headers=cabecalhos, data=dados)
    corpo = criacao.json() if criacao.headers.get("content-type", "").startswith("application/json") else {}
    if criacao.status_code >= 300 or not corpo.get("id"):
        raise RuntimeError(f"criação do container recusada {criacao.status_code}: {criacao.text[:200]}")
    await _esperar_container(corpo["id"], cabecalhos, 300 if _eh_video(item["imagem"]) else 90)
    publicacao = await _http.post(
        f"{GRAPH_URL}/{conta}/media_publish",
        headers=cabecalhos,
        data={"creation_id": corpo["id"]},
        timeout=180,
    )
    if publicacao.status_code >= 300:
        raise RuntimeError(f"publicação recusada {publicacao.status_code}: {publicacao.text[:200]}")
    publicado = publicacao.json() if publicacao.headers.get("content-type", "").startswith("application/json") else {}
    return str(publicado.get("id") or corpo["id"])


def _id_da_pagina() -> str:
    return (os.environ.get("FB_PAGE_ID") or PAGINA_PADRAO).strip()


def _canais() -> list[str]:
    return ["instagram", "pagina"] if _id_da_pagina() else ["instagram"]


async def _token_da_pagina() -> str:
    """O token de sistema não publica como a Página; o token da Página sai dele."""
    global _TOKEN_PAGINA
    if _TOKEN_PAGINA:
        return _TOKEN_PAGINA
    resposta = await _http.get(
        f"{GRAPH_URL}/{_id_da_pagina()}",
        params={"fields": "access_token", "access_token": _access_token()},
    )
    corpo = resposta.json() if resposta.status_code < 300 else {}
    token = (corpo.get("access_token") or "").strip()
    if not token:
        raise RuntimeError(f"sem token da Página {resposta.status_code}: {resposta.text[:150]}")
    _TOKEN_PAGINA = token
    return token


async def _publicar_na_pagina(item: dict) -> str:
    token = await _token_da_pagina()
    if _eh_video(item["imagem"]):
        resposta = await _http.post(
            f"{GRAPH_URL}/{_id_da_pagina()}/videos",
            data={
                "file_url": item["imagem"],
                "description": (item.get("legenda") or "")[:5000],
                "access_token": token,
            },
        )
        corpo = resposta.json() if resposta.headers.get("content-type", "").startswith("application/json") else {}
        if resposta.status_code >= 300 or not corpo.get("id"):
            raise RuntimeError(f"Página recusou o vídeo {resposta.status_code}: {resposta.text[:200]}")
        return str(corpo["id"])
    resposta = await _http.post(
        f"{GRAPH_URL}/{_id_da_pagina()}/photos",
        data={
            "url": item["imagem"],
            "message": (item.get("legenda") or "")[:5000],
            "published": "true",
            "access_token": token,
        },
    )
    corpo = resposta.json() if resposta.headers.get("content-type", "").startswith("application/json") else {}
    if resposta.status_code >= 300 or not corpo.get("id"):
        raise RuntimeError(f"Página recusou {resposta.status_code}: {resposta.text[:200]}")
    return str(corpo["id"])


async def _avisar_publicado(item: dict, canais: list[str]) -> str:
    """Publicou, manda no zap do doutor o que foi ao ar e libera o espaço no Supabase."""
    legenda = (item.get("legenda") or "").strip()
    link = item.get("imagem") or ""
    serie = series.dados(item.get("serie") or "questao")["kicker"]
    canal = await alerta.mandar(
        "Saiu na rua.",
        f"Onde: {', '.join(canais)}\nSérie: {serie}\n\n{legenda[:600]}",
        chave=f"publicado:{item.get('id')}",
        dica=f"O arquivo está aqui: {link}",
    )
    if canal and canal != alerta.SILENCIADO:
        _liberar_espaco(item, link, canal)
    return "texto" if canal and canal != alerta.SILENCIADO else "nada"


def _liberar_espaco(item: dict, link: str, canal: str = "") -> None:
    """Marcado para limpeza: o arquivo sai do servidor depois que as redes terminam de baixar."""
    if nuvem.nome_do_link(link):
        posts.atualizar_publicado(item["id"], avisado=True, avisado_por=canal)


def _limpar_publicados(minutos: int = 15) -> int:
    """Publicado e avisado há mais de 15 minutos: apaga do Supabase e libera o espaço."""
    limite = posts._agora() - timedelta(minutes=minutos)
    limpos = 0
    for item in posts.publicados():
        if item.get("arquivado") or not item.get("avisado"):
            continue
        link = item.get("imagem") or ""
        if not nuvem.nome_do_link(link):
            continue
        try:
            quando = datetime.fromisoformat(item.get("publicado_em") or "")
        except ValueError:
            continue
        if quando > limite:
            continue
        if nuvem.apagar_link(link):
            posts.atualizar_publicado(item["id"], arquivado=True)
            limpos += 1
    if limpos:
        print(f"[nuvem] {limpos} arquivo(s) apagado(s), uso em {nuvem.uso_mb()} MB", flush=True)
    return limpos


def _limpo_legenda(texto: str) -> str:
    return " ".join((texto or "").split())[:60]


async def _ja_publicado(canal: str, item: dict, token: str) -> bool:
    """Retentativa não pode duplicar: se a legenda já saiu na rede, pula o canal."""
    alvo = _limpo_legenda(item.get("legenda"))
    if not alvo or not token:
        return False
    if canal == "pagina":
        conta, campo, caminho = os.environ.get("PAGE_ID", ""), "message", "posts"
    else:
        conta, campo, caminho = os.environ.get("IG_ID", "me"), "caption", "media"
    try:
        resposta = await _http.get(
            f"{GRAPH_URL}/{conta}/{caminho}",
            params={"fields": campo, "limit": 10, "access_token": token},
            timeout=30,
        )
        if resposta.status_code >= 300:
            return False
        for achado in resposta.json().get("data") or []:
            if _limpo_legenda(achado.get(campo)) == alvo:
                return True
    except Exception as exc:
        print(f"[posts] não deu para conferir duplicata em {canal}: {exc}", flush=True)
    return False


async def _midia_viva(endereco: str) -> bool:
    """A imagem ainda existe no cofre? Sem isso o post sai só com texto."""
    if not endereco.startswith("http"):
        return True
    try:
        async with httpx.AsyncClient(timeout=20, follow_redirects=True) as http:
            resposta = await http.head(endereco)
            if resposta.status_code == 405:
                resposta = await http.get(endereco, headers={"Range": "bytes=0-1024"})
            return resposta.status_code < 400
    except Exception as exc:
        print(f"[posts] não consegui conferir a mídia: {exc}", flush=True)
        return True


async def _processar_posts() -> None:
    for item in posts.pendentes():
        if not posts.reservar(item["id"]):
            continue
        if _dry_run():
            print(f"[posts] DRY_RUN publicaria {item['id']} ({item.get('quando')})", flush=True)
            posts.marcar_publicado(item["id"])
            continue
        if item.get("imagem") and not await _midia_viva(item["imagem"]):
            # sem imagem o Instagram publica só o texto: melhor segurar do que sair pela metade
            print(f"[posts] mídia sumiu do cofre, segurando {item['id']}", flush=True)
            tentativas = int(item.get("tentativas") or 0) + 1
            posts._atualizar(
                item["id"],
                erro="mídia indisponível",
                tentativas=tentativas,
                status="falha" if tentativas >= 3 else "fila",
                quando=(posts._agora() + timedelta(minutes=20)).isoformat(timespec="seconds"),
            )
            continue
        feitos = set(item.get("canais_ok") or [])
        erros = []
        for canal in _canais():
            if canal in feitos:
                continue
            try:
                # só quem já foi tentado antes corre risco de duplicar
                if item.get("canais_ok") or item.get("tentativas") or item.get("erro"):
                    try:
                        token = _page_token() if canal == "pagina" else _access_token()
                    except Exception:
                        token = ""
                    if await _ja_publicado(canal, item, token):
                        print(f"[posts] {canal} já tinha esse post, não repito {item['id']}", flush=True)
                        feitos.add(canal)
                        posts.marcar_canal(item["id"], sorted(feitos))
                        continue
                if canal == "pagina":
                    marca = await _publicar_na_pagina(item)
                else:
                    marca = await _publicar_post(item)
                feitos.add(canal)
                posts.marcar_canal(item["id"], sorted(feitos))
                print(f"[posts] {canal} ok {item['id']} -> {marca}", flush=True)
            except Exception as exc:
                motivo = str(exc).strip() or type(exc).__name__
                erros.append(f"{canal}: {motivo}")
                print(f"[posts] {canal} falhou {item['id']}: {motivo}", flush=True)
        if erros:
            junto = "; ".join(erros)
            tentativas = int(item.get("tentativas") or 0) + 1
            if _erro_passageiro(junto) and tentativas < 4:
                quando = (posts._agora() + timedelta(minutes=6)).isoformat(timespec="seconds")
                posts._atualizar(item["id"], status="fila", quando=quando, erro="", tentativas=tentativas)
                print(f"[posts] {item['id']} volta para a fila ({tentativas}): {junto}", flush=True)
                continue
            posts.marcar_erro(item["id"], junto)
            await avisar_falha(
                "Um post da fila não saiu.",
                _resumo_da_falha(item, erros),
                chave=f"posts:{item['id']}",
                dica="O post ficou marcado como erro no painel. Dá para reenviar no botão \"tentar de novo\".",
            )
        else:
            posts.marcar_publicado(item["id"])
            await _avisar_publicado(item, sorted(feitos))


async def _processar_agenda() -> None:
    for item in agenda.pendentes():
        texto = item["texto"]
        if item.get("dado") and "{link}" in texto:
            texto = texto.replace("{link}", item["dado"])
        if item["plataforma"] == "messenger":
            await send_messenger(os.environ.get("PAGE_ID", ""), item["pessoa"], texto)
        else:
            await send_dm(os.environ.get("IG_ID", "me"), item["pessoa"], texto)
        agenda.marcar_feito(item)
        print(f"[agenda] {item['tipo']} enviado para {item['pessoa']}", flush=True)


async def _loop_agenda() -> None:
    """O servidor hiberna quando ninguém escreve, então o webhook também chama a fila."""
    while True:
        await asyncio.sleep(60)
        try:
            await _processar_agenda()
            await _processar_posts()
            await asyncio.to_thread(_limpar_publicados)
        except Exception as exc:
            print(f"[agenda] falha no ciclo: {exc}", flush=True)
            await avisar_falha(
                "A fila de lembretes entrou em pane.",
                f"{type(exc).__name__}: {exc}",
                chave="agenda",
                dica="Os lembretes de follow-up e de Pix parado ficam parados até isso voltar.",
            )


async def configurar_menu() -> None:
    """Menu fixo da conversa (ice breakers). Se a Meta recusar, segue sem ele."""
    if _dry_run() or not _access_token():
        return
    corpo = {
        "platform": "instagram",
        "ice_breakers": [
            {"question": "Ver o manual analítico", "payload": "MENU_METODO"},
            {"question": "Fazer o raio-x de segurança", "payload": "MENU_SEGURANCA"},
            {"question": "Falar com o Dr. John", "payload": "MENU_FALAR"},
        ],
    }
    try:
        resposta = await _http.post(
            f"{GRAPH_URL}/{os.environ.get('IG_ID', 'me')}/messenger_profile",
            headers={"Authorization": f"Bearer {_access_token()}"},
            json=corpo,
        )
    except Exception as exc:
        print(f"[ig] menu fixo indisponível: {exc}", flush=True)
        return
    if resposta.status_code >= 300:
        print(f"[ig] menu fixo recusado {resposta.status_code}: {resposta.text[:150]}", flush=True)


async def send_private_reply(comment_id: str, text: str) -> httpx.Response | None:
    """Leva o comentario para o direct (recurso de resposta privada da Meta)."""
    if _dry_run():
        print(f"[DRY_RUN] direct privado -> {comment_id}: {text}", flush=True)
        return None
    conta = os.environ.get("IG_ID", "me")
    try:
        resposta = await _http.post(
            f"{GRAPH_URL}/{conta}/messages",
            headers={"Authorization": f"Bearer {_access_token()}"},
            json={"recipient": {"comment_id": comment_id}, "message": {"text": text}},
        )
    except Exception as exc:
        print(f"[instagram] private reply falhou: {exc}", flush=True)
        return None
    if not resposta.is_success:
        print(f"[instagram] private reply recusado {resposta.status_code}: {resposta.text[:200]}", flush=True)
    return resposta


async def reply_to_comment(comment_id: str, text: str) -> httpx.Response | None:
    if _dry_run():
        print(f"[DRY_RUN] comment reply -> {comment_id}: {text}", flush=True)
        return None
    return await _http.post(
        f"{GRAPH_URL}/{comment_id}/replies",
        headers={"Authorization": f"Bearer {_access_token()}"},
        data={"message": text},
    )


async def _handle_message(event: dict, platform: str, send) -> None:
    message = event.get("message") or {}
    mid = message.get("mid")
    key = f"{platform}:{mid}"
    if not mid or key in _seen_mids:
        return
    # Echoes are our own outgoing messages coming back through the webhook.
    if message.get("is_echo") or message.get("is_self"):
        _seen_mids.append(key)
        return
    text = message.get("text")
    sender = (event.get("sender") or {}).get("id")
    if not text or not sender:
        _seen_mids.append(key)
        return

    print(f"[{platform}] {sender}: {text}", flush=True)
    await conversas.anotar(platform, sender, "entrada", text)
    ausencia.anotar_mensagem(text, str(sender), canal=platform)

    resposta_story = bool(((message.get("reply_to") or {}).get("story")))

    if painel.pausado():
        print(f"[{platform}] bot pausado, {sender} ficou sem resposta", flush=True)
        _seen_mids.append(key)
        return

    if sender in _esperando_zap:
        zap = _so_digitos(text)
        if zap:
            vendas.registrar_lead(platform, sender, text, "whatsapp", whatsapp=zap)
            await avisar_lead(platform, sender, "deixou o WhatsApp", text, extra=f"WhatsApp: {zap}")
            _parar_de_esperar(sender)
            await send(sender, "Anotado, companheiro. O Dr. John te chama se precisar.")
            _seen_mids.append(key)
            return

    if reunioes.ativo(sender):
        resposta, reuniao = await reunioes.responder(sender, text)
        await send(sender, resposta)
        if reuniao:
            await avisar_lead(
                platform,
                sender,
                "marcou reunião com o senhor",
                text,
                extra=f"{reuniao['meeting_date']} {reuniao['start_time']} · {reuniao['contact_name']}",
            )
        _seen_mids.append(key)
        return

    if reunioes.quer_reuniao(text):
        await send(sender, reunioes.comecar(sender, platform))
        _seen_mids.append(key)
        return

    if palavras.quer_saber_da_grade(text):
        await send(sender, series.resposta_horarios())
        _seen_mids.append(key)
        return

    serie_pedida = series.por_palavra(text)
    if serie_pedida:
        link = (os.environ.get("OFFER_KIT_LINK") or "").strip()
        vendas.registrar_lead(platform, sender, text, f"serie_{serie_pedida}")
        await send(sender, series.resposta(serie_pedida, link))
        _seen_mids.append(key)
        return

    if palavras.quer_falar_com_o_doutor(text):
        await avisar_lead(platform, sender, "pediu para falar com o senhor", text)
        await send(sender, TEXTO_DOUTOR_CHAMADO)
        _seen_mids.append(key)
        return

    pendente = pesquisa.pendente_valido(sender)
    if pendente is not None:
        resposta_binaria = seguranca.resposta_sim_nao(text)
        if resposta_binaria is not None:
            await pesquisa.gravar(platform, sender, pendente, resposta_binaria)
            pesquisa.limpar_pendente(sender)
            await _entregar_explicacao(platform, sender, pendente, resposta_binaria)
            _seen_mids.append(key)
            return

    now = time.monotonic()
    if _muted.get(sender, 0.0) > now:
        print(f"[{platform}] {sender} pediu para não ser contactado", flush=True)
        _seen_mids.append(key)
        return
    if text.strip().lower().rstrip("!.") in STOP_WORDS:
        _muted[sender] = now + MUTE_SECONDS
        await send(sender, "Entendido, companheiro. Não te escrevo mais.")
        _seen_mids.append(key)
        return

    window = _rate.setdefault(sender, deque())
    while window and now - window[0] > 60:
        window.popleft()
    if len(window) >= MAX_PER_MINUTE:
        print(f"[{platform}] {sender} passou de {MAX_PER_MINUTE} mensagens por minuto, ignorado", flush=True)
        _seen_mids.append(key)
        return

    extra = []
    if resposta_story:
        extra.append("Esta mensagem é uma resposta a um story. Reconheça isso em meia frase e siga a conversa.")
    assunto_da_vez, detalhe = assuntos.classificar(text, sender=sender)
    if assunto_da_vez == "venda":
        brio.encerrar(sender)
        extra.append(vendas.bloco_oferta(text))
        extra.append(
            "A pessoa está falando do manual. Fale do manual e do valor dele. "
            "Não ofereça curso grátis, não mande link de curso e não diga que é de graça."
        )
        vendas.registrar_lead(platform, sender, text, "intencao_compra")

    turns = _history.setdefault(f"{platform}:{sender}", deque(maxlen=10))
    recentes = _recent.setdefault(sender, deque(maxlen=3))
    if assunto_da_vez == "bot":
        reply = contato.resposta_bot()
    elif assunto_da_vez == "identidade":
        reply = contato.resposta_identidade()
    elif assunto_da_vez == "inscricao":
        reply = inscricao.guardar(platform, sender, text)
    elif assunto_da_vez == "brio":
        reply = brio.responder(sender, text if detalhe == "ativo" else None)
    elif assunto_da_vez in ("serie", "fluxo"):
        alvo = f"serie:{detalhe}" if assunto_da_vez == "serie" else detalhe
        await _abrir_fluxo(platform, sender, alvo)
        _seen_mids.append(key)
        return
    elif assunto_da_vez == "saudacao":
        reply = contato.resposta_saudacao()
    else:
        reply = await generate_reply(
            text, channel=platform, history=list(turns), recent=list(recentes), extra="\n\n".join(extra)
        )
    if reply in recentes:
        reply = await generate_reply(
            text,
            channel=platform,
            history=list(turns) + [{"role": "system", "content": "Você acabou de responder exatamente isso. Responda de outro jeito."}],
            recent=list(recentes),
        )
    if reply in recentes:
        print(f"[{platform}] resposta repetida, não enviada", flush=True)
        _seen_mids.append(key)
        return

    response = await send(sender, reply)
    if response is None or response.is_success:
        _seen_mids.append(key)
        window.append(now)
        recentes.append(reply)
        turns.append({"role": "user", "content": text})
        turns.append({"role": "assistant", "content": reply})
        print(f"[{platform}] respondido: {reply}", flush=True)
        if assunto_da_vez == "venda" and vendas.item_para_link(text) and pagamento.configurado():
            link = pagamento.criar_link(platform, sender)
            if link:
                await _mandar_oferta(platform, sender, link)
                if sender not in _esperando_zap:
                    _esperar_zap(sender, platform)
                    await send(sender, ZAP_PEDIDO)
    else:
        print(f"[{platform}] envio falhou {response.status_code}: {response.text[:300]}", flush=True)


def _link_do_manual() -> str:
    return (os.environ.get("OFFER_KIT_LINK") or os.environ.get("MANUAL_LINK") or "").strip()


def _primeira_da_serie(serie: str) -> tuple[str, list[tuple[str, str]], bool]:
    """Quem comenta a palavra recebe o conteúdo da série e, no fim, a oferta."""
    dados = series.dados(serie)
    link = _link_do_manual()
    abertura = (
        f"Aqui é o Pracinha. Você comentou {series.palavra(serie)}, então vem o resto de "
        f"{dados.get('kicker', serie)}."
    )
    corpo = f"{abertura}\n\n{dados.get('bordao', '')}".strip()
    oferta = series.oferta(serie, link)
    texto = f"{corpo}\n\n{oferta}" if oferta else corpo
    botoes = [("Ver o manual", link)] if link else []
    return texto, botoes, False


def _publico_do_fluxo(fluxo: str) -> str:
    if fluxo.startswith("serie:"):
        return palavras.PUBLICO_DE_SERIE.get(fluxo.split(":", 1)[1], "Te chamei no direct.")
    return palavras.PUBLICO.get(fluxo, "Te chamei no direct.")


def _primeira_mensagem(fluxo: str, sender: str) -> tuple[str, list[tuple[str, str]], bool]:
    link_curso = (os.environ.get("HACKERS_LINK") or "").strip()
    if fluxo == "metodo":
        texto, botoes = metodo.pagina(0)
        return texto, botoes, True
    if fluxo == "brio":
        return brio.responder(sender, None), [], False
    if fluxo == "seguranca":
        pergunta = seguranca.sortear(sender)
        pesquisa.guardar_pendente(sender, pergunta)
        return (
            pergunta["pergunta"],
            [("Sim", f"pesq:{pergunta['id']}:sim"), ("Não", f"pesq:{pergunta['id']}:nao")],
            True,
        )
    if fluxo == "curso":
        botoes = [("Curso grátis", link_curso)] if link_curso else []
        return seguranca.convite_curso(), botoes, False
    if fluxo.startswith("serie:"):
        return _primeira_da_serie(fluxo.split(":", 1)[1])
    if fluxo == "metodo":
        link = (os.environ.get("OFFER_KIT_LINK") or "").strip()
        botoes = [("Ver o manual", link)] if link else []
        return vendas.bloco_oferta(), botoes, False
    return (
        "É um estudo de caso sobre eugenia burocrática e a dor de peticionar: como as instituições tratam quem pede. Os artigos estão aqui.",
        [("Ler os artigos", palavras.ZENODO)],
        False,
    )


async def _abrir_fluxo(platform: str, sender: str, fluxo: str) -> None:
    texto, botoes, postback = _primeira_mensagem(fluxo, sender)
    await send_botao(platform, sender, texto, botoes, postback=postback)


async def _entregar_explicacao(platform: str, sender: str, pergunta: dict, respondeu_sim: bool) -> None:
    texto = seguranca.explicacao(pergunta, respondeu_sim)
    link = (os.environ.get("HACKERS_LINK") or "").strip()
    if link:
        await send_botao(platform, sender, texto, [("Curso grátis", link)])
    else:
        await (send_messenger if platform == "messenger" else send_dm)("", sender, texto)


MENU = {"MENU_METODO": "metodo", "MENU_SEGURANCA": "seguranca"}


async def _handle_postback(event: dict, platform: str) -> None:
    payload = str((event.get("postback") or {}).get("payload") or "")
    sender = (event.get("sender") or {}).get("id")
    if not sender:
        return
    if payload in MENU:
        await _abrir_fluxo(platform, sender, MENU[payload])
        return
    if payload.startswith("met:"):
        partes = payload.split(":")
        if len(partes) == 3 and partes[1] == "pag":
            texto, botoes = metodo.pagina(int(partes[2]))
        else:
            achado = metodo.resposta(int(partes[1]))
            if achado is None:
                return
            texto, botoes = achado
        await send_botao(platform, sender, texto, botoes, postback=True)
        return
    if payload == "MENU_FALAR":
        await avisar_lead(platform, sender, "apertou \"Falar com o Dr. John\" no menu")
        await (send_messenger if platform == "messenger" else send_dm)(
            "", sender, "Anotado. O Dr. John responde por aqui mesmo, companheiro."
        )
        return
    if not payload.startswith("pesq:"):
        return
    _, pergunta_id, valor = payload.split(":", 2)
    pergunta = seguranca.por_id(pergunta_id)
    if pergunta is None:
        return
    respondeu_sim = valor == "sim"
    await pesquisa.gravar(platform, sender, pergunta, respondeu_sim)
    pesquisa.limpar_pendente(sender)
    await _entregar_explicacao(platform, sender, pergunta, respondeu_sim)


async def _handle_comment(value: dict) -> None:
    if painel.pausado():
        return
    text = value.get("text")
    if not text or not value.get("id"):
        return
    autor = str(value.get("from", {}).get("username") or "anônimo")
    veredito = inspecao.analisar(text)
    if veredito["veredito"] == inspecao.BLOQUEADO:
        inspecao.registrar(f"comentario:{autor}", veredito)
        await reply_to_comment(value["id"], brain._resposta_de_bloqueio())
        return
    if veredito["motivos"]:
        inspecao.registrar(f"comentario:{autor}", veredito)
    text = veredito["texto"]
    votos.registrar(text)
    if presenca.estado()["estado"] == presenca.AUSENTE or emergencia.ativo():
        ausencia.anotar_comentario(text, autor)
    try:
        eugenia.anotar_do_publico(text, autor=autor)
    except Exception as exc:
        print(f"[eugenia] comentário não entrou na fila: {exc}", flush=True)
    if desafios.pediu_citacao(text) or desafios.contestou(text):
        desafios.registrar(autor, text)
    escolhido = palavras.fluxo(text, comentario=True)
    if escolhido:
        resposta = _publico_do_fluxo(escolhido)
        await reply_to_comment(value["id"], resposta)
        await send_private_reply(value["id"], resposta)
        return
    reply = await generate_reply(text, channel="instagram")
    await reply_to_comment(value["id"], reply)


@app.get("/pesquisa")
async def pesquisa_online(request: Request) -> Response:
    if not _autorizado(request):
        if request.query_params.get("chave"):
            raise HTTPException(status_code=403, detail="chave inválida")
        return RedirectResponse("/entrar", status_code=303)
    if request.query_params.get("chave"):
        return _entrar_de_vez(RedirectResponse("/pesquisa", status_code=303), seguro=request.url.scheme == "https")
    import relatorio

    registros = await pesquisa.ler_remoto()
    linhas = pesquisa.resumo(registros)
    total = pesquisa.termometro(registros)
    return Response(relatorio._tabela(linhas, total), media_type="text/plain; charset=utf-8")


@app.get("/capa.png")
async def capa_imagem() -> Response:
    arquivo = pagamento.KIT_PDF.with_name("capa.png")
    if not arquivo.exists():
        raise HTTPException(status_code=404, detail="sem capa")
    return FileResponse(arquivo, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})


@app.get("/privacidade")
async def privacidade() -> HTMLResponse:
    email = os.environ.get("PRIVACIDADE_EMAIL", "contato@pracinha.online")
    return HTMLResponse(f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Política de Privacidade</title>
<style>body{{font-family:system-ui,sans-serif;max-width:44rem;margin:2rem auto;padding:0 1rem;line-height:1.6;color:#1B2A24}}
h1{{color:#1F3A2E}}h2{{color:#1F3A2E;font-size:1.1rem;margin-top:1.6rem}}a{{color:#1F3A2E}}</style></head><body>
<h1>Política de Privacidade</h1>
<p>Última atualização: 15 de dezembro de 2026.</p>
<p>Esta política vale para o atendimento automático feito pelo perfil do Instagram
<b>@el_john_john04</b> e pela página <b>Viciados NO Sucesso</b>, mantidos por John Adrian da Silva do Rosário.</p>
<h2>1. Quais dados são tratados</h2>
<ul>
<li>Identificador da conversa fornecido pelo Instagram ou pelo Facebook e o texto das mensagens trocadas.</li>
<li>Respostas dadas ao raio-x de segurança, gravadas de forma agregada e sem identificação pessoal.</li>
<li>Número de WhatsApp e nome, quando você escolhe informá-los para receber contato.</li>
<li>Dados do pagamento processado pelo Mercado Pago (identificador da transação e valor). Não recebemos número de cartão nem senha.</li>
</ul>
<h2>2. Para que servem</h2>
<p>Responder mensagens, entregar o material adquirido, cumprir obrigações legais e contabilizar resultados do atendimento.</p>
<h2>3. Base legal</h2>
<p>Execução de contrato e legítimo interesse para o atendimento (art. 7º, V e IX, da Lei 13.709/2018). Respostas do raio-x são gravadas
sem identificação e usadas apenas de forma agregada.</p>
<h2>4. Com quem são compartilhados</h2>
<p>Com a Meta Platforms (mensagens), com o Mercado Pago (pagamento) e com o provedor de hospedagem e banco de dados usado pelo serviço.
Não vendemos dados.</p>
<h2>5. Por quanto tempo</h2>
<p>Mensagens por até 12 meses; registros de compra pelo prazo fiscal aplicável. Depois disso, são apagados ou anonimizados.</p>
<h2>6. Seus direitos</h2>
<p>Você pode pedir acesso, correção ou exclusão dos seus dados, e também encerrar o atendimento a qualquer momento
escrevendo "parar" na conversa. Pedidos pelo e-mail <a href="mailto:{email}">{email}</a>.</p>
<h2>7. Atendimento automático</h2>
<p>As respostas são geradas por um sistema automático com supervisão humana. O conteúdo é informativo e não é parecer jurídico.</p>
<h2>8. Exclusão de dados do Facebook</h2>
<p>Para apagar os dados vindos do Instagram ou do Facebook, envie o pedido para <a href="mailto:{email}">{email}</a>
com o nome do perfil usado na conversa. A exclusão é feita em até 15 dias.</p>
</body></html>""")


@app.exception_handler(Exception)
async def erro_inesperado(request: Request, exc: Exception) -> JSONResponse:
    print(f"[erro] {request.url.path}: {type(exc).__name__}: {exc}", flush=True)
    await alerta.mandar(
        "Levei um tombo no meio do serviço.",
        f"{request.method} {request.url.path}\n{type(exc).__name__}: {exc}",
        chave=f"erro:{request.url.path}",
        dica="Se o senhor receber isso muitas vezes seguidas, me dê uma olhada no Render.",
    )
    return JSONResponse({"ok": False, "erro": "falha interna"}, status_code=500)


@app.get("/healthz")
async def healthz() -> dict:
    return {
        "ok": True,
        "pagamento": pagamento.configurado(),
        "alerta": alerta.configurado(),
        "commit": (os.environ.get("RENDER_GIT_COMMIT") or "")[:7],
    }


@app.get("/kit/obrigado")
async def kit_obrigado() -> Response:
    return HTMLResponse(
        "<h1>Pagamento recebido</h1><p>Se aprovado, o manual chega no seu direct em instantes.</p>"
    )


@app.get("/metodo/{token}")
@app.get("/kit/{token}")
async def entregar_kit(token: str, ref: str = "") -> Response:
    if not ref or not pagamento.token_confere(ref, token):
        raise HTTPException(status_code=403, detail="link inválido ou expirado")
    guardado = pagamento.link_do_kit()
    if guardado:
        return RedirectResponse(guardado, status_code=302)
    if pagamento.KIT_PDF.exists():
        return FileResponse(
            pagamento.KIT_PDF, media_type="application/pdf", filename="metodo-pracinha-manual-analitico.pdf"
        )
    raise HTTPException(status_code=503, detail="manual indisponível agora")


@app.post("/mp/webhook")
async def mp_webhook(request: Request) -> dict:
    parametros = request.query_params
    data_id = parametros.get("data.id") or parametros.get("data_id") or parametros.get("id") or ""
    if not pagamento.assinatura_valida(dict(request.headers), data_id):
        print("[mp] webhook recusado: assinatura inválida ou segredo ausente", flush=True)
        raise HTTPException(status_code=401, detail="assinatura inválida")

    corpo = await request.json()
    tipo = str(corpo.get("type") or corpo.get("topic") or "")
    recurso = str((corpo.get("data") or {}).get("id") or corpo.get("id") or data_id)
    if tipo != "payment":
        return {"recebido": True, "ignorado": tipo}

    info = pagamento.buscar_pagamento(recurso)
    if not info:
        return {"recebido": True, "erro": "pagamento não encontrado"}
    if info.get("status") != "approved":
        return {"recebido": True, "status": info.get("status")}

    referencia = str(info.get("external_reference") or "")
    plataforma, _, remetente = referencia.partition(":")
    if plataforma not in {"instagram", "messenger"} or not remetente:
        return {"recebido": True, "erro": "referência inválida"}
    if pagamento.ja_processado(recurso):
        return {"recebido": True, "duplicado": True}

    pagamento.registrar_compra(referencia, recurso, float(info.get("transaction_amount") or 0))
    agenda.cancelar(plataforma, remetente)
    link_manual = pagamento.link_entrega(referencia)
    if not link_manual:
        print("[mp] sem KIT_SEGREDO: link de entrega não foi gerado", flush=True)
        await alerta.mandar("Compra aprovada sem link", f"{referencia} pagou e o link não saiu: configure KIT_SEGREDO")
        return {"recebido": True, "erro": "sem segredo de entrega"}
    texto = (
        "Pagamento confirmado, companheiro. Aqui está o Método Pracinha — manual analítico: "
        f"{link_manual} — o link vale 24 horas."
    )
    enviar = send_messenger if plataforma == "messenger" else send_dm
    conta = os.environ.get("PAGE_ID", "") if plataforma == "messenger" else os.environ.get("IG_ID", "me")
    if not await enviar_arquivo(plataforma, remetente, link_manual):
        await enviar(conta, remetente, texto)
    await _oferecer_auditoria(plataforma, remetente)
    print(f"[mp] manual entregue para {referencia}", flush=True)
    return {"recebido": True, "entregue": True}


@app.get("/auth/callback")
async def oauth_callback(request: Request) -> Response:
    """Troca o code pelo token, só para quem já entrou no painel ou trouxe o state."""
    combinado = (os.environ.get("OAUTH_STATE") or "").strip()
    trouxe = (request.query_params.get("state") or "").strip()
    if not (_autorizado(request) or (combinado and hmac.compare_digest(trouxe, combinado))):
        raise HTTPException(status_code=403, detail="callback sem autorização")
    code = request.query_params.get("code")
    error = request.query_params.get("error_description")
    if not code:
        return HTMLResponse(f"<h1>Falhou</h1><p>{error or 'sem code'}</p>", status_code=400)

    response = await _http.get(
        f"{FB_GRAPH_URL}/oauth/access_token",
        params={
            "client_id": os.environ["APP_ID"],
            "client_secret": os.environ["APP_SECRET"],
            "redirect_uri": os.environ.get("OAUTH_REDIRECT_URI", ""),
            "code": code,
        },
    )
    data = response.json()
    token = data.get("access_token")
    if not token:
        return HTMLResponse(f"<h1>Falhou</h1><pre>{data}</pre>", status_code=400)

    arquivo_token = Path(os.environ.get("TOKEN_FILE", ".token"))
    arquivo_token.write_text(token)
    arquivo_token.chmod(0o600)
    return HTMLResponse("<h1>Autorizado</h1><p>Token salvo. Pode fechar esta janela.</p>")


LIMITE_IMAGEM = 10 * 1024 * 1024
LIMITE_VIDEO = 200 * 1024 * 1024
EXTENSOES_VIDEO = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}

COOKIE_PAINEL = "pracinha_painel"
VALIDADE_COOKIE = 30 * 24 * 3600


def _senha_painel() -> str:
    return (os.environ.get("PAINEL_SENHA") or os.environ.get("ADMIN_KEY") or os.environ.get("META_VERIFY_TOKEN") or "").strip()


def _chave_ok(chave: str) -> bool:
    esperada = _senha_painel()
    return bool(esperada) and hmac.compare_digest(chave, esperada)


def _segredo_cookie() -> str:
    """Sem segredo não há cookie: nunca assinar com valor conhecido.

    Separado do APP_SECRET porque este é da Meta: trocar um não pode derrubar o outro.
    """
    return (os.environ.get("PAINEL_SEGREDO") or os.environ.get("APP_SECRET") or _senha_painel() or "").strip()


def _assinar_cookie(expira: int) -> str:
    return hmac.new(_segredo_cookie().encode(), f"painel:{expira}".encode(), hashlib.sha256).hexdigest()


def _cookie_valido(valor: str) -> bool:
    if not _segredo_cookie():
        return False
    try:
        expira_txt, assinatura = (valor or "").split(".", 1)
        expira = int(expira_txt)
    except (ValueError, AttributeError):
        return False
    if not hmac.compare_digest(_assinar_cookie(expira), assinatura):
        return False
    return expira > int(time.time())


TENTATIVAS: dict[str, list[float]] = {}
LIMITE_TENTATIVAS = 5
LIMITE_GLOBAL = 60
JANELA_TENTATIVAS = 900


def _ip(request: Request) -> str:
    """Vale o último salto: o primeiro da lista é escrito por quem chama e dá para forjar."""
    encaminhado = request.headers.get("x-forwarded-for") or ""
    saltos = [p.strip() for p in encaminhado.split(",") if p.strip()]
    if saltos:
        return saltos[-1]
    return request.client.host if request.client else "?"


def _recentes(marcas: list[float]) -> list[float]:
    agora = time.time()
    return [t for t in marcas if agora - t < JANELA_TENTATIVAS]


def _pode_tentar(ip: str) -> bool:
    """Freio de força bruta: cinco erros por IP em quinze minutos, sessenta no total."""
    total = sum(len(_recentes(v)) for v in TENTATIVAS.values())
    if total >= LIMITE_GLOBAL:
        return False
    return len(_recentes(TENTATIVAS.get(ip, []))) < LIMITE_TENTATIVAS


def _errou(ip: str) -> None:
    TENTATIVAS[ip] = _recentes(TENTATIVAS.get(ip, [])) + [time.time()]


def _acertou(ip: str) -> None:
    TENTATIVAS.pop(ip, None)


def _autorizado(request: Request) -> bool:
    """Cookie assinado, cabeçalho da sessão ou a chave na URL (só no primeiro acesso)."""
    if _cookie_valido(request.cookies.get(COOKIE_PAINEL, "")):
        return True
    apresentada = (request.headers.get("X-Painel-Chave") or request.query_params.get("chave") or "").strip()
    ip = _ip(request)
    if apresentada and _chave_ok(apresentada):
        _acertou(ip)
        return True
    if not _pode_tentar(ip):
        raise HTTPException(status_code=429, detail="muitas tentativas: espere quinze minutos")
    if apresentada:
        _errou(ip)
    return False


def _entrar_de_vez(resposta: Response, seguro: bool = True) -> Response:
    expira = int(time.time()) + VALIDADE_COOKIE
    resposta.set_cookie(
        COOKIE_PAINEL,
        f"{expira}.{_assinar_cookie(expira)}",
        max_age=VALIDADE_COOKIE,
        httponly=True,
        samesite="lax",
        secure=seguro,
        path="/",
    )
    return resposta


@app.get("/entrar")
async def entrar_form(erro: int = 0) -> HTMLResponse:
    return HTMLResponse(
        painel.pagina_entrar(erro=bool(erro)),
        status_code=200 if not erro else 401,
        headers={"Cache-Control": "no-store"},
    )


@app.post("/entrar")
async def entrar(request: Request) -> Response:
    corpo = await request.body()
    campos = parse_qs(corpo.decode("utf-8", "replace"))
    senha = (campos.get("senha") or [""])[0]
    ip = _ip(request)
    # a senha certa entra mesmo durante um ataque: ninguém tranca o doutor para fora
    if _senha_painel() and _chave_ok(senha):
        _acertou(ip)
        return _entrar_de_vez(RedirectResponse("/painel", status_code=303), seguro=request.url.scheme == "https")
    if not _pode_tentar(ip):
        return RedirectResponse("/entrar?erro=2", status_code=303)
    _errou(ip)
    await asyncio.sleep(0.5)
    return RedirectResponse("/entrar?erro=1", status_code=303)


@app.get("/sair")
async def sair() -> Response:
    resposta = RedirectResponse("/entrar", status_code=303)
    resposta.delete_cookie(COOKIE_PAINEL, path="/")
    return resposta


@app.get("/painel")
async def painel_view(request: Request) -> Response:
    if not _autorizado(request):
        if request.query_params.get("chave"):
            raise HTTPException(status_code=403, detail="chave invalida")
        return RedirectResponse("/entrar", status_code=303)
    if request.query_params.get("chave"):
        # limpa a chave da barra de endereço depois do primeiro acesso
        return _entrar_de_vez(RedirectResponse("/painel", status_code=303), seguro=request.url.scheme == "https")
    return HTMLResponse(painel.pagina(), headers={"Cache-Control": "no-store"})


@app.post("/painel/responder")
async def painel_responder(request: Request) -> dict:
    if not _autorizado(request):
        raise HTTPException(status_code=403, detail="chave invalida")
    dados = await request.json()
    pessoa = (dados.get("pessoa") or "").strip()
    texto = (dados.get("texto") or "").strip()
    if not (pessoa and texto):
        return {"ok": False, "erro": "mensagem vazia"}
    alvo = await painel.contato_de(pessoa)
    if alvo is None:
        return {"ok": False, "erro": "esta conversa não guardou o contato; rode o SQL da coluna contato"}
    if alvo.get("plataforma") == "messenger":
        resposta = await send_messenger(os.environ.get("PAGE_ID", ""), alvo["contato"], texto)
    else:
        resposta = await send_dm(os.environ.get("IG_ID", "me"), alvo["contato"], texto)
    if resposta is None:
        return {"ok": True} if _dry_run() else {"ok": False, "erro": "não deu pra falar com a Meta"}
    if not resposta.is_success:
        return {"ok": False, "erro": "a Meta não aceitou o envio (janela de 24h ou token)"}
    await conversas.anotar(alvo.get("plataforma") or "instagram", alvo["contato"], "saida", texto)
    vendas.registrar_lead(alvo.get("plataforma") or "instagram", alvo["contato"], texto, "atendido")
    return {"ok": True}


@app.post("/painel/atender")
async def painel_atender(request: Request) -> dict:
    if not _autorizado(request):
        raise HTTPException(status_code=403, detail="chave invalida")
    dados = await request.json()
    pessoa = (dados.get("pessoa") or "").strip()
    alvo = await painel.contato_de(pessoa) if pessoa else None
    if alvo is None:
        return {"ok": False, "erro": "não achei o contato desta conversa"}
    vendas.registrar_lead(alvo.get("plataforma") or "instagram", alvo["contato"], "", "atendido")
    return {"ok": True}


@app.get("/tique/posts")
async def tique_posts(request: Request) -> dict:
    """Despertador externo (cron-job.org): acorda o Render e publica o que venceu."""
    autorizacao = (request.headers.get("Authorization") or "").strip()
    if autorizacao.lower().startswith("bearer "):
        autorizacao = autorizacao[7:]
    chave = (
        request.headers.get("X-Posts-Chave")
        or autorizacao
        or request.query_params.get("chave")
        or ""
    ).strip()
    # POSTS_SEGREDO é a chave própria do tique; sem ela vale a senha do painel, como antes.
    esperada = (os.environ.get("POSTS_SEGREDO") or _senha_painel() or "").strip()
    if not esperada:
        # sem chave configurada a porta fecha: qualquer um poderia disparar a grade
        raise HTTPException(status_code=503, detail="configure POSTS_SEGREDO para o tique funcionar")
    if not hmac.compare_digest(chave, esperada):
        raise HTTPException(status_code=403, detail="chave invalida")
    await _tique()
    return {"ok": True, "pendentes": len(posts.pendentes())}


def _slot_ja_tem(hora: str) -> bool:
    """O horário já está preenchido na fila: não monta outro por cima."""
    alvo = f"{posts._agora().date().isoformat()}T{hora}"
    return any((item.get("quando") or "").startswith(alvo) for item in posts.fila())


async def _tique() -> None:
    """A roda do dia: monta os episódios do horário e publica o que venceu."""
    for slot in arco.slots():
        if not arco.na_janela(slot["hora"]):
            continue
        if _slot_ja_tem(slot["hora"]):
            continue
        if slot["serie"] == "comercial":
            asyncio.create_task(_comercial(slot["hora"]))
        else:
            asyncio.create_task(_questao_do_dia(slot["serie"], slot["hora"]))
    asyncio.create_task(presenca.checar())
    asyncio.create_task(_acordar_cortes())
    if emergencia.deve_publicar():
        asyncio.create_task(asyncio.to_thread(emergencia.publicar_agora))
        asyncio.create_task(_pedido_de_ajuda())
    await _processar_posts()


async def _acordar_cortes() -> None:
    """O motor de vídeo é outro serviço e só trabalha quando alguém chama."""
    endereco = (os.environ.get("CORTES_URL") or "").strip().rstrip("/")
    chave = (os.environ.get("CORTES_CHAVE") or os.environ.get("PAINEL_SENHA") or "").strip()
    if not (endereco and chave):
        return
    try:
        async with httpx.AsyncClient(timeout=150) as http:
            await http.post(f"{endereco}/trabalhar", json={"chave": chave})
    except Exception as exc:
        print(f"[cortes] o motor não atendeu: {exc}", flush=True)


async def _relogio_de_casa(intervalo: int = 300) -> None:
    """Relógio interno: o cron de fora falha, e sem ele a grade para."""
    while True:
        await asyncio.sleep(intervalo)
        try:
            await _tique()
        except Exception as exc:
            print(f"[relogio] tique não rodou: {exc}", flush=True)


async def _pedido_de_ajuda() -> None:
    """Publica o pedido de informação quando a ausência está ativa."""
    if presenca.estado()["estado"] != presenca.AUSENTE and not emergencia.ativo():
        return
    await asyncio.to_thread(_postar_pedido)


def _postar_pedido() -> None:
    import posts
    import questao

    png = questao._card("Quem falou com o doutor?", "PEDIDO DE INFORMAÇÃO", 2)
    url = questao._subir(png)
    posts.agendar(url, ausencia.pedido_de_ajuda(), serie="ausencia")


_GERANDO: set[str] = set()

emergencia.registrar_reset("gerações em curso", _GERANDO.clear)
emergencia.registrar_reset("mensagens já vistas", _seen_mids.clear)
emergencia.registrar_reset("conversas de agenda", reunioes._ESTADO.clear)


async def _questao_do_dia(serie: str = "questao", hora: str | None = None) -> None:
    """Monta a edição do slot em segundo plano: o reel passa de um minuto."""
    marca = f"{serie}:{hora or ''}"
    if (os.environ.get("QUESTAO_AUTO") or "1").strip() == "0" or marca in _GERANDO:
        return
    _GERANDO.add(marca)
    try:
        if serie == eugenia.SERIE:
            # investigação documental: anda sozinha, uma peça por horário
            pronto = await asyncio.to_thread(eugenia.publicar_slot, hora or eugenia.HORARIO)
            if pronto:
                print(f"[eugenia] T{pronto['temporada']} ep {pronto['episodio']} na fila", flush=True)
            return
        if ausencia.ativa():
            trocado = await asyncio.to_thread(ausencia.publicar_slot)
            if trocado:
                print(f"[{serie}] ausência ativa: slot virou pedido de informação", flush=True)
            return
        pronto = await questao.do_dia(serie=serie, hora=hora)
        if pronto:
            print(f"[{serie}] agendada: {pronto['pergunta'][:60]}", flush=True)
    except Exception as exc:
        print(f"[{serie}] não deu para montar a edição do dia: {exc}", flush=True)
    finally:
        _GERANDO.discard(serie)


async def _comercial(hora: str) -> None:
    """Intervalo comercial do horário fixo: monta a peça e põe na fila."""
    if (os.environ.get("COMERCIAL_AUTO") or "1").strip() == "0":
        return
    marca = f"comercial:{hora}"
    if marca in _GERANDO:
        return
    _GERANDO.add(marca)
    try:
        if ausencia.ativa():
            print(f"[comercial] {hora} suspenso: ausência ativa", flush=True)
            return
        pronto = await asyncio.to_thread(comercial.do_comercial, hora)
        if pronto:
            print(f"[comercial] {hora} na fila: {pronto['peca']}", flush=True)
    except Exception as exc:
        print(f"[comercial] {hora} não deu: {exc}", flush=True)
    finally:
        _GERANDO.discard(marca)


@app.post("/painel/chamado")
async def painel_chamado(request: Request) -> dict:
    """Tira a pessoa da fila de "quer falar": grava o lead como atendido."""
    if not _autorizado(request):
        raise HTTPException(status_code=403, detail="chave invalida")
    dados = await request.json()
    contato = (dados.get("contato") or "").strip()
    if not contato:
        return {"ok": False, "erro": "contato vazio"}
    vendas.registrar_lead(dados.get("plataforma") or "instagram", contato, "", "atendido")
    return {"ok": True}


@app.post("/painel/questao")
async def painel_questao(request: Request) -> dict:
    if not _autorizado(request):
        raise HTTPException(status_code=403, detail="chave invalida")
    video = (request.query_params.get("video") or "").strip() in {"1", "true", "sim"}
    nome = (request.query_params.get("serie") or "questao").strip()
    if video:
        # Gravar segura o processo por mais de um minuto; o painel não pode esperar.
        asyncio.create_task(_reel_do_dia(nome))
        return {"ok": True, "gravando": True, "recado": "o reel entra na fila em um ou dois minutos"}
    try:
        pronto = await questao.gerar_e_agendar(serie=nome)
    except Exception as exc:
        return {"ok": False, "erro": str(exc)}
    return {"ok": True, **pronto}


@app.post("/painel/avisar")
async def painel_avisar(request: Request) -> dict:
    """Manda no zap o último post publicado: serve de teste do aviso."""
    if not _autorizado(request):
        raise HTTPException(status_code=403, detail="chave invalida")
    historico = posts.publicados()
    if not historico:
        return {"ok": False, "erro": "ainda não tem post publicado"}
    ultimo = historico[0]
    via = await _avisar_publicado(ultimo, sorted(ultimo.get("canais_ok") or []))
    return {"ok": via != "nada", "via": via, "post": ultimo["id"], "imagem": ultimo.get("imagem")}


@app.post("/painel/temporada")
async def painel_temporada(request: Request) -> dict:
    if not _autorizado(request):
        raise HTTPException(status_code=403, detail="chave invalida")
    nome = (request.query_params.get("serie") or "questao").strip()
    try:
        quantos = max(1, min(10, int(request.query_params.get("quantos") or 5)))
    except ValueError:
        quantos = 5
    if nome in _GERANDO:
        return {"ok": False, "erro": "essa série já está montando episódio"}
    asyncio.create_task(_temporada(nome, quantos))
    return {
        "ok": True,
        "gravando": True,
        "recado": f"{quantos} episódios da série {series.dados(nome)['kicker'].lower()} entram na fila um por dia",
    }


async def _temporada(serie: str, quantos: int = 5) -> None:
    if serie in _GERANDO:
        return
    _GERANDO.add(serie)
    try:
        feitos = await questao.gerar_temporada(serie, quantos)
        for ep in feitos:
            print(f"[temporada:{serie}] ep {ep['ep']} na fila: {ep['pergunta'][:60]}", flush=True)
    except Exception as exc:
        print(f"[temporada:{serie}] não deu para montar: {exc}", flush=True)
        await avisar_falha(
            "A temporada não saiu.",
            f"Série: {series.dados(serie)['kicker']}\nMotivo: {exc}",
            chave=f"temporada:{serie}",
            dica="Nada foi perdido: dá para pedir de novo no painel.",
        )
    finally:
        _GERANDO.discard(marca)


async def _reel_do_dia(serie: str = "questao") -> None:
    try:
        pronto = await questao.gerar_e_agendar(com_video=True, serie=serie)
        print(f"[reel:{serie}] na fila: {pronto['pergunta'][:60]}", flush=True)
    except Exception as exc:
        print(f"[reel:{serie}] não deu para gravar: {exc}", flush=True)


@app.post("/painel/posts")
async def painel_criar_post(request: Request) -> dict:
    if not _autorizado(request):
        raise HTTPException(status_code=403, detail="chave invalida")
    dados = await request.json()
    imagem = (dados.get("imagem") or "").strip()
    legenda = (dados.get("legenda") or "").strip()
    quando = (dados.get("quando") or "").strip() or None
    serie = (dados.get("serie") or "").strip()
    if not imagem.startswith(("http://", "https://")):
        return {"ok": False, "erro": "a imagem precisa ser uma URL pública (https)"}
    if not legenda:
        return {"ok": False, "erro": "escreve a legenda do post"}
    try:
        item = posts.agendar(imagem, legenda, quando, serie=serie)
    except ValueError as exc:
        return {"ok": False, "erro": str(exc)}
    return {"ok": True, "post": item}


@app.post("/painel/posts/acao")
async def painel_acao_post(request: Request) -> dict:
    if not _autorizado(request):
        raise HTTPException(status_code=403, detail="chave invalida")
    dados = await request.json()
    post_id = (dados.get("id") or "").strip()
    acao = (dados.get("acao") or "").strip()
    alvo = posts.por_id(post_id)
    if alvo is None:
        return {"ok": False, "erro": "post não encontrado"}
    if acao == "cancelar":
        posts.cancelar(post_id)
    elif acao == "excluir":
        posts.excluir(post_id)
    elif acao == "tentar":
        novo = posts.reordenar(post_id)
        if novo is None:
            return {"ok": False, "erro": "nenhum horário livre"}
    elif acao == "trocar":
        imagem = (dados.get("imagem") or "").strip()
        if not imagem.startswith(("http://", "https://")):
            return {"ok": False, "erro": "informa a URL nova do arquivo"}
        posts._atualizar(post_id, imagem=imagem, tentativas=0, erro="")
    elif acao == "remarcar":
        quando = (dados.get("quando") or "").strip()
        if not quando:
            return {"ok": False, "erro": "informa o novo horário"}
        posts._atualizar(post_id, quando=quando, status="fila", erro="")
    else:
        return {"ok": False, "erro": "ação desconhecida"}
    return {"ok": True}


async def _subir_imagem(arquivo: UploadFile) -> str:
    """Sobe a foto para o bucket público 'posts' do Supabase e devolve a URL."""
    if not (arquivo.content_type or "").startswith("image/"):
        raise HTTPException(status_code=415, detail="só imagem entra aqui")
    conteudo = await arquivo.read()
    if not conteudo:
        raise HTTPException(status_code=400, detail="arquivo vazio")
    if len(conteudo) > LIMITE_IMAGEM:
        raise HTTPException(status_code=413, detail="imagem maior que 10 MB")
    url = (os.environ.get("SUPABASE_URL") or "").strip().rstrip("/")
    chave = (os.environ.get("SUPABASE_KEY") or "").strip()
    if not (url and chave):
        raise HTTPException(status_code=503, detail="Supabase não configurado — cole a URL da imagem")
    nome = f"{int(time.time())}-{Path(arquivo.filename or 'foto').name.replace(' ', '_')}"
    cabecalhos = {"apikey": chave, "Authorization": f"Bearer {chave}", "Content-Type": arquivo.content_type or "image/jpeg"}
    subida = await _http.post(f"{url}/storage/v1/object/posts/{nome}", headers=cabecalhos, content=conteudo)
    if subida.status_code == 404 or "Bucket not found" in subida.text:
        criacao = await _http.post(
            f"{url}/storage/v1/bucket",
            headers={**cabecalhos, "Content-Type": "application/json"},
            json={"id": "posts", "name": "posts", "public": True},
        )
        if criacao.status_code >= 300:
            raise HTTPException(status_code=502, detail=f"bucket posts: {criacao.text[:150]}")
        subida = await _http.post(f"{url}/storage/v1/object/posts/{nome}", headers=cabecalhos, content=conteudo)
    if subida.status_code >= 300:
        raise HTTPException(status_code=502, detail=f"upload recusado {subida.status_code}: {subida.text[:150]}")
    return f"{url}/storage/v1/object/public/posts/{nome}"


@app.post("/painel/posts/imagem")
async def painel_upload_imagem(request: Request, arquivo: UploadFile) -> dict:
    if not _autorizado(request):
        raise HTTPException(status_code=403, detail="chave invalida")
    try:
        url = await _subir_imagem(arquivo)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"falha no upload: {exc}")
    return {"ok": True, "url": url}


@app.api_route("/painel/videos", methods=["GET", "POST"])
async def painel_videos(request: Request) -> dict:
    """Acervo do autor: ele sobe o vídeo pelo celular e os agentes leem depois."""
    if not _autorizado(request):
        raise HTTPException(status_code=403, detail="chave invalida")
    if request.method == "POST":
        formulario = await request.form()
        arquivo = formulario.get("video")
        if arquivo is None or not hasattr(arquivo, "read"):
            return {"ok": False, "erro": "manda o arquivo no campo video"}
        conteudo = await arquivo.read()
        if len(conteudo) > LIMITE_VIDEO:
            return {"ok": False, "erro": "vídeo maior que 200 MB"}
        nome = Path(getattr(arquivo, "filename", "") or "video.mp4").name
        if Path(nome).suffix.lower() not in EXTENSOES_VIDEO:
            return {"ok": False, "erro": "formato de vídeo não aceito"}
        pasta = Path("videos_entrada")
        pasta.mkdir(exist_ok=True)
        destino = pasta / nome
        destino.write_bytes(conteudo)
        item = await asyncio.to_thread(
            autor.enviar, str(destino), formulario.get("titulo") or "",
            formulario.get("descricao") or "", formulario.get("tags") or "",
            formulario.get("gravado_em") or "",
        )
        destino.unlink(missing_ok=True)
        return {"ok": True, "video": item}
    return {"ok": True, "videos": await asyncio.to_thread(autor.listar)}


@app.api_route("/painel/audios", methods=["GET", "POST"])
async def painel_audios(request: Request) -> dict:
    if not _autorizado(request):
        raise HTTPException(status_code=403, detail="chave invalida")
    if request.method == "POST":
        dados = await request.json()
        if not (dados.get("nome") or "").strip():
            return {"ok": False, "erro": "o áudio precisa de um nome"}
        item = await asyncio.to_thread(
            audios.salvar, dados["nome"], dados.get("link") or "", dados.get("audio_id") or "",
            dados.get("tags") or "", dados.get("nota") or "", dados.get("usar_em") or "",
        )
        return {"ok": True, "audio": item}
    return {"ok": True, "audios": await asyncio.to_thread(audios.listar)}


@app.api_route("/painel/simples", methods=["POST"])
async def painel_simples(request: Request) -> dict:
    """O botão de verdade: solta ou recolhe os cachorros, sem mexer em código."""
    if not _autorizado(request):
        raise HTTPException(status_code=403, detail="chave invalida")
    dados = await request.json()
    acao = (dados.get("acao") or "").strip()
    if acao == "soltar":
        await presenca.ausentar()
        await asyncio.to_thread(emergencia.ativar, "botão do painel")
        await asyncio.to_thread(emergencia.publicar_agora)
        await asyncio.to_thread(_postar_pedido)
        return {"ok": True, "estado": "ausente"}
    if acao == "recolher":
        await asyncio.to_thread(emergencia.desativar)
        await asyncio.to_thread(presenca.retomar)
        return {"ok": True, "estado": "presente"}
    return {"ok": False, "erro": "acao desconhecida"}


@app.get("/manifest.webmanifest")
async def manifest() -> Response:
    corpo = {
        "id": "/painel",
        "name": "Painel do Pracinha",
        "short_name": "Pracinha",
        "description": "O bot do doutor: conversas, posts, presença e o estudo de caso.",
        "lang": "pt-BR",
        "dir": "ltr",
        "start_url": "/painel",
        "scope": "/",
        "display": "standalone",
        "display_override": ["standalone", "minimal-ui"],
        "orientation": "portrait-primary",
        "background_color": "#080c0d",
        "theme_color": "#080c0d",
        "categories": ["productivity", "business"],
        "prefer_related_applications": False,
        "icons": [
            {"src": "/icone-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": "/icone-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
            {"src": "/icone-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
        ],
        "shortcuts": [
            {"name": "Soltar os cachorros", "url": "/painel#emergencia"},
            {"name": "Conversas", "url": "/painel#conversas"},
            {"name": "Presença", "url": "/painel#presenca"},
        ],
    }
    return Response(json.dumps(corpo), media_type="application/manifest+json")


@app.get("/sw.js")
async def service_worker() -> Response:
    """Deixa o painel abrir mesmo com o servidor acordando."""
    corpo = (
        "const CACHE='pracinha-v1';"
        "self.addEventListener('install',e=>self.skipWaiting());"
        "self.addEventListener('activate',e=>self.clients.claim());"
        "self.addEventListener('fetch',e=>{"
        "if(e.request.method!=='GET')return;"
        "e.respondWith(fetch(e.request).catch(()=>caches.match(e.request)));"
        "});"
    )
    return Response(corpo, media_type="application/javascript")


@app.get("/icone-{tamanho}.png")
async def icone(tamanho: int) -> Response:
    from io import BytesIO

    from PIL import Image, ImageDraw

    lado = 512 if tamanho >= 512 else 192
    verde = "#35d07f"
    traco = max(4, lado // 40)
    imagem = Image.new("RGB", (lado, lado), "#080c0d")
    desenho = ImageDraw.Draw(imagem)
    margem = lado // 6
    desenho.rounded_rectangle(
        [margem, margem, lado - margem, lado - margem - lado // 12],
        radius=lado // 10, outline=verde, width=traco,
    )
    olho_y = lado // 3
    desenho.rounded_rectangle(
        [lado // 3 - lado // 8, olho_y, lado // 3 + lado // 24, olho_y + lado // 12],
        radius=lado // 60, fill=verde,
    )
    desenho.rounded_rectangle(
        [lado - lado // 3 - lado // 24, olho_y, lado - lado // 3 + lado // 8, olho_y + lado // 12],
        radius=lado // 60, fill=verde,
    )
    desenho.line([lado // 3, lado // 3 + lado // 12, lado // 3 + lado // 5, lado // 3 + lado // 12 - lado // 40],
                 fill=verde, width=traco)
    desenho.line([lado - lado // 3, lado // 3 + lado // 12, lado - lado // 3 - lado // 5, lado // 3 + lado // 12 - lado // 40],
                 fill=verde, width=traco)
    boca_y = lado - margem - lado // 6
    desenho.line([lado // 3, boca_y, lado - lado // 3, boca_y], fill=verde, width=traco)
    for passo in range(3):
        x = lado // 3 + passo * (lado // 6)
        desenho.line([x, boca_y, x, boca_y + lado // 22], fill=verde, width=traco)
    desenho.line([lado // 2, margem, lado // 2, margem - lado // 24], fill=verde, width=traco)
    buffer = BytesIO()
    imagem.save(buffer, format="PNG")
    return Response(buffer.getvalue(), media_type="image/png")


@app.api_route("/painel/emergencia", methods=["GET", "POST"])
async def painel_emergencia(request: Request) -> dict:
    if not _autorizado(request):
        raise HTTPException(status_code=403, detail="chave invalida")
    if request.method == "POST":
        dados = await request.json()
        acao = (dados.get("acao") or "").strip()
        if acao == "ativar":
            await asyncio.to_thread(emergencia.ativar, dados.get("motivo") or "")
            await asyncio.to_thread(emergencia.publicar_agora)
        elif acao == "desativar":
            await asyncio.to_thread(emergencia.desativar)
        elif acao == "publicar":
            await asyncio.to_thread(emergencia.publicar_agora)
        elif acao == "testar":
            return {"ok": True, **await asyncio.to_thread(emergencia.diagnostico)}
        elif acao == "reiniciar":
            return {"ok": True, **await asyncio.to_thread(emergencia.reiniciar)}
        else:
            return {"ok": False, "erro": "acao desconhecida"}
    return {"ok": True, **await asyncio.to_thread(emergencia.estado)}


@app.get("/painel/zap")
async def painel_zap(request: Request) -> dict:
    """Teste do aviso no WhatsApp: mostra qual canal entregou."""
    if not _autorizado(request):
        raise HTTPException(status_code=403, detail="chave invalida")
    return await alerta.testar()


@app.api_route("/painel/presenca", methods=["GET", "POST"])
async def painel_presenca(request: Request) -> dict:
    if not _autorizado(request):
        raise HTTPException(status_code=403, detail="chave invalida")
    if request.method == "POST":
        dados = await request.json()
        acao = (dados.get("acao") or "").strip()
        if acao == "verificar":
            await presenca.verificar(forcar=True)
        elif acao == "lembrar":
            await presenca.lembrar()
        elif acao == "encerrar":
            presenca.encerrar(dados.get("motivo") or "")
        elif acao == "retomar":
            presenca.retomar()
        elif acao == "publicar":
            await asyncio.to_thread(presenca.publicar_aviso)
        elif acao == "configurar":
            presenca.configurar(
                frequencia_dias=dados.get("frequencia_dias") or presenca.CONFIG_PADRAO["frequencia_dias"],
                hora=dados.get("hora") or presenca.CONFIG_PADRAO["hora"],
                fuso=dados.get("fuso") or presenca.CONFIG_PADRAO["fuso"],
                prazo_horas=dados.get("prazo_horas") or presenca.CONFIG_PADRAO["prazo_horas"],
                intervalo_lembrete_horas=dados.get("intervalo_lembrete_horas")
                or presenca.CONFIG_PADRAO["intervalo_lembrete_horas"],
                tentativas=dados.get("tentativas") or presenca.CONFIG_PADRAO["tentativas"],
            )
        else:
            return {"ok": False, "erro": "acao desconhecida"}
    return {"ok": True, **await asyncio.to_thread(presenca.estado)}


@app.get("/painel/link-do-manual")
async def painel_link_do_manual(request: Request) -> dict:
    if not _autorizado(request):
        raise HTTPException(status_code=403, detail="chave invalida")
    no_supabase = bool((os.environ.get("SUPABASE_URL") or "").strip() and (os.environ.get("SUPABASE_KEY") or "").strip())
    return {"link": pagamento.link_entrega("painel:teste"), "supabase": no_supabase}


@app.get("/painel/dados")
async def painel_dados(request: Request) -> dict:
    if not _autorizado(request):
        raise HTTPException(status_code=403, detail="chave invalida")
    tipo = request.query_params.get("tipo") or "resumo"
    if tipo == "conversas":
        return {"conversas": await painel.conversas()}
    if tipo == "conversa":
        pessoa = request.query_params.get("pessoa") or ""
        return {"mensagens": await painel.conversa(pessoa), "fila": await painel.posicao_na_fila(pessoa)}
    if tipo == "raiox":
        return await painel.raio_x_resumido()
    if tipo == "nuvem":
        return {"nuvem": await asyncio.to_thread(nuvem.resumo)}
    if tipo == "votos":
        return {"votos": await asyncio.to_thread(votos.resumo)}
    if tipo == "central":
        return await central()
    if tipo == "agenda":
        return await agenda_do_autor()
    if tipo == "emergencia":
        return await asyncio.to_thread(emergencia.estado)
    if tipo == "presenca":
        return {
            **await asyncio.to_thread(presenca.estado),
            **await asyncio.to_thread(ausencia.resumo),
            **(await asyncio.to_thread(tese.tese)),
        }
    if tipo == "guarda":
        return await asyncio.to_thread(guarda.relatorio)
    if tipo == "tese":
        return {
            "secoes": [{"secao": s["secao"], "palavras": s.get("palavras")}
                       for s in await asyncio.to_thread(tese.secoes)],
            "resumo": await asyncio.to_thread(tese.tese),
        }
    if tipo == "arco":
        return {
            "arco": await asyncio.to_thread(arco.plano),
            "linha": await asyncio.to_thread(arco.resumo),
            "problemas": await asyncio.to_thread(arco.confere),
        }
    if tipo == "videos":
        return {"videos": await asyncio.to_thread(autor.listar),
                "audios": await asyncio.to_thread(audios.listar),
                "classica": await asyncio.to_thread(musica.listar)}
    if tipo == "ausencia":
        return await asyncio.to_thread(ausencia.resumo)
    if tipo == "eugenia":
        return await asyncio.to_thread(eugenia.resumo)
    if tipo == "desafios":
        return {"desafios": await asyncio.to_thread(desafios.resumo)}
    if tipo == "posts":
        return {
            "series": [
                {"id": n, **{k: series.SERIES[n][k] for k in ("kicker", "horario", "video")}} for n in series.ORDEM
            ],"posts": posts.listar(), "fila": posts.fila(), "horarios": posts.horarios(),
                "proximo": posts.proximo_horario_livre()}
    if tipo == "chamados":
        pendentes = await painel.fila_de_gente()
        return {"chamados": pendentes, "abertos": len(pendentes)}
    if tipo == "inspecao":
        return await asyncio.to_thread(inspecao.resumo)
    if tipo == "mascote":
        try:
            fila = await painel.fila_de_gente()
        except Exception:
            fila = []
        cara = await asyncio.to_thread(mascote.do_sistema, len(fila))
        return {"mascote": cara, "svg": mascote.svg(cara["cor"], cara["estado"], 64)}
    return await painel.resumo()


async def agenda_do_autor() -> dict:
    """Reuniões, horários livres e configuração da agenda, do jeito que o painel lê."""
    conf = await asyncio.to_thread(reunioes.config)
    reunioes_lista = await asyncio.to_thread(reunioes.listar)
    hoje = datetime.now(reunioes.FUSO).date()
    dias = []
    for adianta in range(0, 14):
        dia = hoje + timedelta(days=adianta)
        if not await asyncio.to_thread(reunioes.dia_util, dia):
            continue
        dias.append(
            {
                "dia": dia.isoformat(),
                "rotulo": f"{reunioes.DIAS[dia.weekday()]} {dia.strftime('%d/%m')}",
                "livres": await asyncio.to_thread(reunioes.livres, dia),
                "ocupados": await asyncio.to_thread(reunioes.ocupados, dia),
            }
        )
    return {
        "reunioes": reunioes_lista,
        "config": conf,
        "dias": dias[:8],
        "tabela_pronta": await asyncio.to_thread(reunioes.tabela_pronta),
        "sem_aviso": len(await asyncio.to_thread(reunioes.sem_aviso)),
    }


@app.post("/painel/replica")
async def painel_replica(request: Request) -> dict:
    if not _autorizado(request):
        raise HTTPException(status_code=403, detail="chave invalida")
    try:
        resultado = await questao.do_replica()
    except Exception as erro:
        return {"ok": False, "erro": str(erro)[:160]}
    if resultado is None:
        return {"ok": False, "erro": "nenhum desafio pendente"}
    return {"ok": True, "quando": resultado["post"]["quando"], "imagem": resultado["imagem"]}


@app.post("/painel/agenda")
async def painel_agenda(request: Request) -> dict:
    if not _autorizado(request):
        raise HTTPException(status_code=403, detail="chave invalida")
    dados = await request.json()
    acao = (dados.get("acao") or "").strip()
    try:
        if acao == "cancelar":
            await asyncio.to_thread(reunioes.cancelar, str(dados.get("id") or ""))
        elif acao == "alterar":
            await asyncio.to_thread(reunioes.alterar, str(dados.get("id") or ""), str(dados.get("dia") or ""), str(dados.get("hora") or ""))
        elif acao == "avisar":
            for r in await asyncio.to_thread(reunioes.listar, "", "confirmed"):
                if r.get("id") == dados.get("id"):
                    await reunioes.avisar(r)
        elif acao == "avisar_pendentes":
            await reunioes.avisar_pendentes()
        elif acao == "config":
            campos = {k: dados.get(k) for k in ("dias", "inicio", "fim", "preferidos", "duracao", "intervalo") if dados.get(k) is not None}
            if "dias" in campos:
                campos["dias"] = [int(d) for d in campos["dias"]]
            if "duracao" in campos:
                campos["duracao"] = max(10, min(180, int(campos["duracao"])))
            if "intervalo" in campos:
                campos["intervalo"] = max(0, min(120, int(campos["intervalo"])))
            await asyncio.to_thread(reunioes.salvar_config, campos)
        elif acao == "bloquear":
            await asyncio.to_thread(reunioes.bloquear, str(dados.get("dia") or ""), str(dados.get("motivo") or ""))
        elif acao == "desbloquear":
            await asyncio.to_thread(reunioes.desbloquear, str(dados.get("dia") or ""))
        else:
            return {"ok": False, "erro": "ação desconhecida"}
    except reunioes.Conflito as erro:
        return {"ok": False, "erro": str(erro)}
    except Exception as erro:
        return {"ok": False, "erro": str(erro)[:160]}
    return {"ok": True, "agenda": await agenda_do_autor()}


async def central() -> dict:
    """Tudo o que o dono precisa ver de uma vez: situação, limites, pesquisa e placar."""
    estado = await painel.resumo()
    return {
        "status": {"bot": estado.get("bot"), "pessoas": estado.get("pessoas"), "ultima": estado.get("ultima")},
        "fila": len(posts.fila()),
        "publicados": len(posts.publicados()),
        "acervo": len(posts.publicados()) + len(posts.fila()),
        "pesquisador": bool((os.environ.get("CF_API_TOKEN") or "").strip()),
        "autonomia": await asyncio.to_thread(autonomia.resumo),
        "votos": await asyncio.to_thread(votos.resumo),
        "orientacoes": await asyncio.to_thread(orientacoes.listar, 10),
        "pesquisas": await asyncio.to_thread(pesquisador.ultimos, 5),
        "desafios": await asyncio.to_thread(desafios.resumo),
    }


@app.post("/painel/orientar")
async def painel_orientar(request: Request) -> dict:
    if not _autorizado(request):
        raise HTTPException(status_code=403, detail="chave invalida")
    corpo = await request.json()
    try:
        item = orientacoes.guardar(str(corpo.get("texto") or ""), str(corpo.get("serie") or ""))
    except ValueError as erro:
        return {"ok": False, "erro": str(erro)}
    return {"ok": True, "orientacao": item}


@app.post("/painel/testar-alerta")
async def painel_testar_alerta(request: Request) -> dict:
    if not _autorizado(request):
        raise HTTPException(status_code=403, detail="chave invalida")
    entregue = await alerta.mandar(
        "Comunicação de campanha funcionando.",
        "Este é só um teste do senhor pelo painel.",
        chave=f"teste:{time.time()}",
        dica="Se eu cair no campo de verdade, o senhor fica sabendo na hora.",
    )
    return {"ok": entregue}


@app.post("/painel/pausar")
async def painel_pausar(request: Request) -> dict:
    if not _autorizado(request):
        raise HTTPException(status_code=403, detail="chave invalida")
    return {"pausado": painel.alternar_pausa()}


@app.get("/webhook")
@app.get("/webhook/")
async def verify(request: Request) -> Response:
    return _verify(request)


@app.get("/whatsapp")
async def whatsapp_verify(request: Request) -> Response:
    """Verificação do webhook do WhatsApp Cloud API (mesmo app da Meta)."""
    params = request.query_params
    esperado = (os.environ.get("WA_VERIFY_TOKEN") or os.environ.get("META_VERIFY_TOKEN") or "").strip()
    if params.get("hub.mode") == "subscribe" and esperado and hmac.compare_digest(
        (params.get("hub.verify_token") or "").strip(), esperado
    ):
        return Response(params.get("hub.challenge", ""), media_type="text/plain")
    raise HTTPException(status_code=403, detail="verify token invalido")


@app.post("/whatsapp")
async def whatsapp_webhook(request: Request) -> dict:
    """Resposta do criador no WhatsApp: alimenta o protocolo de presença."""
    corpo = await request.body()
    segredo = (os.environ.get("APP_SECRET") or "").strip()
    if not segredo:
        raise HTTPException(status_code=503, detail="APP_SECRET não configurado")
    assinatura = request.headers.get("x-hub-signature-256") or ""
    if not _assinatura_valida(corpo, assinatura, segredo):
        raise HTTPException(status_code=403, detail="assinatura invalida")
    try:
        dados = json.loads(corpo or b"{}")
    except Exception:
        return {"ok": False}
    for entrada in dados.get("entry") or []:
        for mudanca in entrada.get("changes") or []:
            valor = mudanca.get("value") or {}
            for mensagem in valor.get("messages") or []:
                texto = ((mensagem.get("text") or {}).get("body") or "").strip()
                if mensagem.get("type") != "text" or not texto:
                    continue
                await _tratar_whatsapp(texto, str(mensagem.get("from") or ""))
    return {"ok": True}


async def _tratar_whatsapp(texto: str, numero: str) -> None:
    resultado = await asyncio.to_thread(presenca.registrar_resposta, texto, numero)
    if resultado.get("autorizado"):
        await alerta.mandar("Presença registrada", resultado["resposta"], chave=f"presenca:resp:{int(time.time())}")
        print(f"[presenca] resposta registrada: {resultado['estado']}", flush=True)
    else:
        # número de terceiro: pode ser notícia, então entra no arquivo da ausência
        ausencia.anotar_mensagem(texto, numero, canal="whatsapp")
        print(f"[presenca] resposta de numero nao autorizado: {numero}", flush=True)


def _assinatura_valida(corpo: bytes, cabecalho: str, segredo: str) -> bool:
    esperado = "sha256=" + hmac.new(segredo.encode(), corpo, hashlib.sha256).hexdigest()
    return hmac.compare_digest(esperado, cabecalho)


@app.post("/webhook")
async def webhook(request: Request) -> dict:
    corpo = await request.body()
    segredo = (os.environ.get("APP_SECRET") or "").strip()
    if not segredo:
        raise HTTPException(status_code=503, detail="APP_SECRET não configurado")
    if not _assinatura_valida(corpo, request.headers.get("X-Hub-Signature-256", ""), segredo):
        raise HTTPException(status_code=403, detail="assinatura invalida")
    try:
        await _processar_agenda()
        await _processar_posts()
    except Exception as exc:
        print(f"[agenda] falha ao processar no webhook: {exc}", flush=True)
    body = json.loads(corpo or b"{}")
    for entry in body.get("entry", []):
        account_id = entry.get("id") or os.environ.get("IG_ID", "me")

        if body.get("object") == "page":
            for event in entry.get("messaging", []):
                if "postback" in event:
                    await _handle_postback(event, "messenger")
                    continue
                await _handle_message(event, "messenger", lambda to, text: send_messenger(account_id, to, text))
            continue

        for event in entry.get("messaging", []):
            if "postback" in event:
                await _handle_postback(event, "instagram")
                continue
            await _handle_message(event, "instagram", lambda to, text: send_dm(account_id, to, text))
        for change in entry.get("changes", []):
            if change.get("field") in {"comments", "live_comments"}:
                await _handle_comment(change.get("value") or {})
    return {"status": "ok"}
