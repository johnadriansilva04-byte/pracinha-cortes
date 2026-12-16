"""Agenda do autor: o Pracinha marca a conversa e avisa o doutor no zap.

A reserva é conferida e gravada no mesmo passo, com trava: dois pedidos no mesmo
horário não passam. Sem Supabase (ou sem a tabela criada), cai para arquivo local
com a mesma trava, e o painel avisa que falta rodar o SQL.
"""

import json
import os
import re
import threading
import unicodedata
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx

FUSO = ZoneInfo("America/Sao_Paulo")
TABELA = "pracinha_meetings"
COFRE, OBJETO = "docs", "agenda.json"
LOCAL = Path(os.environ.get("DATA_DIR", str(Path(__file__).parent))) / "reunioes.json"

DIAS = ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo")

PADRAO = {
    "dias": [1, 2, 3],
    "inicio": "12:00",
    "fim": "18:00",
    "preferidos": ["13:00", "14:00"],
    "duracao": 30,
    "intervalo": 60,
    "bloqueios": [],
}

_TRAVA = threading.Lock()
_MEMORIA: dict = {}
_ESTADO: dict = {}


class Conflito(Exception):
    """O horário acabou de ser tomado por outra pessoa."""


def _cfg() -> tuple[str, str]:
    url = (os.environ.get("SUPABASE_URL") or "").strip().rstrip("/")
    chave = (os.environ.get("SUPABASE_KEY") or "").strip()
    return url, chave


def _cab(chave: str, prefer: str = "return=representation") -> dict:
    return {
        "apikey": chave,
        "Authorization": f"Bearer {chave}",
        "Content-Type": "application/json",
        "Prefer": prefer,
    }


def tabela_pronta() -> bool:
    url, chave = _cfg()
    if not url:
        return False
    try:
        resposta = httpx.get(f"{url}/rest/v1/{TABELA}?select=id&limit=1", headers=_cab(chave), timeout=10)
        return resposta.status_code < 300
    except Exception:
        return False


def _ler_config() -> dict:
    url, chave = _cfg()
    if url:
        try:
            resposta = httpx.get(
                f"{url}/storage/v1/object/{COFRE}/{OBJETO}",
                headers={"apikey": chave, "Authorization": f"Bearer {chave}"},
                params={"t": uuid.uuid4().hex},
                timeout=15,
            )
            if resposta.status_code == 200:
                dados = resposta.json()
                if isinstance(dados, dict):
                    _MEMORIA.clear()
                    _MEMORIA.update(dados)
        except Exception:
            pass
    return {**PADRAO, **(_MEMORIA or {})}


def config() -> dict:
    dados = _ler_config()
    return {
        "dias": list(dados.get("dias") or PADRAO["dias"]),
        "inicio": dados.get("inicio") or PADRAO["inicio"],
        "fim": dados.get("fim") or PADRAO["fim"],
        "preferidos": list(dados.get("preferidos") or PADRAO["preferidos"]),
        "duracao": int(dados.get("duracao") or PADRAO["duracao"]),
        "intervalo": int(dados.get("intervalo") or PADRAO["intervalo"]),
        "bloqueios": list(dados.get("bloqueios") or []),
    }


def salvar_config(nova: dict) -> dict:
    dados = {**config(), **{k: v for k, v in nova.items() if v is not None}}
    _MEMORIA.clear()
    _MEMORIA.update(dados)
    url, chave = _cfg()
    if url:
        try:
            httpx.post(
                f"{url}/storage/v1/object/{COFRE}/{OBJETO}",
                headers={**_cab(chave), "x-upsert": "true"},
                content=json.dumps(dados, ensure_ascii=False).encode(),
                timeout=15,
            )
        except Exception:
            pass
    return dados


def bloquear(dia: str, motivo: str = "") -> dict:
    dados = config()
    bloqueios = [b for b in dados["bloqueios"] if b.get("dia") != dia]
    bloqueios.append({"dia": dia, "motivo": (motivo or "")[:120]})
    return salvar_config({"bloqueios": bloqueios})


def desbloquear(dia: str) -> dict:
    dados = config()
    return salvar_config({"bloqueios": [b for b in dados["bloqueios"] if b.get("dia") != dia]})


def _minutos(hora: str) -> int:
    h, m = (hora or "0:0").split(":")[:2]
    return int(h) * 60 + int(m)


def _hora(minutos: int) -> str:
    return f"{minutos // 60:02d}:{minutos % 60:02d}"


def _grade(conf: dict) -> list[str]:
    passo = max(int(conf["duracao"]) + int(conf["intervalo"]), 10)
    inicio, fim = _minutos(conf["inicio"]), _minutos(conf["fim"])
    horarios = [_hora(m) for m in range(inicio, fim, passo)]
    for preferido in conf["preferidos"]:
        if inicio <= _minutos(preferido) < fim and preferido not in horarios:
            horarios.append(preferido)
    return sorted(horarios, key=_minutos)


def dia_util(dia: date) -> bool:
    conf = config()
    if dia.weekday() not in conf["dias"]:
        return False
    return dia.isoformat() not in {b.get("dia") for b in conf["bloqueios"]}


def horarios_do_dia(dia: date) -> list[str]:
    return _grade(config()) if dia_util(dia) else []


def ocupados(dia: date) -> list[str]:
    tomados = {
        item.get("start_time")
        for item in listar(dia=dia.isoformat())
        if item.get("status") in ("pending", "confirmed")
    }
    return sorted({h for h in tomados if h}, key=_minutos)


def livres(dia: date) -> list[str]:
    tomados = set(ocupados(dia))
    return [h for h in horarios_do_dia(dia) if h not in tomados]


def proximos_livres(quantos: int = 3, a_partir: date | None = None) -> list[dict]:
    """Horários livres mais próximos, com os preferidos na frente no mesmo dia."""
    agora = datetime.now(FUSO)
    hoje = a_partir or agora.date()
    conf = config()
    achados: list[dict] = []
    for adianta in range(0, 45):
        dia = hoje + timedelta(days=adianta)
        if not dia_util(dia):
            continue
        livres_dia = livres(dia)
        preferidos = [h for h in livres_dia if h in conf["preferidos"]]
        outros = [h for h in livres_dia if h not in conf["preferidos"]]
        for hora in preferidos + outros:
            if dia == hoje and _minutos(hora) <= agora.hour * 60 + agora.minute + 60:
                continue
            achados.append({"dia": dia.isoformat(), "hora": hora, "rotulo": rotulo(dia, hora)})
            if len(achados) >= quantos:
                return achados
    return achados


def rotulo(dia: date | str, hora: str) -> str:
    d = date.fromisoformat(dia) if isinstance(dia, str) else dia
    return f"{DIAS[d.weekday()]}, {d.strftime('%d/%m')}, {hora.replace(':00', 'h')}"


def _ler_local() -> list[dict]:
    if not LOCAL.exists():
        return []
    itens = []
    for linha in LOCAL.read_text(encoding="utf-8").splitlines():
        try:
            itens.append(json.loads(linha))
        except json.JSONDecodeError:
            continue
    return itens


def _gravar_local(itens: list[dict]) -> None:
    LOCAL.write_text(
        "\n".join(json.dumps(i, ensure_ascii=False) for i in itens) + ("\n" if itens else ""), encoding="utf-8"
    )


def listar(dia: str = "", status: str = "") -> list[dict]:
    url, chave = _cfg()
    itens: list[dict] | None = None
    if url:
        filtros = ["select=*", "order=meeting_date.asc,start_time.asc", "limit=500"]
        if dia:
            filtros.append(f"meeting_date=eq.{dia}")
        if status:
            filtros.append(f"status=eq.{status}")
        try:
            resposta = httpx.get(f"{url}/rest/v1/{TABELA}?{'&'.join(filtros)}", headers=_cab(chave), timeout=15)
            if resposta.status_code < 300:
                dados = resposta.json()
                itens = dados if isinstance(dados, list) else None
        except Exception:
            itens = None
    if itens is None:
        itens = [
            i
            for i in _ler_local()
            if (not dia or i.get("meeting_date") == dia) and (not status or i.get("status") == status)
        ]
        itens.sort(key=lambda i: (i.get("meeting_date") or "", i.get("start_time") or ""))
    return itens


def _linha(nome: str, contato: str, assunto: str, dia: date, hora: str, origem: str, telefone: str = "") -> dict:
    conf = config()
    agora = datetime.now(FUSO).isoformat(timespec="seconds")
    return {
        "id": uuid.uuid4().hex[:12],
        "contact_name": nome[:80],
        "contact_identifier": contato[:120],
        "contact_phone": telefone[:40],
        "meeting_subject": (assunto or "Conversa com o autor")[:200],
        "meeting_date": dia.isoformat(),
        "start_time": hora,
        "end_time": _hora(_minutos(hora) + int(conf["duracao"])),
        "timezone": "America/Sao_Paulo",
        "status": "confirmed",
        "source": origem[:30],
        "created_at": agora,
        "updated_at": agora,
    }


def marcar(
    nome: str, contato: str, assunto: str, dia: str, hora: str, origem: str = "instagram", telefone: str = ""
) -> dict:
    """Confere e grava no mesmo passo. Se o horário foi tomado, levanta Conflito."""
    d = date.fromisoformat(dia)
    with _TRAVA:
        if not dia_util(d) or hora not in horarios_do_dia(d):
            raise Conflito("horário fora da agenda")
        if hora in ocupados(d):
            raise Conflito("horário já ocupado")
        linha = _linha(nome, contato, assunto, d, hora, origem, telefone)
        url, chave = _cfg()
        if url and tabela_pronta():
            resposta = httpx.post(f"{url}/rest/v1/{TABELA}", headers=_cab(chave), json=linha, timeout=15)
            if resposta.status_code == 409:
                raise Conflito("horário já ocupado")
            if resposta.status_code >= 300:
                raise RuntimeError(f"banco recusou {resposta.status_code}: {resposta.text[:160]}")
        else:
            itens = _ler_local()
            repetido = any(
                i.get("meeting_date") == dia
                and i.get("start_time") == hora
                and i.get("status") in ("pending", "confirmed")
                for i in itens
            )
            if repetido:
                raise Conflito("horário já ocupado")
            itens.append(linha)
            _gravar_local(itens)
        return linha


def _atualizar(id_: str, campos: dict) -> bool:
    campos = {**campos, "updated_at": datetime.now(FUSO).isoformat(timespec="seconds")}
    url, chave = _cfg()
    if url and tabela_pronta():
        resposta = httpx.patch(
            f"{url}/rest/v1/{TABELA}?id=eq.{id_}", headers=_cab(chave, "return=minimal"), json=campos, timeout=15
        )
        return resposta.status_code < 300
    itens = _ler_local()
    for item in itens:
        if item.get("id") == id_:
            item.update(campos)
    _gravar_local(itens)
    return True


def cancelar(id_: str) -> bool:
    return _atualizar(id_, {"status": "cancelled"})


def alterar(id_: str, dia: str, hora: str) -> dict:
    d = date.fromisoformat(dia)
    with _TRAVA:
        if hora in ocupados(d):
            raise Conflito("horário já ocupado")
        fim = _hora(_minutos(hora) + int(config()["duracao"]))
        if not _atualizar(id_, {"meeting_date": dia, "start_time": hora, "end_time": fim, "notified_at": None}):
            raise RuntimeError("não consegui alterar")
    return {"id": id_, "meeting_date": dia, "start_time": hora}


def texto_do_aviso(r: dict) -> str:
    dia = date.fromisoformat(r["meeting_date"])
    linhas = [
        f"Interessado: {r.get('contact_name')}",
        f"Data: {DIAS[dia.weekday()]}, {dia.strftime('%d/%m/%Y')}",
        f"Horário: {str(r.get('start_time')).replace(':00', 'h')}",
        f"Assunto: {r.get('meeting_subject') or 'conversa com o autor'}",
        f"Origem: {r.get('source') or 'instagram'}",
        f"Contato: {r.get('contact_identifier') or '—'}",
        f"Registro: {r.get('id')}",
    ]
    return "\n".join(linhas)


async def avisar(r: dict) -> bool:
    """Manda no zap já configurado. Uma vez por reunião: marca notified_at ao sair."""
    import alerta

    if r.get("notified_at"):
        return True
    ok = await alerta.mandar("NOVO AGENDAMENTO", texto_do_aviso(r), chave=f"reuniao:{r.get('id')}")
    if ok == alerta.SILENCIADO:
        return False  # não saiu e não pode marcar como avisado
    if ok:
        quando = datetime.now(FUSO).isoformat(timespec="seconds")
        _atualizar(r["id"], {"notified_at": quando})
        r["notified_at"] = quando
    return ok


def sem_aviso() -> list[dict]:
    return [r for r in listar(status="confirmed") if not r.get("notified_at")]


async def avisar_pendentes() -> int:
    enviados = 0
    for r in sem_aviso()[:5]:
        if await avisar(r):
            enviados += 1
    return enviados


PEDIDO = re.compile(
    r"(falar|conversar|conhecer|encontrar|marcar|agendar|reunir|reuni[aã]o|conversa|call)\s*"
    r"(com|de)?\s*(o\s+)?(autor|criador|dono|respons[aá]vel|dr\.?\s*john|doutor|john|ele)\b"
    r"|(marcar|agendar)\s+(uma\s+)?(reuni[aã]o|conversa|call)"
    r"|(quero|queria|gostaria)\s+(de\s+)?(falar|conversar|conhecer)",
    re.I,
)


def quer_reuniao(texto: str) -> bool:
    return bool(PEDIDO.search(texto or ""))


def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", (texto or "").lower()) if unicodedata.category(c) != "Mn")


def _escolher(texto: str, opcoes: list[dict]) -> dict | None:
    """Aceita '1', '13h', 'quarta 13h' ou 'terça'."""
    limpo = _sem_acento(texto)
    numeros = re.findall(r"\b([1-9])\b", limpo)
    if numeros:
        indice = int(numeros[0]) - 1
        if 0 <= indice < len(opcoes):
            return opcoes[indice]
    for hora, minuto in re.findall(r"\b(\d{1,2})\s*(?:h|:)\s*(\d{2})?\b", limpo):
        alvo = f"{int(hora):02d}:{minuto or '00'}"
        for opcao in opcoes:
            if opcao["hora"] == alvo:
                return opcao
    for indice, nome in enumerate(DIAS):
        if _sem_acento(nome) in limpo:
            for opcao in opcoes:
                if date.fromisoformat(opcao["dia"]).weekday() == indice:
                    return opcao
    return None


def _lista(opcoes: list[dict]) -> str:
    return "\n".join(f"{n}. {o['rotulo']}" for n, o in enumerate(opcoes, 1))


def _abertura(conf: dict) -> str:
    dias = ", ".join(DIAS[d] for d in conf["dias"][:3])
    return (
        f"Eu organizo a conversa com o Dr. John, companheiro. Ele atende {dias} "
        f"das {conf['inicio'].replace(':00', 'h')} às {conf['fim'].replace(':00', 'h')}."
    )


def comecar(sender: str, origem: str = "instagram") -> str:
    opcoes = proximos_livres(3)
    if not opcoes:
        return (
            "A agenda do Dr. John está cheia nos próximos dias, companheiro. "
            "Te aviso assim que abrir um horário."
        )
    _ESTADO[sender] = {"passo": "horario", "opcoes": opcoes, "origem": origem}
    return _abertura(config()) + "\n\nTenho estes horários livres:\n" + _lista(opcoes) + "\n\nQual fica melhor pra você?"


def ativo(sender: str) -> bool:
    return sender in _ESTADO


def cancelar_conversa(sender: str) -> None:
    _ESTADO.pop(sender, None)


async def responder(sender: str, texto: str) -> tuple[str, dict | None]:
    """Um passo por mensagem. Devolve (resposta, reunião criada ou None)."""
    estado = _ESTADO.get(sender)
    if not estado:
        return comecar(sender), None

    if estado["passo"] == "horario":
        escolha = _escolher(texto, estado["opcoes"])
        if not escolha:
            return (
                "Não peguei o horário. Me diz o número da lista (1, 2, 3) ou o dia e a hora.\n\n"
                + _lista(estado["opcoes"])
            ), None
        estado.update(
            {"passo": "nome", "dia": escolha["dia"], "hora": escolha["hora"], "rotulo": escolha["rotulo"]}
        )
        return f"Fechado: {escolha['rotulo']}. Como você se chama?", None

    if estado["passo"] == "nome":
        nome = " ".join((texto or "").split())[:80]
        if len(nome) < 2:
            return "Preciso do seu nome pra reservar, companheiro.", None
        estado.update({"passo": "contato", "nome": nome})
        return "Anotado. Me passa um contato (WhatsApp ou e-mail) pra confirmar com você?", None

    if estado["passo"] == "contato":
        contato = " ".join((texto or "").split())[:120]
        if len(contato) < 5:
            return "Preciso de um contato válido: WhatsApp com DDD ou e-mail.", None
        estado.update({"passo": "assunto", "contato": contato})
        return "E o assunto? Em uma linha, pra ele chegar preparado.", None

    assunto = " ".join((texto or "").split())[:200] or "Conversa com o autor"
    try:
        reuniao = marcar(
            nome=estado["nome"],
            contato=estado["contato"],
            assunto=assunto,
            dia=estado["dia"],
            hora=estado["hora"],
            origem=estado.get("origem") or "instagram",
            telefone="" if "@" in estado["contato"] else estado["contato"],
        )
    except Conflito:
        opcoes = proximos_livres(3)
        if not opcoes:
            _ESTADO.pop(sender, None)
            return (
                "Esse horário acabou de ser tomado e não tenho outro livre agora. Te aviso quando abrir.",
                None,
            )
        _ESTADO[sender] = {"passo": "horario", "opcoes": opcoes, "origem": estado.get("origem") or "instagram"}
        return "Esse horário acabou de ser tomado, companheiro. Ficaram estes:\n\n" + _lista(opcoes) + "\n\nQual deles?", None

    _ESTADO.pop(sender, None)
    await avisar(reuniao)
    return (
        f"Confirmado, {reuniao['contact_name']}: {rotulo(reuniao['meeting_date'], reuniao['start_time'])}.\n"
        "Já avisei o Dr. John. Se precisar remarcar, me chama aqui."
    ), reuniao
