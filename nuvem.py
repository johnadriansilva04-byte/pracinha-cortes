"""Espaço no Supabase: mede o uso, apaga o que já foi publicado e segura o limite do plano.

O plano free dá 1 GB de arquivos. A regra da casa: o que já foi ao ar e já foi avisado no
zap sai do servidor, e antes de subir arquivo novo a limpeza abre espaço.
"""

import os
import uuid

import httpx

COFRE = "posts"
COFRES = ("posts", "fontes", "autor", "docs")
LIMITE_MB = 1024
FOLGA = 0.90


def _chave() -> tuple[str, str]:
    url = (os.environ.get("SUPABASE_URL") or "").strip().rstrip("/")
    chave = (os.environ.get("SUPABASE_KEY") or "").strip()
    return url, chave


def _cabecalhos(chave: str) -> dict:
    return {"apikey": chave, "Authorization": f"Bearer {chave}"}


def listar(cofre: str = COFRE) -> list[dict]:
    url, chave = _chave()
    if not (url and chave):
        return []
    try:
        resposta = httpx.post(
            f"{url}/storage/v1/object/list/{cofre}",
            headers={**_cabecalhos(chave), "Content-Type": "application/json"},
            json={"prefix": "", "limit": 1000, "sortBy": {"column": "created_at", "order": "asc"}},
            timeout=30,
        )
        if resposta.status_code != 200:
            return []
        itens = resposta.json()
        return [i for i in itens if isinstance(i, dict) and i.get("name")]
    except Exception:
        return []


def uso_mb(cofre: str = COFRE) -> float:
    total = 0
    for item in listar(cofre):
        meta = item.get("metadata") or {}
        total += int(meta.get("size") or 0)
    return round(total / (1024 * 1024), 2)


def resumo() -> dict:
    """O limite do plano é do projeto inteiro, não de um cofre só."""
    por_cofre = {cofre: uso_mb(cofre) for cofre in COFRES}
    usado = round(sum(por_cofre.values()), 2)
    return {
        "uso_mb": usado,
        "limite_mb": LIMITE_MB,
        "livre_mb": round(LIMITE_MB - usado, 2),
        "porcento": round(usado / LIMITE_MB * 100, 1),
        "arquivos": len(listar()),
        "por_cofre": por_cofre,
    }


def apagar(nomes: list[str], cofre: str = COFRE) -> bool:
    url, chave = _chave()
    if not (url and chave and nomes):
        return False
    try:
        resposta = httpx.request(
            "DELETE",
            f"{url}/storage/v1/object/{cofre}",
            headers={**_cabecalhos(chave), "Content-Type": "application/json"},
            json={"prefixes": nomes},
            timeout=30,
        )
        return resposta.status_code < 300
    except Exception:
        return False


def nome_do_link(link: str, cofre: str = COFRE) -> str:
    """Extrai o nome do arquivo de uma URL pública do nosso cofre."""
    url, _ = _chave()
    if not (url and link and link.startswith(url)):
        return ""
    marca = f"/object/public/{cofre}/"
    if marca not in link:
        return ""
    return link.split(marca, 1)[1].split("?")[0]


def apagar_link(link: str, cofre: str = COFRE) -> bool:
    nome = nome_do_link(link, cofre)
    return apagar([nome], cofre) if nome else False


def abrir_espaco(mb: float = 0, cofre: str = COFRE, protegidos: set[str] | None = None) -> float:
    """Apaga os arquivos mais antigos até caber o que vai subir. Devolve o uso depois.

    `protegidos` são os nomes que a fila de posts ainda vai usar: apagar um deles
    transforma o post programado em publicação sem imagem.
    """
    alvo = LIMITE_MB * FOLGA - max(mb, 0)
    usado = uso_mb(cofre)
    if usado <= alvo:
        return usado
    guardados = protegidos or set()
    for item in listar(cofre):
        if usado <= alvo:
            break
        if item.get("name") in guardados:
            continue
        tamanho = int((item.get("metadata") or {}).get("size") or 0) / (1024 * 1024)
        if apagar([item["name"]], cofre):
            usado = round(usado - tamanho, 2)
            print(f"[nuvem] apagado {item['name']} ({tamanho:.1f} MB)", flush=True)
    return usado
