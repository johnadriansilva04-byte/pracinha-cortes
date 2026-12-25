"""Voz padrao do Pracinha: Kokoro-82M pm_santa, local, sem pitch forcado.

Escolha do dono em 21/12/2026 entre amostras (voz E): masculina pt,
grave, pausas naturais por pontuacao. Substitui o
edge-tts Antonio com pitch/rate forcados e o Piper faber, rejeitados
por soarem feios/roboticos. Gratis (Apache 2.0), roda em CPU, sem
limite de uso e sem rede depois do primeiro download do modelo
(92+28 MB, baixado sozinho pra dados/voz/; nada pro dono configurar).

Lei do dono: tempo em toda requisicao. A sintese roda em subprocesso
com teto duro — estourou, mata e quem chamou cai pra reserva.
"""

import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import imageio_ffmpeg

VOZ = "pm_santa"
SPEED = 1.06
LANG = "pt-br"
TETO_SEG = 300.0
PAUSAS = {".": 0.26, "?": 0.34, "!": 0.30}

_URLS = {
    "kokoro-v1.0-quantized.onnx":
        "https://github.com/thewh1teagle/kokoro-onnx/releases/download/"
        "model-files-v1.0/kokoro-v1.0-quantized.onnx",
    "voices-v1.0.bin":
        "https://github.com/thewh1teagle/kokoro-onnx/releases/download/"
        "model-files-v1.0/voices-v1.0.bin",
}

# Roda no subprocesso: le frases do stdin (uma por linha), escreve
# frase-N.wav na pasta dada. Sem pitch forcado, sem acelerar pra caber.
_PROGRAMA = """
import sys, wave
from pathlib import Path
from kokoro_onnx import Kokoro
modelo, vozes, pasta = sys.argv[1], sys.argv[2], Path(sys.argv[3])
kokoro = Kokoro(modelo, vozes)
velocidade = float(sys.argv[4])
frases = [l.strip() for l in sys.stdin.read().splitlines() if l.strip()]
for i, frase in enumerate(frases):
    amostras, sr = kokoro.create(frase, voice="pm_santa", speed=velocidade, lang="pt-br")
    pcm = (amostras.clip(-1, 1) * 32767).astype("<i2")
    with wave.open(str(pasta / f"frase-{i}.wav"), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(pcm.tobytes())
print(len(frases))
"""


def _pasta_modelo() -> Path:
    env = (os.environ.get("KOKORO_MODEL") or "").strip()
    if env:
        return Path(env).parent
    dados = Path(os.environ.get("DATA_DIR") or "/data")
    return dados / "voz"


def arquivos() -> tuple[Path, Path]:
    """Modelo+vozes: cache local ou download uma unica vez."""
    pasta = _pasta_modelo()
    if all((pasta / nome).is_file() for nome in _URLS):
        return pasta / "kokoro-v1.0-quantized.onnx", pasta / "voices-v1.0.bin"
    pasta.mkdir(parents=True, exist_ok=True)
    for nome, url in _URLS.items():
        destino = pasta / nome
        if destino.is_file():
            continue
        req = urllib.request.Request(url, headers={"User-Agent": "PracinhaMotor/1.0"})
        with urllib.request.urlopen(req, timeout=300) as r:
            destino.write_bytes(r.read())
    return pasta / "kokoro-v1.0-quantized.onnx", pasta / "voices-v1.0.bin"


def disponivel() -> bool:
    try:
        import kokoro_onnx  # noqa: F401
        return True
    except ImportError:
        return False


def teto() -> float:
    try:
        return max(30.0, float(os.environ.get("KOKORO_TETO_SEG") or TETO_SEG))
    except ValueError:
        return TETO_SEG


def _frases(texto: str) -> list[str]:
    import re
    return [f.strip() for f in re.findall(r"[^.!?]+[.!?]+|[^.!?]+$", texto.strip())
            if f.strip()]


def _duracao(arquivo: Path) -> float:
    import re
    try:
        r = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-i", str(arquivo)],
                           capture_output=True, text=True, timeout=30)
    except Exception:
        return 0.0
    achado = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", r.stderr)
    if not achado:
        return 0.0
    return int(achado.group(1)) * 3600 + int(achado.group(2)) * 60 + float(achado.group(3))


def falar(texto: str, destino: Path, teto_seg: float | None = None) -> bool:
    """Sintetiza `texto` em `destino` (mp3/wav) com Kokoro pm_santa.

    Fala curta demais pra janela de 35s refaz em ritmo natural (1,0) em
    vez de ser desacelerada depois: atempo abaixo de 1 arrastava a voz.
    """
    if not _falar_com(texto, destino, SPEED, teto_seg):
        return False
    d = _duracao(Path(destino))
    if d and d < 34.0 and SPEED > 1.0:
        alvo = max(1.0, SPEED * d / 36.0)
        if alvo < SPEED - 0.005:
            print(f"[voz_kokoro] {d:.1f}s curto demais: refazendo a {alvo:.2f}",
                  flush=True)
            return _falar_com(texto, destino, alvo, teto_seg)
    return True


def _falar_com(texto: str, destino: Path, velocidade: float,
               teto_seg: float | None = None) -> bool:
    if not disponivel():
        print("[voz_kokoro] kokoro-onnx nao instalado: sem voz padrao", flush=True)
        return False
    frases = _frases(texto or "")
    if not frases:
        return False
    limite = teto_seg if teto_seg is not None else teto()
    comeco = time.monotonic()
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    try:
        modelo, vozes = arquivos()
    except Exception as exc:
        print(f"[voz_kokoro] modelo nao baixou: {exc}", flush=True)
        return False
    with tempfile.TemporaryDirectory() as pasta:
        try:
            resultado = subprocess.run(
                [sys.executable, "-c", _PROGRAMA, str(modelo), str(vozes),
                 pasta, f"{velocidade:.3f}"],
                input="\n".join(frases), capture_output=True, text=True,
                timeout=limite,
            )
        except subprocess.TimeoutExpired:
            print(f"[voz_kokoro] estourou o teto de {limite:.0f}s e foi morto", flush=True)
            return False
        partes = [Path(pasta) / f"frase-{i}.wav" for i in range(len(frases))]
        if resultado.returncode != 0 or not all(
                p.is_file() and p.stat().st_size > 1000 for p in partes):
            detalhe = (resultado.stderr or "").strip()[-300:]
            print(f"[voz_kokoro] nao saiu (codigo {resultado.returncode}): {detalhe}",
                  flush=True)
            return False
        # Cola frase a frase com a pausa natural da pontuacao e pos
        # limpo (highpass + compressao suave); loudnorm final e da mix.
        entradas, filtros = [], []
        for i, (parte, frase) in enumerate(zip(partes, frases)):
            entradas += ["-i", str(parte)]
            pausa = 0.0 if i == len(frases) - 1 else PAUSAS.get(frase[-1], 0.38)
            aparo = ("silenceremove=start_periods=1:start_silence=0.03:"
                     "start_threshold=-45dB,areverse,"
                     "silenceremove=start_periods=1:start_silence=0.03:"
                     "start_threshold=-45dB,areverse")
            filtros.append(f"[{i}:a]{aparo},apad=pad_dur={pausa}[f{i}]")
        filtros.append("".join(f"[f{i}]" for i in range(len(frases)))
                       + f"concat=n={len(frases)}:v=0:a=1,"
                         # Afftdn tira o chiado de fundo do TTS; o gate fecha
                         # o piso entre frases pra ele não voltar na pausa.
                         "afftdn=nr=12:nf=-38,"
                         "agate=threshold=0.006:ratio=2:range=0.04,"
                         "highpass=f=75,lowpass=f=15500,"
                         "acompressor=threshold=0.125:ratio=2:attack=8:"
                         "release=140:makeup=1.05[voz]")
        restante = limite - (time.monotonic() - comeco)
        if restante <= 5:
            print("[voz_kokoro] sintese comeu o teto: colagem nao cabe", flush=True)
            return False
        codec = (["-c:a", "pcm_s16le"] if destino.suffix.lower() == ".wav"
                 else ["-c:a", "libmp3lame", "-q:a", "2"])
        try:
            colagem = subprocess.run(
                [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-v", "error"] + entradas +
                ["-filter_complex", ";".join(filtros), "-map", "[voz]",
                 "-ar", "44100", "-ac", "1"] + codec + [str(destino)],
                capture_output=True, text=True, timeout=restante,
            )
        except subprocess.TimeoutExpired:
            print("[voz_kokoro] colagem estourou o teto", flush=True)
            return False
        if colagem.returncode != 0:
            print(f"[voz_kokoro] colagem falhou: {colagem.stderr[-300:]}", flush=True)
            return False
    saiu = destino.exists() and destino.stat().st_size > 1000
    if saiu:
        print(f"[voz_kokoro] voz pm_santa saiu em {time.monotonic() - comeco:.1f}s",
              flush=True)
    return saiu
