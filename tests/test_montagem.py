"""Montagem sem capa na frente: o corpo abre em movimento, do tamanho dele."""

import re
import subprocess
import tempfile
from pathlib import Path

import imageio_ffmpeg

import montagem
import narracao


def _video(pasta: Path, segundos: int = 4) -> Path:
    destino = pasta / "corpo.mp4"
    subprocess.run(
        [
            imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", f"testsrc=size=720x1280:rate=30:duration={segundos}",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(destino),
        ],
        check=True,
        capture_output=True,
    )
    return destino


def _duracao(arquivo: Path) -> float:
    resultado = subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-i", str(arquivo)], capture_output=True, text=True
    )
    achado = re.search(r"Duration: (\d+):(\d+):([\d.]+)", resultado.stderr)
    if not achado:
        return 0.0
    return int(achado.group(1)) * 3600 + int(achado.group(2)) * 60 + float(achado.group(3))


def test_nenhuma_capa_entra_na_frente_do_corte(monkeypatch):
    # sem voz, a montagem devolve o corpo como ele é: nada prependido
    monkeypatch.setattr(narracao, "falar_sincrono", lambda texto, destino: False)
    with tempfile.TemporaryDirectory() as pasta:
        raiz = Path(pasta)
        corpo = _video(raiz, 4)
        foto = raiz / "capa.jpg"
        foto.write_bytes(b"foto-da-caixa")
        final = montagem.montar_corte(corpo, "blusa", 4, raiz / "final.mp4", capa=foto)
        assert final.exists() and final.stat().st_size > 0
        assert abs(_duracao(final) - 4) < 0.6
    assert not hasattr(montagem, "com_capa")
