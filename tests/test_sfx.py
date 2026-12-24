"""Efeitos sonoros: sintetizados, no lugar certo e sem estourar."""
import array
import wave

from novo import sfx


def _ler(caminho):
    with wave.open(str(caminho)) as w:
        assert w.getnchannels() == 1
        assert w.getframerate() == sfx.TAXA
        return array.array("h", w.readframes(w.getnframes()))


def _rms(amostras, taxa, inicio_s, fim_s):
    trecho = amostras[int(inicio_s * taxa):int(fim_s * taxa)]
    if not trecho:
        return 0.0
    return (sum(v * v for v in trecho) / len(trecho)) ** 0.5


def test_faixa_tem_a_duracao_pedida(tmp_path):
    r = sfx.faixa([], 2.5, tmp_path / "vazio.wav")
    assert abs(r["duracao_s"] - 2.5) < 0.01
    assert r["eventos"] == []


def test_cada_efeito_cai_no_instante_pedido(tmp_path):
    destino = tmp_path / "fx.wav"
    r = sfx.faixa([{"tipo": "hit", "em": 0.0},
                   {"tipo": "whoosh", "em": 2.0},
                   {"tipo": "pop", "em": 3.0}], 4.0, destino)
    assert [e["tipo"] for e in r["eventos"]] == ["hit", "whoosh", "pop"]
    amostras = _ler(destino)
    # o ataque do whoosh é o ponto mais forte dele: ali tem energia,
    # e 1s antes só tem silêncio (o hit do começo já morreu)
    no_whoosh = _rms(amostras, sfx.TAXA, 2.0, 2.3)
    silencio = _rms(amostras, sfx.TAXA, 1.0, 1.7)
    assert no_whoosh > 10 * silencio
    assert _rms(amostras, sfx.TAXA, 0.0, 0.2) > 100


def test_tipo_desconhecido_e_ignorado(tmp_path):
    r = sfx.faixa([{"tipo": "explosao", "em": 1.0}], 2.0, tmp_path / "x.wav")
    assert r["eventos"] == []


def test_evento_depois_do_fim_e_descartado(tmp_path):
    r = sfx.faixa([{"tipo": "pop", "em": 30.0}], 1.0, tmp_path / "x.wav")
    assert r["eventos"] == []
    assert abs(r["duracao_s"] - 1.0) < 0.01


def test_nunca_estoura(tmp_path):
    eventos = [{"tipo": "hit", "em": 0.0}, {"tipo": "hit", "em": 0.01},
               {"tipo": "whoosh", "em": 0.02}, {"tipo": "pop", "em": 0.03}]
    destino = tmp_path / "cheio.wav"
    sfx.faixa(eventos, 1.0, destino)
    amostras = _ler(destino)
    assert max(abs(v) for v in amostras) <= int(0.9 * 32767)
