"""Guarda as respostas do raio-x e calcula o termômetro do cidadão."""

import hashlib
import json
import os
import time

import httpx
from datetime import datetime, timezone
from pathlib import Path

import seguranca

DATA_DIR = Path(os.environ.get("DATA_DIR", str(Path(__file__).parent)))
REGISTRO = DATA_DIR / "pesquisa.jsonl"
VALIDADE_PENDENTE = 1800

pendente: dict[str, tuple[dict, float]] = {}


def _pessoa(sender: str) -> str:
    """Guarda só um código da pessoa: nem nome, nem ID da conta."""
    return hashlib.sha256(sender.encode()).hexdigest()[:12]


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


def registrar(plataforma: str, sender: str, pergunta: dict, respondeu_sim: bool) -> dict:
    entrada = _montar(plataforma, sender, pergunta, respondeu_sim)
    _anexar(entrada)
    return entrada


def _montar(plataforma: str, sender: str, pergunta: dict, respondeu_sim: bool) -> dict:
    return {
        "quando": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "plataforma": plataforma,
        "pessoa": _pessoa(sender),
        "pergunta": pergunta["id"],
        "resposta": "sim" if respondeu_sim else "nao",
        "risco": seguranca.risco(pergunta, respondeu_sim),
    }


def _anexar(entrada: dict) -> None:
    REGISTRO.parent.mkdir(parents=True, exist_ok=True)
    with REGISTRO.open("a", encoding="utf-8") as arquivo:
        arquivo.write(json.dumps(entrada, ensure_ascii=False) + "\n")


async def gravar(plataforma: str, sender: str, pergunta: dict, respondeu_sim: bool) -> dict:
    """Grava no arquivo local e, se o Supabase estiver configurado, tambem la."""
    entrada = _montar(plataforma, sender, pergunta, respondeu_sim)
    _anexar(entrada)
    configurado = _supabase()
    if configurado is None:
        return entrada
    url, headers = configurado
    try:
        async with httpx.AsyncClient(timeout=5) as http:
            resposta = await http.post(f"{url}/rest/v1/pesquisa", json=entrada, headers=headers)
        if resposta.status_code >= 400:
            print(f"[pesquisa] supabase recusou {resposta.status_code}: {resposta.text[:200]}", flush=True)
    except Exception as exc:  # banco fora do ar nao pode travar o atendimento
        print(f"[pesquisa] supabase indisponivel: {exc}", flush=True)
    return entrada


async def ler_remoto() -> list[dict] | None:
    configurado = _supabase()
    if configurado is None:
        return None
    url, headers = configurado
    try:
        async with httpx.AsyncClient(timeout=10) as http:
            resposta = await http.get(
                f"{url}/rest/v1/pesquisa",
                params={"select": "quando,plataforma,pessoa,pergunta,resposta,risco", "order": "quando.asc"},
                headers=headers,
            )
        if resposta.status_code >= 400:
            return None
        return resposta.json()
    except Exception as exc:
        print(f"[pesquisa] supabase indisponivel: {exc}", flush=True)
        return None


def guardar_pendente(sender: str, pergunta: dict) -> None:
    pendente[sender] = (pergunta, time.time())


def pendente_valido(sender: str) -> dict | None:
    guardada = pendente.get(sender)
    if not guardada:
        return None
    pergunta, quando = guardada
    if time.time() - quando > VALIDADE_PENDENTE:
        pendente.pop(sender, None)
        return None
    return pergunta


def limpar_pendente(sender: str) -> None:
    pendente.pop(sender, None)


def ler(caminho: Path | None = None) -> list[dict]:
    caminho = caminho or REGISTRO
    if not caminho.exists():
        return []
    linhas = []
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        try:
            linhas.append(json.loads(linha))
        except json.JSONDecodeError:
            continue
    return linhas


def resumo(registros: list[dict] | None = None) -> list[dict]:
    registros = ler() if registros is None else registros
    linhas = []
    for pergunta in seguranca.PERGUNTAS:
        do_grupo = [r for r in registros if r.get("pergunta") == pergunta["id"]]
        total = len(do_grupo)
        riscos = sum(1 for r in do_grupo if r.get("risco"))
        linhas.append(
            {
                "id": pergunta["id"],
                "pergunta": pergunta["pergunta"],
                "respostas": total,
                "riscos": riscos,
                "percentual": round(100 * riscos / total) if total else 0,
            }
        )
    return linhas


def termometro(registros: list[dict] | None = None) -> dict:
    registros = ler() if registros is None else registros
    total = len(registros)
    riscos = sum(1 for r in registros if r.get("risco"))
    percentual = round(100 * riscos / total) if total else 0
    if total == 0:
        estado = "sem dados"
    elif percentual <= 25:
        estado = "cuidadoso"
    elif percentual <= 50:
        estado = "exposto"
    else:
        estado = "vazando"
    return {"respostas": total, "riscos": riscos, "percentual": percentual, "estado": estado}
