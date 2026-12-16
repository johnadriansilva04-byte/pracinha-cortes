"""Busca trechos do acervo do Dr. John no Supabase.

O bot só pode afirmar o que está no acervo; este módulo entrega os trechos que
o modelo deve usar como base da resposta.
"""

import os
import re
import unicodedata

import httpx

STOPWORDS = {
    "a", "o", "as", "os", "de", "da", "do", "das", "dos", "e", "que", "em", "um", "uma",
    "para", "pra", "com", "por", "no", "na", "nos", "nas", "se", "sobre", "me", "te",
    "voce", "você", "eu", "ele", "ela", "isso", "esse", "essa", "ai", "aí", "mais",
    "como", "qual", "quais", "onde", "quando", "tem", "ter", "ser", "sou", "é", "eh",
    "artigo", "artigos", "texto", "textos", "pesquisa", "pesquisas", "diz", "fala", "falar",
    "existe", "existem", "algum", "alguma", "tudo", "coisa",
}


def _limpar(termo: str) -> str:
    palavras = [p for p in re.findall(r"\w+", termo.lower()) if len(p) > 2 and p not in STOPWORDS]
    return " ".join(palavras[:12])


def _recortar(texto: str, limite: int) -> str:
    texto = re.sub(r"\s+", " ", texto or "").strip()
    return texto[:limite]


def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")


async def _consultar(url: str, headers: dict, palavras: list[str], limite: int) -> list[dict]:
    filtros = ",".join(
        f"{campo}.imatch.\\y{re.escape(p)}\\y" for p in palavras for campo in ("titulo", "trecho")
    )
    params = {"select": "titulo,trecho", "or": f"({filtros})", "limit": "40"}
    async with httpx.AsyncClient(timeout=15) as http:
        resposta = await http.get(f"{url}/rest/v1/documentos", params=params, headers=headers)
    if resposta.status_code >= 400:
        return []
    return resposta.json()


def _pontuar(linhas: list[dict], palavras: list[str], limite: int) -> list[dict]:
    """Prefere documentos que contêm todas as palavras, e títulos que batem."""
    com_trecho = [l for l in linhas if (l.get("trecho") or "").strip()]

    def acertos(linha: dict) -> int:
        alvo = f"{linha.get('titulo') or ''} {linha.get('trecho') or ''}".lower()
        return sum(p in alvo for p in palavras)

    # só vale documento que contém todas as palavras: melhor nada do que citação errada
    completos = [l for l in com_trecho if acertos(l) == len(palavras)]
    if not completos:
        return []

    def relevancia(linha: dict) -> int:
        titulo = (linha.get("titulo") or "").lower()
        return 3 * sum(p in titulo for p in palavras) + acertos(linha)

    completos.sort(key=relevancia, reverse=True)
    return completos[:limite]


async def buscar(termo: str, limite: int = 2, max_chars: int = 280) -> list[dict]:
    url = os.environ.get("SUPABASE_URL")
    key = os.environ.get("SUPABASE_KEY")
    palavras = _limpar(termo).split()
    if not (url and key and palavras):
        return []

    headers = {"apikey": key, "Authorization": f"Bearer {key}"}
    usadas = palavras
    linhas = await _consultar(url, headers, usadas, limite)
    if not linhas:
        # o acervo mistura texto com e sem acento
        usadas = [_sem_acento(p) for p in palavras]
        linhas = await _consultar(url, headers, usadas, limite)

    trechos = []
    for linha in _pontuar(linhas, usadas, limite):
        trechos.append({"titulo": linha.get("titulo") or "sem titulo", "trecho": _recortar(linha["trecho"], max_chars)})
    return trechos


def como_contexto(trechos: list[dict]) -> str:
    if not trechos:
        return ""
    blocos = [f"- {t['titulo']}: {t['trecho']}" for t in trechos]
    return "Trechos do acervo do Dr. John (use só o que responder à pergunta; não invente além disso):\n" + "\n".join(blocos)
