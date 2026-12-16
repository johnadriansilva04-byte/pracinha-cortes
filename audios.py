"""Banco de áudios do autor.

O Instagram não entrega o áudio licenciado para download: o que dá é guardar a
referência (link, nome) para usar na mão no aplicativo e, quando a API aceitar o
id do áudio, mandar esse id na publicação do Reel.
"""

import json
import os
from datetime import datetime

import httpx

TABELA = "pracinha_audios"
ARQUIVO = "audios.jsonl"


def _cfg() -> tuple[str, str]:
    url = (os.environ.get("SUPABASE_URL") or "").strip().rstrip("/")
    chave = (os.environ.get("SUPABASE_KEY") or "").strip()
    return url, chave


def _cab(chave: str, escrita: bool = False) -> dict:
    cabecalho = {"apikey": chave, "Authorization": f"Bearer {chave}"}
    if escrita:
        cabecalho.update({"Content-Type": "application/json", "Prefer": "return=representation"})
    return cabecalho


def _tags(tags) -> list[str]:
    if isinstance(tags, str):
        return [t.strip() for t in tags.split(",") if t.strip()]
    return [str(t).strip() for t in (tags or []) if str(t).strip()]


def salvar(nome: str, link: str = "", audio_id: str = "", tags=None, nota: str = "", usar_em: str = "") -> dict:
    item = {
        "nome": (nome or "").strip(),
        "link": (link or "").strip(),
        "audio_id": (audio_id or "").strip(),
        "tags": _tags(tags),
        "nota": nota or "",
        "usar_em": usar_em or "",
        "ativo": True,
        "criado_em": datetime.now().isoformat(timespec="seconds"),
    }
    if not item["nome"]:
        raise ValueError("o áudio precisa de um nome")
    url, chave = _cfg()
    if url and chave:
        try:
            resposta = httpx.post(f"{url}/rest/v1/{TABELA}", headers=_cab(chave, escrita=True), json=item, timeout=20)
            if resposta.status_code < 300:
                dados = resposta.json()
                return dados[0] if isinstance(dados, list) and dados else item
        except Exception:
            pass
    try:
        with open(ARQUIVO, "a", encoding="utf-8") as lista:
            lista.write(json.dumps(item, ensure_ascii=False) + "\n")
    except Exception:
        pass
    return item


def listar(limite: int = 100) -> list[dict]:
    url, chave = _cfg()
    if url and chave:
        try:
            resposta = httpx.get(
                f"{url}/rest/v1/{TABELA}",
                headers=_cab(chave),
                params={"select": "*", "order": "criado_em.desc", "limit": str(limite)},
                timeout=20,
            )
            if resposta.status_code < 300:
                dados = resposta.json()
                if isinstance(dados, list):
                    return dados
        except Exception:
            pass
    itens = []
    try:
        with open(ARQUIVO, encoding="utf-8") as lista:
            for linha in lista:
                linha = linha.strip()
                if linha:
                    itens.append(json.loads(linha))
    except Exception:
        return []
    return list(reversed(itens))[:limite]


def buscar(termo: str, limite: int = 5) -> list[dict]:
    alvo = (termo or "").strip().lower()
    if not alvo:
        return []
    return [
        i for i in listar(200)
        if alvo in " ".join([i.get("nome") or "", i.get("nota") or "", " ".join(i.get("tags") or [])]).lower()
    ][:limite]


def escolhido(serie: str = "") -> dict | None:
    """O áudio marcado para esta série, se houver id utilizável."""
    for item in listar(200):
        if not item.get("ativo", True) or not item.get("audio_id"):
            continue
        if not serie or item.get("usar_em") in ("", serie):
            return item
    return None


def config_do_post(serie: str = "") -> dict | None:
    """audio_config para a publicação do Reel. Desligado por padrão."""
    if (os.environ.get("USAR_AUDIO_INSTAGRAM") or "").strip() not in ("1", "true", "sim"):
        return None
    item = escolhido(serie)
    if not item:
        return None
    return {"audio_id": item["audio_id"], "volume": float(os.environ.get("AUDIO_VOLUME") or 100)}


def contexto(termo: str = "") -> str:
    itens = buscar(termo) if termo else listar(5)
    if not itens:
        return ""
    linhas = [f"- {i['nome']}" + (f" · {i['nota']}" if i.get("nota") else "") for i in itens]
    return "ÁUDIOS SALVOS PELO AUTOR (só referência; o áudio do Instagram não é baixado):\n" + "\n".join(linhas)
