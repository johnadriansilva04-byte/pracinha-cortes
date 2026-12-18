"""A grade do dia: oito publicações, cada série no seu horário.

O relógio é fixo e o público já sabe:

    07:00  série de tema (abre o dia)
    09:00  série de tema
    12:00  intervalo comercial
    15:00  série de tema
    18:00  série de tema
    21:00  A Voz das Máquinas
    00:00  O Estudo de Caso da Eugenia
    02:00  série de tema (madrugada)

São mais séries de tema do que horários: quem ocupa cada vaga é a votação dos
comentários. O dono do horário não muda: quando a temporada de dez episódios
acaba, a mesma série abre temporada nova, com tema novo, no mesmo horário.
"""

import os
from datetime import date, datetime, time, timedelta

import cofre

COFRE, OBJETO = "docs", "grade.json"

HORARIOS = ("07:00", "09:00", "12:00", "15:00", "18:00", "21:00", "00:00", "02:00")
COMERCIAL = "12:00"
MAQUINAS = "21:00"
ESTUDO = "00:00"
ROTATIVOS = ("07:00", "09:00", "15:00", "18:00", "02:00")
ROTATIVAS = len(ROTATIVOS)
POSTS_POR_DIA = len(HORARIOS)

_MAPA: dict[str, str] | None = None


def _agora() -> datetime:
    from zoneinfo import ZoneInfo

    return datetime.now(ZoneInfo("America/Sao_Paulo"))


def _dia(dia: date | None = None) -> date:
    hoje = dia or _agora().date()
    return hoje.date() if isinstance(hoje, datetime) else hoje


def _chave(nome: str) -> str:
    return " ".join((nome or "").split()).lower()


def _estudo() -> str:
    try:
        import eugenia

        return eugenia.SERIE
    except Exception:
        return "eugenia"


def serie_do_estudo() -> str:
    return _estudo()


def _mapa() -> dict[str, str]:
    global _MAPA
    if _MAPA is None:
        dados = cofre.ler(COFRE, OBJETO, dict, padrao={})
        _MAPA = {str(hora): str(nome) for hora, nome in (dados.get("slots") or {}).items()}
    return _MAPA


def _guardar(mapa: dict[str, str]) -> None:
    global _MAPA
    _MAPA = dict(mapa)
    cofre.gravar(COFRE, OBJETO, {"slots": dict(mapa)})


def hora_da_serie(serie: str) -> str:
    """O horário em que a série está de verdade, não o que ela prefere."""
    alvo = _chave(serie)
    if not alvo:
        return ""
    if alvo == _chave(_estudo()):
        return ESTUDO
    if alvo in {"comercial", "intervalo", "comercial 1"}:
        return COMERCIAL
    for hora, nome in _mapa().items():
        if hora in ROTATIVOS and _chave(nome) == alvo:
            return hora
    return ""


def _no_ar(nome: str) -> bool:
    try:
        import temporada

        return bool(temporada.total(nome)) and not temporada.acabou(nome)
    except Exception:
        return False


def _acabou(nome: str) -> bool:
    try:
        import temporada

        return bool(temporada.total(nome)) and bool(temporada.acabou(nome))
    except Exception:
        return False


def _votos() -> dict[str, int]:
    try:
        import votos

        return {linha["serie"]: int(linha.get("votos") or 0) for linha in votos.placar()}
    except Exception:
        return {}


def _fila() -> list[str]:
    """Quem entra primeiro numa vaga: quem está no ar, depois a mais votada.

    Temporada encerrada não entra numa vaga nova: ela só volta a disputar
    horário depois que `rodizio.assumir` abre a temporada nova dela. Quem já
    tem horário não perde a vaga ao fechar a temporada.
    """
    import series

    estudo = _estudo()
    pool = [nome for nome in series.ORDEM if nome != estudo and not _acabou(nome)]
    votos = _votos()
    return sorted(pool, key=lambda nome: (0 if _no_ar(nome) else 1, -votos.get(nome, 0), pool.index(nome)))


def _preferida(nome: str) -> str:
    try:
        import series

        return series.horario_de(nome)
    except Exception:
        return ""


def atribuir() -> dict[str, str]:
    """Mapa horário → série: mantém quem está no ar e preenche vaga com a fila.

    Vaga aberta vai primeiro para quem já tem aquele horário como preferido
    (cinema às 15h, brasil às 7h...) e só depois para a mais votada.
    """
    mapa = {hora: nome for hora, nome in _mapa().items() if hora in ROTATIVOS}
    for hora, nome in list(mapa.items()):
        # temporada acabada não perde o horário: a esteira abre a próxima
        # temporada da mesma série, com tema novo, na mesma vaga
        if nome == _estudo():
            mapa.pop(hora)
    ocupadas = set(mapa.values())
    livres = [hora for hora in ROTATIVOS if hora not in mapa]
    fila = [nome for nome in _fila() if nome not in ocupadas]
    for hora in list(livres):
        for nome in fila:
            if _preferida(nome) == hora:
                mapa[hora] = nome
                ocupadas.add(nome)
                livres.remove(hora)
                break
    for hora, nome in zip(livres, [n for n in fila if n not in ocupadas]):
        mapa[hora] = nome
    if mapa != _mapa():
        _guardar(mapa)
    return mapa


def series_do_dia(dia: date | None = None) -> list[str]:
    """As quatro séries de tema, na ordem dos horários."""
    mapa = atribuir()
    return [mapa[hora] for hora in ROTATIVOS if hora in mapa]


def do_dia(dia: date | None = None) -> list[dict]:
    """As oito publicações, na ordem do arco, com quem ocupa cada horário."""
    import series

    mapa = atribuir()
    ocupantes = {hora: mapa.get(hora, "") for hora in ROTATIVOS}
    ocupantes[COMERCIAL] = "comercial"
    ocupantes[MAQUINAS] = "maquinas"
    ocupantes[ESTUDO] = _estudo()
    itens = []
    for hora in HORARIOS:
        serie = ocupantes.get(hora) or ""
        if not serie:
            continue
        ficha = {"kicker": "INTERVALO COMERCIAL"} if serie == "comercial" else series.dados(serie)
        itens.append({"hora": hora, "serie": serie, "kicker": ficha.get("kicker", "")})
    return itens


def _alvo(dia: date, hora: str) -> datetime:
    h, m = (int(parte) for parte in hora.split(":"))
    return datetime.combine(dia, time(h, m), tzinfo=_agora().tzinfo)


def arrumar(dias: int = 30) -> dict:
    """Cada episódio no horário da sua série, um por dia, sem perder nada.

    Quem tem horário fixo entra primeiro e fica com a vaga; série sem vaga ocupa
    o que sobrar da grade. O que já vai sair (duas horas ou menos) não é tocado:
    o dono mandou publicar agora.
    """
    import posts

    agora = _agora()
    limite = agora + timedelta(days=dias)
    pendentes = sorted(
        posts.fila(),
        key=lambda i: (
            0 if posts._hora_da_serie(str(i.get("serie") or "")) else 1,
            i.get("quando") or "",
            i.get("criado_em") or "",
        ),
    )
    usados: set[str] = set()
    dias_da_serie: dict[str, set[str]] = {}
    movidos = 0
    sobrando = 0

    for item in pendentes:
        serie = str(item.get("serie") or "")
        chave = posts._sem_espaco(serie)
        quando = str(item.get("quando") or "")
        instante = posts._instante(quando, agora.tzinfo) if quando else None
        if serie == "emergencia" or (instante and instante <= agora + timedelta(hours=2)):
            if quando:
                usados.add(quando)
                dias_da_serie.setdefault(chave, set()).add(quando[:10])
            continue
        hora = posts._hora_da_serie(serie)
        no_lugar = (
            quando
            and quando[11:16] in HORARIOS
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
    """O que está fora do combinado: mais de seis posts, horário repetido, série repetida."""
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
