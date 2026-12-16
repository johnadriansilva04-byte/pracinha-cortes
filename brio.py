"""Teste do Brio: três desafios, veredito no fim. A mensagem é montada aqui, sem modelo."""

import os
import random
import unicodedata

DESAFIOS = [
    ("Entra na água e não se molha. O que é?", ("sombra", "reflexo")),
    ("Quanto mais você tira, maior fica. O que é?", ("buraco", "cova")),
    ("Tem dentes e não morde. O que é?", ("pente", "garfo")),
    ("Quanto mais lava, mais sujo fica. O que é?", ("agua",)),
    ("Está sempre na sua frente e você nunca vê. O que é?", ("futuro",)),
    ("Tem chave e não abre porta. O que é?", ("piano", "teclado", "mapa")),
]

ABERTURAS = ("Quer testar o brio? Então responde:", "Bora ver esse brio:", "Teste do brio, valendo:")
ACERTOS = ("Certo.", "Esse foi.", "Boa.")
ERROS = ("Era {resposta}.", "Não era. Era {resposta}.", "Passou longe: era {resposta}.")
FECHOS_BOM = (
    "Fechou: {acertos} de 3. Tem brio, companheiro.",
    "{acertos} de 3. Tem brio. Isso não se compra.",
)
FECHOS_RUIM = (
    "Fechou: {acertos} de 3. Tosquinho, mas tosquinho tem conserto.",
    "{acertos} de 3. Perdeu o brio no caminho, mas brio volta.",
)
CONVITE = " Agora me conta a pior burocracia que você já enfrentou."


def _convite_curso() -> str:
    """Veredito vira porta de entrada para o curso gratuito, quando configurado."""
    link = os.environ.get("HACKERS_LINK", "").strip()
    if not link:
        return CONVITE
    return f" Brio se usa assim: curso grátis de segurança do governo — {link}"

GATILHOS = ("brio", "desafio", "me testa", "testa meu", "testa minha", "quero ver")

_estado: dict[str, dict] = {}


def _normaliza(texto: str) -> str:
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFD", texto or "") if unicodedata.category(c) != "Mn"
    )
    return sem_acento.lower()


def pediu(texto: str) -> bool:
    baixo = _normaliza(texto)
    return any(gatilho in baixo for gatilho in GATILHOS)


def ativo(sender: str) -> bool:
    return sender in _estado


def encerrar(sender: str) -> None:
    _estado.pop(sender, None)


def responder(sender: str, texto: str | None = None) -> str:
    """texto None inicia o teste; nos outros turnos avalia a resposta da pessoa."""
    estado = _estado.get(sender)
    if estado is None or texto is None:
        _estado[sender] = {"desafio": 0, "acertos": 0, "respondidas": 0}
        pergunta = DESAFIOS[0][0]
        return f"{random.choice(ABERTURAS)} {pergunta} Três rodadas, duas certas e você tem brio."

    pergunta, aceitas = DESAFIOS[estado["desafio"] % len(DESAFIOS)]
    acertou = any(_normaliza(a) in _normaliza(texto) for a in aceitas)
    if acertou:
        estado["acertos"] += 1
    estado["respondidas"] += 1
    estado["desafio"] += 1

    if estado["respondidas"] >= 3:
        modelo = random.choice(FECHOS_BOM if estado["acertos"] >= 2 else FECHOS_RUIM)
        _estado.pop(sender, None)
        return modelo.format(acertos=estado["acertos"]) + _convite_curso()

    proxima = DESAFIOS[estado["desafio"] % len(DESAFIOS)][0]
    if acertou:
        return f"{random.choice(ACERTOS)} {estado['acertos']} de 3. Próxima: {proxima}"
    return f"{random.choice(ERROS).format(resposta=aceitas[0].capitalize())} Próxima: {proxima}"
