"""Protocolo de presença e ausência do criador.

O Pracinha chama o doutor no WhatsApp de tempos em tempos. Se ele responde, o
ciclo reinicia. Se não responde depois das tentativas configuradas, o estado vira
ausência prolongada — que é um registro, não uma conclusão sobre o que aconteceu.
"""

import json
import os
import re
import time
import uuid
from datetime import datetime, timedelta, timezone

import httpx

import alerta

COFRE, OBJETO = "docs", "presenca.json"
ARQUIVO = "presenca.json"

FUSO_PADRAO = "America/Sao_Paulo"

ESPERA_APOS_FALHA = timedelta(minutes=30)
LIMITE_DE_FALHAS = 5

CONFIG_PADRAO = {
    "frequencia_dias": 7,
    "hora": "10:00",
    "fuso": FUSO_PADRAO,
    "prazo_horas": 24,
    "intervalo_lembrete_horas": 24,
    "tentativas": 1,
    "inicio": "",
}

LIMITES = {
    "frequencia_dias": (1, 30),
    "prazo_horas": (1, 72),
    "intervalo_lembrete_horas": (1, 72),
    "tentativas": (1, 10),
}

PRESENTE = "presente"
PENDENTE = "pendente"
ATENCAO = "atencao"
SEM_RESPOSTA = "sem_resposta"
AUSENTE = "ausente_prolongado"
ENCERRADO = "encerrado"

ROTULOS = {
    PRESENTE: "Presença confirmada",
    PENDENTE: "Verificação pendente",
    ATENCAO: "Respondeu pedindo atenção",
    SEM_RESPOSTA: "Sem resposta",
    AUSENTE: "Ausência prolongada",
    ENCERRADO: "Protocolo encerrado",
}

SIM = ("sim", "tudo certo", "tudo bem", "estou bem", "to bem", "tô bem", "ok", "beleza", "certo", "aqui")
NAO = ("nao", "não", "preciso de atencao", "preciso de atenção", "problema", "atenção", "atencao")
ALERTA_GRAVE = ("preso", "presídio", "presidio", "delegacia", "cadeia", "hospital", "internado", "ameaça", "ameaca")

MENSAGEM_VERIFICACAO = (
    "Conferência semanal de presença.\n\n"
    "Aqui é o assistente do Dr. John Adrian da Silva do Rosário, veterano da Força "
    "Expedicionária Brasileira.\n\n"
    "Estou fazendo a conferência de rotina, de semana em semana.\n"
    "Responda SIM se está tudo certo.\n"
    "Responda NÃO se precisa de atenção ou se quer comunicar alguma situação.\n\n"
    "Se eu não tiver resposta em 24 horas, o protocolo entra em alerta e o registro fica "
    "disponível para revisão."
)
MENSAGEM_LEMBRETE = (
    "Conferência de presença em aberto.\n\n"
    "Ainda não recebi sua resposta. Está tudo certo?\n"
    "Responda SIM ou NÃO. O prazo é de 24 horas."
)
MENSAGEM_ATENCAO = (
    "Registrei que precisa de atenção. Se quiser, escreva em uma linha o que está acontecendo.\n\n"
    "O registro é interno: não vira comunicado público."
)
MENSAGEM_PRESENTE = "Presença confirmada. Protocolo reiniciado, conferência encerrada."
MENSAGEM_TERCEIRO = (
    "Este número não está autorizado a responder pela conferência do autor. O protocolo segue como está."
)


def _cfg() -> tuple[str, str]:
    url = (os.environ.get("SUPABASE_URL") or "").strip().rstrip("/")
    chave = (os.environ.get("SUPABASE_KEY") or "").strip()
    return url, chave


def _vazio() -> dict:
    return {"config": dict(CONFIG_PADRAO), "estado": PENDENTE, "ultima_confirmacao": None,
            "ausente_desde": None, "ciclo": {}, "historico": [], "aviso_publico": {}}


def _ler() -> dict:
    url, chave = _cfg()
    if url and chave:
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
                    return {**_vazio(), **dados}
        except Exception:
            pass
    try:
        with open(ARQUIVO, encoding="utf-8") as arquivo:
            dados = json.load(arquivo)
        if isinstance(dados, dict):
            return {**_vazio(), **dados}
    except Exception:
        pass
    return _vazio()


def _gravar(dados: dict) -> None:
    texto = json.dumps(dados, ensure_ascii=False)
    url, chave = _cfg()
    if url and chave:
        try:
            resposta = httpx.post(
                f"{url}/storage/v1/object/{COFRE}/{OBJETO}",
                headers={"apikey": chave, "Authorization": f"Bearer {chave}",
                         "Content-Type": "application/json", "x-upsert": "true"},
                content=texto.encode(),
                timeout=15,
            )
            if resposta.status_code < 300:
                return
        except Exception:
            pass
    try:
        with open(ARQUIVO, "w", encoding="utf-8") as arquivo:
            arquivo.write(texto)
    except Exception:
        pass


def _fuso(nome: str):
    try:
        from zoneinfo import ZoneInfo

        return ZoneInfo(nome or FUSO_PADRAO)
    except Exception:
        return timezone(timedelta(hours=-3))


def agora() -> datetime:
    return datetime.now(_fuso(config().get("fuso")))


def _iso(momento: datetime | None = None) -> str:
    return (momento or agora()).isoformat(timespec="seconds")


def _quando(texto: str | None) -> datetime | None:
    if not texto:
        return None
    try:
        lido = datetime.fromisoformat(str(texto))
    except Exception:
        return None
    return lido if lido.tzinfo else lido.replace(tzinfo=_fuso(config().get("fuso")))


def config() -> dict:
    return {**CONFIG_PADRAO, **(_ler().get("config") or {})}


def configurar(**mudancas) -> dict:
    dados = _ler()
    nova = dict(dados.get("config") or {})
    for chave, valor in mudancas.items():
        if chave == "inicio":
            nova[chave] = str(valor or "")
        elif chave in LIMITES:
            minimo, maximo = LIMITES[chave]
            nova[chave] = max(minimo, min(int(valor), maximo))
        elif chave == "hora" and re.fullmatch(r"\d{2}:\d{2}", str(valor or "")):
            nova[chave] = str(valor)
        elif chave == "fuso" and valor:
            nova[chave] = str(valor)
    dados["config"] = {**CONFIG_PADRAO, **nova}
    _gravar(dados)
    return dados["config"]


def autorizados() -> set[str]:
    numeros = [alerta.numero(), os.environ.get("CRIADOR_WHATSAPP") or "", os.environ.get("ALERTA_WHATSAPP") or ""]
    return {_so_digitos(n) for n in numeros if _so_digitos(n)}


def _so_digitos(numero: str) -> str:
    digitos = "".join(c for c in str(numero or "") if c.isdigit())
    return digitos[-11:] if len(digitos) > 11 else digitos


def _anotar(dados: dict, tipo: str, texto: str = "", de: str = "sistema") -> None:
    dados.setdefault("historico", []).append(
        {"quando": _iso(), "tipo": tipo, "de": de, "texto": (texto or "")[:600]}
    )
    dados["historico"] = dados["historico"][-400:]


def estado() -> dict:
    dados = _ler()
    return {
        "estado": dados.get("estado") or PENDENTE,
        "rotulo": ROTULOS.get(dados.get("estado") or PENDENTE, "—"),
        "ultima_confirmacao": dados.get("ultima_confirmacao"),
        "ausente_desde": dados.get("ausente_desde"),
        "ciclo": dados.get("ciclo") or {},
        "config": {**CONFIG_PADRAO, **(dados.get("config") or {})},
        "historico": list(reversed(dados.get("historico") or []))[:60],
        "aviso_publico": dados.get("aviso_publico") or {},
        "proxima_verificacao": _iso_de(proxima_verificacao()),
    }


def _texto_do_estado(dados: dict) -> str:
    return dados.get("estado") or PENDENTE


async def _enviar(texto: str, chave: str) -> bool:
    try:
        return await alerta.mandar("Conferência de presença", texto, chave=chave)
    except Exception as exc:
        print(f"[presenca] WhatsApp falhou: {exc}", flush=True)
        return False


async def verificar(forcar: bool = False, enviar=None) -> dict | None:
    """Manda a verificação de presença e abre o ciclo. Sem duplicar envio."""
    enviar = enviar or _enviar
    dados = _ler()
    if _texto_do_estado(dados) == ENCERRADO and not forcar:
        return None
    ciclo = dados.get("ciclo") or {}
    ultimo = _quando(ciclo.get("ultimo_envio"))
    if ultimo and not forcar:
        if agora() - ultimo < timedelta(hours=int(config()["intervalo_lembrete_horas"])):
            return None
    ok = await enviar(MENSAGEM_VERIFICACAO, "presenca:verificacao")
    if ok == "silenciado":
        return None
    dados = _ler()
    if not ok:
        _anotar(dados, "falha", "WhatsApp não entregou a verificação")
        _gravar(dados)
        return None
    dados["ciclo"] = {"iniciado": _iso(), "tentativas": 1, "ultimo_envio": _iso()}
    dados["estado"] = PENDENTE
    _anotar(dados, "envio", "verificação enviada pelo WhatsApp")
    _gravar(dados)
    return estado()


async def lembrar(enviar=None) -> dict | None:
    enviar = enviar or _enviar
    dados = _ler()
    if _texto_do_estado(dados) not in (PENDENTE, SEM_RESPOSTA):
        return None
    ciclo = dados.get("ciclo") or {}
    tentativas = int(ciclo.get("tentativas") or 0)
    limite = int(config()["tentativas"])
    if tentativas >= limite:
        return await ausentar()
    if int(ciclo.get("falhas") or 0) >= LIMITE_DE_FALHAS:
        return None  # o canal caiu de vez: queimar a cota do aviso não resolve, o doutor olha o painel
    falhou = _quando(ciclo.get("ultima_falha"))
    if falhou and agora() - falhou < ESPERA_APOS_FALHA:
        return None  # canal fora do ar: meia hora de silêncio em vez de martelar a cada minuto
    ultimo = _quando(ciclo.get("ultimo_envio"))
    espera = timedelta(hours=int(config()["prazo_horas"]))
    if ultimo and agora() - ultimo < espera:
        return None
    ok = await enviar(MENSAGEM_LEMBRETE, "presenca:lembrete")
    if ok == "silenciado":
        return None  # aviso repetido: nem saiu, nem falhou
    dados = _ler()
    if not ok:
        dados["ciclo"] = {
            **(dados.get("ciclo") or {}),
            "ultima_falha": _iso(),
            "falhas": int((dados.get("ciclo") or {}).get("falhas") or 0) + 1,
        }
        _anotar(dados, "falha", "lembrete não entregue")
        _gravar(dados)
        return None
    dados["ciclo"] = {**ciclo, "tentativas": tentativas + 1, "ultimo_envio": _iso(), "falhas": 0}
    dados["estado"] = SEM_RESPOSTA
    _anotar(dados, "lembrete", f"lembrete {tentativas + 1} de {limite}")
    _gravar(dados)
    return estado()


async def ausentar() -> dict:
    """Limite de tentativas atingido: registra ausência prolongada, sem concluir causa."""
    dados = _ler()
    dados["estado"] = AUSENTE
    dados["ausente_desde"] = dados.get("ausente_desde") or _iso()
    dados["aviso_publico"] = {"texto": texto_publico(dados), "publicado": False, "quando": None}
    try:
        import emergencia

        if not emergencia.ativo():
            print("[presenca] ausência registrada: emergência disponível no painel", flush=True)
    except Exception:
        pass
    _anotar(dados, "ausencia", "limite de tentativas atingido: ausência prolongada")
    _gravar(dados)
    return estado()


def _classificar(texto: str) -> str:
    limpo = (texto or "").strip().lower()
    if any(p in limpo for p in ALERTA_GRAVE):
        return ATENCAO
    if any(p in limpo for p in NAO) and not limpo.startswith("sim"):
        return ATENCAO
    if any(p in limpo for p in SIM):
        return PRESENTE
    return ATENCAO


def registrar_resposta(texto: str, numero: str = "") -> dict:
    """Resposta recebida no WhatsApp. Só o número do criador muda o protocolo."""
    digitos = _so_digitos(numero)
    dados = _ler()
    if digitos and digitos not in autorizados():
        _anotar(dados, "terceiro", f"resposta ignorada de {digitos}: {texto}")
        _gravar(dados)
        return {"autorizado": False, "resposta": MENSAGEM_TERCEIRO, "estado": _texto_do_estado(dados)}
    novo = _classificar(texto)
    dados["ultima_confirmacao"] = _iso()
    dados["estado"] = novo
    dados["ausente_desde"] = None
    dados["ciclo"] = {}
    dados["aviso_publico"] = {**(dados.get("aviso_publico") or {}), "encerrado": _iso()}
    _anotar(dados, "resposta", texto, de="criador")
    if novo == PRESENTE:
        _anotar(dados, "retorno", "presença confirmada pelo WhatsApp", de="criador")
        resposta = MENSAGEM_PRESENTE
    else:
        resposta = MENSAGEM_ATENCAO
    _gravar(dados)
    return {"autorizado": True, "estado": novo, "resposta": resposta}


def encerrar(motivo: str = "") -> dict:
    dados = _ler()
    dados["estado"] = ENCERRADO
    dados["ciclo"] = {}
    _anotar(dados, "encerramento", motivo or "protocolo encerrado no painel", de="painel")
    _gravar(dados)
    return estado()


def retomar() -> dict:
    dados = _ler()
    dados["estado"] = PRESENTE
    dados["ausente_desde"] = None
    dados["ciclo"] = {}
    dados["ultima_confirmacao"] = _iso()
    _anotar(dados, "retorno", "retomada manual pelo painel", de="painel")
    _gravar(dados)
    return estado()


def devido(momento: datetime | None = None) -> bool:
    momento = momento or agora()
    dados = _ler()
    if _texto_do_estado(dados) == ENCERRADO:
        return False
    conf = {**CONFIG_PADRAO, **(dados.get("config") or {})}
    inicio = _quando(conf.get("inicio"))
    if inicio and momento < inicio:
        return False
    hora = str(conf["hora"])
    if momento.strftime("%H:%M") < hora:
        return False
    ultima = _quando(dados.get("ultima_confirmacao"))
    if ultima is None:
        return True
    return momento - ultima >= timedelta(days=int(conf["frequencia_dias"]))


def _iso_de(momento: datetime | None) -> str:
    return momento.isoformat(timespec="minutes") if momento else ""


def proxima_verificacao(momento: datetime | None = None) -> datetime | None:
    """Quando o Pracinha confere de novo se o doutor está presente."""
    momento = momento or agora()
    dados = _ler()
    atual = _texto_do_estado(dados)
    if atual == ENCERRADO:
        return None
    conf = {**CONFIG_PADRAO, **(dados.get("config") or {})}
    hora, minuto = (int(parte) for parte in str(conf["hora"]).split(":"))
    inicio = _quando(conf.get("inicio"))
    alvo = momento.replace(hour=hora, minute=minuto, second=0, microsecond=0)
    if atual not in (PENDENTE, SEM_RESPOSTA):
        ultima = _quando(dados.get("ultima_confirmacao"))
        if ultima:
            alvo = (ultima + timedelta(days=int(conf["frequencia_dias"]))).replace(
                hour=hora, minute=minuto, second=0, microsecond=0
            )
    if alvo <= momento:
        alvo = momento  # vencida: sai na próxima batida do relógio
    if inicio and alvo < inicio:
        alvo = inicio
    return alvo


async def checar(enviar=None) -> dict | None:
    """Chamada pelo despertador: verifica, lembra ou ativa a ausência conforme o estado."""
    dados = _ler()
    atual = _texto_do_estado(dados)
    if atual in (PENDENTE, SEM_RESPOSTA):
        return await lembrar(enviar=enviar)
    if atual == AUSENTE:
        return None
    if devido():
        return await verificar(enviar=enviar)
    return None


def texto_publico(dados: dict | None = None) -> str:
    """Comunicado público: fatos registrados de um lado, hipóteses do outro."""
    dados = dados or _ler()
    conf = {**CONFIG_PADRAO, **(dados.get("config") or {})}
    ultima = _quando(dados.get("ultima_confirmacao"))
    desde = _quando(dados.get("ausente_desde"))
    ciclo = dados.get("ciclo") or {}
    tentativas = int(ciclo.get("tentativas") or 0)
    linhas = ["Comunicado do sistema sobre o Dr. John Adrian da Silva do Rosário.", ""]
    linhas.append("O que está registrado:")
    if ultima:
        linhas.append(f"- Última confirmação de presença: {ultima.strftime('%d/%m/%Y às %H:%M')}.")
    else:
        linhas.append("- Não há confirmação de presença registrada neste protocolo.")
    if desde:
        linhas.append(f"- Ausência prolongada registrada em {desde.strftime('%d/%m/%Y')}.")
    linhas.append(f"- Tentativas de contato pelo WhatsApp: {tentativas}.")
    linhas.append("")
    linhas.append("O que não está confirmado:")
    linhas.append("- O paradeiro e a situação atual do doutor não estão confirmados.")
    linhas.append("- A possibilidade de detenção é hipótese não verificada: não há documento que a sustente.")
    linhas.append("")
    linhas.append("A ausência de resposta não prova prisão, desaparecimento ou impedimento.")
    linhas.append("O protocolo segue ativo e será encerrado com a primeira resposta dele.")
    arquivo = _arquivo_do_caso()
    if arquivo:
        linhas.append("")
        linhas.append(arquivo)
    try:
        import eugenia

        contato = eugenia.bloco_de_contato()
    except Exception:
        contato = ""
    if contato:
        linhas.append("")
        linhas.append(contato)
    return "\n".join(linhas)


def _arquivo_do_caso() -> str:
    """O que os autos dizem, com o nome de cada documento. Sem autos, fica vazio."""
    try:
        import caso

        return caso.resumo_publico()
    except Exception as exc:
        print(f"[presenca] arquivo do caso indisponivel: {exc}", flush=True)
        return ""


def publicar_aviso() -> dict | None:
    """Põe o comunicado na fila de posts, com a mesma arte das outras peças."""
    import posts
    import questao

    dados = _ler()
    if _texto_do_estado(dados) != AUSENTE:
        return None
    texto = texto_publico(dados)
    png = questao._card("O doutor não respondeu à conferência", "COMUNICADO", 3)
    url = questao._subir(png)
    post = posts.agendar(url, texto, serie="comunicado")
    dados["aviso_publico"] = {"texto": texto, "publicado": True, "quando": _iso()}
    _anotar(dados, "aviso_publico", "comunicado entrou na fila de posts")
    _gravar(dados)
    return {"post": post, "imagem": url, "texto": texto}
