"""Rodízio dos horários: cada hora tem a sua série, e o horário não muda.

Quando os dez episódios de uma temporada terminam, a mesma série abre uma
temporada nova, com tema novo, no mesmo horário. O público não vê buraco
na grade nem troca de horário.
"""

import grade
import temporada

EPISODIOS_POR_TEMPORADA = 10
TEMPORADAS = {}  # toda série fecha a temporada em dez episódios


def _disponivel(nome: str) -> bool:
    """Nunca começou ou já terminou: pode assumir um horário."""
    return not temporada.total(nome) or temporada.acabou(nome)


def da_vez(horario: str) -> str | None:
    """Série que ocupa o horário agora."""
    if horario == grade.COMERCIAL:
        return "comercial"
    if horario == grade.ESTUDO:
        return grade.serie_do_estudo()
    return grade.atribuir().get(horario)


def proxima(serie: str) -> str | None:
    """Quem já assumiu a vaga de quem saiu: a grade preenche a vaga pela votação."""
    import series

    hora = grade.hora_da_serie(serie) or series.horario_de(serie)
    if not hora or hora not in grade.ROTATIVOS:
        return None
    nome = grade.atribuir().get(hora)
    return nome if nome and nome != serie else None


def assumir(serie: str) -> str | None:
    """Temporada acabou: a mesma série volta com temporada e tema novos.

    O horário é fixo e não muda de dono por causa do fim da temporada.
    """
    nova = serie
    ja_contados = max(temporada.proximo_episodio(nova) - 1, 0)
    temporada.definir_total(
        nova, ja_contados + TEMPORADAS.get(nova, EPISODIOS_POR_TEMPORADA)
    )
    temporada.marcar_nova_temporada(nova)
    return nova
