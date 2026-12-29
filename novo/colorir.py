"""Cena colorida -> folha de colorir (traço fechado, regiões pra tocar).

O pollinations entrega cena bonita mas nunca folha de colorir limpa:
contorno_de_imagem (edge detect cru) sai ralo e o app não consegue
preencher por toque. Aqui o caminho é gradiente por canal + limiar
por percentil + dilatação morfológica — fecha as frestas por onde a
cor vazaria e engrossa o traço pro dedo pequeno.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter


def _gradiente(img: Image.Image) -> np.ndarray:
    """Magnitude do gradiente por canal (pega borda de cor, não só
    de brilho): vermelho-ao-lado-de-azul tem gradiente mesmo com
    luminância parecida."""
    a = np.asarray(img.convert("RGB"), dtype=np.float32)
    dx = np.abs(np.diff(a, axis=1, prepend=a[:, :1]))
    dy = np.abs(np.diff(a, axis=0, prepend=a[:1, :]))
    return np.sqrt((dx ** 2).sum(axis=2) + (dy ** 2).sum(axis=2))


def _dilatar(wall: np.ndarray, vezes: int) -> np.ndarray:
    """Engrossa o traço: máximo numa janela 3x3 por iteração. Sem
    scipy — quatro shifts por volta."""
    w = wall.copy()
    for _ in range(vezes):
        d = w.copy()
        d[1:, :] |= w[:-1, :]
        d[:-1, :] |= w[1:, :]
        d[:, 1:] |= w[:, :-1]
        d[:, :-1] |= w[:, 1:]
        w = d
    return w


def folha_de_colorir(origem: str | Path, destino: str | Path,
                     espessura: int = 3, limiar_pct: float = 96.0,
                     desfoque: float = 3.0, cores: int = 8) -> Path:
    """Gera PNG de colorir: fundo branco, traço preto fechado.

    origem: cena colorida (jpg/png). destino: PNG da folha.
    espessura: iterações de dilatação do traço (1-4; 2 é o padrão
    pra dedo de criança). limiar_pct: quanto do gradiente vira traço
    (maior = menos detalhe, mais região fechada). cores: quantização
    pra poucos tons antes do traço — interior de cor chapada zera o
    gradiente, então o traço só nasce na fronteira verdadeira entre
    regiões (é o que fecha o desenho pra criança pequena).
    """
    img = Image.open(origem).convert("RGB")
    if cores and cores > 0:
        img = img.quantize(colors=cores, method=Image.Quantize.MEDIANCUT).convert("RGB")
    # leve desfoque mata o ruído de compressão JPG antes do gradiente
    if desfoque:
        img = img.filter(ImageFilter.GaussianBlur(desfoque))
    grad = _gradiente(img)
    corte = np.percentile(grad, limiar_pct)
    wall = grad >= corte
    wall = _dilatar(wall, espessura)
    # traço preto sobre branco; parede vira linha visível
    saida = np.where(wall, 0, 255).astype(np.uint8)
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(saida, "L").convert("RGB").save(destino, "PNG")
    return destino
