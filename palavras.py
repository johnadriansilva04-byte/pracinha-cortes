"""Palavras que levam a pessoa para dentro do fluxo certo."""

import unicodedata

ZENODO = "https://zenodo.org/records/24577717"

GATILHOS = (
    ("brio", ("brio", "brioooo", "brioo")),
    ("seguranca", ("seguranca", "raio x", "raio-x", "exposicao", "to vazando", "me testa")),
    ("curso", ("curso", "hackers", "hackers do bem")),
    ("metodo", ("metodo", "kit", "manual")),
    ("pesquisa", ("pesquisa", "artigo", "artigos", "dossie", "zenodo")),
)


def _normaliza(texto: str) -> str:
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFD", texto or "") if unicodedata.category(c) != "Mn"
    )
    return " ".join(sem_acento.lower().replace("?", " ").replace("!", " ").split())


# "quero" e "link" só valem em comentário de post: no direct eles pegariam
# qualquer pedido de preço e mandariam o curso grátis no lugar do manual.
GATILHOS_COMENTARIO = (("curso", ("quero", "link")),)


def fluxo(texto: str, comentario: bool = False) -> str | None:
    baixo = _normaliza(texto)
    if not baixo:
        return None
    gatilhos_da_vez = GATILHOS + (GATILHOS_COMENTARIO if comentario else ())
    for nome, gatilhos in gatilhos_da_vez:
        if any(gatilho == baixo or gatilho in baixo.split() or baixo.startswith(gatilho + " ") for gatilho in gatilhos):
            return nome
    return None


PEDIDOS_DE_GENTE = (
    "falar com o dr",
    "falar com dr",
    "falar com o doutor",
    "falar com doutor",
    "chamar o dr",
    "chamar o doutor",
    "falar com o john",
    "chamar o john",
    "atendente",
    "humano",
    "me liga",
    "pode me ligar",
    "ligar para mim",
    "me chama no zap",
    "me chama no whatsapp",
)


def quer_falar_com_o_doutor(texto: str) -> bool:
    """O dono precisa saber na hora quando alguém pede gente de verdade."""
    baixo = _normaliza(texto)
    return any(pedido in baixo for pedido in PEDIDOS_DE_GENTE)


def menciona_manual(texto: str) -> bool:
    baixo = _normaliza(texto)
    return any(palavra in baixo for palavra in ("manual", "metodo", "comprar"))


PUBLICO = {
    "brio": "Brio se testa no direct. Te chamei lá.",
    "seguranca": "Fiz uma pergunta de segurança pra você no direct.",
    "curso": "O link do curso grátis do governo tá no seu direct.",
    "metodo": "Te mandei o método no direct.",
    "pesquisa": "Os artigos estão no seu direct.",
}
