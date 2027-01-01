"""Regressao trecho fora da janela medida (01/01/2027).

A janela era medida arredondando pra baixo (cena de 8,8s medida
em 8s) e o trecho era deslocado pra tras quando passava do fim do
filme: o corte entrava em trecho nao conferido, cartao/creditos
inclusive, e a conferencia aprovava o torto.
"""
import pytest

from novo import melhores


def _janela(inicio):
    media = {"desvio": 40.0, "nitidez": 10.0, "movimento": 5.0,
             "pele": 0.05, "media": 110.0}
    return {"inicio_s": inicio, "fim_s": inicio + 10.0,
            "desvio": 40.0, "media": 110.0, "nitidez": 10.0,
            "movimento": 5.0, "pele": 0.05, "_media": media}


def test_trecho_comeca_onde_foi_medido(monkeypatch):
    monkeypatch.setattr(melhores, "analisar",
                        lambda *a, **k: [_janela(10.0), _janela(30.0),
                                         _janela(50.0)])
    sel = melhores.selecionar("filme.mp4", 100.0, 26.4,
                              roteiro={"cenas": [{}, {}, {}]})
    inicios = [t["inicio_s"] for t in sel["trechos"]]
    assert set(inicios) <= {10.0, 30.0, 50.0}
    assert all(t["duracao_s"] == 8.8 for t in sel["trechos"])


def test_janela_que_passa_do_fim_nao_desloca_pra_tras(monkeypatch):
    # Unica janela comeca a 90s num filme de 96s: cena de 8,8s nao
    # cabe. Antes deslocava pra 87,2s (trecho nao medido) e
    # entregava; agora reprova alto pra pular de candidato.
    monkeypatch.setattr(melhores, "analisar",
                        lambda *a, **k: [_janela(90.0)])
    with pytest.raises(RuntimeError, match="faltou trecho bom"):
        melhores.selecionar("filme.mp4", 96.0, 44.0,
                            roteiro={"cenas": [{}] * 5})
