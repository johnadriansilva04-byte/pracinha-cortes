"""Fundo psicodélico desenhado na hora: cada edição da série sai com uma arte diferente."""

import colorsys
import math
import random

from PIL import Image


def _pequeno(largura: int, altura: int) -> tuple[int, int]:
    return max(24, largura // 8), max(24, altura // 8)


def psicodelico(largura: int, altura: int, semente: int = 0, veu: float = 0.55) -> Image.Image:
    """Plasma colorido ampliado; o véu escuro mantém o texto legível por cima."""
    largura_baixa, altura_baixa = _pequeno(largura, altura)
    bruto = Image.new("RGB", (largura_baixa, altura_baixa))
    pontos = bruto.load()
    sorteio = random.Random(semente)
    f1, f2, f3 = (sorteio.uniform(1.5, 5.5) for _ in range(3))
    fase = sorteio.uniform(0, 2 * math.pi)
    giro = sorteio.choice((1, -1))

    for y in range(altura_baixa):
        v = y / altura_baixa
        for x in range(largura_baixa):
            u = x / largura_baixa
            a = (
                math.sin(f1 * u * 6.283 + fase)
                + math.sin(f2 * v * 6.283 - fase)
                + math.sin(f3 * (u + v) * 6.283 * giro)
            )
            b = math.sin(f2 * u * 6.283 - fase * 2) + math.sin(f1 * v * 6.283 + fase)
            matiz = (a / 3 + 0.5) % 1.0
            luz = 0.45 + 0.22 * (b / 2)
            r, g, bl = colorsys.hls_to_rgb(matiz, luz, 0.8)
            pontos[x, y] = (int(r * 255), int(g * 255), int(bl * 255))

    grande = bruto.resize((largura, altura), Image.BICUBIC)
    if veu <= 0:
        return grande
    return Image.blend(grande, Image.new("RGB", (largura, altura), "#0b0f0c"), veu)
