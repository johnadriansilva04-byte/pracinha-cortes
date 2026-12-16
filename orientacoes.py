"""Orientações do dono: o recado que ele manda pelo painel e que entra na próxima produção."""

import json
import os
import time
import uuid

import httpx

COFRE, OBJETO = "docs", "orientacoes.json"
_MEMORIA: dict = {}


def _chave() -> tuple[str, str]:
    url = (os.environ.get("SUPABASE_URL") or "").strip().rstrip("/")
    chave = (os.environ.get("SUPABASE_KEY") or "").strip()
    return url, chave


def _ler() -> dict:
    url, chave = _chave()
    if not (url and chave):
        return dict(_MEMORIA)
    try:
        resposta = httpx.get(
            f"{url}/storage/v1/object/{COFRE}/{OBJETO}",
            headers={"apikey": chave, "Authorization": f"Bearer {chave}"},
            params={"t": uuid.uuid4().hex},
            timeout=15,
        )
        if resposta.status_code == 200:
            dados = resposta.json()
            return dados if isinstance(dados, dict) else {}
    except Exception:
        pass
    return dict(_MEMORIA)


def _gravar(dados: dict) -> None:
    _MEMORIA.clear()
    _MEMORIA.update(dados)
    url, chave = _chave()
    if not (url and chave):
        return
    try:
        httpx.post(
            f"{url}/storage/v1/object/{COFRE}/{OBJETO}",
            headers={
                "apikey": chave,
                "Authorization": f"Bearer {chave}",
                "Content-Type": "application/json",
                "x-upsert": "true",
            },
            content=json.dumps(dados, ensure_ascii=False).encode(),
            timeout=15,
        )
    except Exception:
        pass


def guardar(texto: str, serie: str = "") -> dict:
    """Aceita a orientação e guarda com data; a produção lê a mais recente."""
    limpo = " ".join((texto or "").split())
    if not limpo:
        raise ValueError("orientação vazia")
    item = {"texto": limpo[:600], "serie": serie or "", "quando": time.time()}
    dados = _ler()
    lista = list(dados.get("lista") or [])
    lista.append(item)
    _gravar({"lista": lista[-60:]})
    return item


def listar(quantas: int = 10) -> list[dict]:
    return list(reversed(list(_ler().get("lista") or [])))[:quantas]


def ultima(serie: str = "") -> str:
    """A orientação mais recente, que entra no pedido do modelo."""
    for item in listar(20):
        if not serie or not item.get("serie") or item.get("serie") == serie:
            return item.get("texto") or ""
    return ""
