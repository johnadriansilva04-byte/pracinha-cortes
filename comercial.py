"""Intervalo comercial: horário fixo que o público já sabe que é oferta.

Uma pausa por dia, entre as sessões. Vende uma coisa só, com o link pronto,
para o afiliado cair direto no checkout.
"""

import os
from datetime import datetime

import campanha
import metodo
import posts
import questao
import vendas
import vitrine

HORARIOS = ("12:00",)  # uma pausa por dia: a grade tem seis publicações no total
KICKER = "INTERVALO COMERCIAL"

SOBERANIA = (
    "Soberania intelectual e tecnológica: ferramenta própria no seu nome, "
    "dado no seu disco, conta que ninguém desliga."
)

PECAS = (
    {
        "titulo": "A VPN que eu indico",
        "linhas": (
            "Sem VPN, o golpista sabe onde você está antes de você abrir a boca.",
            "Com VPN, o rastro some: rede pública vira rede sua.",
            "Ferramenta que você instala é ferramenta que você domina.",
        ),
        "chave": "OFFER_VPN",
        "padrao": ("VPN com desconto pelo meu link", ""),
    },
    {
        "titulo": "Quer uma investigação assim, sua?",
        "linhas": (
            "O que você assiste aqui é pesquisa automatizada: robô varre documento, separa fato de "
            "interpretação e monta a série — episódio por episódio, todo dia no mesmo horário.",
            "O Método Pracinha é o aplicativo, a metodologia e a fórmula A + B¹/Bₙ = D: "
            "o roteiro que eu uso para achar o ponto em que a decisão deixou de considerar o fato.",
            "Gostou do canal? Você pode ter um Pracinha assim trabalhando para você. "
            "Começa pelo método. Link na bio.",
        ),
        "chave": "OFFER_KIT",
        "padrao": ("Manual analítico do Método Pracinha", "R$ 49,99"),
    },
    {
        "titulo": "Seu caso organizado em A, B¹, B₂ e D",
        "linhas": (
            "Auditoria documental: cada peça no lugar, cada lacuna apontada.",
            "Serve para quem já tem processo e não sabe o que provar primeiro.",
            "Chama no direct que eu explico como funciona.",
        ),
        "chave": "OFFER_AUDITORIA",
        "padrao": ("Auditoria documental", ""),
    },
    {
        "titulo": "Antivírus que eu instalo",
        "linhas": (
            "Golpe não entra por porta trancada: ele entra pelo aplicativo que você baixou.",
            "Uma camada de proteção no celular resolve metade dos casos que eu conto aqui.",
            "Instale, atualize e esqueça que ele existe. É assim que funciona.",
        ),
        "chave": "OFFER_ANTIVIRUS",
        "padrao": ("Proteção para celular e computador", ""),
    },
    {
        "titulo": "Monte a sua ferramenta",
        "linhas": (
            "Hospedagem própria, domínio próprio, dados no seu nome.",
            "Mensalidade de plataforma é aluguel: no dia que o dono sobe o preço, você paga.",
            "Quem fabrica a ferramenta não pede licença pra trabalhar.",
        ),
        "chave": "OFFER_HOSPEDAGEM",
        "padrao": ("Hospedagem para o seu projeto", ""),
    },
    {
        "titulo": "O atendimento que não dorme",
        "linhas": (
            "Um Pracinha no seu escritório: responde, separa e anota.",
            "Feito para advogado e coletivo que perde contato por demora.",
            "Comenta BOT que eu mando o resumo.",
        ),
        "chave": "OFFER_BOT",
        "padrao": ("Atendimento automático", ""),
    },
)


def _oferta(chave: str, padrao: tuple[str, str]) -> tuple[str, str]:
    nome = os.environ.get(f"{chave}_NOME") or padrao[0]
    preco = os.environ.get(f"{chave}_PRECO") or padrao[1]
    return nome, preco


def peca(edicao: int = 0) -> dict:
    return PECAS[int(edicao or 0) % len(PECAS)]


def peca_do_dia(edicao: int = 0) -> dict:
    """No mês do presente, o intervalo vende o presente; fora dele, rodízio normal."""
    if campanha.ativa():
        return campanha.do_dia()
    return peca(edicao)


def trilha(hora: str = "") -> str:
    """A faixa clássica do intervalo, quando houver arquivo baixado."""
    try:
        import musica

        faixa = musica.faixa_do_slot(hora)
        if not faixa or not musica.arquivo_local(faixa):
            return ""
        return f"Trilha do intervalo: {faixa['titulo']} ({faixa['autor']}), domínio público."
    except Exception:
        return ""


def legenda(item: dict) -> str:
    linhas = [item["titulo"], "", *item["linhas"]]
    if item["chave"] != "VITRINE":
        nome, preco = _oferta(item["chave"], item["padrao"])
        linhas += ["", nome + (f" · {preco}" if preco else "")]
    # cada peça leva o link do seu próprio item: link do kit em peça de VPN é mentira
    if item["chave"] == "VITRINE":
        link = vitrine.link()
    else:
        link = vendas.link(vendas._item(item["chave"]) or {"link_env": (f"{item['chave']}_LINK",)})
    if link:
        linhas.append(link)
    linhas.append("")
    linhas.append(metodo.resumo_para_comercial())
    linhas.append(SOBERANIA)
    linhas.append("")
    linhas.append("Intervalo comercial do Pracinha. Volto com a série na próxima sessão.")
    return "\n".join(linhas)


async def do_comercial(hora: str, quando: str | None = None) -> dict | None:
    """Monta a peça do horário e põe na fila. Uma por slot por dia de publicação.

    A esteira produz adiantado: a marca é o dia em que a peça vai ao ar,
    senão só sairia uma peça por dia de produção e a fila nunca encheria.
    """
    hoje = posts._agora().date().isoformat()
    alvo = quando or f"{hoje}T{hora}:00"
    dia_do_alvo = alvo[:10]
    memoria = questao._memoria()
    if memoria.get(f"comercial:{hora}:{dia_do_alvo}") or (
        dia_do_alvo == hoje and memoria.get(f"comercial:{hora}") == hoje
    ):
        return None
    if any(
        item.get("serie") == "comercial" and str(item.get("quando") or "")[:10] == dia_do_alvo
        for item in posts.fila()
    ):
        return None
    edicao = len(posts.publicados()) + sum(
        1 for item in posts.fila() if item.get("serie") == "comercial"
    )
    item = peca_do_dia(edicao)
    if item["chave"] != "VITRINE" and not vendas.pronta(item["chave"]):
        # peça de item que ainda não tem preço nem link não vai ao ar
        item = peca(1)
    texto_do_reel = {
        "pergunta": item["titulo"],
        "fato": item.get("texto") or item["titulo"],
        "dica": item.get("texto") or "",
    }
    estilo = edicao % len(questao.ESTILOS)
    url = ""
    try:
        url = await questao._video_no_motor(texto_do_reel, estilo, edicao, KICKER, "", "comercial")
    except Exception as exc:
        print(f"[comercial] o motor não gravou a peça: {exc}", flush=True)
    if not url:
        if (os.environ.get("CORTES_URL") or "").strip():
            # peça não sai em card: com motor configurado, espera a próxima volta
            raise RuntimeError("o motor não entregou a peça agora; tento na próxima volta")
        url = questao.montar_aqui(texto_do_reel, "comercial", estilo, edicao)
    texto = legenda(item)
    som = trilha(hora)
    if som:
        texto = f"{texto}\n{som}"
    post = posts.agendar(url, texto, quando=alvo, serie="comercial")
    memoria = questao._memoria()
    memoria[f"comercial:{hora}:{dia_do_alvo}"] = True
    memoria[f"comercial:{hora}"] = dia_do_alvo
    questao._guardar_memoria(memoria)
    return {"post": post, "imagem": url, "peca": item["titulo"]}


def horarios_do_dia() -> list[str]:
    return list(HORARIOS)


def proximo_horario(agora: datetime | None = None) -> str:
    agora = agora or datetime.now()
    for hora in HORARIOS:
        if hora > agora.strftime("%H:%M"):
            return hora
    return HORARIOS[0]


def soberania() -> str:
    return SOBERANIA


def grade_texto() -> str:
    return " · ".join(h.replace(":00", "h") for h in HORARIOS) + " · intervalo comercial"


def na_grade() -> str:
    """Linha para a resposta de horários, mostrando as pausas comerciais."""
    return f"Comercial fixo às {grade_texto().split(' · intervalo')[0]}, entre as sessões."
