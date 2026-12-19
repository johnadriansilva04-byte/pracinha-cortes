"""Voz local de reserva (Piper): episódio nunca sai mudo porque a rede falhou.

O edge-tts depende de websocket para fora; onde o proxy quebra o handshake
(provado na VM: WSServerHandshakeError 101), a voz simplesmente não saía e o
episódio nascia mudo aceito como ok. Com PIPER_MODEL apontando para um .onnx
local (e o pacote piper-tts instalado), a síntese roda na própria máquina.

Sem PIPER_MODEL ou sem o pacote, nada muda: devolve False e quem chamou
decide (reprovar alto, nunca entregar mudo em silêncio).

Lei do dono: tempo em toda requisição. A síntese roda em subprocesso com
teto duro — estourou, mata e pula, nunca segura a trava de render.
"""

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import imageio_ffmpeg

# Teto da síntese local inteira (carregar modelo + falar + converter).
TETO_PIPER_SEG = 90.0

# Roda no subprocesso: lê o texto do stdin, escreve o wav no caminho dado.
# Import guardado dos dois nomes do pacote (piper virou piper_tts).
_PROGRAMA = """
import sys, wave
modelo, destino = sys.argv[1], sys.argv[2]
texto = sys.stdin.read()
try:
    from piper_tts import PiperVoice
except ImportError:
    from piper import PiperVoice
voz = PiperVoice.load(modelo)
config = None
try:
    try:
        from piper_tts import SynthesisConfig
    except ImportError:
        from piper import SynthesisConfig
    # +8% de ritmo, igual ao VOZ_RATE padrão do edge: veterano vivo, não arrastado
    config = SynthesisConfig(length_scale=0.926)
except Exception:
    config = None
with wave.open(destino, "wb") as wav:
    if config is not None:
        voz.synthesize_wav(texto, wav, syn_config=config)
    else:
        voz.synthesize_wav(texto, wav)
"""


def modelo() -> Path | None:
    """O .onnx configurado, se existir de verdade no disco."""
    caminho = (os.environ.get("PIPER_MODEL") or "").strip()
    if not caminho:
        return None
    alvo = Path(caminho)
    return alvo if alvo.is_file() else None


def disponivel() -> bool:
    return modelo() is not None


def teto() -> float:
    try:
        return max(5.0, float(os.environ.get("PIPER_TETO_SEG") or TETO_PIPER_SEG))
    except ValueError:
        return TETO_PIPER_SEG


def falar(texto: str, destino: Path, teto_seg: float | None = None) -> bool:
    """Sintetiza `texto` em `destino` (mp3/wav) com a voz local. False = não saiu."""
    alvo_modelo = modelo()
    if alvo_modelo is None:
        print("[voz_local] PIPER_MODEL não configurado ou modelo ausente: sem voz local", flush=True)
        return False
    if not (texto or "").strip():
        print("[voz_local] texto vazio: nada para falar", flush=True)
        return False
    limite = teto_seg if teto_seg is not None else teto()
    comeco = time.monotonic()
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as pasta:
        wav = Path(pasta) / "voz.wav"
        try:
            resultado = subprocess.run(
                [sys.executable, "-c", _PROGRAMA, str(alvo_modelo), str(wav)],
                input=texto, capture_output=True, text=True, timeout=limite,
            )
        except subprocess.TimeoutExpired:
            print(f"[voz_local] piper estourou o teto de {limite:.0f}s e foi morto", flush=True)
            return False
        except Exception as exc:
            print(f"[voz_local] piper não rodou: {exc}", flush=True)
            return False
        if resultado.returncode != 0 or not wav.exists() or wav.stat().st_size <= 1000:
            detalhe = (resultado.stderr or "").strip()[-300:]
            print(f"[voz_local] piper falhou (código {resultado.returncode}): {detalhe}", flush=True)
            return False
        restante = limite - (time.monotonic() - comeco)
        if restante <= 2:
            print("[voz_local] piper comeu o teto inteiro: conversão não cabe", flush=True)
            return False
        if destino.suffix.lower() == ".wav":
            destino.write_bytes(wav.read_bytes())
        else:
            # quem consome espera mp3 (duração, marcas, emenda): converte de verdade
            try:
                conversao = subprocess.run(
                    [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-i", str(wav),
                     "-c:a", "libmp3lame", "-q:a", "2", str(destino)],
                    capture_output=True, text=True, timeout=restante,
                )
            except subprocess.TimeoutExpired:
                print("[voz_local] conversão wav->mp3 estourou o teto", flush=True)
                return False
            if conversao.returncode != 0:
                print(f"[voz_local] conversão falhou: {conversao.stderr[-300:]}", flush=True)
                return False
    saiu = destino.exists() and destino.stat().st_size > 1000
    if saiu:
        print(f"[voz_local] voz local saiu em {time.monotonic() - comeco:.1f}s", flush=True)
    else:
        print("[voz_local] voz local não saiu (arquivo vazio)", flush=True)
    return saiu
