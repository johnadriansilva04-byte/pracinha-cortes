"""Vigia nao derruba render: /saude diz se o motor esta ocupado."""
import worker_cortes


def test_saude_mostra_ocupado():
    dados = worker_cortes.saude()
    assert dados["ok"] is True
    assert dados["ocupado"] is False
