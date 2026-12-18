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
PASTA_FOTOS_ENTRADA = "caixa-do-dono/entrada/fotos"

GRAPH = "https://graph.facebook.com/v21.0"

MENU_BOTOES = (
    "🎬 Pracinha na linha.\n"
    "\n"
    "Manda vídeo ou foto que eu guardo na caixa certa, na pasta da série.\n"
    "O que você quer?"
)

MENU = (
    "Pracinha na linha.\n"
    "\n"
    "O que você quer?\n"
    "\n"
    "1 mandar vídeo ou foto\n"
    "2 ver a fila de 25\n"
    "3 pausar ou religar o robô\n"
    "4 status do robô\n"
    "5 ver as caixas\n"
    "\n"
    "Responde com o número."
)

SERIES = (
    "brasil",
    "questao",
    "comercial",
    "cinema",
    "guerra",
    "social",
    "reversa",
    "replica",
    "maquinas",
    "eugenia",
)

NOMES = {
    "brasil": "Brasil de Arquivo",
    "questao": "Questão do Dia",
    "comercial": "Intervalo Comercial",
    "cinema": "Cinema de Arquivo",
    "guerra": "Guerra",
    "social": "Social",
    "reversa": "Reversa",
    "replica": "Réplica",
    "maquinas": "Voz das Máquinas",
    "eugenia": "Estudo de Caso",
}
ICONES = {
    "brasil": "🇧🇷", "questao": "❓", "comercial": "🛒", "cinema": "🎞️",
    "guerra": "🪖", "social": "👥", "reversa": "🔄", "replica": "🪞",
    "maquinas": "🤖", "eugenia": "🔬",
}


def rotulo_serie(serie: str) -> str:
    """Botão da série com ícone e o horário dela na grade."""
    try:
        import grade
        import series as fichas

        hora = grade.hora_da_serie(serie) or fichas.dados(serie).get("horario") or ""
    except Exception:
        hora = ""
    nome = NOMES.get(serie, serie)
    return f"{ICONES.get(serie, '🎬')} {nome}" + (f" · {hora}" if hora else "")


GRUPOS = (
    ("manha", "🌅 manhã", ("brasil", "questao", "comercial")),
    ("tarde", "☀️ tarde", ("cinema", "guerra", "social")),
    ("noite", "🌙 noite", ("reversa", "replica", "maquinas", "eugenia")),
)


def series_do_grupo(grupo: str) -> tuple[str, ...]:
    return next((series for nome, _, series in GRUPOS if nome == grupo), ())


def resumo_caixas() -> str:
    """O que tem na caixa do dono, série por série."""
    import caixas
    import fotos as banco

    linhas = ["📦 Caixa do dono", ""]
    for pasta in caixas.pastas():
        serie = pasta["serie"]
        videos = len(caixas.da_serie(serie))
        fotos = len(banco.por_serie(serie))
        hora = f" · {pasta['hora']}" if pasta["hora"] else ""
        linhas.append(f"{rotulo_serie(serie)}{hora}: {videos} vídeo(s), {fotos} foto(s) de capa")
    linhas += ["", "Vídeo e foto que você manda entram aqui, na pasta da série, e têm prioridade sobre os baixados."]
    return "\n".join(linhas)


def _serie_escolhida(texto: str) -> str:
    """A lista vai numerada, então o número também vale como resposta."""
    limpo = (texto or "").strip().lower()
    if limpo.startswith("serie:"):
        nome = limpo.split(":", 1)[1].strip()
        return nome if nome in SERIES else ""
    pedaco = limpo.split()
    if pedaco and pedaco[0].isdigit():
        indice = int(pedaco[0])
        if 1 <= indice <= len(SERIES):
            return SERIES[indice - 1]
    procurado = _sem_acento(texto)
    return next(
        (s for s in SERIES if _sem_acento(s) in procurado or _sem_acento(NOMES.get(s, s)) in procurado),
        "",
    )


def _sem_acento(texto: str) -> str:
    import unicodedata

    limpo = unicodedata.normalize("NFKD", texto or "")
    return "".join(c for c in limpo if not unicodedata.combining(c))


def lista_de_series() -> str:
    """Uma série por linha: no celular a lista comprida vira coluna, não textão."""
    return "\n".join(f"{i} · {rotulo_serie(serie)}" for i, serie in enumerate(SERIES, start=1))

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


def _fila_do_motor() -> tuple[int, int]:
    """Pedidos no motor de vídeo: quantos esperam corte e quantos já estão prontos."""
    try:
        import cortes

        return len(cortes.pendentes()), len(cortes.prontos())
    except Exception:
        return 0, 0


def resumo_fila() -> str:
    """A fila do dono e a do motor: vazia de verdade é quando as duas estão zeradas."""
    fila = na_fila()
    pedidos, prontos = _fila_do_motor()
    if not fila and not pedidos and not prontos:
        return "Nenhum vídeo na fila: nem seu, nem do motor."
    linhas = []
    if fila:
        linhas += [f"{len(fila)} vídeo(s) na fila:", ""]
        for item in fila[-5:]:
            linhas.append(
                f"· {item.get('serie', '?')} — {item.get('roteiro', '?')} "
                f"({int(item.get('tamanho') or 0) // 1024} KB)"
            )
    else:
        linhas.append("Nenhum vídeo seu na fila.")
    if pedidos or prontos:
        linhas += ["", f"Motor de corte: {pedidos} pedido(s) na fila, {prontos} pronto(s) para publicar."]
    linhas += ["", "Escreve menu para voltar."]
    return "\n".join(linhas)


def alternar_pausa() -> str:
    """O dono pausa o atendimento sem abrir o painel."""
    import painel

    pausado = painel.alternar_pausa()
    if pausado:
        return "Robô pausado.\n\nEle para de responder o público até você religar.\nEscreve 4 de novo para voltar."
    return "Robô de volta ao ar.\n\nO público volta a ser atendido agora."


def fila_de_posts() -> str:
    """A fila inteira que o doutor quer ver: as próximas 25 publicações.

    Não é só a de hoje: a esteira mantém uns três dias de grade prontos,
    cada série no seu horário fixo, e é isso que aparece aqui, por dia.
    """
    try:
        import posts

        fila = sorted(posts.fila(), key=lambda item: str(item.get("quando") or ""))
    except Exception as exc:
        return f"Não consegui ler a fila: {exc}"
    if not fila:
        return "A fila de posts está vazia.\n\nEscreve menu para voltar."
    mostrados = fila[:25]
    linhas = [f"{len(mostrados)} publicação(ões) na fila:", ""]
    dia_atual = ""
    for item in mostrados:
        quando = str(item.get("quando") or "")
        dia = quando[:10]
        if dia != dia_atual:
            dia_atual = dia
            rotulo = f"{dia[8:10]}/{dia[5:7]}" if len(dia) == 10 else "sem dia"
            linhas.append(rotulo)
        hora = quando[11:16] or "sem hora"
        serie = str(item.get("serie") or "livre")
        ideia = str(item.get("legenda") or "").split("\n")[0][:40]
        linhas.append(f"· {hora} — {serie}: {ideia}")
    if len(fila) > len(mostrados):
        linhas.append(f"· e mais {len(fila) - len(mostrados)} post(s) depois dessas")
    primeiro = str((mostrados[0] or {}).get("imagem") or "")
    if primeiro.lower().split("?")[0].endswith((".mp4", ".mov", ".m4v")):
        linhas += ["", f"Vídeo do próximo: {primeiro}"]
    linhas += ["", "Escreve menu para voltar."]
    return "\n".join(linhas)


def do_dia() -> str:
    """O que saiu hoje e o que ainda sai, para o dono conferir pelo celular."""
    try:
        import posts

        publicados = posts.publicados()
        fila = posts.fila()
    except Exception as exc:
        return f"Não consegui ler o dia: {exc}"
    hoje = _agora()[:10]
    saiu = sorted(
        [p for p in publicados if str(p.get("publicado_em") or "")[:10] == hoje],
        key=lambda item: str(item.get("publicado_em") or ""),
    )
    vem = sorted(
        [p for p in fila if str(p.get("quando") or "")[:10] == hoje],
        key=lambda item: str(item.get("quando") or ""),
    )
    blocos = []
    if saiu:
        blocos.append(
            "Já saiu hoje:\n"
            + "\n".join(
                f"- {item.get('serie') or 'livre'} às {str(item.get('publicado_em') or '')[11:16]}"
                for item in saiu
            )
        )
    else:
        blocos.append("Nada saiu hoje ainda.")
    if vem:
        blocos.append(
            "Ainda sai hoje:\n"
            + "\n".join(
                f"- {item.get('serie') or 'livre'} às {str(item.get('quando') or '')[11:16]}"
                for item in vem
            )
        )
    else:
        blocos.append("Nada mais marcado para hoje.")
    return "\n\n".join(blocos)


def status_do_robo() -> str:
    """Um retrato do que está de pé, sem precisar abrir o painel."""
    linhas = []
    try:
        import painel

        linhas.append("Robô: pausado" if painel.pausado() else "Robô: de pé")
    except Exception as exc:
        linhas.append(f"Robô: sem leitura do painel ({exc})")
    try:
        import posts

        fila = posts.fila()
        linhas.append(f"Posts na fila: {len(fila)}")
        proximo = min((str(i.get("quando") or "") for i in fila), default="")
        if proximo:
            linhas.append(f"Próximo post: {_horario_do_dia(proximo)}")
        try:
            import estoque

            geral = estoque.nivel()
            linhas.append(f"Estoque de vídeo: {geral['prontos']}/{geral['alvo']} ({geral['estado']})")
        except Exception:
            pass
    except Exception as exc:
        linhas.append(f"Fila de posts: erro ({exc})")
    try:
        pedidos, _prontos = _fila_do_motor()
        linhas.append(f"Vídeos esperando corte: {len(na_fila()) + pedidos}")
    except Exception:
        pass
    return "\n".join(linhas)


def _pergunta(titulo: str, opcoes: tuple[str, ...], com_botoes: bool) -> str:
    """Com botão na tela a pergunta vai limpa: número escrito em cima só confunde."""
    if com_botoes:
        return titulo
    linhas = "\n".join(f"{i} {opcao}" for i, opcao in enumerate(opcoes, start=1))
    return f"{titulo}\n\n{linhas}"


def _com_series(pergunta: str, com_botoes: bool) -> str:
    """A lista de séries vem dos botões; no texto só quando não há botão."""
    return pergunta if com_botoes else f"{pergunta}\n\n{lista_de_series()}"


def tratar(numero: str, texto: str, com_botoes: bool = False) -> str:
    """Responde o menu e conduz até o vídeo entrar na fila.

    `com_botoes` é o Telegram: a pergunta vai sem os números, porque as opções
    estão nos botões. No WhatsApp e no Direct, sem botão, a lista escrita fica.
    """
    limpo = " ".join((texto or "").lower().split())
    if limpo in {
        "oi", "olá", "ola", "opa", "eai", "eae", "e aí", "menu", "start",
        "bom dia", "boa tarde", "boa noite", "tudo bem", "tudo bom", "fala",
    }:
        guardar_passo(numero, "menu")
        return MENU_BOTOES if com_botoes else MENU

    guardado = passo_de(numero)
    if not guardado and limpo[:1] in {"1", "2", "3", "4"}:
        # número solto sem menu aberto: trata como escolha do menu
        guardar_passo(numero, "menu")
        guardado = ("menu", {})
    if not guardado:
        # qualquer recado abre o menu: o dono escreve "opa", "e aí", o que vier
        guardar_passo(numero, "menu")
        return MENU_BOTOES if com_botoes else MENU
    passo, dados = guardado

    if passo == "menu":
        if limpo.startswith("1"):
            guardar_passo(numero, "tipo")
            return _pergunta("Vídeo ou foto?", ("vídeo", "foto (pode mandar um grupo)"), com_botoes)
        if limpo.startswith("2"):
            guardar_passo(numero, "menu")
            return fila_de_posts()
        if limpo.startswith("3"):
            guardar_passo(numero, "menu")
            return alternar_pausa()
        if limpo.startswith("4"):
            guardar_passo(numero, "status")
            return status_do_robo()
        if limpo.startswith("5"):
            guardar_passo(numero, "menu")
            return resumo_caixas()
        return "Toca num botão abaixo para escolher."

    if passo == "status":
        if limpo.startswith("1"):
            guardar_passo(numero, "status")
            return alternar_pausa()
        return status_do_robo()

    if passo == "tipo":
        if limpo.startswith("1"):
            guardar_passo(numero, "quando")
            return _pergunta(
                "Publicar agora ou entrar na fila?", ("agora", "entrar na fila"), com_botoes
            )
        if limpo.startswith("2"):
            guardar_passo(numero, "fotos", {"quando": "fila", "fotos": []})
            return (
                "Manda as fotos. Eu junto todas e depois você escolhe a série. "
                "Escreve pronto quando acabar."
            )
        return _pergunta("Vídeo ou foto?", ("vídeo", "foto (pode mandar um grupo)"), com_botoes)

    if passo == "fotos":
        if limpo in {"pronto", "acabei", "fim", "ok", "isso"}:
            fotos = dados.get("fotos") or []
            if not fotos:
                return "Ainda não chegou nenhuma foto. Manda as fotos ou escreve menu pra sair."
            guardar_passo(numero, "serie_foto", dados)
            return _com_series(f"{len(fotos)} foto(s) guardada(s).\n\nQual série?", com_botoes)
        return "Manda as fotos e escreve pronto quando acabar."

    if passo in ("serie", "serie_foto") and limpo.startswith("grupo:"):
        guardar_passo(numero, passo, {**dados, "grupo": limpo.split(":", 1)[1]})
        return "Qual série?"
    if passo == "serie_foto":
        serie = _serie_escolhida(limpo)
        if not serie:
            return _com_series("Não achei essa série.", com_botoes)
        guardar_passo(numero, "origem_foto", {**dados, "serie": serie})
        return _pergunta(
            "Essas fotos são de câmera ou geradas por IA?", ("câmera", "IA"), com_botoes
        )

    if passo == "origem_foto":
        import fotos as banco

        origem = "ia" if limpo.startswith("2") else "camera"
        serie = str(dados.get("serie") or "")
        temporarias = dados.get("fotos") or []
        salvos = banco.guardar(serie, temporarias, origem)
        if not salvos:
            return "Não consegui guardar as fotos. Tenta de novo."
        gasto = sum(int(i.get("custo") or 0) for i in salvos)
        guardar_passo(numero, "destino_foto", {**dados, "serie": serie, "salvos": salvos})
        return (
            f"📷 {len(salvos)} foto(s) guardada(s) em caixa-do-dono/{serie}/fotos, "
            f"origem {banco.TIPOS.get(origem, origem)}.\n\n"
            + _pergunta(
                "Uso como capa dos vídeos dessa série ou publico as fotos também?",
                ("só capa", "publicar também"),
                com_botoes,
            )
        )

    if passo == "destino_foto":
        if limpo.startswith("1"):
            guardar_passo(numero, "menu")
            return (
                f"✅ Pronto: foto de capa da série {dados.get('serie') or ''} guardada na sua caixa.\n"
                "Quando o motor montar o vídeo, a capa é essa foto, sem texto gerado."
            )
        if limpo.startswith("2"):
            guardar_passo(numero, "legenda_foto", dados)
            return _pergunta(
                "Como fica a legenda?",
                ("escrever a legenda", "pegar um roteiro pronto"),
                com_botoes,
            )
        return _pergunta(
            "Uso como capa ou publico também?", ("só capa", "publicar também"), com_botoes
        )

    if passo == "legenda_foto":
        if limpo.startswith("2"):
            return _legenda_pronta(numero, dados, com_botoes)
        if limpo.startswith("1"):
            guardar_passo(numero, "texto_foto", dados)
            return "Escreve a legenda. Eu publico com as fotos que acabei de guardar."
        if len(limpo) >= 10:
            return _pedir_quando_foto(numero, dados, (texto or "").strip(), com_botoes)
        return _pergunta(
            "Como fica a legenda?",
            ("escrever a legenda", "pegar um roteiro pronto"),
            com_botoes,
        )

    if passo == "texto_foto":
        legenda = (texto or "").strip()
        if len(legenda) < 10:
            return "Legenda curta demais. Escreve pelo menos uma frase."
        return _pedir_quando_foto(numero, dados, legenda, com_botoes)

    if passo == "quando_foto":
        if not limpo.startswith(("1", "2")):
            return _pergunta("Publicar agora ou entrar na grade?", ("agora", "na grade"), com_botoes)
        return _agendar_foto(numero, dados, limpo.startswith("1"))

    if passo == "quando" and limpo.startswith(("http://", "https://")):
        guardar_passo(numero, "legenda", {"quando": "fila", "link": limpo})
        return "Link anotado.\n\n" + _pergunta(
            "Como fica a legenda?",
            ("escrever o roteiro", "pegar um roteiro pronto", "usar o áudio do vídeo"),
            com_botoes,
        )

    if passo == "quando":
        if limpo.startswith("1"):
            guardar_passo(numero, "video", {"quando": "agora"})
            return "Manda o vídeo que eu publico assim que estiver cortado."
        if limpo.startswith("2"):
            guardar_passo(numero, "video", {"quando": "fila"})
            return "Manda o vídeo. Ele entra na fila e eu te aviso quando sair."
        return _pergunta(
            "Publicar agora ou entrar na fila?", ("agora", "entrar na fila"), com_botoes
        )

    if passo == "video" and limpo.startswith(("http://", "https://")):
        guardar_passo(numero, "legenda", {**dados, "link": limpo})
        return "Link anotado.\n\n" + _pergunta(
            "Como fica a legenda?",
            ("escrever o roteiro", "pegar um roteiro pronto", "usar o áudio do vídeo"),
            com_botoes,
        )

    if passo == "video":
        return (
            "Ainda esperando o vídeo.\n\n"
            "Manda o arquivo (até 19 MB) ou o link do Drive/YouTube.\n"
            "Para sair do fluxo, escreve menu."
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
        return _pergunta(
            "E agora?", ("mandar mais um vídeo", "encerrar a série"), com_botoes
        )

    if passo == "legenda":
        fixa = str(dados.get("serie_fixa") or "")
        if limpo.startswith("3"):
            escolha = "audio"
            if fixa:
                return _fechar_registro(numero, {**dados, "roteiro": escolha}, fixa)
            guardar_passo(numero, "serie", {**dados, "roteiro": escolha})
            return _com_series("Sem narração, fica o som do vídeo.\n\nQual série?", com_botoes)
        if limpo.startswith("1") and fixa:
            guardar_passo(numero, "roteiro_texto", {**dados, "serie_fixa": fixa})
            return "Escreve o roteiro. Eu narro esse texto no vídeo."
        if limpo.startswith("2") and fixa:
            return _fechar_registro(numero, {**dados, "roteiro": "pronto"}, fixa)
        if limpo.startswith("1"):
            guardar_passo(numero, "roteiro_texto", dados)
            return "Escreve o roteiro. Eu narro esse texto no vídeo."
        if limpo.startswith("2"):
            guardar_passo(numero, "serie", {**dados, "roteiro": "pronto"})
            return _com_series("Qual série?", com_botoes)
        return _pergunta(
            "Como fica a legenda?",
            ("escrever o roteiro", "pegar um roteiro pronto", "usar o áudio do vídeo"),
            com_botoes,
        )

    if passo == "roteiro_texto":
        escrito = (texto or "").strip()
        if limpo.startswith("2") and len(escrito) < 20:
            novos = {**dados, "roteiro": "pronto"}
            fixa = str(dados.get("serie_fixa") or "")
            if fixa:
                return _fechar_registro(numero, novos, fixa)
            guardar_passo(numero, "serie", novos)
            return _com_series("Qual série?", com_botoes)
        if len(escrito) < 20:
            return "Roteiro curto demais. Escreve pelo menos uma frase inteira."
        novos = {**dados, "roteiro": escrito}
        fixa = str(dados.get("serie_fixa") or "")
        if fixa:
            return _fechar_registro(numero, novos, fixa)
        guardar_passo(numero, "serie", novos)
        return _com_series("Roteiro anotado.\n\nQual série?", com_botoes)

    if passo == "serie":
        serie = _serie_escolhida(limpo)
        if not serie:
            return _com_series("Não achei essa série.", com_botoes)
        guardar_passo(numero, "nome_serie", {**dados, "serie": serie})
        return (
            f"Série {serie}. Como você quer chamar esta série?\n"
            "Escreve o nome (ex: A volta) ou toca em pronto para ficar sem nome."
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
            f"✅ Guardado em caixa-do-dono/{serie}/ ({titulo}), roteiro {registro['roteiro']}, "
            f"{registro['tamanho'] // 1024} KB.\n"
            f"{aviso}\n"
            "Eu te aviso quando estiver cortado."
        )

    return _repetir(numero, passo, dados, limpo, com_botoes)


def _repetir(numero: str, passo: str, dados: dict, limpo: str, com_botoes: bool) -> str:
    """Texto solto no meio do fluxo: repete a pergunta, não derruba o dono no menu."""
    if passo == "tipo":
        return _pergunta("Vídeo ou foto?", ("vídeo", "foto (pode mandar um grupo)"), com_botoes)
    if passo == "fotos":
        return "Manda as fotos e escreve pronto quando acabar."
    if passo == "serie_foto":
        return _com_series("Qual série?", com_botoes)
    if passo == "legenda_foto":
        return _pergunta(
            "Como fica a legenda?", ("escrever a legenda", "pegar um roteiro pronto"), com_botoes
        )
    if passo == "texto_foto":
        return "Escreve a legenda. Eu publico com as fotos que guardei."
    if passo == "quando_foto":
        return _pergunta("Publicar agora ou entrar na grade?", ("agora", "na grade"), com_botoes)
    if passo == "origem_foto":
        return _pergunta("Essas fotos são de câmera ou geradas por IA?", ("câmera", "IA"), com_botoes)
    if passo == "quando":
        return _pergunta(
            "Publicar agora ou entrar na fila?", ("agora", "entrar na fila"), com_botoes
        )
    if passo == "video":
        return "Manda o vídeo (até 19 MB) ou o link. Se quiser sair, manda menu."
    if passo == "legenda":
        return _pergunta(
            "Como fica a legenda?",
            ("escrever o roteiro", "pegar um roteiro pronto", "usar o áudio do vídeo"),
            com_botoes,
        )
    if passo == "serie":
        return _com_series("Qual série?", com_botoes)
    if passo == "roteiro_texto":
        return "Escreve o roteiro. Eu narro esse texto no vídeo."
    if passo == "nome_serie":
        return "Como você quer chamar esta série? Escreve o nome ou toca em pronto."
    if passo == "fechar_serie":
        return _pergunta("E agora?", ("mandar mais um vídeo", "encerrar a série"), com_botoes)
    return MENU_BOTOES if com_botoes else MENU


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


def _legenda_pronta(numero: str, dados: dict, com_botoes: bool) -> str:
    """Legenda da foto sai do banco de roteiros da série, quando tem."""
    import roteiros

    serie = str(dados.get("serie") or "")
    if serie == "comercial":
        import comercial

        peca = comercial.peca_do_dia(len(posts.publicados()))
        legenda = comercial.legenda(peca).strip()
        guardar_passo(numero, "quando_foto", {**dados, "legenda": legenda})
        return (
            f"Legenda do intervalo: {legenda}\n\n"
            + _pergunta("Publicar agora ou entrar na grade?", ("agora", "na grade"), com_botoes)
        )
    item = roteiros.sortear(serie)
    legenda = str((item or {}).get("fala") or "").strip()
    if not legenda:
        guardar_passo(numero, "texto_foto", dados)
        return f"Sem roteiro pronto em {serie or 'geral'}. Escreve a legenda que eu publico."
    roteiros.usar(str(item.get("id") or ""))
    guardar_passo(numero, "quando_foto", {**dados, "legenda": legenda})
    return (
        f"Legenda do roteiro: {legenda}\n\n"
        + _pergunta("Publicar agora ou entrar na grade?", ("agora", "na grade"), com_botoes)
    )


def _pedir_quando_foto(numero: str, dados: dict, legenda: str, com_botoes: bool) -> str:
    guardar_passo(numero, "quando_foto", {**dados, "legenda": legenda})
    return (
        f"Legenda: {legenda[:140]}\n\n"
        + _pergunta("Publicar agora ou entrar na grade?", ("agora", "na grade"), com_botoes)
    )


def _agendar_foto(numero: str, dados: dict, agora: bool) -> str:
    """A foto vira post na fila: sem isso ela só ficava guardada na pasta da série."""
    import posts

    links = [str(i.get("link") or "") for i in (dados.get("salvos") or []) if i.get("link")]
    legenda = str(dados.get("legenda") or "").strip()
    serie = str(dados.get("serie") or "")
    limpar_passo(numero)
    if not links or not legenda:
        return "Perdi as fotos no caminho. Manda de novo, por favor."
    quando = posts._agora().isoformat(timespec="seconds") if agora else None
    try:
        item = posts.agendar(links[0], legenda, quando=quando, serie=serie)
    except ValueError as exc:
        return f"Não entrou na fila: {exc}."
    if len(links) > 1:
        posts._atualizar(item["id"], imagens=links[:10])
    if agora:
        return (
            f"{len(links)} foto(s) marcadas para sair agora. "
            "Eu publico no próximo ciclo (até 5 minutos) e te aviso."
        )
    hora = _horario_do_dia(item.get("quando") or "")
    return (
        f"Marcado para {hora or 'o próximo horário livre'}, série {serie or 'livre'}.\n"
        f"{len(links)} foto(s) no carrossel, legenda de {len(legenda)} caracteres.\n"
        "Eu te aviso quando sair."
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
        f"✅ Guardado em caixa-do-dono/{serie}/, roteiro {registro['roteiro']}.\n"
        f"{'Vai ao ar em ' + quando if quando else 'Entra no próximo horário livre da grade.'}\n"
        "Manda o próximo vídeo ou escreve 2 pra eu fechar a série."
    )


def registrar(numero: str, dados: dict, serie: str) -> dict | None:
    if not dados.get("arquivo") and not dados.get("link"):
        return None
    itens = entradas()
    registro_id = uuid.uuid4().hex[:12]
    arquivo = str(dados.get("arquivo") or "")
    if arquivo and not arquivo.startswith("http"):
        # o vídeo mora na pasta da série dentro da caixa do dono
        destino = f"caixa-do-dono/{serie}/{registro_id}.mp4"
        conteudo = posts.baixar_bytes(arquivo)
        if conteudo and posts.subir_bytes(destino, conteudo, "video/mp4"):
            posts.apagar_bytes(arquivo)
            arquivo = destino
    registro = {
        "id": registro_id,
        "numero": _digitos(numero),
        "caixa": "caixa-do-dono",
        "pasta": f"caixa-do-dono/{serie}",
        "serie": serie,
        "roteiro": dados.get("roteiro", "pronto"),
        "nome": dados.get("nome", ""),
        "quando": dados.get("quando", "fila"),
        "legenda": dados.get("legenda", ""),
        "arquivo": arquivo,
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
    """Poucos botões por vez: cada toque abre só o próximo rumo."""
    dados = dados or {}
    voltar = [{"text": "↩️ menu", "callback_data": "menu"}]
    if passo == "menu":
        return [
            [{"text": "🎬 mandar vídeo ou foto", "callback_data": "1"}],
            [{"text": "📋 fila de 25", "callback_data": "2"},
             {"text": "📦 caixas", "callback_data": "5"}],
            [{"text": "📊 status", "callback_data": "4"}],
        ]
    if passo == "status":
        import painel

        return [
            [{"text": "▶ religar o robô" if painel.pausado() else "⏸ pausar o robô", "callback_data": "1"}],
            voltar,
        ]
    if passo == "tipo":
        return [
            [{"text": "🎥 vídeo", "callback_data": "1"},
             {"text": "📷 foto de capa", "callback_data": "2"}],
            voltar,
        ]
    if passo == "quando":
        return [
            [{"text": "⚡ agora", "callback_data": "1"},
             {"text": "🗓 na grade", "callback_data": "2"}],
            voltar,
        ]
    if passo == "video":
        return [voltar]
    if passo == "legenda":
        return [
            [{"text": "✍️ eu escrevo", "callback_data": "1"}],
            [{"text": "🤖 roteiro pronto", "callback_data": "2"},
             {"text": "🔊 áudio do vídeo", "callback_data": "3"}],
            voltar,
        ]
    if passo in ("serie", "serie_foto"):
        grupo = str(dados.get("grupo") or "")
        if not grupo:
            return [
                [{"text": rotulo, "callback_data": f"grupo:{nome}"} for nome, rotulo, _ in GRUPOS[:2]],
                [{"text": GRUPOS[2][1], "callback_data": f"grupo:{GRUPOS[2][0]}"}],
                voltar,
            ]
        series = series_do_grupo(grupo)
        return [
            [{"text": rotulo_serie(serie), "callback_data": f"serie:{serie}"} for serie in series[i:i + 2]]
            for i in range(0, len(series), 2)
        ] + [voltar]
    if passo == "fotos":
        return [[{"text": "✅ pronto, acabou", "callback_data": "pronto"}], voltar]
    if passo == "origem_foto":
        return [
            [{"text": "📷 câmera", "callback_data": "1"},
             {"text": "🤖 gerada por IA", "callback_data": "2"}],
            voltar,
        ]
    if passo == "destino_foto":
        return [
            [{"text": "🖼️ só capa", "callback_data": "1"}],
            [{"text": "📤 publicar também", "callback_data": "2"}],
            voltar,
        ]
    if passo == "legenda_foto":
        return [
            [{"text": "✍️ eu escrevo", "callback_data": "1"},
             {"text": "📜 roteiro pronto", "callback_data": "2"}],
            voltar,
        ]
    if passo == "quando_foto":
        return [
            [{"text": "⚡ agora", "callback_data": "1"},
             {"text": "🗓 na grade", "callback_data": "2"}],
            voltar,
        ]
    if passo == "roteiro_texto":
        return [[{"text": "⏭ usar roteiro pronto", "callback_data": "2"}], voltar]
    if passo == "nome_serie":
        return [[{"text": "⏭ pronto, sem nome", "callback_data": "pronto"}], voltar]
    if passo == "texto_foto":
        return [voltar]
    if passo == "usuario":
        return [
            [{"text": "🔑 entrar como administrador", "callback_data": "/admin"}],
            [{"text": "🛒 ver o acervo", "callback_data": "/acervo"}],
        ]
    if passo == "fechar_serie":
        return [
            [{"text": "➕ mandar mais um vídeo", "callback_data": "1"}],
            [{"text": "✅ encerrar a série", "callback_data": "2"}],
            voltar,
        ]
    return [voltar]
