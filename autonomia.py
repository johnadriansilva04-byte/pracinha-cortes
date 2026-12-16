"""Autonomia com limites: o que o Pracinha pode fazer sozinho e o que ele nunca pode.

A missão é fixa. O acervo é protegido. O gasto do dia tem teto. Fora disso ele
pesquisa, escreve e publica sem pedir licença.
"""

import json
import os
import time
import uuid

import httpx

COFRE, OBJETO = "docs", "autonomia.json"

MISSAO = (
    "Levar ao povo, em linguagem de gente, o que o documento prova: o Brasil que podia ser, "
    "a guerra que a humanidade repete e a defesa do cidadão diante do golpe e do Estado. "
    "A missão não muda por conta própria: só o dono altera."
)

REGRAS = (
    "Não altera a própria missão nem o próprio prompt.",
    "Não apaga nem sobrescreve o acervo: filme baixado, post publicado e dossiê ficam.",
    "Não publica acima do teto diário de posts e de vídeos.",
    "Não gasta em serviço pago sem autorização do dono.",
    "Toda decisão que sai da rotina fica registrada e espera o dono no painel.",
)

TETO_POSTS = 12
TETO_VIDEOS = 6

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


def _hoje() -> str:
    return time.strftime("%Y-%m-%d")


def consumo() -> dict:
    """Quanto já foi usado hoje, contra o teto."""
    dados = _ler()
    if dados.get("dia") != _hoje():
        return {"dia": _hoje(), "posts": 0, "videos": 0}
    return {"dia": dados["dia"], "posts": int(dados.get("posts") or 0), "videos": int(dados.get("videos") or 0)}


def registrar(tipo: str = "posts") -> None:
    dados = consumo()
    dados[tipo] = int(dados.get(tipo) or 0) + 1
    _gravar(dados)


def pode(tipo: str = "posts") -> bool:
    dados = consumo()
    if tipo == "videos":
        return int(dados["videos"]) < TETO_VIDEOS
    return int(dados["posts"]) < TETO_POSTS


def recontar() -> dict:
    """Refaz o número do dia a partir do que saiu de verdade.

    A fila pode ter vinte posts esperando; o teto é sobre publicação. Se o contador
    ficou inflado (fila contada como se fosse post), esta conta conserta.
    """
    import posts

    hoje = _hoje()
    saiu = [i for i in posts.publicados() if (i.get("publicado_em") or "").startswith(hoje)]
    dados = {
        "dia": hoje,
        "posts": sum(1 for i in saiu if not (i.get("imagem") or "").endswith(".mp4")),
        "videos": sum(1 for i in saiu if (i.get("imagem") or "").endswith(".mp4")),
    }
    _gravar(dados)
    return dados


def resumo() -> dict:
    dados = consumo()
    return {
        "missao": MISSAO,
        "regras": list(REGRAS),
        "teto": {"posts": TETO_POSTS, "videos": TETO_VIDEOS},
        "uso": dados,
    }
