"""Banco de fotos: uma pasta por série, com o custo de cada foto.

Foto de câmera é barata; foto gerada por IA pesa mais. O custo é só contagem
interna — serve para o dono saber quanto o banco consumiu, não para cobrar.
"""

import os
import uuid
from pathlib import Path

import posts

OBJETO = "fotos.json"
ARQUIVO = Path("fotos.json")
COFRE = os.environ.get("POSTS_BUCKET", "docs")
CUSTO_CAMERA = int(os.environ.get("FOTO_CUSTO_CAMERA", "1"))
CUSTO_IA = int(os.environ.get("FOTO_CUSTO_IA", "3"))
TIPOS = {"camera": "câmera", "ia": "IA"}


def todas() -> list[dict]:
    return posts._ler_de(OBJETO, ARQUIVO)


def _gravar(itens: list[dict]) -> None:
    posts._gravar_em(OBJETO, ARQUIVO, itens)


def custo(origem: str) -> int:
    return CUSTO_IA if str(origem).lower() in ("ia", "ai", "gerada") else CUSTO_CAMERA


def pasta(serie: str) -> str:
    return f"caixa-do-dono/{serie or 'sem-serie'}/fotos"


def publico(objeto: str) -> str:
    url = (os.environ.get("SUPABASE_URL") or "").strip().rstrip("/")
    return f"{url}/storage/v1/object/public/{COFRE}/{objeto}" if url else objeto


def guardar(serie: str, temporarios: list[str], origem: str = "camera") -> list[dict]:
    """Move as fotos que chegaram para a pasta da série e registra o custo."""
    salvos = []
    for objeto in temporarios:
        dados = posts.baixar_bytes(objeto)
        if not dados:
            continue
        destino = f"{pasta(serie)}/{uuid.uuid4().hex[:10]}.jpg"
        if not posts.subir_bytes(destino, dados, "image/jpeg"):
            continue
        salvos.append(
            {
                "arquivo": destino,
                "link": publico(destino),
                "serie": serie,
                "caixa": "caixa-do-dono",
                "origem": origem,
                "custo": custo(origem),
            }
        )
        posts.apagar_bytes(objeto)
    if salvos:
        itens = todas()
        itens.extend(salvos)
        _gravar(itens)
    return salvos


def por_serie(serie: str, tipo: str = "foto") -> list[dict]:
    return [i for i in todas() if i.get("serie") == serie and (i.get("tipo") or "foto") == tipo]


def salvar(serie: str, nome: str, dados: bytes, content_type: str = "") -> dict | None:
    """Guarda a foto ou o clipe que o dono mandou para a série e registra no banco."""
    if not dados:
        return None
    tipo = "video" if (content_type or "").startswith("video/") else "foto"
    extensao = "mp4" if tipo == "video" else "jpg"
    destino = f"{pasta(serie)}/{uuid.uuid4().hex[:10]}.{extensao}"
    if not posts.subir_bytes(destino, dados, content_type or "image/jpeg"):
        return None
    item = {
        "arquivo": destino,
        "link": publico(destino),
        "serie": serie,
        "caixa": "caixa-do-dono",
        "tipo": tipo,
        "origem": "autor",
        "custo": custo("camera"),
    }
    itens = todas()
    itens.append(item)
    _gravar(itens)
    return item


def resumo() -> str:
    itens = todas()
    if not itens:
        return "Banco de fotos vazio."
    por: dict[str, int] = {}
    gasto = 0
    for item in itens:
        serie = str(item.get("serie") or "sem-serie")
        por[serie] = por.get(serie, 0) + 1
        gasto += int(item.get("custo") or 0)
    linhas = [f"{n} foto(s) na série {serie}" for serie, n in sorted(por.items())]
    return "Banco de fotos: " + "; ".join(linhas) + f". Custo total {gasto}."
