"""Fila de lembretes: follow-up de quem pediu preço e recuperação de Pix parado.

A fila vive em arquivo para sobreviver a reinício do servidor. Cada item guarda
quando deve sair, para quem, em que canal e o texto pronto.
"""

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

DATA_DIR = Path(os.environ.get("DATA_DIR", str(Path(__file__).parent)))
ARQUIVO = DATA_DIR / "agenda.jsonl"

FOLLOW_UP_MINUTOS = int(os.environ.get("FOLLOW_UP_MINUTOS", "60"))
PIX_PARADO_MINUTOS = int(os.environ.get("PIX_PARADO_MINUTOS", "40"))


def _agora() -> datetime:
    return datetime.now(timezone.utc)


def _ler() -> list[dict]:
    if not ARQUIVO.exists():
        return []
    itens = []
    for linha in ARQUIVO.read_text(encoding="utf-8").splitlines():
        try:
            itens.append(json.loads(linha))
        except json.JSONDecodeError:
            continue
    return itens


def _gravar(itens: list[dict]) -> None:
    ARQUIVO.write_text(
        "\n".join(json.dumps(item, ensure_ascii=False) for item in itens) + ("\n" if itens else ""),
        encoding="utf-8",
    )


def agendar(plataforma: str, pessoa: str, tipo: str, texto: str, minutos: int, dado: str = "") -> dict:
    itens = [i for i in _ler() if not (i["plataforma"] == plataforma and i["pessoa"] == pessoa
                                       and i["tipo"] == tipo and not i.get("feito"))]
    item = {
        "quando": (_agora() + timedelta(minutes=minutos)).isoformat(timespec="seconds"),
        "plataforma": plataforma,
        "pessoa": pessoa,
        "tipo": tipo,
        "texto": texto,
        "dado": dado,
        "feito": False,
    }
    itens.append(item)
    _gravar(itens)
    return item


def pendentes(agora: datetime | None = None) -> list[dict]:
    limite = (agora or _agora()).isoformat(timespec="seconds")
    return [i for i in _ler() if not i.get("feito") and i["quando"] <= limite]


def marcar_feito(item: dict) -> None:
    itens = _ler()
    for atual in itens:
        if (atual["quando"] == item["quando"] and atual["plataforma"] == item["plataforma"]
                and atual["pessoa"] == item["pessoa"] and atual["tipo"] == item["tipo"]):
            atual["feito"] = True
    _gravar(itens)


def cancelar(plataforma: str, pessoa: str, tipo: str | None = None) -> None:
    itens = _ler()
    mudou = False
    for atual in itens:
        if atual.get("feito"):
            continue
        if atual["plataforma"] == plataforma and atual["pessoa"] == pessoa and (tipo is None or atual["tipo"] == tipo):
            atual["feito"] = True
            mudou = True
    if mudou:
        _gravar(itens)
