"""Roteiro do formato longo: validação antes de gastar render."""
import pytest

from novo import longo


def _roteiro(palavras=250):
    fala = "palavra " * palavras
    return {
        "titulo": "A história",
        "cenas": [
            {"fala": fala, "busca": ["guerra"]},
            {"fala": fala, "busca": ["batalha"]},
            {"fala": fala, "busca": ["vitoria"]},
        ],
    }


def test_aprovar_roteiro_valido():
    r = longo.aprovar(_roteiro())
    assert r["aprovado"] and r["titulo"] == "A história"


def test_cenas_demais_recusa():
    r = _roteiro()
    r["cenas"] = r["cenas"] * 6  # 18 cenas
    with pytest.raises(Exception):
        longo.aprovar(r)


def test_cena_sem_busca_recusa():
    r = _roteiro()
    r["cenas"][0]["busca"] = []
    with pytest.raises(Exception):
        longo.aprovar(r)


def test_texto_curto_demais_recusa():
    # 3 cenas x 30 palavras = 90, abaixo do mínimo de história
    r = {"titulo": "x", "cenas": [
        {"fala": "curta " * 30, "busca": ["a"]},
        {"fala": "curta " * 30, "busca": ["b"]},
        {"fala": "curta " * 30, "busca": ["c"]},
    ]}
    with pytest.raises(Exception):
        longo.aprovar(r)


def test_sem_titulo_recusa():
    r = _roteiro()
    r["titulo"] = ""
    with pytest.raises(Exception):
        longo.aprovar(r)
