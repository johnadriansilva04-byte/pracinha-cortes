"""Vitrine: o corte de afiliado abre com capa e fecha com a chamada da loja.

Pode haver várias vitrines (moda, calçado, casa...), cada uma com a sua palavra e o
seu link. O bot não vê produto nem preço: só o endereço geral. Então fala de
categoria e nunca de item, preço ou desconto.
"""

import io
import json
import os
import re

from PIL import Image, ImageDraw

import questao

LARGURA, ALTURA = 720, 1280
FUNDO = "#0b0d10"
TITULO = "#ffffff"
DESTAQUE = "#ffd166"

CATEGORIAS = ("roupa", "blusa", "calça", "vestido", "moda feminina", "achadinhos")

ABERTURA = "Aqui é o Pracinha. Sou gerente da loja de afiliados do Dr. John."
CORPO = "Clica e vê os melhores preços do mercado."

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
)

# A saída é sempre a mesma ideia: o que a pessoa achou e a palavra da série.
SAIDAS = (
    "Comenta aí o que você acha. E escreve {palavra} que eu te mando o link.",
    "Me diz nos comentários o que você achou. Escreve {palavra} que o link cai no seu direct.",
)

# Fim do dia e comercial: a conversa termina em compra.
VENDAS = (
    "Se você quer comprar agora, escreve {palavra} que eu te mando o link da {loja}.",
    "Quer levar? Comenta {palavra} e o link da {loja} vai no seu direct.",
)


def _limpa(item: dict, indice: int) -> dict:
    return {
        "nome": str(item.get("nome") or f"vitrine {indice + 1}").strip(),
        "palavra": str(item.get("palavra") or "VITRINE").strip().upper(),
        "link": str(item.get("link") or "").strip(),
        "loja": str(item.get("loja") or "Shopee").strip(),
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
            "link": (os.environ.get("VITRINE_LINK") or "").strip(),
            "loja": (os.environ.get("VITRINE_LOJA") or "Shopee").strip(),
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
    """O fecho: pede o comentário e a palavra. No fim do dia, chama para comprar."""
    item = escolher(categoria)
    modelo = (VENDAS if venda else SAIDAS)[indice % 2]
    return modelo.format(palavra=item["palavra"], loja=item["loja"])


def roteiro(
    segundos: int = 30, indice: int = 0, categoria: str = "", ideia: str = "", venda: bool = False
) -> str:
    """Entrada fixa, corpo com a ideia do doutor e saída que pede o comentário."""
    pedacos = frases(ideia)
    corpo = pedacos[indice % len(pedacos)] if pedacos else CORPO
    return f"{entrada(indice)} {corpo} {saida(indice, categoria, venda)}"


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
    if item["link"]:
        linhas.append(item["link"])
    linhas.append("")
    linhas.append("Link de afiliado: eu recebo comissão se você comprar por ele, e o preço é o mesmo pra você.")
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


def capa(titulo: str = "", categoria: str = "") -> bytes:
    """A capa do corte: fundo escuro, a palavra da vitrine em destaque."""
    imagem = Image.new("RGB", (LARGURA, ALTURA), FUNDO)
    desenho = ImageDraw.Draw(imagem)

    meio = ALTURA / 2
    for linha in range(ALTURA):
        longe = abs(linha - meio) / meio
        tom = int(12 + 18 * (1 - longe) ** 2)
        desenho.line([(0, linha), (LARGURA, linha)], fill=(tom, tom + 2, tom + 5))
    desenho.rectangle([28, 28, LARGURA - 28, ALTURA - 28], outline=DESTAQUE, width=2)

    alto = titulo or "SALVE!"
    fonte = questao._fonte_do_titulo(desenho, alto, LARGURA - 140, 96)
    largura = desenho.textlength(alto, font=fonte)
    desenho.text(((LARGURA - largura) / 2, meio - fonte.size * 1.2), alto, font=fonte, fill=TITULO)

    quem = "eu sou o Pracinha"
    fonte_quem = questao._fonte("DejaVuSans.ttf", 44)
    largura = desenho.textlength(quem, font=fonte_quem)
    desenho.text(((LARGURA - largura) / 2, meio - 24), quem, font=fonte_quem, fill=TITULO)
    convite = f"{categoria.upper()} · comenta {palavra(categoria)}" if categoria else f"comenta {palavra(categoria)}"
    fonte_convite = questao._fonte("DejaVuSans.ttf", 38)
    largura = desenho.textlength(convite, font=fonte_convite)
    desenho.text(((LARGURA - largura) / 2, meio + 40), convite, font=fonte_convite, fill=DESTAQUE)

    saida = io.BytesIO()
    imagem.save(saida, format="PNG", optimize=True)
    return saida.getvalue()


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


def capa_animada(frase: str, destino, segundos: float = 3.0, cor: str = "") -> "object":
    """Capa que se mexe: cada palavra entra crescendo, uma de cada vez.

    A capa é chamada, não repetição do que a voz fala: entra letra por letra e
    segura a atenção nos três primeiros segundos.
    """
    import subprocess
    from pathlib import Path

    from PIL import Image, ImageDraw

    FPS = 25
    L, A = LARGURA, ALTURA
    acento = cor or DESTAQUE
    palavras = [p for p in (frase or "SALVE!").split() if p]
    fonte_base = questao._fonte("DejaVuSans-Bold.ttf", 96)

    # distribui as palavras em linhas que caibam na largura
    medida = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    linhas, atual = [], []
    for palavra in palavras:
        teste = " ".join(atual + [palavra])
        if medida.textlength(teste, font=fonte_base) > L - 160 and atual:
            linhas.append(atual)
            atual = [palavra]
        else:
            atual.append(palavra)
    if atual:
        linhas.append(atual)

    total = len(palavras)
    quadros = int(segundos * FPS)
    comando = [
        "ffmpeg", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{L}x{A}",
        "-r", str(FPS), "-i", "-", "-an", "-c:v", "libx264", "-preset", "veryfast",
        "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(destino),
    ]
    processo = subprocess.Popen(comando, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL)
    indice = 0
    for quadro in range(quadros):
        t = quadro / FPS
        imagem = Image.new("RGB", (L, A), FUNDO)
        desenho = ImageDraw.Draw(imagem)
        for y in range(A):
            longe = abs(y - A / 2) / (A / 2)
            tom = int(10 + 22 * (1 - longe) ** 2)
            desenho.line([(0, y), (L, y)], fill=(tom, tom + 2, tom + 6))
        # zoom lento no fundo inteiro, pra capa nunca ficar parada
        desenho.rectangle([30, 30, L - 30, A - 30], outline=acento, width=3)

        altura_linha = fonte_base.size * 1.35
        topo = A / 2 - altura_linha * len(linhas) / 2
        for n_linha, linha in enumerate(linhas):
            texto_linha = " ".join(linha)
            largura_linha = medida.textlength(texto_linha, font=fonte_base)
            x = (L - largura_linha) / 2
            for palavra in linha:
                inicio = 0.15 + indice * 0.22
                avanco = min(1.0, max(0.0, (t - inicio) / 0.30))
                if avanco <= 0:
                    indice += 1
                    continue
                escala = 1.0 + 0.55 * (1 - avanco) ** 3
                fonte = questao._fonte("DejaVuSans-Bold.ttf", int(fonte_base.size * escala))
                largura = medida.textlength(palavra, font=fonte)
                cor_da_palavra = acento if indice == 0 else TITULO
                desenho.text((x + (medida.textlength(palavra, font=fonte_base) - largura) / 2,
                              topo + n_linha * altura_linha - (fonte.size - fonte_base.size) / 2),
                             palavra, font=fonte, fill=cor_da_palavra)
                x += medida.textlength(palavra + " ", font=fonte_base)
                indice += 1
        # barra de acento que cresce: dá o movimento de "locução"
        largura_barra = int((L - 120) * min(1.0, t / (segundos * 0.8)))
        desenho.rectangle([60, A - 220, 60 + largura_barra, A - 208], fill=acento)
        processo.stdin.write(imagem.tobytes())
        indice = 0
    processo.stdin.close()
    processo.wait()
    return Path(destino)
