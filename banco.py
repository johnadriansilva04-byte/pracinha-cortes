"""Gravação de leads e compras no Supabase, com arquivo local como reserva.

Nunca levanta erro: se o Supabase estiver fora ou a tabela não existir, a linha
vai para o arquivo e o bot segue atendendo.
"""

import json
import os
from pathlib import Path

import httpx

DATA_DIR = Path(os.environ.get("DATA_DIR", str(Path(__file__).parent)))


def _cfg() -> tuple[str, str]:
    url = (os.environ.get("SUPABASE_URL") or "").strip().rstrip("/")
    chave = (os.environ.get("SUPABASE_KEY") or "").strip()
    return (url, chave) if url and chave else ("", "")


def _cabecalhos(chave: str, contagem: bool = False) -> dict:
    cabecalhos = {"apikey": chave, "Authorization": f"Bearer {chave}", "Content-Type": "application/json"}
    if contagem:
        cabecalhos["Prefer"] = "count=exact"
    else:
        cabecalhos["Prefer"] = "return=minimal"
    return cabecalhos


def inserir(tabela: str, linha: dict, arquivo: Path | None = None) -> bool:
    url, chave = _cfg()
    if url:
        try:
            resposta = httpx.post(
                f"{url}/rest/v1/{tabela}", headers=_cabecalhos(chave), json=linha, timeout=10
            )
            if resposta.status_code < 300:
                return True
            print(f"[banco] {tabela} recusou {resposta.status_code}: {resposta.text[:150]}", flush=True)
        except Exception as exc:
            print(f"[banco] falha ao gravar em {tabela}: {exc}", flush=True)
    if arquivo is not None:
        try:
            with arquivo.open("a", encoding="utf-8") as saida:
                saida.write(json.dumps(linha, ensure_ascii=False) + "\n")
        except OSError as exc:
            print(f"[banco] sem arquivo para {tabela}: {exc}", flush=True)
    return False


def listar(tabela: str, parametros: str = "select=*&order=quando.desc&limit=500") -> list[dict] | None:
    url, chave = _cfg()
    if not url:
        return None
    try:
        resposta = httpx.get(f"{url}/rest/v1/{tabela}?{parametros}", headers=_cabecalhos(chave), timeout=15)
    except Exception as exc:
        print(f"[banco] falha ao ler {tabela}: {exc}", flush=True)
        return None
    if resposta.status_code >= 300:
        return None
    dados = resposta.json()
    return dados if isinstance(dados, list) else None


def contar(tabela: str, filtro: str = "") -> int | None:
    url, chave = _cfg()
    if not url:
        return None
    alvo = f"{url}/rest/v1/{tabela}?select=id&limit=1"
    if filtro:
        alvo += f"&{filtro}"
    try:
        resposta = httpx.get(alvo, headers=_cabecalhos(chave, contagem=True), timeout=15)
    except Exception as exc:
        print(f"[banco] falha ao contar {tabela}: {exc}", flush=True)
        return None
    if resposta.status_code >= 300:
        return None
    faixa = resposta.headers.get("content-range") or ""
    total = faixa.split("/")[-1]
    return int(total) if total.isdigit() else None


def linhas_locais(arquivo: Path) -> list[dict]:
    if not arquivo.exists():
        return []
    itens = []
    for linha in arquivo.read_text(encoding="utf-8").splitlines():
        try:
            itens.append(json.loads(linha))
        except json.JSONDecodeError:
            continue
    return itens
