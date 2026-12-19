"""Pracinha novo (motor): roteiro aprovado e banido fora da fonte."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from novo import fontes, midia


def test_banido_nunca_volta():
    assert "aranhas" in fontes.BANIDOS
    assert "ince" in fontes.BANIDOS


def test_roteiro_reprovado_nao_segue():
    try:
        midia.aprovar_roteiro({"roteiro": "curto demais"})
        raise AssertionError("devia reprovar")
    except RuntimeError:
        pass


class _Registro:
    def gravar(self, *args):
        pass


def test_baixar_recusa_mp4_acima_do_teto(monkeypatch, tmp_path):
    """Comercial: candidato gigante pula pro próximo, nunca trava a vaga."""
    monkeypatch.setattr(
        fontes, "_get_json",
        lambda url, teto=30: {"files": [
            {"name": "gigante.mp4",
             "size": str(fontes.TETO_MP4_BYTES + 1)}]})
    try:
        fontes.baixar({"identifier": "gigante", "title": "Gigante",
                       "licenca": "dominio_publico", "pontos": 5},
                      tmp_path, _Registro())
        raise AssertionError("devia recusar pelo teto")
    except RuntimeError as exc:
        assert "teto" in str(exc)
