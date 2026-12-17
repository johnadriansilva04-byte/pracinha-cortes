"""A esteira: cada vídeo vira uma série inteira, fechada, esperando a vez.

Um vídeo entra, o motor corta tudo, e o lote fica fechado na reserva. Quando a
série que está no ar termina, o próximo lote fechado daquela série assume e os
episódios entram na fila, um por dia. Nada publica fora de hora.
"""

import json
import os
import uuid

import httpx

COFRE, OBJETO = "docs", "lotes.json"
ESTADOS = ("montando", "fechada", "no_ar", "encerrada")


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
            content=json.dumps(itens[-500:]).encode(),
            timeout=20,
        )
    except Exception:
        pass


def _agora() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def abrir(serie: str, url: str, total: int = 10, ideia: str = "") -> dict:
    """O vídeo entrou: abre o lote que vai virar a série inteira."""
    itens = _ler()
    lote = {
        "id": uuid.uuid4().hex[:12],
        "serie": serie,
        "url": url,
        "ideia": ideia,
        "total": int(total or 10),
        "cortes": [],
        "estado": "montando",
        "criado_em": _agora(),
    }
    itens.append(lote)
    _gravar(itens)
    return lote


def fechar(lote_id: str, cortes: list[dict]) -> dict | None:
    """O motor entregou os cortes: o lote está fechado e vai para a reserva.

    Cada corte guarda o vídeo e a legenda: o agendamento não precisa recalcular nada.
    """
    itens = _ler()
    for lote in itens:
        if lote.get("id") == lote_id:
            lote["cortes"] = [c for c in cortes if c and c.get("video")]
            lote["estado"] = "fechada" if lote["cortes"] else "encerrada"
            lote["fechado_em"] = _agora()
            _gravar(itens)
            return lote
    return None


def marcar(lote_id: str, estado: str) -> dict | None:
    if estado not in ESTADOS:
        raise ValueError(f"estado desconhecido: {estado}")
    itens = _ler()
    for lote in itens:
        if lote.get("id") == lote_id:
            lote["estado"] = estado
            lote["mudou_em"] = _agora()
            _gravar(itens)
            return lote
    return None


def da_serie(serie: str) -> list[dict]:
    return [l for l in _ler() if l.get("serie") == serie]


def no_ar(serie: str) -> dict | None:
    for lote in da_serie(serie):
        if lote.get("estado") == "no_ar":
            return lote
    return None


def reserva(serie: str = "") -> list[dict]:
    return [l for l in _ler() if l.get("estado") == "fechada" and (not serie or l.get("serie") == serie)]


def puxar(serie: str, publicados: set[str] | None = None) -> dict | None:
    """Faz a esteira andar: encerra o lote que acabou e põe o próximo fechado no ar.

    Quem agenda os episódios é o `posts`; aqui só se decide qual série está na vez.
    """
    publicados = publicados or set()
    atual = no_ar(serie)
    if atual and atual.get("cortes") and all(str(c.get("video")) in publicados for c in atual["cortes"]):
        marcar(atual["id"], "encerrada")
        atual = None
    if atual:
        return atual
    proximos = sorted(reserva(serie), key=lambda l: str(l.get("criado_em") or ""))
    if not proximos:
        return None
    return marcar(proximos[0]["id"], "no_ar")


def resumo() -> dict:
    """O que o painel mostra: no ar, reserva e quantos episódios faltam."""
    itens = _ler()
    por_serie: dict[str, dict] = {}
    for lote in itens:
        serie = str(lote.get("serie") or "")
        conta = por_serie.setdefault(
            serie, {"serie": serie, "no_ar": 0, "no_ar_total": 0, "reserva": 0, "reserva_episodios": 0, "montando": 0}
        )
        if lote.get("estado") == "no_ar":
            conta["no_ar"] += 1
            conta["no_ar_total"] += len(lote.get("cortes") or [])
        elif lote.get("estado") == "fechada":
            conta["reserva"] += 1
            conta["reserva_episodios"] += len(lote.get("cortes") or [])
        elif lote.get("estado") == "montando":
            conta["montando"] += 1
    return {
        "por_serie": list(por_serie.values()),
        "reserva_total": sum(c["reserva"] for c in por_serie.values()),
        "montando": sum(c["montando"] for c in por_serie.values()),
    }
