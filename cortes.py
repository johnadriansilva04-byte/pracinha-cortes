"""Fila de cortes: o app pede, o serviço de corte (outro Render) faz.

O app nunca baixa nem renderiza vídeo — no plano free ele não tem memória para isso.
Aqui só ficam os pedidos e o resultado, em `docs/cortes.json`.
"""

import threading
import uuid
from datetime import datetime, timedelta

import cofre
import posts

COFRE, OBJETO = "docs", "cortes.json"
LIMITE_RESERVA = timedelta(minutes=20)
_TRAVA = threading.RLock()


def _serializado(funcao):
    """A fila é um JSON lido e regravado inteiro: um mexe por vez neste processo."""

    def embrulho(*argumentos, **opcoes):
        with _TRAVA:
            return funcao(*argumentos, **opcoes)

    return embrulho


def _vencido(item: dict) -> bool:
    """Reserva parada além do limite é motor que caiu no meio do corte: a vaga volta."""
    if item.get("status") != "cortando":
        return False
    try:
        reservado = datetime.fromisoformat(str(item.get("reservado_em") or ""))
    except ValueError:
        return True
    agora = posts._agora()
    if reservado.tzinfo is None:
        reservado = reservado.replace(tzinfo=agora.tzinfo)
    return agora - reservado > LIMITE_RESERVA


def _ler() -> list[dict]:
    return cofre.ler(COFRE, OBJETO, list)


def _gravar(itens: list[dict]) -> None:
    cofre.gravar(COFRE, OBJETO, itens[-200:])


@_serializado
def enfileirar(fonte: str, serie: str, duracao: int = 45, rotulo: str = "", episodio: int = 0) -> dict:
    itens = _ler()
    for item in itens:
        if item.get("fonte") != fonte:
            continue
        if item.get("status") in {"pedido", "pronto"} or (item.get("status") == "cortando" and not _vencido(item)):
            return item
        if _vencido(item):
            item.update(
                status="pedido",
                pedido_em=posts._agora().isoformat(timespec="seconds"),
                episodio=episodio or item.get("episodio") or 0,
            )
            item.pop("reservado_em", None)
            _gravar(itens)
            return item
    pedido = {
        "id": uuid.uuid4().hex[:12],
        "caixa": "caixa-dos-baixados",
        "pasta": f"caixa-dos-baixados/{serie}",
        "fonte": fonte,
        "serie": serie,
        "duracao": duracao,
        "rotulo": rotulo,
        "episodio": episodio,
        "status": "pedido",
        "pedido_em": posts._agora().isoformat(timespec="seconds"),
    }
    itens.append(pedido)
    _gravar(itens)
    return pedido


def pendentes() -> list[dict]:
    return [i for i in _ler() if i.get("status") == "pedido" or _vencido(i)]


def prontos(serie: str = "") -> list[dict]:
    return [
        i
        for i in _ler()
        if i.get("status") == "pronto" and not i.get("publicado_em") and (not serie or i.get("serie") == serie)
    ]


@_serializado
def reservar(corte_id: str) -> dict | None:
    itens = _ler()
    for item in itens:
        if item.get("id") != corte_id:
            continue
        if item.get("status") != "pedido" and not _vencido(item):
            continue
        item["status"] = "cortando"
        item["reservado_em"] = posts._agora().isoformat(timespec="seconds")
        _gravar(itens)
        return item
    return None


@_serializado
def concluir(corte_id: str, imagem: str, legenda: str, capa: str = "") -> None:
    itens = _ler()
    for item in itens:
        if item.get("id") == corte_id:
            item.update(
                status="pronto",
                imagem=imagem,
                # capa foto da caixa ou quadro bom, entregue pelo motor
                capa=capa,
                legenda=legenda,
                pronto_em=posts._agora().isoformat(timespec="seconds"),
            )
    _gravar(itens)


@_serializado
def falhar(corte_id: str, erro: str) -> None:
    itens = _ler()
    for item in itens:
        if item.get("id") == corte_id:
            item.update(status="erro", erro=erro[:300])
    _gravar(itens)


@_serializado
def descartar(corte_id: str, motivo: str = "") -> None:
    """Corte que só ficou pronto depois de o episódio ir ao ar não entra mais na fila."""
    itens = _ler()
    for item in itens:
        if item.get("id") == corte_id:
            item.update(status="descartado", erro=motivo[:300])
    _gravar(itens)


@_serializado
def marcar_publicado(corte_id: str) -> None:
    itens = _ler()
    for item in itens:
        if item.get("id") == corte_id:
            item["publicado_em"] = posts._agora().isoformat(timespec="seconds")
    _gravar(itens)


def enfileirar_dono(item: dict) -> dict:
    """Vídeo da caixa do dono: quem corta e edita é o motor, nunca o bot."""
    fonte = f"dono:{item['id']}"
    for pedido in _ler():
        if pedido.get("fonte") == fonte and pedido.get("status") in {"pedido", "cortando", "pronto"}:
            return pedido
    pedido = {
        "id": uuid.uuid4().hex[:12],
        "tipo": "dono",
        "caixa": "caixa-do-dono",
        "pasta": f"caixa-do-dono/{item.get('serie') or ''}",
        "fonte": fonte,
        "entrada_id": item["id"],
        "serie": item.get("serie") or "",
        "arquivo": item.get("arquivo") or "",
        "link": item.get("link") or "",
        "roteiro": item.get("roteiro") or "",
        "status": "pedido",
        "pedido_em": posts._agora().isoformat(timespec="seconds"),
    }
    itens = _ler(); itens.append(pedido); _gravar(itens)
    return pedido


def concluir_dono(corte_id: str, blocos: list[dict]) -> None:
    itens = _ler()
    for item in itens:
        if item.get("id") == corte_id:
            item.update(status="pronto", blocos=blocos,
                        pronto_em=posts._agora().isoformat(timespec="seconds"))
    _gravar(itens)
