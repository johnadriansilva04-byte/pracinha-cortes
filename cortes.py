"""Fila de cortes: o app pede, o serviço de corte (outro Render) faz.

O app nunca baixa nem renderiza vídeo — no plano free ele não tem memória para isso.
Aqui só ficam os pedidos e o resultado, em `docs/cortes.json`.
"""

import json
import os
import uuid
from datetime import timedelta

import httpx

import posts

COFRE, OBJETO = "docs", "cortes.json"
LIMITE_RESERVA = timedelta(minutes=20)


def _chave() -> tuple[str, str]:
    url = (os.environ.get("SUPABASE_URL") or "").strip().rstrip("/")
    chave = (os.environ.get("SUPABASE_KEY") or "").strip()
    return url, chave


def _ler() -> list[dict]:
    url, chave = _chave()
    if not (url and chave):
        return []
    try:
        resposta = httpx.get(
            f"{url}/storage/v1/object/{COFRE}/{OBJETO}",
            headers={"apikey": chave, "Authorization": f"Bearer {chave}"},
            params={"t": uuid.uuid4().hex},
            timeout=15,
        )
        if resposta.status_code == 200:
            dados = resposta.json()
            return dados if isinstance(dados, list) else []
    except Exception:
        pass
    return []


def _gravar(itens: list[dict]) -> None:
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
            content=json.dumps(itens[-200:]).encode(),
            timeout=15,
        )
    except Exception:
        pass


def enfileirar(fonte: str, serie: str, duracao: int = 45, rotulo: str = "", episodio: int = 0) -> dict:
    itens = _ler()
    for item in itens:
        if item.get("fonte") == fonte and item.get("status") in {"pedido", "cortando", "pronto"}:
            return item
    pedido = {
        "id": uuid.uuid4().hex[:12],
        "fonte": fonte,
        "serie": serie,
        "duracao": duracao,
        "rotulo": rotulo,
        "episodio": episodio,
        "status": "pedido",
        "pedido_em": posts._agora().isoformat(timespec="seconds"),
    }
    itens.append(pedido)
    _gravar(itens)
    return pedido


def pendentes() -> list[dict]:
    return [i for i in _ler() if i.get("status") == "pedido"]


def prontos(serie: str = "") -> list[dict]:
    return [
        i
        for i in _ler()
        if i.get("status") == "pronto" and not i.get("publicado_em") and (not serie or i.get("serie") == serie)
    ]


def reservar(corte_id: str) -> dict | None:
    itens = _ler()
    for item in itens:
        if item.get("id") != corte_id or item.get("status") != "pedido":
            continue
        item["status"] = "cortando"
        item["reservado_em"] = posts._agora().isoformat(timespec="seconds")
        _gravar(itens)
        return item
    return None


def concluir(corte_id: str, imagem: str, legenda: str) -> None:
    itens = _ler()
    for item in itens:
        if item.get("id") == corte_id:
            item.update(
                status="pronto",
                imagem=imagem,
                legenda=legenda,
                pronto_em=posts._agora().isoformat(timespec="seconds"),
            )
    _gravar(itens)


def falhar(corte_id: str, erro: str) -> None:
    itens = _ler()
    for item in itens:
        if item.get("id") == corte_id:
            item.update(status="erro", erro=erro[:300])
    _gravar(itens)


def marcar_publicado(corte_id: str) -> None:
    itens = _ler()
    for item in itens:
        if item.get("id") == corte_id:
            item["publicado_em"] = posts._agora().isoformat(timespec="seconds")
    _gravar(itens)
