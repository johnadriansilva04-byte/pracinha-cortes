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

HORARIOS = ("09:00", "12:00", "15:00", "18:00", "21:00")
COMERCIAL = "12:00"
ESTUDO = "21:00"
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
    """Põe a fila nos cinco horários fixos: um post por slot, nada perdido.

    O top das 02:30 fica onde está (é abertura de temporada, fora da grade).
    Todo o resto é recolocado em ordem de chegada, respeitando a série do slot.
    """
    import posts

    agora = _agora()
    vagas: list[tuple[datetime, str]] = []
    for passo in range(dias + 3):
        dia = (agora + timedelta(days=passo)).date()
        for hora, serie in zip(HORARIOS, (i["serie"] for i in do_dia(dia))):
            instante = _alvo(dia, hora)
            if instante > agora:
                vagas.append((instante, serie))

    pendentes = sorted(posts.fila(), key=lambda i: (i.get("criado_em") or "", i.get("quando") or ""))
    intocaveis = [i for i in pendentes if (i.get("quando") or "")[11:16] == "02:30"]
    fila = [i for i in pendentes if i not in intocaveis]

    movidos = 0
    for vaga in vagas:
        if not fila:
            break
        escolhido = next((i for i in fila if (i.get("serie") or "") == vaga[1]), fila[0])
        fila.remove(escolhido)
        quando = vaga[0].isoformat(timespec="seconds")
        if escolhido.get("quando") != quando:
            posts._atualizar(escolhido["id"], quando=quando)
            movidos += 1

    return {
        "movidos": movidos,
        "intocados": len(intocaveis),
        "sobrando": len(fila),
        "slots": len(vagas),
    }


def _estudo() -> str:
    try:
        import eugenia

        return eugenia.SERIE
    except Exception:
        return "eugenia"


def _serie_do_slot(dia: date, hora: str) -> str:
    for item in do_dia(dia):
        if item["hora"] == hora:
            return item["serie"]
    return ""


async def completar(dias: int = 2, limite: int = 6) -> dict:
    """Enche os buracos da grade antes da hora: o slot não pode chegar vazio.

    Quem não tem episódio passa o horário para a próxima série da fila (rodízio),
    então nenhum slot fica órfão. O Estudo de Caso fica de fora: ele sai no relógio.
    """
    import comercial
    import posts
    import questao
    import rodizio

    feitos, falhas, pulados = [], [], []
    for alvo in buracos(dias)[:limite]:
        dia_txt, hora = alvo.split()
        serie = _serie_do_slot(date.fromisoformat(dia_txt), hora)
        quando = _alvo(date.fromisoformat(dia_txt), hora).isoformat(timespec="seconds")
        if not serie:
            continue
        if serie == _estudo():
            pulados.append(f"{alvo} {serie}")
            continue
        try:
            if serie == "comercial":
                item = await asyncio.to_thread(comercial.do_comercial, hora, quando)
            elif serie in ("cinema", "brasil", "guerra"):
                item = await questao.do_dia_cinema(serie, quando=quando, hora=hora)
            else:
                item = await questao.gerar_e_agendar(quando=quando, serie=serie, hora=hora)
        except Exception as exc:
            falhas.append(f"{alvo} {serie}: {exc}")
            item = None
        if item is None and serie != "comercial":
            # arquivo sem episódio não deixa o horário vazio: a próxima da fila assume
            nova = rodizio.assumir(serie) or serie
            try:
                item = await questao.gerar_e_agendar(quando=quando, serie=nova, hora=hora)
                serie = nova
            except Exception as exc:
                falhas.append(f"{alvo} {nova}: {exc}")
                item = None
        if item:
            feitos.append(f"{alvo} {serie}")
        else:
            falhas.append(f"{alvo} {serie}: sem episódio")
    return {"feitos": feitos, "falhas": falhas, "pulados": pulados, "faltando": len(buracos(dias))}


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
