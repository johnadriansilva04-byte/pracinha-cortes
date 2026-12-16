"""Os artigos científicos do autor: a fonte primária de toda investigação.

Lê a tabela `artigos` do Supabase (ou o arquivo `docs/artigos.json`); sem nenhum
dos dois, usa a lista publicada no manual. Nada é inventado: só entra o que está
escrito com título e link.
"""

import json
import os
import re
import unicodedata
import uuid

import httpx

TABELA = "artigos"
COFRE, OBJETO = "docs", "artigos.json"
ZENODO = "https://zenodo.org/records/24577717"

BASE = (
    {
        "titulo": "A eugenia burocrática: a metamorfose da seleção estatal no Brasil contemporâneo",
        "resumo": "Artigo-âncora da tese: a seleção estatal não precisa de ato explícito para acontecer.",
        "link": ZENODO,
        "ano": "",
        "doi": "",
    },
    {
        "titulo": "A dor de peticionar / The pain of petitioning",
        "resumo": "Como as instituições tratam quem pede: a vitimização secundária como arquitetura.",
        "link": ZENODO,
        "ano": "",
        "doi": "",
    },
    {
        "titulo": "O Método Pracinha: uma fórmula de auditoria da confrontação entre teses",
        "resumo": "O método: separar o que o documento prova do que é interpretação, e comparar as teses.",
        "link": ZENODO,
        "ano": "",
        "doi": "",
    },
)


def _cfg() -> tuple[str, str]:
    url = (os.environ.get("SUPABASE_URL") or "").strip().rstrip("/")
    chave = (os.environ.get("SUPABASE_KEY") or "").strip()
    return url, chave


def _cab(chave: str) -> dict:
    return {"apikey": chave, "Authorization": f"Bearer {chave}"}


def _da_tabela() -> list[dict] | None:
    url, chave = _cfg()
    if not url:
        return None
    try:
        resposta = httpx.get(
            f"{url}/rest/v1/{TABELA}?select=*&order=ano.desc&limit=100", headers=_cab(chave), timeout=15
        )
        if resposta.status_code < 300:
            dados = resposta.json()
            if isinstance(dados, list) and dados:
                return dados
    except Exception:
        pass
    return None


def _do_cofre() -> list[dict] | None:
    url, chave = _cfg()
    if not url:
        return None
    try:
        resposta = httpx.get(
            f"{url}/storage/v1/object/{COFRE}/{OBJETO}",
            headers=_cab(chave),
            params={"t": uuid.uuid4().hex},
            timeout=15,
        )
        if resposta.status_code == 200:
            dados = resposta.json()
            if isinstance(dados, list) and dados:
                return dados
    except Exception:
        pass
    return None


def listar() -> list[dict]:
    return list(_da_tabela() or _do_cofre() or BASE)


def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", (texto or "").lower()) if unicodedata.category(c) != "Mn")


def _termos(texto: str) -> set[str]:
    return {p for p in re.findall(r"\w{4,}", _sem_acento(texto))}


def para_tema(tema: str, quantos: int = 3) -> list[dict]:
    """Artigos que encostam no tema; sem acerto, devolve os do próprio autor assim mesmo."""
    alvo = _termos(tema)
    pontuados = []
    for item in listar():
        texto = " ".join(str(item.get(c) or "") for c in ("titulo", "resumo", "trecho", "palavras"))
        acertos = len(alvo & _termos(texto))
        pontuados.append((acertos, item))
    pontuados.sort(key=lambda par: -par[0])
    escolhidos = [item for acertos, item in pontuados if acertos > 0][:quantos]
    return escolhidos or [item for _, item in pontuados[:quantos]]


def _linha(item: dict) -> str:
    pedacos = [item.get("titulo") or "sem título"]
    if item.get("ano"):
        pedacos.append(str(item["ano"]))
    if item.get("doi"):
        pedacos.append(f"DOI {item['doi']}")
    if item.get("link"):
        pedacos.append(item["link"])
    texto = " · ".join(pedacos)
    if item.get("resumo") or item.get("trecho"):
        texto += f"\n  {(item.get('resumo') or item.get('trecho'))[:300]}"
    return f"- {texto}"


def contexto(tema: str = "") -> str:
    """Bloco para o prompt: a obra do autor vem antes de qualquer outra fonte."""
    itens = para_tema(tema) if tema else listar()[:3]
    if not itens:
        return ""
    linhas = "\n".join(_linha(i) for i in itens)
    return (
        "OBRA DO AUTOR (fonte primária: é daqui que sai a tese, cite título e link, "
        "não invente dado que não esteja aqui):\n" + linhas
    )
