import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from novo import fontes, melhores

def _quadro(cor, texto=False):
    q = bytearray()
    for y in range(melhores.ALT):
        for x in range(melhores.LARG):
            if texto and 20 < y < 100 and y % 12 < 6 and 20 < x < 140 and x % 7 < 3:
                q += bytes((240, 240, 240))
            elif texto:
                q += bytes((15, 15, 15))
            else:
                v = cor + ((x * 7 + y * 13) % 60) - 30
                q += bytes((v, v, v))
    return bytes(q)

def test_quadro_solido_e_cartao_reprovam():
    solido = melhores.medir(bytes((128, 128, 128)) * melhores.LARG * melhores.ALT)
    assert solido["solido"]
    cartao = melhores.medir(_quadro(0, texto=True))
    assert cartao["cartao"], cartao
    cena = melhores.medir(_quadro(120))
    assert not cena["solido"] and not cena["cartao"]

def test_filme_fora_do_tema_reprova_no_gate():
    roteiro = {"termos_obrigatorios": ["brazil", "brasil"],
               "termos_proibidos": ["aranhas"]}
    assert fontes._tema_confere(roteiro, "ford film in brazil 1930")
    assert not fontes._tema_confere(roteiro, "traffic in new york 1930")
    assert not fontes._tema_confere(roteiro, "aranhas do brasil")
