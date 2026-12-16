"""Historico das conversas para o painel: guarda o texto trocado com cada pessoa."""

import hashlib
import os
from datetime import datetime, timezone

import httpx

LIMITE = 1000


def _supabase() -> tuple[str, dict] | None:
    url = os.environ.get("SUPABASE_URL")
    key = os.environ.get("SUPABASE_KEY")
    if not (url and key):
        return None
    return url.rstrip("/"), {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "Prefer": "return=minimal",
    }


def codigo(sender: str) -> str:
    """Codigo publico da pessoa: nem nome, nem ID da conta."""
    return hashlib.sha256(sender.encode()).hexdigest()[:12]


async def registrar(plataforma: str, sender: str, direcao: str, texto: str) -> None:
    configurado = _supabase()
    if configurado is None or not (texto or "").strip():
        return
    url, headers = configurado
    linha = {
        "quando": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "plataforma": plataforma,
        "pessoa": codigo(sender),
        "contato": sender,
        "direcao": direcao,
        "texto": texto.strip()[:LIMITE],
    }
    try:
        async with httpx.AsyncClient(timeout=5) as http:
            resposta = await http.post(f"{url}/rest/v1/mensagens", json=linha, headers=headers)
            if resposta.status_code >= 400 and "contato" in resposta.text:
                # banco antigo, sem a coluna do contato: grava sem ela e o painel avisa
                linha.pop("contato", None)
                resposta = await http.post(f"{url}/rest/v1/mensagens", json=linha, headers=headers)
        if resposta.status_code >= 400:
            print(f"[conversas] supabase recusou {resposta.status_code}: {resposta.text[:200]}", flush=True)
    except Exception as exc:  # historico fora do ar nao pode atrasar a resposta
        print(f"[conversas] supabase indisponivel: {exc}", flush=True)


async def anotar(plataforma: str, sender: str, direcao: str, texto: str) -> None:
    """Grava a mensagem; o registro engole o erro para não atrasar o atendimento."""
    await registrar(plataforma, sender, direcao, texto)
