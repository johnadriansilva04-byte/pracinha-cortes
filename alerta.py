"""Avisa o dono no WhatsApp quando o bot falha, dizendo qual foi o erro."""

import os
import time

import httpx

NUMERO_PADRAO = "554899880030"  # número que o CallMeBot ativou para a chave do dono
ESPERA = 300  # segundos entre dois avisos do mesmo tipo


def numero() -> str:
    return "".join(c for c in (os.environ.get("ALERTA_WHATSAPP") or NUMERO_PADRAO) if c.isdigit())


def _texto(titulo: str, detalhe: str, dica: str) -> str:
    """Blocos curtos separados por linha em branco: no celular precisa de respiro."""
    blocos = ["Doutor, aqui é o Pracinha.", f"*{titulo}*"]
    for linha in (detalhe or "").splitlines():
        if linha.strip():
            blocos.append(linha.strip()[:220])
    if dica:
        blocos.append(dica.strip()[:400])
    return "\n\n".join(blocos)


async def _pela_cloud_api(texto: str) -> bool:
    telefone_id = (os.environ.get("WA_PHONE_ID") or "").strip()
    token = (os.environ.get("WA_TOKEN") or "").strip()
    if not (telefone_id and token):
        return False
    async with httpx.AsyncClient(timeout=10) as http:
        resposta = await http.post(
            f"https://graph.facebook.com/v21.0/{telefone_id}/messages",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "messaging_product": "whatsapp",
                "to": numero(),
                "type": "text",
                "text": {"body": texto},
            },
        )
    if resposta.status_code >= 300:
        print(f"[alerta] cloud api recusou {resposta.status_code}: {resposta.text[:200]}", flush=True)
        return False
    return True


async def mandar_midia(link: str, legenda: str = "", tipo: str = "video") -> bool:
    """Manda o vídeo ou a foto publicada no zap, com a legenda do post."""
    telefone_id = (os.environ.get("WA_PHONE_ID") or "").strip()
    token = (os.environ.get("WA_TOKEN") or "").strip()
    if not (telefone_id and token and link):
        return False
    try:
        async with httpx.AsyncClient(timeout=30) as http:
            resposta = await http.post(
                f"https://graph.facebook.com/v21.0/{telefone_id}/messages",
                headers={"Authorization": f"Bearer {token}"},
                json={
                    "messaging_product": "whatsapp",
                    "to": numero(),
                    "type": tipo,
                    tipo: {"link": link, "caption": (legenda or "")[:900]},
                },
            )
    except Exception as exc:
        print(f"[alerta] mídia não saiu: {exc}", flush=True)
        return False
    if resposta.status_code >= 300:
        print(f"[alerta] mídia recusada {resposta.status_code}: {resposta.text[:200]}", flush=True)
        return False
    return True


async def _pelo_callmebot(texto: str) -> bool:
    chave = (os.environ.get("CALLMEBOT_KEY") or "").strip()
    if not chave:
        return False
    async with httpx.AsyncClient(timeout=15) as http:
        resposta = await http.get(
            "https://api.callmebot.com/whatsapp.php",
            params={"phone": f"+{numero()}", "text": texto, "apikey": chave},
        )
    if resposta.status_code >= 300 or "ERROR" in resposta.text.upper():
        print(f"[alerta] callmebot recusou: {resposta.status_code} {resposta.text[:200]}", flush=True)
        return False
    return True


async def _pelo_webhook(texto: str) -> bool:
    destino = (os.environ.get("ALERTA_WEBHOOK") or "").strip()
    if not destino:
        return False
    async with httpx.AsyncClient(timeout=10) as http:
        resposta = await http.post(destino, json={"text": texto, "content": texto})
    return resposta.status_code < 300


_ultimo: dict[str, float] = {}


async def mandar(titulo: str, detalhe: str = "", chave: str = "geral", dica: str = "") -> bool:
    """Tenta WhatsApp (Cloud API, depois CallMeBot) e por fim o webhook. Evita repetir."""
    agora = time.time()
    if agora - _ultimo.get(chave, 0) < ESPERA:
        return False
    _ultimo[chave] = agora

    texto = _texto(titulo, detalhe, dica)
    for transporte in (_pela_cloud_api, _pelo_callmebot, _pelo_webhook):
        try:
            if await transporte(texto):
                return True
        except Exception as exc:  # transporte fora do ar não pode derrubar o atendimento
            print(f"[alerta] {transporte.__name__} falhou: {exc}", flush=True)
    print(f"[alerta] nenhum canal configurado para: {texto[:200]}", flush=True)
    return False


def configurado() -> bool:
    return bool(
        os.environ.get("CALLMEBOT_KEY")
        or (os.environ.get("WA_PHONE_ID") and os.environ.get("WA_TOKEN"))
        or os.environ.get("ALERTA_WEBHOOK")
    )
