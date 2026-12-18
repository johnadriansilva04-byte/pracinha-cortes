"""Fontes do motor: o desenho do vídeo não depende do código do bot."""

from pathlib import Path

from PIL import ImageDraw, ImageFont

FONTES_DIR = Path(__file__).with_name("assets") / "fontes"


def _fonte(nome: str, tamanho: int) -> ImageFont.FreeTypeFont:
    caminho = FONTES_DIR / nome
    if not caminho.exists():
        caminho = FONTES_DIR / "DejaVuSans.ttf"
    if caminho.exists():
        return ImageFont.truetype(str(caminho), tamanho)
    return ImageFont.load_default(size=tamanho)


def _quebrar(texto: str, fonte, largura: int, desenho: ImageDraw.ImageDraw) -> list[str]:
    linhas, atual = [], ""
    for palavra in texto.split():
        teste = f"{atual} {palavra}".strip()
        if desenho.textlength(teste, font=fonte) <= largura or not atual:
            atual = teste
        else:
            linhas.append(atual)
            atual = palavra
    if atual:
        linhas.append(atual)
    return linhas


def _fonte_do_titulo(desenho, texto: str, largura: int, tamanho: int = 32):
    while tamanho > 18:
        fonte = _fonte("DejaVuSans-Bold.ttf", tamanho)
        if desenho.textlength(texto, font=fonte) <= largura:
            return fonte
        tamanho -= 2
    return _fonte("DejaVuSans-Bold.ttf", 18)
