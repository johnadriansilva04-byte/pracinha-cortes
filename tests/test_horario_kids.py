"""Kids cancelado (01/01/2027): motor rejeita a série e toda
montagem nasce com uma das duas vinhetas do dono na frente."""
import subprocess
from pathlib import Path

import pytest

from novo import midia
from novo.produzir import Motor


def test_motor_rejeita_kids(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    with pytest.raises(RuntimeError, match="Kids cancelado"):
        Motor().produzir(
            {"serie": "kids", "nome": "KIDS",
             "quando": "2027-01-02T11:30:00-03:00"},
            "kids-2027-01-02-1130", {"roteiro": "oi"})


def test_vinhetas_do_dono_no_repo():
    for nome in midia.VINHETAS:
        arquivo = (Path(midia.__file__).resolve().parent.parent
                   / "assets" / "mundo" / (nome + ".b64"))
        assert arquivo.exists() and arquivo.stat().st_size > 100_000
    assert midia.vinheta_para("a").name in midia.VINHETAS
    assert 4.0 <= midia.duracao(midia.vinheta_para("a")) <= 5.0
    assert midia.vinheta_para("a") == midia.vinheta_para("a")


def test_prepend_vinheta_curto_e_longo(tmp_path, monkeypatch):
    def voz_falsa(texto, destino, modelo, teto=180):
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
             "sine=frequency=440:duration=1:sample_rate=44100",
             "-ac", "1", str(destino)], check=True, capture_output=True)
        return {"arquivo": str(destino), "aprovado": True}
    monkeypatch.setattr(midia, "narrar_subtitulo", voz_falsa)
    for largura, altura in ((720, 1280), (1280, 720)):
        corpo = tmp_path / f"corpo-{largura}.mp4"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
             f"testsrc=size={largura}x{altura}:rate=30:duration=2",
             "-f", "lavfi", "-i", "sine=frequency=330:duration=2",
             "-shortest", "-c:v", "libx264", "-preset", "ultrafast",
             "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000",
             "-ac", "2", str(corpo)], check=True)
        resultado = midia.prepend_vinheta(
            corpo, corpo, tmp_path, teto=300, semente=f"s{largura}",
            largura=largura, altura=altura)
        assert resultado["vinheta_mundo"] is True
        assert 9.1 <= resultado["duracao_s"] <= 9.7  # corpo+vinheta+segura+fecho
        assert resultado["brasao_pracinha"] is True
        assert resultado["subtitulo_narrado"] is True
