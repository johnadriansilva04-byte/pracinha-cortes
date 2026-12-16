"""Inventário: tudo que entra e tudo que sai, numerado, com quantos faltam.

Duas origens: `presente` é a filmagem do doutor (rua, movimento, o hoje) e
`arquivo` é a imagem de pesquisa (o passado). Cada peça ganha número fixo — P-001,
A-001 — para nunca se perder no meio do caminho.
"""

import json
import os
import uuid

import httpx

COFRE, OBJETO = "docs", "inventario.json"

PREFIXOS = {"presente": "P", "arquivo": "A"}
SITUACOES = ("recebido", "cortado", "na_fila", "publicado")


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
            content=json.dumps(itens[-2000:]).encode(),
            timeout=20,
        )
    except Exception:
        pass


def _proximo_numero(itens: list[dict], tipo: str) -> str:
    prefixo = PREFIXOS[tipo]
    maior = 0
    for item in itens:
        numero = str(item.get("numero") or "")
        if numero.startswith(prefixo + "-"):
            try:
                maior = max(maior, int(numero.split("-", 1)[1]))
            except ValueError:
                continue
    return f"{prefixo}-{maior + 1:03d}"


def registrar(tipo: str, nome: str, url: str = "", segundos: float = 0) -> dict:
    """Entra uma peça nova e recebe número. Peça repetida devolve a que já existe."""
    if tipo not in PREFIXOS:
        raise ValueError(f"origem desconhecida: {tipo}")
    itens = _ler()
    for item in itens:
        if nome and item.get("nome") == nome and item.get("tipo") == tipo:
            return item
    peca = {
        "numero": _proximo_numero(itens, tipo),
        "tipo": tipo,
        "nome": nome,
        "url": url,
        "segundos": round(float(segundos or 0), 1),
        "situacao": "recebido",
        "criado_em": _agora(),
    }
    itens.append(peca)
    _gravar(itens)
    return peca


def marcar(numero: str, situacao: str) -> dict | None:
    if situacao not in SITUACOES:
        raise ValueError(f"situação desconhecida: {situacao}")
    itens = _ler()
    for item in itens:
        if item.get("numero") == numero:
            item["situacao"] = situacao
            item["mudou_em"] = _agora()
            _gravar(itens)
            return item
    return None


def listar(tipo: str = "") -> list[dict]:
    itens = _ler()
    return [i for i in itens if not tipo or i.get("tipo") == tipo]


def resumo() -> dict:
    """Quantos tem, quantos estão prontos e quantos faltam para a meta do dia."""
    itens = _ler()
    meta = int(os.environ.get("CORTES_POR_DIA") or 8)
    por_situacao = {s: 0 for s in SITUACOES}
    for item in itens:
        situacao = item.get("situacao") or "recebido"
        por_situacao[situacao] = por_situacao.get(situacao, 0) + 1
    publicados = por_situacao.get("publicado", 0)
    prontos = por_situacao.get("cortado", 0) + por_situacao.get("na_fila", 0)
    return {
        "total": len(itens),
        "presente": len([i for i in itens if i.get("tipo") == "presente"]),
        "arquivo": len([i for i in itens if i.get("tipo") == "arquivo"]),
        "por_situacao": por_situacao,
        "prontos": prontos,
        "publicados": publicados,
        "meta": meta,
        "faltam": max(0, meta - prontos - publicados),
    }


def _agora() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def linhas() -> list[str]:
    """O inventário em texto, para o painel: um item por linha, com número e situação."""
    itens = _ler()
    if not itens:
        return ["inventário vazio"]
    return [
        f"{i.get('numero')} · {i.get('situacao')} · {i.get('nome')}"
        for i in sorted(itens, key=lambda x: str(x.get("numero")))
    ]
