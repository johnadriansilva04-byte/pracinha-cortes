"""Avisa o dono no WhatsApp quando o bot falha, dizendo qual foi o erro."""

import asyncio
import os
import time

import httpx

NUMERO_PADRAO = "554899880030"  # zap do doutor: é este o número que o CallMeBot tem na chave
ATIVACAO = "+34 663 59 19 47"  # é para este número que o celular manda a liberação uma vez
ESPERA = 300  # segundos entre dois avisos do mesmo tipo
SILENCIADO = "silenciado"  # aviso repetido dentro da espera: não saiu, mas também não falhou


def numero() -> str:
    bruto = "".join(c for c in (os.environ.get("ALERTA_WHATSAPP") or NUMERO_PADRAO) if c.isdigit())
    # celular brasileiro: 55 + DDD + 8 ou 9 dígitos. Env torto já mandou aviso pro vazio
    # e o CallMeBot respondeu "queued" do mesmo jeito, então o erro passava calado.
    if not (bruto.startswith("55") and 12 <= len(bruto) <= 13):
        print(f"[alerta] ALERTA_WHATSAPP inválido ({bruto}); usando {NUMERO_PADRAO}", flush=True)
        return NUMERO_PADRAO
    return bruto


def _texto(titulo: str, detalhe: str, dica: str) -> str:
    """Blocos curtos separados por linha em branco: no celular precisa de respiro."""
    blocos = ["Doutor, aqui é o Pracinha.", f"*{titulo}*"]
    for linha in (detalhe or "").splitlines():
        if linha.strip():
            blocos.append(linha.strip()[:220])
    if dica:
        blocos.append(dica.strip()[:400])
    return "\n\n".join(blocos)


# o CallMeBot recusa com HTTP 200 e a frase no corpo: "APIKey is invalid." não tem a palavra ERROR
RECUSAS_DO_CALLMEBOT = ("ERROR", "INVALID", "NOT ACTIVATED", "LIMIT", "BLOCKED", "SUSPENDED")


async def _callmebot(texto: str) -> tuple[bool, str]:
    """Devolve o que o CallMeBot respondeu: é a única forma de saber por que não chegou."""
    chave = (os.environ.get("CALLMEBOT_KEY") or "").strip()
    if not chave:
        return False, "sem CALLMEBOT_KEY"
    async with httpx.AsyncClient(timeout=15) as http:
        resposta = await http.get(
            "https://api.callmebot.com/whatsapp.php",
            params={"phone": f"+{numero()}", "text": texto, "apikey": chave},
        )
    corpo = (resposta.text or "").strip()[:200]
    alto = corpo.upper()
    if resposta.status_code >= 300 or any(palavra in alto for palavra in RECUSAS_DO_CALLMEBOT):
        print(f"[alerta] callmebot recusou para +{numero()}: {resposta.status_code} {corpo}", flush=True)
        return False, corpo
    return True, corpo


async def _pelo_callmebot(texto: str) -> bool:
    ok, _ = await _callmebot(texto)
    return ok


async def _pelo_webhook(texto: str) -> bool:
    destino = (os.environ.get("ALERTA_WEBHOOK") or "").strip()
    if not destino:
        return False
    async with httpx.AsyncClient(timeout=10) as http:
        resposta = await http.post(destino, json={"text": texto, "content": texto})
    return resposta.status_code < 300


_ultimo: dict[str, float] = {}


async def mandar(titulo: str, detalhe: str = "", chave: str = "geral", dica: str = "") -> str:
    """Manda em todos os canais configurados e diz quais entregaram.

    Antes parava no primeiro que respondia: o Telegram aceitava e o WhatsApp, que é onde
    o dono lê, nunca era tentado.
    """
    agora = time.time()
    if agora - _ultimo.get(chave, 0) < ESPERA:
        return SILENCIADO
    _ultimo[chave] = agora

    texto = _texto(titulo, detalhe, dica)
    entregues = []
    for transporte in (_pelo_telegram, _pelo_callmebot, _pelo_webhook):
        try:
            if await transporte(texto):
                entregues.append(transporte.__name__.replace("_pelo_", ""))
        except Exception as exc:  # transporte fora do ar não pode derrubar o atendimento
            print(f"[alerta] {transporte.__name__} falhou: {exc}", flush=True)
    if entregues:
        return ",".join(entregues)
    print(f"[alerta] nenhum canal entregou: {texto[:200]}", flush=True)
    return ""


async def testar() -> dict:
    """Diz, canal por canal, o que está funcionando no zap do doutor."""
    texto = _texto("Teste do aviso", "Se isso chegou, o zap do Pracinha está de pé.", "")
    saida: dict = {"numero": numero(), "telegram_dono": (os.environ.get("TELEGRAM_DONO") or "").strip()}
    try:
        saida["telegram"] = await _pelo_telegram(texto) if saida["telegram_dono"] else "sem TELEGRAM_DONO"
    except Exception as exc:
        saida["telegram"] = f"erro: {exc}"
    for nome, transporte in (
        ("callmebot", _pelo_callmebot),
        ("webhook", _pelo_webhook),
    ):
        try:
            saida[nome] = await transporte(texto)
        except Exception as exc:
            saida[nome] = f"erro: {exc}"
    try:
        ok, disse = await _callmebot(texto)
        saida["callmebot_disse"] = disse
        if not ok:
            saida["ativacao"] = f"libere o número: mande a mensagem de permissão no WhatsApp para {ATIVACAO}"
    except Exception as exc:
        saida["callmebot_disse"] = f"erro: {exc}"
    return saida


async def _pelo_telegram(texto: str) -> bool:
    """Telegram do dono: o canal mais estável para aviso e arquivo."""
    dono = (os.environ.get("TELEGRAM_DONO") or "").strip()
    if not dono or not (os.environ.get("TELEGRAM_TOKEN") or "").strip():
        return False
    import telegram

    return await asyncio.to_thread(telegram.enviar, dono, texto)


def configurado() -> bool:
    return bool(
        os.environ.get("CALLMEBOT_KEY")
        or os.environ.get("ALERTA_WEBHOOK")
        or ((os.environ.get("TELEGRAM_TOKEN") or "").strip() and (os.environ.get("TELEGRAM_DONO") or "").strip())
    )
