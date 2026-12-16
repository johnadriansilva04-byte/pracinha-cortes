"""Primeiro contato neutro: cumprimento curto e apresentação só quando perguntam."""

import random
import re
import unicodedata

SAUDACOES = {
    "opa", "oi", "oii", "oie", "ola", "eai", "eae", "salve", "fala", "hey", "blz",
    "beleza", "bom", "boa", "dia", "tarde", "noite", "tudo", "bem", "certo", "como",
    "vai", "suave", "ai", "por", "aqui", "cheguei", "oiu", "e",
}
FILLER = {"dr", "doutor", "john", "pracinha", "companheiro", "meu", "amigo", "e"}

CUMPRIMENTOS = (
    "Opa, tudo bem? Como posso ajudar?",
    "Opa! Como posso ajudar?",
    "Oi, tudo certo? Como posso ajudar?",
    "Opa, tudo em ordem. Como posso ajudar?",
)

IDENTIDADE = (
    "Aqui é o Pracinha, batedor do Dr. John Adrian. Ele tá na pesquisa e eu seguro o direct. Como posso ajudar?",
    "Sou o Pracinha, assistente do Dr. John Adrian da Silva do Rosário. Como posso ajudar?",
)
BOT = (
    "Sou sim, o Pracinha: atendimento automático do Dr. John. Ele responde o que for de pesquisa.",
    "Sou um assistente do Dr. John, sim. Como posso ajudar?",
)

PEDIDOS_DE_IDENTIDADE = (
    "quem e voce", "quem ta falando", "quem esta falando", "com quem estou falando",
    "com quem eu falo", "com quem to falando", "voce e quem", "quem e o pracinha",
    "e o pracinha", "voce e o john", "e o john", "quem me atende", "quem sou eu falando",
)
PEDIDOS_DE_BOT = (
    "voce e um bot", "voce e bot", "e um bot", "um bot", "e um robo", "voce e um robo",
    "voce e ia", "e uma ia", "e humano", "voce e humano", "isso e um robo",
)


def _normaliza(texto: str) -> str:
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFD", texto or "") if unicodedata.category(c) != "Mn"
    )
    return re.sub(r"[^a-z0-9 ]", " ", sem_acento.lower())


def saudacao(texto: str) -> bool:
    """Só cumprimento puro: 'opa', 'bom dia', 'e aí, tudo bem'."""
    palavras = _normaliza(texto).split()
    if not palavras or len(palavras) > 5:
        return False
    if palavras[0] not in SAUDACOES:
        return False
    return all(p in SAUDACOES or p in FILLER for p in palavras)


def pergunta_quem_e(texto: str) -> bool:
    baixo = " ".join(_normaliza(texto).split())
    return any(pedido in baixo for pedido in PEDIDOS_DE_IDENTIDADE)


def pergunta_se_e_bot(texto: str) -> bool:
    baixo = " ".join(_normaliza(texto).split())
    return any(pedido in baixo for pedido in PEDIDOS_DE_BOT)


def resposta_saudacao() -> str:
    return random.choice(CUMPRIMENTOS)


def resposta_identidade() -> str:
    return random.choice(IDENTIDADE)


def resposta_bot() -> str:
    return random.choice(BOT)
