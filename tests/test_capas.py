import io

from PIL import Image

import capas


def test_capa_sai_em_pe_com_tamanho_de_reel():
    imagem = Image.open(io.BytesIO(capas.gerar("cinema", 0)))
    assert imagem.size == (1080, 1920)
    assert imagem.format == "JPEG"


def test_variante_do_post_e_estavel_e_varia():
    item = {"id": "abc123", "serie": "cinema"}
    assert capas.variante_do_post(item) == capas.variante_do_post(dict(item))
    variantes = {capas.variante_do_post({"id": str(n), "serie": "cinema"}) for n in range(40)}
    assert len(variantes) > 1


def test_serie_desconhecida_nao_quebra():
    assert capas.gerar("serie-que-nao-existe", 3)
