"""Canal de comando do dono: o Pracinha fala com você no WhatsApp.

O WhatsApp aqui é a sua linha direta com o robô, não o balcão do público: o robô
não atende ninguém no seu número, ele te avisa e recebe ordem. Quem chega de fora
continua sendo atendido no Instagram.

Fluxo: "oi" abre o menu, o vídeo enviado é baixado, guardado no cofre e entra na
fila de corte com a série e a escolha de roteiro.
"""

import os
import threading
import time
import uuid
from datetime import datetime

from pathlib import Path

import entrada
import httpx
import posts

OBJETO = "entradas.json"
ARQUIVO = Path("entradas.json")
PASTA_VIDEOS = "videos"
PASTA_FOTOS_ENTRADA = "fotos/entrada"

GRAPH = "https://graph.facebook.com/v21.0"

MENU = (
    "Pracinha na linha. O que você quer?\n"
    "1 publicar vídeo\n"
    "2 ver a fila\n"
    "3 status do robô\n"
    "4 pausar ou religar o robô\n"
    "5 o que saiu hoje"
)

SERIES = (
    "replica",
    "cinema",
    "guerra",
    "brasil",
    "questao",
    "social",
    "reversa",
    "eugenia",
    "comercial",
)

NOMES = {"replica": "réplica", "questao": "questão", "comercial": "comercial"}


def _sem_acento(texto: str) -> str:
    import unicodedata

    limpo = unicodedata.normalize("NFKD", texto or "")
    return "".join(c for c in limpo if not unicodedata.combining(c))


def lista_de_series() -> str:
    return ", ".join(NOMES.get(serie, serie) for serie in SERIES)

_PASSOS: dict[str, tuple[str, dict, float]] = {}
_TRAVA = threading.Lock()
VALIDADE = 60 * 60
ESTADO = "estado_zap.json"


def _agora() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _digitos(numero: str) -> str:
    return "".join(c for c in str(numero or "") if c.isdigit())


def autorizado(numero: str) -> bool:
    """Só o dono manda no robô; qualquer outro número segue o fluxo de presença."""
    dono = _digitos(os.environ.get("CRIADOR_WHATSAPP") or os.environ.get("WA_DONO") or "")
    if not dono:
        return True
    return _digitos(numero).endswith(dono[-8:])


def _token() -> str:
    return (
        os.environ.get("WA_TOKEN")
        or os.environ.get("META_TOKEN")
        or os.environ.get("IG_TOKEN")
        or ""
    ).strip()


def enviar(numero: str, texto: str) -> bool:
    """Manda texto para o dono pelo WhatsApp Cloud API."""
    telefone = (os.environ.get("WA_PHONE_ID") or "").strip()
    token = _token()
    if not telefone or not token:
        print("[zap] sem WA_PHONE_ID ou token: não consegui responder", flush=True)
        return False
    try:
        resposta = httpx.post(
            f"{GRAPH}/{telefone}/messages",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "messaging_product": "whatsapp",
                "to": _digitos(numero),
                "type": "text",
                "text": {"body": texto[:4000]},
            },
            timeout=20,
        )
    except Exception as exc:
        print(f"[zap] falha ao responder: {exc}", flush=True)
        return False
    if resposta.status_code >= 300:
        print(f"[zap] resposta recusada: {resposta.status_code} {resposta.text[:200]}", flush=True)
        return False
    return True


def baixar_video(media_id: str) -> bytes | None:
    """O WhatsApp manda o id da mídia; o arquivo vem em duas chamadas."""
    token = _token()
    if not token or not media_id:
        return None
    try:
        meta = httpx.get(
            f"{GRAPH}/{media_id}", headers={"Authorization": f"Bearer {token}"}, timeout=20
        )
        if meta.status_code >= 300:
            print(f"[zap] mídia não encontrada: {meta.status_code}", flush=True)
            return None
        url = (meta.json() or {}).get("url") or ""
        if not url:
            return None
        arquivo = httpx.get(url, headers={"Authorization": f"Bearer {token}"}, timeout=120)
        if arquivo.status_code >= 300:
            print(f"[zap] download recusado: {arquivo.status_code}", flush=True)
            return None
        return arquivo.content
    except Exception as exc:
        print(f"[zap] falha no download: {exc}", flush=True)
        return None


RECADOS = "zap-recados.json"


def recado_de(numero: str) -> int:
    """Id da última mensagem com botões: a próxima apaga os botões dela."""
    try:
        for item in posts._ler_de(RECADOS, Path(RECADOS)):
            if str(item.get("numero")) == str(numero):
                return int(item.get("mensagem") or 0)
    except Exception:
        return 0
    return 0


def guardar_recado(numero: str, mensagem: int) -> None:
    if not mensagem:
        return
    try:
        itens = [i for i in posts._ler_de(RECADOS, Path(RECADOS)) if str(i.get("numero")) != str(numero)]
        itens.append({"numero": str(numero), "mensagem": int(mensagem)})
        posts._gravar_em(RECADOS, Path(RECADOS), itens)
    except Exception as exc:
        print(f"[zap] não guardei o recado: {exc}", flush=True)


def _ler_estado() -> dict[str, dict]:
    """O passo fica no cofre: o Render reinicia e a conversa não pode se perder."""
    try:
        bruto = posts._ler_de(ESTADO, Path(ESTADO))
    except Exception:
        return {}
    if not isinstance(bruto, list):
        return {}
    return {
        str(item.get("numero")): item
        for item in bruto
        if isinstance(item, dict) and item.get("numero")
    }


def _gravar_estado(estado: dict[str, dict]) -> None:
    posts._gravar_em(ESTADO, Path(ESTADO), list(estado.values()))


def guardar_passo(numero: str, passo: str, dados: dict | None = None) -> None:
    _PASSOS[numero] = (passo, dados or {}, time.time())
    with _TRAVA:
        estado = _ler_estado()
        estado[numero] = {"numero": numero, "passo": passo, "dados": dados or {}, "quando": time.time()}
        _gravar_estado(estado)


def passo_de(numero: str) -> tuple[str, dict] | None:
    guardado = _PASSOS.get(numero)
    if not guardado:
        salvo = _ler_estado().get(numero)
        if not salvo:
            return None
        guardado = (str(salvo.get("passo")), salvo.get("dados") or {}, float(salvo.get("quando") or 0))
        _PASSOS[numero] = guardado
    passo, dados, quando = guardado
    if time.time() - quando > VALIDADE:
        limpar_passo(numero)
        return None
    return passo, dados


def limpar_passo(numero: str) -> None:
    _PASSOS.pop(numero, None)
    with _TRAVA:
        estado = _ler_estado()
        if estado.pop(numero, None) is not None:
            _gravar_estado(estado)


def entradas() -> list[dict]:
    return posts._ler_de(OBJETO, ARQUIVO)


def _gravar(itens: list[dict]) -> None:
    with _TRAVA:
        posts._gravar_em(OBJETO, ARQUIVO, itens)


def na_fila() -> list[dict]:
    return [item for item in entradas() if item.get("situacao") == "na fila"]


def resumo_fila() -> str:
    fila = na_fila()
    if not fila:
        return "A fila de corte está vazia."
    linhas = [f"{len(fila)} vídeo(s) na fila:"]
    for item in fila[-5:]:
        linhas.append(
            f"- {item.get('serie', '?')} · {item.get('roteiro', '?')} · "
            f"{int(item.get('tamanho') or 0) // 1024} KB"
        )
    return "\n".join(linhas)


def alternar_pausa() -> str:
    """O dono pausa o atendimento sem abrir o painel."""
    import painel

    pausado = painel.alternar_pausa()
    return "Robô pausado: ele para de responder o público até você religar." if pausado else "Robô de volta ao ar."


def do_dia() -> str:
    """O que já saiu hoje, para o dono conferir pelo celular."""
    try:
        import posts

        publicados = posts.publicados()
    except Exception as exc:
        return f"Não consegui ler o que saiu: {exc}"
    hoje = _agora()[:10]
    saida = [p for p in publicados if str(p.get("quando") or "")[:10] == hoje]
    if not saida:
        return "Nada saiu hoje ainda."
    return "Hoje saiu:\n" + "\n".join(
        f"- {item.get('serie') or item.get('tipo') or '?'} às {str(item.get('quando') or '')[11:16]}"
        for item in saida[-8:]
    )


def tratar(numero: str, texto: str) -> str:
    """Responde o menu e conduz até o vídeo entrar na fila."""
    limpo = " ".join((texto or "").lower().split())
    if limpo in {"oi", "olá", "ola", "menu", "bom dia", "boa tarde", "boa noite", "start"}:
        guardar_passo(numero, "menu")
        return MENU

    guardado = passo_de(numero)
    if not guardado and limpo[:1] in {"1", "2", "3", "4", "5"}:
        # número solto sem menu aberto: trata como escolha do menu
        guardar_passo(numero, "menu")
        guardado = ("menu", {})
    if not guardado:
        return "Não entendi. Escolhe pelo botão abaixo ou manda oi para abrir o menu."
    passo, dados = guardado

    if passo == "menu":
        if limpo.startswith("1"):
            guardar_passo(numero, "tipo")
            return "Vídeo ou foto?\n1 vídeo\n2 foto (pode mandar um grupo)"
        if limpo.startswith("2"):
            guardar_passo(numero, "menu")
            return resumo_fila()
        if limpo.startswith("3"):
            guardar_passo(numero, "menu")
            return f"Robô de pé. {resumo_fila()}"
        if limpo.startswith("4"):
            guardar_passo(numero, "menu")
            return alternar_pausa()
        if limpo.startswith("5"):
            guardar_passo(numero, "menu")
            return do_dia()
        return "Escolhe pelo número ou toca no botão."

    if passo == "tipo":
        if limpo.startswith("1"):
            guardar_passo(numero, "quando")
            return "Publicar agora ou entrar na fila?\n1 agora\n2 entrar na fila"
        if limpo.startswith("2"):
            guardar_passo(numero, "fotos", {"quando": "fila", "fotos": []})
            return "Manda as fotos. Eu junto todas e depois você escolhe a série. Escreve pronto quando acabar."
        return "1 vídeo ou 2 foto?"

    if passo == "fotos":
        if limpo in {"pronto", "acabei", "fim", "ok", "isso"}:
            fotos = dados.get("fotos") or []
            if not fotos:
                return "Ainda não chegou nenhuma foto. Manda as fotos ou escreve menu pra sair."
            guardar_passo(numero, "serie_foto", dados)
            return f"{len(fotos)} foto(s) guardada(s). Qual série? " + lista_de_series()
        return "Manda as fotos e escreve pronto quando acabar."

    if passo == "serie_foto":
        procurado = _sem_acento(limpo)
        serie = next((s for s in SERIES if _sem_acento(NOMES.get(s, s)) in procurado), "")
        if not serie:
            return "Não achei essa série. " + lista_de_series()
        guardar_passo(numero, "origem_foto", {**dados, "serie": serie})
        return "Essas fotos são de câmera ou geradas por IA?\n1 câmera\n2 IA"

    if passo == "origem_foto":
        import fotos as banco

        origem = "ia" if limpo.startswith("2") else "camera"
        serie = str(dados.get("serie") or "")
        temporarias = dados.get("fotos") or []
        limpar_passo(numero)
        salvos = banco.guardar(serie, temporarias, origem)
        if not salvos:
            return "Não consegui guardar as fotos. Tenta de novo."
        gasto = sum(int(i.get("custo") or 0) for i in salvos)
        return (
            f"{len(salvos)} foto(s) na pasta da série {serie}, origem {banco.TIPOS.get(origem, origem)}.\n"
            f"Custo {gasto}. {banco.resumo()}"
        )

    if passo == "quando":
        if limpo.startswith("1"):
            guardar_passo(numero, "video", {"quando": "agora"})
            return "Manda o vídeo que eu publico assim que estiver cortado."
        if limpo.startswith("2"):
            guardar_passo(numero, "video", {"quando": "fila"})
            return "Manda o vídeo. Ele entra na fila e eu te aviso quando sair."
        return "1 agora ou 2 entrar na fila?"

    if passo == "video" and limpo.startswith(("http://", "https://")):
        guardar_passo(numero, "legenda", {**dados, "link": limpo})
        return "Link anotado. Legenda: 1 escrever o roteiro ou 2 pegar um roteiro pronto?"

    if passo == "video":
        return (
            "Ainda esperando o vídeo. Manda o arquivo (até 19 MB) ou o link do Drive/YouTube.\n"
            "Se quiser sair do fluxo, manda menu."
        )

    if passo == "usuario":
        return [
            [{"text": "🔑 entrar como administrador", "callback_data": "/admin"},
             {"text": "🛒 ver o acervo", "callback_data": "/acervo"}],
        ]
    if passo == "fechar_serie":
        if limpo.startswith("1"):
            guardar_passo(numero, "video", {"quando": "fila", "serie_fixa": dados.get("serie")})
            return "Beleza. Manda o próximo vídeo da série."
        if limpo.startswith("2"):
            encerrada = entrada.fechar(str(dados.get("entrada_id") or ""))
            limpar_passo(numero)
            tema = str((encerrada or {}).get("serie") or dados.get("serie") or "")
            calendario = calendario_da_serie(tema)
            if not encerrada:
                return "Série encerrada com o que já foi cortado. Eu aviso quando for ao ar."
            fecho = (
                f"Série {tema} #{encerrada.get('temporada') or 1} fechada. "
                "O próximo vídeo começa uma série nova, mesmo no mesmo tema."
            )
            if calendario:
                return f"{fecho}\n\nO que já está marcado para {tema}:\n{calendario}"
            return fecho
        return "1 mandar mais um vídeo ou 2 encerrar a série?"

    if passo == "legenda":
        fixa = str(dados.get("serie_fixa") or "")
        if limpo.startswith("3"):
            escolha = "audio"
            if fixa:
                return _fechar_registro(numero, {**dados, "roteiro": escolha}, fixa)
            guardar_passo(numero, "serie", {**dados, "roteiro": escolha})
            return "Sem narração, fica o som do vídeo. Qual série? " + lista_de_series()
        if limpo.startswith("1") and fixa:
            return _fechar_registro(numero, {**dados, "roteiro": "escrever"}, fixa)
        if limpo.startswith("2") and fixa:
            return _fechar_registro(numero, {**dados, "roteiro": "pronto"}, fixa)
        if limpo.startswith("1"):
            guardar_passo(numero, "serie", {**dados, "roteiro": "escrever"})
            return "Qual série? " + lista_de_series()
        if limpo.startswith("2"):
            guardar_passo(numero, "serie", {**dados, "roteiro": "pronto"})
            return "Qual série? " + lista_de_series()
        return "1 escrever o roteiro, 2 pegar um roteiro pronto ou 3 usar o áudio do vídeo?"

    if passo == "serie":
        procurado = _sem_acento(limpo)
        serie = next((s for s in SERIES if _sem_acento(NOMES.get(s, s)) in procurado), "")
        if not serie:
            return "Não achei essa série. " + lista_de_series()
        guardar_passo(numero, "nome_serie", {**dados, "serie": serie})
        return (
            f"Série {serie}. Como você quer chamar esta série?\n"
            "Escreve o nome (ex: A volta) ou manda pronto pra ficar sem nome."
        )

    if passo == "nome_serie":
        serie = str(dados.get("serie") or "")
        nome = "" if limpo in {"pronto", "nao", "não", "-", "sem nome"} else (texto or "").strip()[:60]
        registro = registrar(numero, {**dados, "nome": nome}, serie)
        limpar_passo(numero)
        if not registro:
            return "Perdi o vídeo no caminho. Manda de novo, por favor."
        quando = _horario_do_dia(registro.get("publica_em") or "")
        aviso = (
            f"Vai ao ar em {quando}." if quando else "Entra no próximo horário livre da grade."
        )
        titulo = f"{serie} #{registro.get('temporada') or 1}" + (f" · {nome}" if nome else "")
        return (
            f"Guardado: {titulo}, roteiro {registro['roteiro']}, "
            f"{registro['tamanho'] // 1024} KB no cofre.\n"
            f"{aviso}\n"
            "Eu te aviso quando estiver cortado."
        )

    return _repetir(passo)


def _repetir(passo: str) -> str:
    """Texto solto no meio do fluxo: repete a pergunta, não derruba o dono no menu."""
    if passo == "tipo":
        if limpo.startswith("1"):
            guardar_passo(numero, "quando")
            return "Publicar agora ou entrar na fila?\n1 agora\n2 entrar na fila"
        if limpo.startswith("2"):
            guardar_passo(numero, "fotos", {"quando": "fila", "fotos": []})
            return "Manda as fotos. Eu junto todas e depois você escolhe a série. Escreve pronto quando acabar."
        return "1 vídeo ou 2 foto?"

    if passo == "fotos":
        if limpo in {"pronto", "acabei", "fim", "ok", "isso"}:
            fotos = dados.get("fotos") or []
            if not fotos:
                return "Ainda não chegou nenhuma foto. Manda as fotos ou escreve menu pra sair."
            guardar_passo(numero, "serie_foto", dados)
            return f"{len(fotos)} foto(s) guardada(s). Qual série? " + lista_de_series()
        return "Manda as fotos e escreve pronto quando acabar."

    if passo == "serie_foto":
        procurado = _sem_acento(limpo)
        serie = next((s for s in SERIES if _sem_acento(NOMES.get(s, s)) in procurado), "")
        if not serie:
            return "Não achei essa série. " + lista_de_series()
        guardar_passo(numero, "origem_foto", {**dados, "serie": serie})
        return "Essas fotos são de câmera ou geradas por IA?\n1 câmera\n2 IA"

    if passo == "origem_foto":
        import fotos as banco

        origem = "ia" if limpo.startswith("2") else "camera"
        serie = str(dados.get("serie") or "")
        temporarias = dados.get("fotos") or []
        limpar_passo(numero)
        salvos = banco.guardar(serie, temporarias, origem)
        if not salvos:
            return "Não consegui guardar as fotos. Tenta de novo."
        gasto = sum(int(i.get("custo") or 0) for i in salvos)
        return (
            f"{len(salvos)} foto(s) na pasta da série {serie}, origem {banco.TIPOS.get(origem, origem)}.\n"
            f"Custo {gasto}. {banco.resumo()}"
        )

    if passo == "quando":
        return "1 agora ou 2 entrar na fila?"
    if passo == "video":
        return "Manda o vídeo (até 19 MB) ou o link. Se quiser sair, manda menu."
    if passo == "legenda":
        return "1 escrever o roteiro, 2 pegar um roteiro pronto ou 3 usar o áudio do vídeo?"
    if passo == "serie":
        return "Qual série? " + lista_de_series()
    if passo == "nome_serie":
        return "Como você quer chamar esta série? Escreve o nome ou manda pronto."
    if passo == "usuario":
        return [
            [{"text": "🔑 entrar como administrador", "callback_data": "/admin"},
             {"text": "🛒 ver o acervo", "callback_data": "/acervo"}],
        ]
    if passo == "fechar_serie":
        return "1 mandar mais um vídeo ou 2 encerrar a série?"
    if passo == "tipo":
        return "1 vídeo ou 2 foto?"
    if passo == "fotos":
        return "Manda as fotos e escreve pronto quando acabar."
    if passo == "serie_foto":
        return "Qual série? " + lista_de_series()
    if passo == "origem_foto":
        return "1 câmera ou 2 IA?"
    return MENU


def receber_foto(numero: str, media_id: str, baixar=None) -> str:
    """Foto que chega vira item do lote; a série é escolhida no fim do grupo."""
    guardado = passo_de(numero)
    passo, dados = guardado if guardado else ("fotos", {"quando": "fila", "fotos": []})
    if passo not in ("fotos", "video"):
        passo, dados = "fotos", {"quando": "fila", "fotos": []}
    bytes_da_foto = (baixar or baixar_video)(media_id)
    if not bytes_da_foto:
        return "Não consegui baixar a foto. Tenta mandar de novo."
    nome = f"{PASTA_FOTOS_ENTRADA}/{uuid.uuid4().hex[:12]}.jpg"
    caminho = posts.subir_bytes(nome, bytes_da_foto, "image/jpeg")
    lote = list(dados.get("fotos") or [])
    lote.append(caminho or nome)
    guardar_passo(numero, "fotos", {**dados, "fotos": lote})
    return (
        f"Foto {len(lote)} recebida ({len(bytes_da_foto) // 1024} KB). "
        "Manda mais ou escreve pronto."
    )


def receber_video(numero: str, media_id: str, legenda: str = "", baixar=None) -> str:
    """Chegou vídeo do dono: guarda o arquivo e pede a escolha de legenda."""
    guardado = passo_de(numero)
    dados = guardado[1] if guardado and guardado[0] == "video" else {"quando": "fila"}
    bytes_do_video = (baixar or baixar_video)(media_id)
    if not bytes_do_video:
        return "Não consegui baixar o vídeo. Tenta mandar de novo."
    nome = f"{PASTA_VIDEOS}/{uuid.uuid4().hex[:12]}.mp4"
    caminho = posts.subir_bytes(nome, bytes_do_video, "video/mp4")
    guardar_passo(
        numero,
        "legenda",
        {**dados, "arquivo": caminho or nome, "tamanho": len(bytes_do_video), "legenda": legenda[:200]},
    )
    return (
        f"Vídeo recebido ({len(bytes_do_video) // 1024} KB).\n"
        "Legenda: 1 escrever o roteiro, 2 pegar um roteiro pronto ou 3 usar o áudio do próprio vídeo?"
    )


def _horario_do_dia(texto: str) -> str:
    """'2026-12-17T12:00:00' vira '17/12 às 12:00'."""
    limpo = str(texto or "")
    if len(limpo) < 16:
        return ""
    try:
        dia, hora = limpo[:10].split("-")[2], limpo[11:16]
    except ValueError:
        return ""
    return f"{dia}/{limpo[5:7]} às {hora}"


def proximo_do_serie(serie: str) -> str:
    """O horário em que o vídeo vai ao ar: o próximo slot livre, contando as promessas."""
    try:
        import posts

        prometidos, dias = set(), set()
        try:
            for item in entrada.todas():
                if item.get("situacao") == "publicado":
                    continue
                quando = posts._instante(str(item.get("publica_em") or ""), posts._agora().tzinfo)
                if not quando:
                    continue
                iso = quando.isoformat(timespec="seconds")
                prometidos.add(iso)
                if posts._sem_espaco(str(item.get("serie") or "")) == posts._sem_espaco(serie):
                    dias.add(iso[:10])
        except Exception as exc:
            print(f"[zap] promessas antigas fora da conta: {exc}", flush=True)
        quando = posts.proximo_horario_livre(reservados=prometidos, serie=serie, dias_tomados=dias)
    except Exception as exc:
        print(f"[zap] não consegui ver a grade: {exc}", flush=True)
        return ""
    return quando or ""


def calendario_da_serie(serie: str) -> str:
    """As datas da série, na ordem em que vão ao ar: um episódio por dia."""
    try:
        import posts

        alvo = posts._sem_espaco(serie)
        itens = [
            item
            for item in posts.fila()
            if posts._sem_espaco(str(item.get("serie") or "")) == alvo
        ]
        itens.sort(key=lambda item: item.get("quando") or "")
        linhas = []
        for numero, item in enumerate(itens, 1):
            quando = posts._instante(str(item.get("quando") or ""), posts._agora().tzinfo)
            if quando:
                linhas.append(f"{numero} · {quando.strftime('%d/%m')} às {quando.strftime('%H:%M')}")
        return "\n".join(linhas)
    except Exception as exc:
        print(f"[zap] não consegui montar o calendário: {exc}", flush=True)
        return ""


def _fechar_registro(numero: str, dados: dict, serie: str) -> str:
    """Vídeo que continua uma série já escolhida: não pergunta a série de novo."""
    registro = registrar(numero, dados, serie)
    limpar_passo(numero)
    if not registro:
        return "Perdi o vídeo no caminho. Manda de novo, por favor."
    quando = _horario_do_dia(registro.get("publica_em") or "")
    guardar_passo(numero, "fechar_serie", {"serie": serie, "entrada_id": registro["id"]})
    return (
        f"Guardado na série {serie}, roteiro {registro['roteiro']}.\n"
        f"{'Vai ao ar em ' + quando if quando else 'Entra no próximo horário livre da grade.'}\n"
        "Manda o próximo vídeo ou escreve 2 pra eu fechar a série."
    )


def registrar(numero: str, dados: dict, serie: str) -> dict | None:
    if not dados.get("arquivo") and not dados.get("link"):
        return None
    itens = entradas()
    registro = {
        "id": uuid.uuid4().hex[:12],
        "numero": _digitos(numero),
        "serie": serie,
        "roteiro": dados.get("roteiro", "pronto"),
        "nome": dados.get("nome", ""),
        "quando": dados.get("quando", "fila"),
        "legenda": dados.get("legenda", ""),
        "arquivo": dados.get("arquivo") or "",
        "link": dados.get("link") or "",
        "tamanho": int(dados.get("tamanho") or 0),
        "temporada": entrada.temporada_aberta(serie),
        "situacao": "na fila",
        "publica_em": proximo_do_serie(serie),
        "criado_em": _agora(),
    }
    itens.append(registro)
    _gravar(itens)
    return registro


def ultimo_recado(numero: str, texto: str) -> str:
    """Atalho para o aviso de publicação ir no mesmo canal."""
    return texto


def botoes_do_passo(passo: str, dados: dict | None = None) -> list[list[dict]]:
    """Cada pergunta vem com botões: ninguém precisa digitar número no escuro."""
    dados = dados or {}
    if passo == "menu":
        return [
            [{"text": "🎬 1 · mandar vídeo ou foto", "callback_data": "1"},
             {"text": "📋 2 · ver a fila", "callback_data": "2"}],
            [{"text": "📅 3 · o que sai hoje", "callback_data": "3"},
             {"text": "⏸ 4 · pausar", "callback_data": "4"}],
        ]
    if passo == "tipo":
        return [
            [{"text": "🎥 1 · vídeo", "callback_data": "1"},
             {"text": "📷 2 · foto", "callback_data": "2"}],
        ]
    if passo == "quando":
        return [
            [{"text": "⚡ 1 · agora", "callback_data": "1"},
             {"text": "🗓 2 · na grade", "callback_data": "2"}],
        ]
    if passo == "legenda":
        return [
            [{"text": "✍️ 1 · escrevo eu", "callback_data": "1"}],
            [{"text": "🤖 2 · IA escreve", "callback_data": "2"}],
            [{"text": "🔊 3 · áudio do vídeo", "callback_data": "3"}],
        ]
    if passo == "serie":
        linhas = [
            [{"text": f"{i + 1} · {NOMES.get(s, s)}", "callback_data": NOMES.get(s, s)}]
            for i, s in enumerate(SERIES)
        ]
        return linhas
    if passo == "nome_serie":
        return [[{"text": "⏭ pronto, sem nome", "callback_data": "pronto"}]]
    if passo == "usuario":
        return [
            [{"text": "🔑 entrar como administrador", "callback_data": "/admin"},
             {"text": "🛒 ver o acervo", "callback_data": "/acervo"}],
        ]
    if passo == "fechar_serie":
        return [
            [{"text": "➕ 1 · mandar mais um", "callback_data": "1"},
             {"text": "✅ 2 · encerrar a série", "callback_data": "2"}],
        ]
    return []
