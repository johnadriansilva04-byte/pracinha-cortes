"""O JSON que mora no Supabase Storage: ler e gravar num lugar só.

Cada módulo repetia a mesma chamada HTTP, com o mesmo timeout e o mesmo
tratamento de erro. Aqui a regra é uma: sem nuvem configurada, o vazio do tipo
pedido (ou o `padrao` que o módulo já tinha em memória).
"""

import json
import os
import time
import uuid

import httpx


def chave() -> tuple[str, str]:
    """Endereço e chave do Supabase, quando existem."""
    url = (os.environ.get("SUPABASE_URL") or "").strip().rstrip("/")
    return url, (os.environ.get("SUPABASE_KEY") or "").strip()


def ler(cofre: str, objeto: str, tipo: type = dict, padrao=None, timeout: float = 30):
    """O JSON do objeto, ou `padrao` quando a nuvem não responde."""
    vazio = padrao if padrao is not None else tipo()
    url, chave_ = chave()
    if not (url and chave_):
        return vazio
    try:
        resposta = httpx.get(
            f"{url}/storage/v1/object/{cofre}/{objeto}",
            headers={"apikey": chave_, "Authorization": f"Bearer {chave_}"},
            params={"t": uuid.uuid4().hex},
            timeout=timeout,
        )
        if resposta.status_code == 200:
            dados = resposta.json()
            if isinstance(dados, tipo):
                return dados
            print(f"[cofre] {objeto}: tipo inesperado, usando vazio", flush=True)
        elif resposta.status_code != 404:
            print(f"[cofre] ler {objeto}: HTTP {resposta.status_code}", flush=True)
    except Exception as exc:
        print(f"[cofre] ler {objeto} falhou: {type(exc).__name__} {exc}", flush=True)
    return vazio


def gravar(cofre: str, objeto: str, dados, timeout: float = 30) -> bool:
    """Sobe o JSON. `True` quando a nuvem aceitou; sem nuvem, `False`."""
    url, chave_ = chave()
    if not (url and chave_):
        return False
    try:
        resposta = httpx.post(
            f"{url}/storage/v1/object/{cofre}/{objeto}",
            headers={
                "apikey": chave_,
                "Authorization": f"Bearer {chave_}",
                "Content-Type": "application/json",
                "x-upsert": "true",
            },
            content=json.dumps(dados, ensure_ascii=False).encode(),
            timeout=timeout,
        )
        if resposta.status_code >= 300:
            print(f"[cofre] gravar {objeto}: HTTP {resposta.status_code}", flush=True)
        return resposta.status_code < 300
    except Exception as exc:
        print(f"[cofre] gravar {objeto} falhou: {type(exc).__name__} {exc}", flush=True)
        return False
