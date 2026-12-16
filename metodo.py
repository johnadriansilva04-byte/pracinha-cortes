"""O Método Pracinha em 11 comandos, cada um no seu botão.

O direct não recebe paredão de texto: a pessoa escolhe o comando e recebe só
aquele pedaço. Duas opções por tela, com botão de avançar.
"""

import os

COMANDOS = (
    {
        "n": 1,
        "titulo": "O que é o método",
        "texto": (
            "É uma auditoria da confrontação entre teses: o que a instituição disse que ia fazer, "
            "o que fez e o que sobrou de fora. Documento no centro, opinião de fora."
        ),
    },
    {
        "n": 2,
        "titulo": "A fórmula",
        "texto": (
            "Cada peça vira quatro campos: A (o que foi pedido), B¹ (o que foi feito), "
            "B₂ (o que foi decidido) e D (o que ficou de fora). O ímpar fica ao lado do par."
        ),
    },
    {
        "n": 3,
        "titulo": "Regras de numeração",
        "texto": (
            "A é o pedido. B¹ é o ato praticado. B₂ é o ato que decide. D é o silêncio. "
            "Número repetido é confronto; número que falta é lacuna — e lacuna também é prova."
        ),
    },
    {
        "n": 4,
        "titulo": "Admissibilidade",
        "texto": (
            "A só entra se existir documento primário que o prove: certidão, boletim, contrato, "
            "artigo de lei. Sem documento, não é A: é hipótese, e hipótese não vai na tabela."
        ),
    },
    {
        "n": 5,
        "titulo": "Os dois modos",
        "texto": (
            "Modo leitura: entender o que aconteceu. Modo prova: montar a peça. "
            "Não misture os dois na mesma coluna, senão a interpretação contamina o fato."
        ),
    },
    {
        "n": 6,
        "titulo": "O ciclo cumulativo",
        "texto": (
            "Cada resposta da instituição abre um novo confronto. O dossiê cresce em ciclos: "
            "pedido, resposta, novo pedido. O que não foi respondido volta como D."
        ),
    },
    {
        "n": 7,
        "titulo": "Fracionamento",
        "texto": (
            "Quando a instituição responde por partes para não responder o todo, separe cada parte "
            "e cobre o que ficou faltando. Fracionar é a forma educada de negar."
        ),
    },
    {
        "n": 8,
        "titulo": "Limites declarados",
        "texto": (
            "O método organiza informação. Não é parecer jurídico, não promete resultado e não "
            "substitui advogado. O que ele faz é deixar a trajetória visível."
        ),
    },
    {
        "n": 9,
        "titulo": "Checklist de uso",
        "texto": (
            "Imprima e preencha: documento, data, órgão, o que foi pedido, o que foi feito, "
            "o que foi decidido, o que ficou de fora. Uma linha por confronto."
        ),
    },
    {
        "n": 10,
        "titulo": "Modelo de dossiê",
        "texto": (
            "Capa, linha do tempo, tabela de confrontos, lacunas e fontes. É o mesmo formato que eu "
            "uso nos episódios: primeiro o documento, depois a leitura."
        ),
    },
    {
        "n": 11,
        "titulo": "Os artigos",
        "texto": (
            "Os artigos que sustentam o método estão publicados com DOI no Zenodo. "
            "Estão abertos: leia antes de aceitar o que eu digo."
        ),
    },
)

POR_TELA = 2


def total() -> int:
    return len(COMANDOS)


def comando(n: int) -> dict | None:
    for item in COMANDOS:
        if item["n"] == int(n):
            return item
    return None


def _link_manual() -> str:
    return (os.environ.get("OFFER_KIT_LINK") or "").strip()


def paginas() -> int:
    return (total() + POR_TELA - 1) // POR_TELA


def pagina(indice: int = 0) -> tuple[str, list[tuple[str, str]]]:
    """Duas opções por tela, mais o botão de avançar. Nunca mais de três botões."""
    indice = max(0, min(int(indice), paginas() - 1))
    inicio = indice * POR_TELA
    pedaco = COMANDOS[inicio : inicio + POR_TELA]
    texto = (
        f"O Método Pracinha tem {total()} comandos. Este é o {inicio + 1} de {total()}.\n"
        "Escolhe um que eu explico em duas linhas:"
    )
    botoes = [(item["titulo"], f"met:{item['n']}") for item in pedaco]
    if indice + 1 < paginas():
        botoes.append(("Mais comandos", f"met:pag:{indice + 1}"))
    else:
        botoes.append(("Do começo", "met:pag:0"))
    return texto, botoes


def resposta(n: int) -> tuple[str, list[tuple[str, str]]] | None:
    item = comando(n)
    if item is None:
        return None
    texto = f"Comando {item['n']} · {item['titulo']}\n\n{item['texto']}"
    botoes = [("Próximo comando", f"met:{item['n'] + 1 if item['n'] < total() else 1}")]
    link = _link_manual()
    if link:
        botoes.append(("Quero o manual", link))
    botoes.append(("Ver todos", "met:pag:0"))
    return texto, botoes[:3]


def resumo_para_comercial() -> str:
    return "O Método Pracinha em 11 comandos: cada um resolve um pedaço da auditoria."
