"""As duas caixas de material, separadas por série.

Quando o cron acorda o bicho, ele não sai baixando: primeiro olha a caixa
do dono, na pasta da série dona daquele horário. Se o dono colocou vídeo
lá, é esse que entra — a prioridade é sempre dele. Só com a pasta do dono
vazia é que a produção vai para a caixa dos baixados (catálogo, filme ou
vídeo de fora) ou fabrica o episódio do jeito normal.
"""

import entrada
import posts
import series

DONO = "caixa-do-dono"
BAIXADOS = "caixa-dos-baixados"


def pasta(caixa: str, serie: str) -> str:
    """A pasta da série dentro da caixa: cada série separada, pelo horário dela."""
    return f"{caixa}/{(serie or 'geral').strip().lower()}"


def pastas() -> list[dict]:
    """Todas as pastas da caixa do dono, uma por série, com o horário de cada uma."""
    nomes = list(series.ORDEM) + ["comercial"]
    # a hora vem da grade; sem grade fechada, a hora fixa da própria série
    return [
        {"serie": nome, "hora": posts._hora_da_serie(nome), "pasta": pasta(DONO, nome)}
        for nome in nomes
    ]


def _do_dono(item: dict) -> bool:
    return item.get("caixa") == DONO or bool(item.get("numero"))


def da_serie(serie: str, caixa: str = DONO) -> list[dict]:
    """O que tem na pasta da série, na ordem em que chegou."""
    itens = [
        item
        for item in entrada.todas()
        if str(item.get("serie") or "") == serie
        and (_do_dono(item) if caixa == DONO else not _do_dono(item))
        and item.get("situacao") in ("na fila", "cortado")
    ]
    return sorted(itens, key=lambda i: str(i.get("criado_em") or ""))


def bloco_pronto(serie: str) -> tuple[dict, dict] | None:
    """Bloco já cortado e ainda não usado da caixa do dono, se tiver."""
    for item in da_serie(serie):
        for corte in item.get("cortes") or []:
            if not corte.get("usado"):
                return item, corte
    return None


def aguardando_corte(serie: str) -> dict | None:
    """Vídeo do dono ainda bruto na pasta da série: a vaga é dele, não baixa outro."""
    for item in da_serie(serie):
        if item.get("situacao") == "na fila" and not item.get("cortes"):
            return item
    return None


def tem_do_dono(serie: str) -> bool:
    return bloco_pronto(serie) is not None or aguardando_corte(serie) is not None
