"""Pracinha novo (motor): roteiro aprovado e banido fora da fonte."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from novo import fontes, midia


def test_banido_nunca_volta():
    # "ince" genérico saiu de propósito (19/12): banir o catálogo inteiro
    # era largo demais. O que fica é o material gasto, nomeado.
    assert "aranhas" in fontes.BANIDOS
    assert "orchidas" in fontes.BANIDOS
    assert "ince" not in fontes.BANIDOS


def test_roteiro_reprovado_nao_segue():
    try:
        midia.aprovar_roteiro({"roteiro": "curto demais"})
        raise AssertionError("devia reprovar")
    except RuntimeError:
        pass
