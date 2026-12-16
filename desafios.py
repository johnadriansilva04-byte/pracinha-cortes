"""Desafios do povo: quem contesta ou pede para ser citado vira o próximo episódio.

O Pracinha lê o comentário, guarda o nome e a tese de quem o desafiou, e no vídeo
seguinte dá o salve, repete a acusação com honestidade e vai atrás da fonte. Se a
fonte der razão ao outro, ele diz isso na cara. Confronto com documento, não com
ofensa.
"""

import json
import os
import re
import time
import uuid

import httpx

COFRE, OBJETO = "docs", "desafios.json"
_MEMORIA: dict = {}

CITAR = re.compile(
    r"(me cita|pode me citar|quero ser citad|fala meu nome|me menciona|cita eu|quero aparecer"
    r"|me marca|me coloca no v[ií]deo)",
    re.I,
)
CONTESTA = re.compile(
    r"(t[aá] errado|est[aá] errado|discordo|n[aã]o [eé] verdade|isso [eé] mentira|mentira"
    r"|cad[eê] (a |as )?fonte|prova isso|fonte\s*\?|de onde (voc[eê] )?tirou|baseado em qu[eê])",
    re.I,
)


def _chave() -> tuple[str, str]:
    url = (os.environ.get("SUPABASE_URL") or "").strip().rstrip("/")
    chave = (os.environ.get("SUPABASE_KEY") or "").strip()
    return url, chave


def _ler() -> dict:
    url, chave = _chave()
    if not url:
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
            if isinstance(dados, dict):
                return dados
    except Exception:
        pass
    return dict(_MEMORIA)


def _gravar(dados: dict) -> None:
    _MEMORIA.clear()
    _MEMORIA.update(dados)
    url, chave = _chave()
    if not url:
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


def pediu_citacao(texto: str) -> bool:
    return bool(CITAR.search(texto or ""))


def contestou(texto: str) -> bool:
    return bool(CONTESTA.search(texto or ""))


def registrar(autor: str, texto: str, serie: str = "", video: str = "") -> dict | None:
    """Guarda quem desafiou. O mesmo nome não entra duas vezes com o mesmo texto."""
    limpo = " ".join((texto or "").split())[:400]
    if not limpo:
        return None
    dados = _ler()
    lista = list(dados.get("lista") or [])
    if any(i.get("autor") == autor and i.get("texto") == limpo for i in lista[-40:]):
        return None
    item = {
        "id": uuid.uuid4().hex[:10],
        "autor": (autor or "anônimo")[:60],
        "texto": limpo,
        "serie": serie or "",
        "video": video or "",
        "quando": time.time(),
        "status": "pendente",
    }
    lista.append(item)
    _gravar({"lista": lista[-120:]})
    return item


def pendentes() -> list[dict]:
    return [i for i in (_ler().get("lista") or []) if i.get("status") == "pendente"]


def proximo() -> dict | None:
    fila = sorted(pendentes(), key=lambda i: i.get("quando") or 0)
    return fila[0] if fila else None


def marcar_usado(id_: str, video: str = "") -> None:
    dados = _ler()
    for item in dados.get("lista") or []:
        if item.get("id") == id_:
            item["status"] = "usado"
            item["usado_em"] = time.time()
            if video:
                item["video_usado"] = video
    _gravar(dados)


def resumo() -> dict:
    lista = list(_ler().get("lista") or [])
    return {
        "pendentes": [i for i in lista if i.get("status") == "pendente"][-10:],
        "usados": [i for i in lista if i.get("status") == "usado"][-10:],
        "total": len(lista),
    }
