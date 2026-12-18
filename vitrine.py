"""Vitrine: o corte de afiliado abre no filme em movimento e fecha com a chamada da loja.

Pode haver várias vitrines (moda, calçado, casa...), cada uma com a sua palavra e o
seu link. O bot não vê produto nem preço: só o endereço geral. Então fala de
categoria e nunca de item, preço ou desconto.
"""

import json
import os
import re

CATEGORIAS = ("roupa", "blusa", "calça", "vestido", "moda feminina", "achadinhos")

# a vitrine do doutor; VITRINE_LINK no ambiente manda, se estiver preenchida
LOJA_PADRAO = "https://collshp.com/pracinhafeb?view=storefront"

ABERTURA = "Aqui é o Pracinha, o garimpeiro do Dr. John. Eu ando a plataforma inteira para achar o que vale o seu dinheiro."
CORPO = (
    "Eu garimpo o dia inteiro: comparo, confiro o que baixou e só ponho na lista o que "
    "eu compraria. O que sobe de preço sai; o que aparece melhor entra no lugar."
)

CHAMADAS = (
    "Comenta {palavra} que eu te mando o link da {loja}.",
    "A loja tá aberta: comenta {palavra} e o link da {loja} cai no seu direct.",
    "Quer ver os achadinhos? Comenta {palavra} que eu mando a {loja}.",
)

# A entrada é sempre a mesma: saudação, identificação e uma pergunta que segura.
ENTRADAS = (
    "Salve! Eu sou o Pracinha. {gancho}",
    "Salve, companheiro. Aqui é o Pracinha. {gancho}",
    "Salve! Pracinha falando. {gancho}",
)

GANCHOS = (
    "Você já viu o preço disso hoje?",
    "Você já parou pra olhar isso de perto?",
    "Você já sabia que isso existia?",
    "Você já pensou em ter isso?",
    "Tem coisa boa escondida em preço pequeno.",
)

# A saída é sempre a mesma ideia: o que a pessoa achou e a palavra da série.
SAIDAS = (
    "Comenta aí o que você acha. E escreve {palavra} que eu te mando o link.",
    "Me diz nos comentários o que você achou. Escreve {palavra} que o link cai no seu direct.",
    "Não deixa pra depois: escreve {palavra} e o link chega no seu direct.",
)

# Fim do dia e comercial: a conversa termina em compra.
VENDAS = (
    "Se você quer comprar agora, escreve {palavra} que eu te mando o link da plataforma.",
    "Quer levar? Comenta {palavra} e o link da plataforma vai no seu direct.",
    "Corre: escreve {palavra} que eu mando o link da plataforma agora no seu direct.",
    "É só escrever {palavra} aqui embaixo que o link da plataforma cai no seu direct.",
)

# com o link na mão, pedir a palavra é pedir duas vezes a mesma coisa
SAIDAS_COM_LINK = (
    "O link da vitrine está aqui embaixo.",
    "A vitrine está no link aqui embaixo.",
)

VENDAS_COM_LINK = (
    "O link da {loja} está aqui embaixo: toca e cai direto na vitrine.",
    "Toca no link da {loja} aqui embaixo e cai direto na vitrine.",
)


def _limpa(item: dict, indice: int) -> dict:
    return {
        "nome": str(item.get("nome") or f"vitrine {indice + 1}").strip(),
        "palavra": str(item.get("palavra") or "VITRINE").strip().upper(),
        "link": str(item.get("link") or "").strip(),
        "loja": str(item.get("loja") or "plataforma").strip(),
        "categorias": [str(c).strip().lower() for c in (item.get("categorias") or CATEGORIAS)],
    }


def vitrines() -> list[dict]:
    """As vitrines cadastradas. `VITRINE_JSON` manda; sem ela, uma só, do ambiente."""
    bruto = (os.environ.get("VITRINE_JSON") or "").strip()
    if bruto:
        try:
            itens = json.loads(bruto)
        except ValueError:
            itens = []
        if isinstance(itens, list) and itens:
            return [_limpa(i, n) for n, i in enumerate(itens) if isinstance(i, dict)]
    return [
        {
            "nome": "principal",
            "palavra": (os.environ.get("VITRINE_PALAVRA") or "VITRINE").strip().upper(),
            "link": (os.environ.get("VITRINE_LINK") or LOJA_PADRAO).strip(),
            "loja": (os.environ.get("VITRINE_LOJA") or "plataforma").strip(),
            "categorias": list(CATEGORIAS),
        }
    ]


def escolher(categoria: str = "") -> dict:
    """A vitrine que combina com o assunto do corte; sem combinar, a principal."""
    lista = vitrines()
    alvo = (categoria or "").strip().lower()
    if alvo:
        for item in lista:
            if alvo in item["categorias"]:
                return item
    return lista[0]


def palavra(categoria: str = "") -> str:
    return escolher(categoria)["palavra"]


def link(categoria: str = "") -> str:
    return escolher(categoria)["link"]


def loja(categoria: str = "") -> str:
    return escolher(categoria)["loja"]


def chamada(indice: int = 0, categoria: str = "") -> str:
    """A saída de todo corte: a palavra que entrega o link da vitrine."""
    item = escolher(categoria)
    return CHAMADAS[int(indice) % len(CHAMADAS)].format(palavra=item["palavra"], loja=item["loja"])


def frases(ideia: str) -> list[str]:
    """A ideia do doutor em pedaços: um pedaço por corte, na ordem que ele escreveu."""
    limpo = " ".join(str(ideia or "").split())
    if not limpo:
        return []
    pedacos = [p.strip() for p in re.split(r"(?<=[.!?])\s+|\s*[;|]\s*", limpo) if p.strip()]
    return pedacos or [limpo]


def entrada(indice: int = 0) -> str:
    """Saudação, identificação e gancho. Muda a variação, nunca a estrutura."""
    modelo = ENTRADAS[indice % len(ENTRADAS)]
    return modelo.format(gancho=GANCHOS[indice % len(GANCHOS)])


def saida(indice: int = 0, categoria: str = "", venda: bool = False) -> str:
    """O fecho: pede a palavra no comentário. O link sai no direct, nunca na legenda."""
    item = escolher(categoria)
    lista = VENDAS if venda else SAIDAS
    modelo = lista[indice % len(lista)]
    return modelo.format(palavra=item["palavra"], loja=item["loja"])


# Fala de apoio: cobre o vídeo inteiro sem repetir frase. Nada de preço nem de
# promessa — o que muda de preço não vira texto.
ENCHIMENTO = (
    "A vitrine é minha: eu garimpo preço de roupa, calçado, casa e achadinho de tecnologia.",
    "Todo dia eu confiro o que baixou antes de pôr na lista.",
    "Não é loja nova: é a mesma plataforma, com o preço que eu garimpei pra você.",
    "Tem coisa de vestir, tem coisa de calçar e tem coisa pra deixar a casa melhor.",
    "Se o preço subiu, sai da vitrine. Se apareceu melhor, entra no lugar.",
    "Quem me acompanha já sabe: eu só ponho o que eu compraria.",
    "Tem achadinho barato e tem coisa de gente grande.",
    "A lista muda toda semana, então vale voltar pra olhar de novo.",
    "Eu não invento promoção: eu mostro o que está na loja agora.",
    "Se você gosta de preço bom, essa vitrine é pra você.",
)

# ritmo médio da voz do Pracinha: serve para medir o texto pelo tamanho do vídeo
PALAVRAS_POR_SEGUNDO = 2.9


# Bordão de venda: o Pracinha se apresenta e promete o trabalho, sempre na mesma voz.
BORDAO = (
    "É o Pracinha trazendo o melhor pra você.",
    "É o Pracinha pesquisando sempre o melhor pra você.",
    "É o Pracinha, trazendo sempre o melhor pra você.",
    "Aqui é o Pracinha, pesquisando sempre o melhor pra você.",
)


def bordao(indice: int = 0) -> str:
    return BORDAO[indice % len(BORDAO)]


def roteiro(
    segundos: int = 30, indice: int = 0, categoria: str = "", ideia: str = "", venda: bool = False
) -> str:
    """Fala que cobre o vídeo inteiro: entra, fala do que está na tela e fecha na palavra."""
    pedacos = frases(ideia)
    corpo = pedacos[indice % len(pedacos)] if pedacos else CORPO
    fecho = saida(indice, categoria, venda)
    alvo = max(8, int(segundos * PALAVRAS_POR_SEGUNDO))
    # o fecho é o que fecha a venda: entra inteiro, e o resto cabe no que sobra
    sobra = alvo - len(fecho.split())
    apoio = ENCHIMENTO[indice % len(ENCHIMENTO):] + ENCHIMENTO[: indice % len(ENCHIMENTO)]
    texto = ""
    abertura = entrada(indice)
    if venda:
        # o bordão entra logo depois da saudação: é a assinatura que o público reconhece
        abertura = f"{abertura} {bordao(indice)}".strip()
    for parte in [abertura, corpo, *apoio]:
        if not parte or parte.lower() in texto.lower():
            continue
        if len(texto.split()) + len(parte.split()) > sobra:
            continue
        texto = f"{texto} {parte}".strip()
    return f"{texto} {fecho}".strip()


def legenda(categoria: str = "", ideia: str = "", indice: int = 0, venda: bool = False) -> str:
    """Texto do post. Sem preço e sem nome de produto: o que está na vitrine muda."""
    item = escolher(categoria)
    pedacos = frases(ideia)
    abertura = pedacos[indice % len(pedacos)] if pedacos else CORPO
    linhas = [
        entrada(indice),
        "",
        abertura,
        "",
        saida(indice, categoria, venda),
    ]
    # link de loja não vai na legenda: a palavra no comentário abre o direct
    return "\n".join(linhas)


def _por_nome(nome: str) -> dict:
    lista = vitrines()
    for item in lista:
        if item["nome"] == nome:
            return item
    return lista[0]


def por_palavra(texto: str) -> str:
    """Qual vitrine o comentário pediu. Devolve o nome, ou vazio."""
    baixo = " " + " ".join(str(texto or "").lower().split()) + " "
    for item in vitrines():
        for chave in [item["palavra"].lower(), *item["categorias"]]:
            if f" {chave} " in baixo or f" {chave}s " in baixo:
                return item["nome"]
    return ""


def resposta(nome: str = "") -> str:
    """O que vai no direct. Link solto não sai: a vitrine vai em botão."""
    item = _por_nome(nome)
    linhas = [ABERTURA, CORPO, ""]
    if item["link"]:
        linhas.append("Toca no botão aqui embaixo e cai direto na vitrine.")
        linhas.append("")
        linhas.append("Link de afiliado: eu recebo comissão se você comprar por ele, e o preço é o mesmo pra você.")
    else:
        linhas.append("A vitrine está fechando agora. Me chama daqui a pouco que eu te mando o link.")
    return "\n".join(linhas)


def botoes(nome: str = "") -> list[tuple[str, str]]:
    """O botão da vitrine: link nunca vai solto no texto."""
    item = _por_nome(nome)
    return [("Ver a vitrine", item["link"])] if item["link"] else []


def plano(duracao: float, tamanhos: tuple[int, ...] = (30, 15)) -> list[dict]:
    """Reparte o vídeo em cortes que não se repetem, alternando 30 s e 15 s."""
    plano, inicio, volta = [], 0.0, 0
    while inicio + 15 <= duracao:
        tamanho = tamanhos[volta % len(tamanhos)]
        if inicio + tamanho > duracao:
            tamanho = int(duracao - inicio)
        if tamanho < 15:
            break
        plano.append({"inicio": round(inicio, 1), "segundos": tamanho})
        inicio += tamanho
        volta += 1
    return plano


