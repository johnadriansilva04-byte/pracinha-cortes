"""Trava no motor: abertura solida reprova, banido do cofre nao busca."""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from novo import fontes, midia


def _video(tmp_path, nome, fonte):
    destino = tmp_path / nome
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", fonte,
         "-t", "3", "-pix_fmt", "yuv420p", str(destino)],
        check=True, timeout=60)
    return destino


def test_abertura_solida_reprova(tmp_path):
    bege = _video(tmp_path, "bege.mp4",
                  "color=c=0xE8DCC0:s=720x1280:r=24")
    abertura = midia._abertura(bege)
    assert abertura["aprovada"] is False
    assert abertura["solidos_ou_cartao"] >= 1


def test_abertura_movimento_aprova(tmp_path):
    vivo = _video(tmp_path, "vivo.mp4",
                  "testsrc2=s=720x1280:r=24")
    assert midia._abertura(vivo)["aprovada"] is True


def test_banido_generico_ince_saiu():
    # Banir catalogo INCE inteiro foi largo demais (dono, 19/12).
    assert "ince" not in fontes.BANIDOS
    assert "aranhas" in fontes.BANIDOS
