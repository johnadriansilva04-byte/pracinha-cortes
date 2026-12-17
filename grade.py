"""A grade do dia: cinco publicações, nem uma a mais.

O Instagram não aguenta mais do que isso sem perder alcance. A divisão é fixa:

    09:00  série de tema (abre o fio)
    12:00  intervalo comercial
    15:00  série de tema
    18:00  série de tema
    21:00  O Estudo de Caso da Eugenia — fica dez horas no ar e fecha o dia

Os três horários de tema são rotativos: entram as séries que estão no ar, na
ordem que o público pediu nos comentários. Quando uma temporada acaba, a
seguinte da fila assume o horário sem deixar buraco.
"""

import asyncio
import os
from datetime import date, datetime, time, timedelta

HORARIOS = ("09:00", "12:00", "15:00", "18:00", "00:00")
COMERCIAL = "12:00"
ESTUDO = "00:00"
POSTS_POR_DIA = len(HORARIOS)
ROTATIVAS = 3


def _agora() -> datetime:
    from zoneinfo import ZoneInfo

    return datetime.now(ZoneInfo("America/Sao_Paulo"))


def _dia(dia: date | None = None) -> date:
    hoje = dia or _agora().date()
    return hoje.date() if isinstance(hoje, datetime) else hoje


def _no_ar(nome: str) -> bool:
    """Série que já começou e ainda não terminou a temporada."""
    try:
        import temporada

        return bool(temporada.total(nome)) and not temporada.acabou(nome)
    except Exception:
        return False


def _votos() -> dict[str, int]:
    try:
        import votos

        return {linha["serie"]: int(linha.get("votos") or 0) for linha in votos.placar()}
    except Exception:
        return {}


def series_do_dia(dia: date | None = None) -> list[str]:
    """As três séries que ocupam os horários de tema hoje."""
    import series

    try:
        import eugenia

        estudo = eugenia.SERIE
    except Exception:
        estudo = "eugenia"
    pool = [nome for nome in series.ORDEM if nome != estudo]
    votos = _votos()

    def peso(nome: str) -> tuple[int, int]:
        return (-votos.get(nome, 0), pool.index(nome))

    no_ar = sorted([nome for nome in pool if _no_ar(nome)], key=peso)
    if len(no_ar) < ROTATIVAS:
        fora = sorted([nome for nome in pool if nome not in no_ar], key=peso)
        no_ar += fora[: ROTATIVAS - len(no_ar)]
    return no_ar[:ROTATIVAS]


def do_dia(dia: date | None = None) -> list[dict]:
    """As cinco publicações, na ordem do relógio, com quem ocupa cada horário."""
    import series

    try:
        import eugenia

        estudo = eugenia.SERIE
    except Exception:
        estudo = "eugenia"
    rotativas = series_do_dia(dia)
    ocupantes = [rotativas[0], "comercial", rotativas[1], rotativas[2], estudo]
    itens = []
    for hora, serie in zip(HORARIOS, ocupantes):
        ficha = series.dados(serie) if serie not in ("comercial",) else {"kicker": "INTERVALO COMERCIAL"}
        itens.append({"hora": hora, "serie": serie, "kicker": ficha.get("kicker", "")})
    return itens


def _alvo(dia: date, hora: str) -> datetime:
    h, m = (int(parte) for parte in hora.split(":"))
    return datetime.combine(dia, time(h, m), tzinfo=_agora().tzinfo)


def arrumar(dias: int = 7) -> dict:
    """Cada episódio no horário fixo da sua série, um por dia, sem perder nada.

    A série manda no relógio: cinema às 02:00, guerra às 11:00, comercial às 12:00.
    O que a grade decide é o dia, nunca o horário.
    """
    import posts

    agora = _agora()
    limite = agora + timedelta(days=dias)
    pendentes = sorted(posts.fila(), key=lambda i: (i.get("quando") or "", i.get("criado_em") or ""))
    usados: set[str] = set()
    dias_da_serie: dict[str, set[str]] = {}
    movidos = 0
    sobrando = 0

    for item in pendentes:
        serie = str(item.get("serie") or "")
        chave = posts._sem_espaco(serie)
        quando = str(item.get("quando") or "")
        hora = posts._hora_da_serie(serie)
        no_lugar = (
            quando
            and (not hora or quando[11:16] == hora)
            and quando not in usados
            and quando[:10] not in dias_da_serie.get(chave, set())
        )
        if not no_lugar:
            novo = posts.proximo_horario_livre(
                serie=serie, reservados=usados, dias_tomados=dias_da_serie.get(chave, set())
            )
            instante = posts._instante(novo or "", agora.tzinfo)
            if novo and instante and instante <= limite:
                posts._atualizar(item["id"], quando=novo)
                quando = novo
                movidos += 1
            else:
                sobrando += 1
        if quando:
            usados.add(quando)
            dias_da_serie.setdefault(chave, set()).add(quando[:10])

    return {"ok": True, "movidos": movidos, "sobrando": sobrando}


def buracos(dias: int = 7) -> list[str]:
    """Dia e hora que vão sair vazios se ninguém gerar post até lá."""
    import posts

    agora = _agora()
    ocupados = {(i.get("quando") or "")[:16] for i in posts.fila()}
    faltando = []
    for passo in range(dias):
        dia = (agora + timedelta(days=passo)).date()
        for hora in HORARIOS:
            instante = _alvo(dia, hora)
            if instante <= agora:
                continue
            if instante.isoformat(timespec="seconds")[:16] not in ocupados:
                faltando.append(f"{dia.isoformat()} {hora}")
    return faltando


def confere() -> list[str]:
    """O que está fora do combinado: mais de cinco posts, horário repetido, série repetida."""
    itens = do_dia()
    problemas = []
    if len(itens) != POSTS_POR_DIA:
        problemas.append(f"a grade tem {len(itens)} publicações, e o combinado é {POSTS_POR_DIA}")
    horas = [i["hora"] for i in itens]
    if len(set(horas)) != len(horas):
        problemas.append("tem horário repetido na grade")
    de_tema = [i["serie"] for i in itens if i["serie"] not in ("comercial",)]
    if len(set(de_tema)) != len(de_tema):
        problemas.append("a mesma série ocupa dois horários no mesmo dia")
    if os.environ.get("GRADE_TRAVADA", "").strip() == "1":
        problemas.append("grade travada à mão: o sistema não monta sozinho")
    return problemas


def resumo(dia: date | None = None) -> str:
    linhas = [f"{i['hora']} · {i['kicker']}" for i in do_dia(dia)]
    return "\n".join(linhas)
