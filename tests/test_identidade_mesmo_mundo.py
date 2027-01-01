"""Identidade Mesmo Mundo (dono 01/01/2027): vinheta com subtítulo
escrito e narrado na mesma voz, transição suave, brasão no canto o
vídeo inteiro, vinheta alterada no fecho e fecho em variação."""
import shutil
import subprocess
from pathlib import Path

import pytest

from novo import fala, midia

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"),
                                reason="sem ffmpeg no ambiente")


def _corpo(pasta: Path, largura=720, altura=1280, dur=6):
    destino = pasta / f"corpo-{largura}.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
         f"testsrc2=size={largura}x{altura}:rate=30:duration={dur}",
         "-f", "lavfi", "-i", f"sine=frequency=330:duration={dur}",
         "-shortest", "-c:v", "libx264", "-preset", "ultrafast",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000",
         "-ac", "2", str(destino)], check=True, capture_output=True)
    return destino


def _voz_falsa(texto, destino, modelo, teto=180):
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
         "sine=frequency=440:duration=1.2:sample_rate=44100",
         "-ac", "1", str(destino)], check=True, capture_output=True)
    return {"arquivo": str(destino), "texto": texto, "aprovado": True}


def test_assets_identidade_no_repo():
    pasta = Path(midia.__file__).resolve().parent.parent / "assets" / "mundo"
    assert (pasta / "brasao-pracinha.png.b64").stat().st_size > 50_000
    assert midia.brasao_para().exists()
    assert midia._subtitulo_vinheta("Epstein e Trump") == "Epstein e Trump"
    longo = midia._subtitulo_vinheta("Uma história muito longa sobre o "
                                     "arquivo secreto que ninguém abriu")
    assert len(longo) <= 42 and not longo.endswith((" ", ",", "-"))


def test_fecho_variacao_idempotente_um_cta():
    base = "Você sabe o que aconteceu? Ada escreveu o programa."
    fechado = midia.aplicar_fecho(base, "Ada Lovelace")
    assert midia.fecho_de(fechado)
    assert fechado.endswith(
        "Estamos no mesmo mundo? Segue aqui e comenta a palavra "
        "MUNDO que eu te mando o resto no direct.")
    assert fechado.count("comenta a palavra") == 1
    assert midia.aplicar_fecho(fechado, "Ada Lovelace") == fechado
    variacoes = {midia.fecho_para(str(i)) for i in range(40)}
    assert len(variacoes) >= 3


def test_prepend_identidade_completa(tmp_path, monkeypatch):
    monkeypatch.setattr(midia, "narrar_subtitulo", _voz_falsa)
    corpo = _corpo(tmp_path)
    resultado = midia.prepend_vinheta(
        corpo, corpo, tmp_path, teto=300, semente="epstein",
        subtitulo="Epstein e Trump", modelo=None)
    assert resultado["vinheta_mundo"] is True
    assert resultado["subtitulo_vinheta"] == "Epstein e Trump"
    assert resultado["subtitulo_inicio_s"] >= midia.VINHETA_S - 0.1
    assert resultado["subtitulo_clima"] == "ruim"
    assert resultado["subtitulo_segura_s"] == midia.SUBTITULO_SEGURA_S
    assert resultado["subtitulo_narrado"] is True
    assert resultado["brasao_pracinha"] is True
    assert resultado["transicao_suave"] is True
    assert resultado["vinheta_fecho"] is True
    esperado = (6 + midia.VINHETA_S + midia.SUBTITULO_SEGURA_S
                + midia.VINHETA_FECHO_S
                - 2 * midia.TRANSICAO_VINHETA_S - midia.TRANSICAO_S)
    assert abs(resultado["duracao_s"] - esperado) < 0.35
    ass = (tmp_path / "subtitulo-vinheta.ass").read_text(encoding="utf-8")
    assert "Epstein e Trump" in ass
    assert (tmp_path / "titulo-vinheta.png").stat().st_size > 1000
    # Brasão próprio mascarado; sem declarar, o canto reprova.
    assert midia._sem_marca_fonte(
        corpo, inicio=resultado["vinheta_s"],
        brasao_caixa=resultado["brasao_caixa"])["aprovado"] is True


def test_pronuncia_subtitulo_e_clima_titulo(tmp_path):
    # Legenda mantém o nome; a fala lê certo (dono 01/01/2027).
    assert fala.normalizar("Epstein versus Trump.") == \
        "Épstin versus Trâmp."
    assert midia.clima_titulo("Epstein versus Trump") == "ruim"
    assert midia.clima_titulo("Ada Lovelace") == "boa"
    assert midia.clima_titulo("Ada", clima="ruim") == "ruim"
    assert midia.clima_titulo("Crime", clima="boa") == "boa"
    for clima in ("ruim", "boa"):
        png = midia._titulo_png("Epstein versus Trump", clima,
                                tmp_path / f"titulo-{clima}.png",
                                720, 1280)
        assert png.stat().st_size > 1000
