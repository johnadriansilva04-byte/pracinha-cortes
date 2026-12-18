"""A esteira de produção: 25 publicações prontas na grade, com folga para a máquina.

A grade tem oito horários por dia e cada série ocupa sempre o seu horário.
A esteira mantém as próximas 25 vagas da grade preenchidas — uns três dias de
publicação — divididas entre as séries donas de cada horário. Quando a fila
cai para um dia de reserva (oito publicações), ela entra em reposição e
produz um episódio por vez, com folga entre produções, até voltar a 25.
"""

import asyncio
import os
import time
from datetime import datetime, time as hora_do_dia, timedelta

import cofre
import grade
import posts

TETO = int(os.environ.get("ESTOQUE_TOTAL", "25"))
REPOR_EM = int(os.environ.get("ESTOQUE_MINIMO", "8"))
FOLGA = int(os.environ.get("ESTEIRA_FOLGA_MIN", "12")) * 60

COFRE, OBJETO = "docs", "esteira.json"


def _e_video(item: dict) -> bool:
    endereco = (item.get("imagem") or "").split("?")[0].lower()
    return endereco.endswith((".mp4", ".mov", ".m4v"))


def proximos_slots(quantidade: int | None = None, agora: datetime | None = None) -> list[dict]:
    """As próximas vagas da grade, cada uma com a série dona do horário.

    A distribuição das 25 publicações sai daqui: três dias completos de grade
    e a primeira vaga do quarto dia, cada série no seu horário fixo.
    """
    quantidade = TETO if quantidade is None else quantidade
    agora = agora or posts._agora()
    slots: list[dict] = []
    dia = agora.date()
    # a grade lista a madrugada no fim do arco do dia; aqui a ordem é a do
    # relógio, para as 25 serem mesmo as próximas 25 a ir ao ar
    while len(slots) < quantidade + len(grade.HORARIOS):
        for item in grade.do_dia(dia):
            h, m = (int(parte) for parte in item["hora"].split(":"))
            instante = datetime.combine(dia, hora_do_dia(h, m), tzinfo=agora.tzinfo)
            if instante <= agora:
                continue
            slots.append(
                {
                    "quando": instante.isoformat(timespec="seconds"),
                    "hora": item["hora"],
                    "serie": item["serie"],
                }
            )
        dia += timedelta(days=1)
    slots.sort(key=lambda slot: slot["quando"])
    return slots[:quantidade]


def _ocupacao() -> dict[str, dict]:
    """Vaga da grade já preenchida, pela chave dia+hora."""
    ocupadas: dict[str, dict] = {}
    for item in posts.fila():
        quando = str(item.get("quando") or "")
        if len(quando) >= 16:
            ocupadas[quando[:16]] = item
    return ocupadas


def prontos(serie: str = "") -> list[dict]:
    """Publicações já na fila ocupando as próximas vagas da grade."""
    ocupadas = _ocupacao()
    itens = []
    for slot in proximos_slots():
        item = ocupadas.get(slot["quando"][:16])
        if item and str(item.get("serie") or "") == slot["serie"]:
            itens.append(item)
    if serie:
        itens = [i for i in itens if i.get("serie") == serie]
    return itens


def faltantes() -> list[dict]:
    """Vagas das próximas 25 ainda vazias, na ordem em que vão ao ar."""
    ocupadas = _ocupacao()
    return [
        slot
        for slot in proximos_slots()
        if slot["quando"][:16] not in ocupadas
    ]


def alvo(serie: str = "") -> int:
    """Quantas das 25 vagas são da série (pelo horário fixo dela)."""
    if not serie:
        return TETO
    return sum(1 for slot in proximos_slots() if slot["serie"] == serie)


def _series_de_video() -> list[str]:
    import series

    return [nome for nome in series.ORDEM if series.dados(nome).get("video")]


def nivel(serie: str = "") -> dict:
    quantidade = len(prontos(serie))
    teto = alvo(serie)
    if quantidade >= teto:
        estado = "cheio"
    elif quantidade >= max(1, teto // 2):
        estado = "medio"
    elif quantidade:
        estado = "baixo"
    else:
        estado = "vazio"
    proximo = posts.proximo() or {}
    return {
        "serie": serie,
        "prontos": quantidade,
        "alvo": teto,
        "faltam": max(0, teto - quantidade),
        "estado": estado,
        "proximo": {
            "quando": str(proximo.get("quando") or ""),
            "serie": str(proximo.get("serie") or ""),
            "video": str(proximo.get("imagem") or ""),
        },
    }


def _marca() -> dict:
    dados = cofre.ler(COFRE, OBJETO, dict, padrao={})
    return dados if isinstance(dados, dict) else {}


def _gravar_marca(dados: dict) -> None:
    try:
        cofre.gravar(COFRE, OBJETO, dados)
    except Exception:
        pass


def _repondo(total: int | None = None) -> bool:
    """Histerese da esteira: só repõe quando cai para um dia de reserva.

    Sem isso ela produziria a cada publicação que sai. Com isso, o lote de
    reposição acontece de três em três dias: caiu para oito, fabrica até 25
    e depois descansa enquanto a grade anda.
    """
    if total is None:
        total = len(prontos())
    dados = _marca()
    if total <= REPOR_EM:
        novo = True
    elif total >= TETO:
        novo = False
    else:
        novo = bool(dados.get("repondo", True))
    if dados.get("repondo") is not novo:
        dados["repondo"] = novo
        _gravar_marca(dados)
    return novo


def precisa_repor(serie: str = "") -> bool:
    if serie:
        return any(slot["serie"] == serie for slot in faltantes())
    return _repondo()


def _quando() -> float:
    try:
        return float(_marca().get("ultimo") or 0)
    except Exception:
        return 0.0


def esfriou(serie: str = "") -> bool:
    """A última produção já tem folga suficiente para a máquina respirar.

    A folga é da máquina, não da série: o motor e o modelo são os mesmos para todas.
    """
    return time.time() - _quando() >= FOLGA


def _anotar(serie: str, repondo: bool | None = None) -> None:
    dados = _marca()
    agora = str(time.time())
    dados["ultimo"] = agora
    dados[serie] = agora
    if repondo is not None:
        dados["repondo"] = repondo
    _gravar_marca(dados)


def _aberta(serie: str) -> bool:
    """Temporada que acabou não fecha o horário: abre temporada nova no mesmo slot.

    A Voz das Máquinas é eterna e só zera o total. As demais séries passam
    pelo rodízio em `questao.do_dia`, que abre a próxima temporada — com tema
    novo — sem deixar a vaga vazia.
    """
    import series
    import temporada

    if series.dados(serie).get("eterna") and temporada.acabou(serie):
        try:
            temporada.definir_total(serie, 0)
        except Exception:
            pass
    return True


def _candidatas() -> list[str]:
    """Séries com vaga vazia nas próximas 25, na ordem da primeira vaga."""
    vistas: list[str] = []
    for slot in faltantes():
        if slot["serie"] not in vistas:
            vistas.append(slot["serie"])
    return vistas


def proxima_serie() -> str:
    candidatas = _candidatas()
    return candidatas[0] if candidatas else ""


def _cofre_cheio() -> bool:
    """O Supabase free tem teto: sem folga no cofre, a esteira espera publicar."""
    try:
        import nuvem

        resumo = nuvem.resumo()
        return float(resumo.get("uso_mb") or 0) >= nuvem.LIMITE_MB * nuvem.FOLGA
    except Exception:
        return False


async def _produzir(slot: dict) -> dict | None:
    serie, hora, quando = slot["serie"], slot["hora"], slot["quando"]
    import entrada

    do_dono = entrada.usar_na_vaga(serie, quando)
    if do_dono is not None:
        return do_dono
    if serie == "comercial":
        import comercial

        return await comercial.do_comercial(hora, quando=quando)
    if serie == "eugenia":
        import eugenia

        return await asyncio.to_thread(eugenia.publicar_slot, hora, quando)
    import questao

    return await questao.do_dia(serie=serie, hora=hora, quando=quando)


async def puxar() -> dict:
    """Produz no máximo um episódio por chamada, se a esteira estiver repondo."""
    import questao

    if not esfriou():
        return {"ok": True, "produzidos": 0, "motivo": "folga da esteira"}
    total = len(prontos())
    if not _repondo(total):
        return {
            "ok": True,
            "produzidos": 0,
            "motivo": f"estoque com {total}/{TETO}: reposição só ao cair para {REPOR_EM}",
        }
    vagas = faltantes()
    if not vagas:
        return {"ok": True, "produzidos": 0, "motivo": "nenhuma vaga vazia nas próximas publicações"}
    if _cofre_cheio():
        return {"ok": True, "produzidos": 0, "motivo": "cofre do Supabase sem folga"}
    if getattr(questao, "em_espera", None) and questao.em_espera():
        return {"ok": True, "produzidos": 0, "motivo": "cota do modelo estourada"}
    forja = getattr(questao, "_UM_POR_VEZ", None)
    if forja is not None and forja.locked():
        return {"ok": True, "produzidos": 0, "motivo": "já tem episódio na forja"}
    for slot in vagas:
        serie = slot["serie"]
        _aberta(serie)
        try:
            pronto = await _produzir(slot)
        except Exception as exc:
            print(f"[esteira] {serie} não saiu: {exc}", flush=True)
            continue
        if not pronto:
            continue
        _anotar(serie, repondo=len(prontos()) < TETO)
        return {
            "ok": True,
            "produzidos": 1,
            "serie": serie,
            "hora": slot["hora"],
            "quando": slot["quando"],
            "nivel": nivel(),
        }
    return {"ok": True, "produzidos": 0, "motivo": "nenhuma vaga vazia nas próximas publicações"}


def producao_do_dia() -> int:
    """Quantos episódios a esteira já produziu hoje (para o painel)."""
    hoje = datetime.now().strftime("%Y-%m-%d")
    total = 0
    for nome, valor in _marca().items():
        if nome in {"ultimo", "repondo"}:
            continue
        try:
            if datetime.fromtimestamp(float(valor)).strftime("%Y-%m-%d") == hoje:
                total += 1
        except Exception:
            continue
    return total
