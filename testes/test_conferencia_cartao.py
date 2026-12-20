"""Regressão 20/12: comercial inteiro em tela de texto passou.

A conferência confiava no carimbo e não remedia o vídeo final.
_fracao_cartao mede o arquivo pronto: cartão reprova, filme passa.
"""
import subprocess

from novo.midia import _fracao_cartao


def _video(destino, fonte, filtro=None):
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", fonte]
    if filtro:
        cmd += ["-vf", filtro]
    cmd += ["-t", "6", "-pix_fmt", "yuv420p", str(destino)]
    subprocess.run(cmd, check=True, timeout=120)


def test_tela_de_texto_reprova(tmp_path):
    texto = tmp_path / "texto.mp4"
    linhas = ",".join(
        f"drawtext=text='linha de credito {i} em ingles':"
        f"fontsize=44:fontcolor=white:x=20:y={30 + i * 72}"
        for i in range(16))
    _video(texto, "color=black:s=720x1280:r=10", linhas)
    assert _fracao_cartao(texto, 6) > 0.2


def test_filme_em_movimento_passa(tmp_path):
    filme = tmp_path / "filme.mp4"
    _video(filme, "testsrc2=s=720x1280:r=10")
    assert _fracao_cartao(filme, 6) <= 0.2
