"""Rodízio dos horários: cada hora tem a sua série até a temporada acabar.

Quando os episódios de uma série terminam, o mesmo horário recebe a próxima da
fila e o público não vê buraco na grade.
"""

import series
import temporada

FILA = {
    "02:00": ["cinema", "brasil"],
    "07:00": ["questao", "social"],
    "09:00": ["brasil", "guerra"],
    "11:00": ["guerra", "cinema"],
    "12:00": ["questao", "social"],
    "14:00": ["social", "questao"],
    "16:00": ["reversa"],
    "18:00": ["replica", "reversa"],
    "20:00": ["cinema", "brasil"],
    "22:00": ["brasil", "guerra"],
    "00:00": ["guerra", "cinema"],
}

TEMPORADAS = {"cinema": 5, "brasil": 5, "guerra": 15}


def _no_ar(nome: str) -> bool:
    return bool(temporada.total(nome)) and not temporada.acabou(nome)


def _disponivel(nome: str) -> bool:
    """Nunca começou ou já terminou: pode assumir um horário."""
    return not temporada.total(nome) or temporada.acabou(nome)


def da_vez(horario: str) -> str | None:
    """Série que ocupa o horário agora: a primeira que está no ar."""
    for nome in FILA.get(horario, []):
        if _no_ar(nome):
            return nome
    return None


def proxima(serie: str) -> str | None:
    horario = series.dados(serie)["horario"]
    fila = FILA.get(horario, [])
    if serie not in fila:
        return None
    for candidata in fila[fila.index(serie) + 1 :]:
        if _disponivel(candidata):
            return candidata
    return None


def assumir(serie: str) -> str | None:
    """Temporada acabou: a próxima da fila assume o horário; sem fila, a mesma série
    volta com temporada nova, e o horário nunca fica vazio."""
    nova = proxima(serie) or serie
    ja_contados = max(temporada.proximo_episodio(nova) - 1, 0)
    temporada.definir_total(nova, ja_contados + TEMPORADAS.get(nova, 5))
    return nova
