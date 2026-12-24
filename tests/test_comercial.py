"""Comercial de produto: validação do pedido (sem ffmpeg/rede)."""
import pytest

from novo import comercial


def test_aprovar_completo():
    p = comercial.aprovar({
        "titulo": "Fone", "narracao": "Olha esse fone.",
        "imagens": ["https://x/1.jpg", "https://x/2.jpg"],
        "textos": {"titulo": "Fone TWS", "oferta": "R$ 39,90",
                   "cta": "Comenta VITRINE"},
        "chave": "abc"})
    assert p["narracao"] == "Olha esse fone."
    assert len(p["imagens"]) == 2
    assert p["chave"] == "abc"


def test_aprovar_exige_narracao_e_imagem():
    with pytest.raises(Exception):
        comercial.aprovar({"imagens": ["https://x/1.jpg"]})
    with pytest.raises(Exception):
        comercial.aprovar({"narracao": "oi"})


def test_aprovar_limita_imagens():
    p = comercial.aprovar({"narracao": "oi",
                           "imagens": [f"https://x/{i}.jpg"
                                       for i in range(10)]})
    assert len(p["imagens"]) == comercial.MAX_IMAGENS
