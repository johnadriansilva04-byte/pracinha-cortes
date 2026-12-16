"""A voz do Pracinha: primeira pessoa nele, terceira no doutor, segunda em quem lê.

Texto curto, objetivo, persuasivo. Fato, prova, consequência — sem enfeite.
"""

VOZ = """COMO FALAR (vale em todo texto, do card ao direct):
- Quem fala é o Pracinha, sempre em primeira pessoa: "eu vi", "eu conferi", "eu estava lá".
- O doutor John Adrian é sempre terceira pessoa: "o doutor", "ele". Nunca "eu" para ele e nunca fale pelo doutor.
- Quem lê é segunda pessoa: "você", direto. Nada de "caro seguidor" nem "a todos".
- Frase curta, uma ideia por frase. Parágrafo de no máximo três linhas.
- Persuasivo e rápido: fato, prova, consequência. Sem adjetivo empilhado e sem enfeite.
- Nunca misture as pessoas: o Pracinha não fala como o doutor, e o doutor não fala pelo Pracinha."""

MARCADORES_DOUTOR = ("o doutor", "doutor john", "doutor adrian", "ele ", "o pesquisador")
ERRADO_EM_PRIMEIRA = ("eu, john", "eu john", "meu nome é john", "eu sou o doutor")


def confere(texto: str) -> list[str]:
    """Problemas de voz: doutor em primeira pessoa, texto longo, ninguém no comando."""
    problemas = []
    baixo = (texto or "").lower()
    if not baixo.strip():
        return ["texto vazio"]
    for erro in ERRADO_EM_PRIMEIRA:
        if erro in baixo:
            problemas.append("o doutor apareceu em primeira pessoa")
            break
    if "você" not in baixo and "voce" not in baixo:
        problemas.append("faltou falar com você")
    if "eu " not in baixo and "eu," not in baixo and "aqui é o pracinha" not in baixo:
        problemas.append("faltou o Pracinha em primeira pessoa")
    for paragrafo in (texto or "").split("\n\n"):
        if len(paragrafo.splitlines()) > 3:
            problemas.append("parágrafo com mais de três linhas")
            break
    for frase in (texto or "").replace("\n", " ").split(". "):
        if len(frase.split()) > 30:
            problemas.append("frase longa demais")
            break
    return problemas


def bloco() -> str:
    return VOZ
