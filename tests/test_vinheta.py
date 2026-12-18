"""A capa é o personagem oficial sobre a chuva de código, sem tarja."""

import io

from PIL import Image

import vinheta


def test_quadro_da_capa_tem_o_personagem():
    arte = Image.open(io.BytesIO(vinheta.quadro("guerra", semente=7)))
    assert arte.size == (vinheta.LARGURA, vinheta.ALTURA)
    # azul dos olhos/sorriso e verde da chuva presentes na arte
    cores = arte.convert("RGB").getcolors(maxcolors=1_000_000)
    tem_azul = any(b > 180 and g > 90 and r < 90 for _, (r, g, b) in cores)
    tem_verde = any(g > 140 and r < 80 and b < 120 for _, (r, g, b) in cores)
    assert tem_azul and tem_verde
