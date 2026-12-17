"""Intervalo comercial: horário fixo que o público já sabe que é oferta.

Três pausas por dia, entre as sessões. Cada uma vende uma coisa só, com o link
pronto, para o afiliado cair direto no checkout.
"""

import os
from datetime import datetime

import campanha
import metodo
import posts
import questao
import series
import vendas
import vitrine

HORARIOS = ("12:00",)  # uma pausa por dia: a grade tem cinco publicações no total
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
            "O Método Pracinha em 11 comandos é o roteiro que eu uso para auditar qualquer caso, "
            "inclusive o seu.",
            "Gostou do canal? Você pode ter um Pracinha assim trabalhando para você. "
            "Começa pelo método. Link na bio.",
        ),
        "chave": "OFFER_KIT",
        "padrao": ("Manual analítico do Método Pracinha", "R$ 49,99"),
    },
    {
        "titulo": "Seu caso organizado em A, B e D",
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
    nome, preco = _oferta(item["chave"], item["padrao"])
    rotulo = "" if item["chave"] == "VITRINE" else nome + (f" · {preco}" if preco else "")
    linhas = [item["titulo"], "", *item["linhas"]]
    if rotulo:
        linhas += ["", rotulo]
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


def do_comercial(hora: str, quando: str | None = None) -> dict | None:
    """Monta a peça do horário e põe na fila. Uma por slot por dia."""
    hoje = posts._agora().date().isoformat()
    if questao._memoria().get(f"comercial:{hora}") == hoje:
        return None
    edicao = len(posts.publicados())
    item = peca_do_dia(edicao)
    if item["chave"] != "VITRINE" and not vendas.pronta(item["chave"]):
        # peça de item que ainda não tem preço nem link não vai ao ar
        item = peca(1)
    png = questao._card(item["titulo"], KICKER, edicao % len(questao.ESTILOS))
    url = questao._subir(png)
    alvo = quando or f"{hoje}T{hora}:00"
    texto = legenda(item)
    som = trilha(hora)
    if som:
        texto = f"{texto}\n{som}"
    post = posts.agendar(url, texto, quando=alvo, serie="comercial")
    memoria = questao._memoria()
    memoria[f"comercial:{hora}"] = hoje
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
