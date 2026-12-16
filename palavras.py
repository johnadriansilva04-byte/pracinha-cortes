"""Palavras que levam a pessoa para dentro do fluxo certo."""

import unicodedata

ZENODO = "https://zenodo.org/records/24577717"

GATILHOS = (
    ("brio", ("brio", "brioooo", "brioo")),
    ("seguranca", ("seguranca", "raio x", "raio-x", "exposicao", "to vazando")),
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
    try:
        import series

        da_serie = series.por_palavra_curta(baixo)
    except Exception:
        da_serie = None
    if da_serie:
        return f"serie:{da_serie}"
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


PEDIDOS_DE_GRADE = (
    "que horas voce posta", "qual o horario", "horario dos posts", "que hora sai",
    "tem horario", "qual a grade", "quando sai o video", "que horas sai",
    "qual o padrao", "tem padrao", "sempre no mesmo horario",
)


def quer_saber_da_grade(texto: str) -> bool:
    limpo = _normaliza(texto)
    return any(pedido in limpo for pedido in PEDIDOS_DE_GRADE)


def menciona_manual(texto: str) -> bool:
    baixo = _normaliza(texto)
    return any(palavra in baixo for palavra in ("manual", "metodo", "comprar"))


PUBLICO_DE_SERIE = {
    "replica": "Te chamei no direct com a réplica e a fonte.",
    "cinema": "Te chamei no direct com o arquivo e o resto da história.",
    "guerra": "Te chamei no direct com o documento da guerra.",
    "brasil": "Te chamei no direct com o Brasil que podia ser.",
    "questao": "Te chamei no direct com a resposta da questão.",
    "social": "Te chamei no direct com o passo a passo do golpe.",
    "reversa": "Te chamei no direct para abrir a caixa.",
    "eugenia": "Te chamei no direct com o dossiê do processo e a cronologia dos autos.",
}


PUBLICO = {
    "brio": "Brio se testa no direct. Te chamei lá.",
    "seguranca": "Fiz uma pergunta de segurança pra você no direct.",
    "curso": "O link do curso grátis do governo tá no seu direct.",
    "metodo": "Te mandei o método no direct.",
    "pesquisa": "Os artigos estão no seu direct.",
}
