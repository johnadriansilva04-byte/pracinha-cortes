"""Cobrança no Mercado Pago e entrega do manual só depois do pagamento aprovado."""

import hashlib
import hmac
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

import banco

MP_API = "https://api.mercadopago.com"
DATA_DIR = Path(os.environ.get("DATA_DIR", str(Path(__file__).parent)))
COMPRAS = DATA_DIR / "compras.jsonl"
KIT_PDF = Path(__file__).with_name("kit") / "metodo-pracinha-manual-analitico.pdf"
KIT_BUCKET = os.environ.get("KIT_BUCKET", "docs")
KIT_OBJETO = os.environ.get("KIT_OBJETO", "metodo-pracinha-manual-analitico.pdf")
KIT_LINK_SEGUNDOS = int(os.environ.get("KIT_LINK_SEGUNDOS", "300"))
ENTREGA_VALIDADE = int(os.environ.get("KIT_LINK_VALIDADE", "86400"))


def _token() -> str:
    return os.environ.get("MP_ACCESS_TOKEN", "").strip()


def _segredo() -> str:
    return os.environ.get("MP_WEBHOOK_SECRET", "").strip()


def _segredo_kit() -> str:
    """Chave que assina o link de entrega. Sem chave não há link: nada de valor fixo."""
    for chave in ("KIT_SEGREDO", "MP_WEBHOOK_SECRET", "APP_SECRET", "PAINEL_SENHA"):
        valor = (os.environ.get(chave) or "").strip()
        if valor:
            return valor
    return ""


def configurado() -> bool:
    return bool(_token()) and preco() > 0


def preco() -> float:
    bruto = (os.environ.get("KIT_PRECO_VALOR") or "49.99").strip().replace("R$", "").strip()
    if "," in bruto:
        bruto = bruto.replace(".", "").replace(",", ".")
    try:
        return float(bruto)
    except ValueError:
        return 0.0


def _base_url() -> str:
    return os.environ.get("PUBLIC_URL", "").rstrip("/")


def criar_link(platform: str, sender: str) -> str | None:
    """Cria a preferência do Checkout Pro e devolve o link de pagamento."""
    if not configurado():
        return None
    referencia = f"{platform}:{sender}"
    corpo = {
        "items": [
            {
                "title": os.environ.get("OFFER_KIT_NOME", "Método Pracinha — manual analítico"),
                "description": "Manual analítico em PDF: método, checklist e modelo de dossiê",
                "quantity": 1,
                "currency_id": "BRL",
                "unit_price": preco(),
            }
        ],
        "external_reference": referencia,
        "metadata": {"kind": "kit"},
        "notification_url": f"{_base_url()}/mp/webhook",
        "back_urls": {
            "success": f"{_base_url()}/kit/obrigado",
            "pending": f"{_base_url()}/kit/obrigado",
            "failure": f"{_base_url()}/kit/obrigado",
        },
        "auto_return": "approved",
    }
    try:
        resposta = httpx.post(
            f"{MP_API}/checkout/preferences",
            headers={"Authorization": f"Bearer {_token()}"},
            json=corpo,
            timeout=20,
        )
    except Exception as exc:
        print(f"[mp] falha ao criar preferência: {exc}", flush=True)
        return None
    if resposta.status_code >= 300:
        print(f"[mp] preferência recusada: {resposta.status_code} {resposta.text[:200]}", flush=True)
        return None
    return (resposta.json() or {}).get("init_point")


def assinatura_valida(cabecalhos: dict, data_id: str) -> bool:
    """Fail-closed: sem segredo configurado, nada é aceito."""
    segredo = _segredo()
    if not segredo:
        return False
    bruto = cabecalhos.get("x-signature") or ""
    partes = dict(item.split("=", 1) for item in bruto.split(",") if "=" in item)
    ts = partes.get("ts", "")
    v1 = partes.get("v1", "")
    if not ts or not v1:
        return False
    try:
        if abs(time.time() - int(ts)) > 600:
            return False
    except ValueError:
        return False
    request_id = cabecalhos.get("x-request-id") or ""
    manifesto = f"id:{data_id};request-id:{request_id};ts:{ts};"
    esperado = hmac.new(segredo.encode(), manifesto.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(esperado, v1)


def buscar_pagamento(payment_id: str) -> dict | None:
    try:
        resposta = httpx.get(
            f"{MP_API}/v1/payments/{payment_id}",
            headers={"Authorization": f"Bearer {_token()}"},
            timeout=20,
        )
    except Exception as exc:
        print(f"[mp] falha ao consultar pagamento: {exc}", flush=True)
        return None
    if resposta.status_code >= 300:
        return None
    return resposta.json()


def ja_processado(payment_id: str) -> bool:
    if any(item.get("pagamento") == payment_id for item in banco.linhas_locais(COMPRAS)):
        return True
    remoto = banco.listar("compras", f"select=pagamento&pagamento=eq.{payment_id}&limit=1")
    return bool(remoto)


def registrar_compra(referencia: str, payment_id: str, valor: float) -> None:
    linha = {
        "quando": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "referencia": referencia,
        "pagamento": payment_id,
        "valor": valor,
    }
    banco.inserir("compras", linha, COMPRAS)


def _assinatura_entrega(referencia: str, expira: int) -> str:
    segredo = _segredo_kit()
    if not segredo:
        return ""
    return hmac.new(segredo.encode(), f"{referencia}:{expira}".encode(), hashlib.sha256).hexdigest()[:32]


def token_entrega(referencia: str) -> str:
    expira = int(time.time()) + ENTREGA_VALIDADE
    assinatura = _assinatura_entrega(referencia, expira)
    return f"{expira}.{assinatura}" if assinatura else ""


def referencia_do_token(token: str) -> str | None:
    """O token carrega só a expiração; a referência vem assinada na consulta."""
    if "." not in token:
        return None
    expira_txt, assinatura = token.split(".", 1)
    if not expira_txt.isdigit() or int(expira_txt) < int(time.time()):
        return None
    return assinatura


def token_confere(referencia: str, token: str) -> bool:
    if not _segredo_kit():
        return False
    if "." not in token:
        return False
    expira_txt, assinatura = token.split(".", 1)
    if not expira_txt.isdigit() or int(expira_txt) < int(time.time()):
        return False
    return hmac.compare_digest(_assinatura_entrega(referencia, int(expira_txt)), assinatura)


def link_entrega(referencia: str) -> str:
    token = token_entrega(referencia)
    if not token:
        return ""
    return f"{_base_url()}/metodo/{token}?ref={referencia}"


def link_do_kit(segundos: int | None = None) -> str | None:
    """Link temporário do PDF guardado no Supabase: o arquivo não fica no código."""
    url = (os.environ.get("SUPABASE_URL") or "").strip().rstrip("/")
    chave = (os.environ.get("SUPABASE_KEY") or "").strip()
    if not (url and chave):
        return None
    try:
        resposta = httpx.post(
            f"{url}/storage/v1/object/sign/{KIT_BUCKET}/{KIT_OBJETO}",
            json={"expiresIn": segundos or KIT_LINK_SEGUNDOS},
            headers={"apikey": chave, "Authorization": f"Bearer {chave}"},
            timeout=10,
        )
    except Exception as exc:
        print(f"[kit] não pedi o link ao Supabase: {exc}", flush=True)
        return None
    if resposta.status_code >= 300:
        print(f"[kit] Supabase recusou o link {resposta.status_code}: {resposta.text[:150]}", flush=True)
        return None
    caminho = (resposta.json() or {}).get("signedURL") or ""
    return f"{url}/storage/v1{caminho}" if caminho else None
