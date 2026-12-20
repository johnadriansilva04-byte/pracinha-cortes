"""Audiovisual: corta e junta, narra, legenda, música, capa, conferência.

Cada função confere a entrada aprovada e reprova alto. Padrão do dono:
35-50s, filme do tema desde o 1º quadro, sem caixa/capa colorida,
série e legenda pequenas, música audível sob a voz, um CTA só.
"""
import json
import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

from . import melhores

MUSICA = {
    "titulo": "Banda do Batalhão Naval — Capitão Caçula (1918)",
    "licenca": "dominio_publico",
    "url": "https://archive.org/download/sem-titulo_202208/sem-t%C3%ADtulo.mp3",
}


def rodar(cmd, teto, etapa):
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=teto)
    if r.returncode != 0:
        raise RuntimeError(f"{etapa}: {r.stderr.strip()[-400:]}")
    return r


def duracao(arquivo):
    r = rodar(["ffprobe", "-v", "error", "-show_entries", "format=duration",
               "-of", "csv=p=0", str(arquivo)], 60, "ffprobe")
    return float(r.stdout.strip())


def aprovar_roteiro(roteiro):
    texto = roteiro["roteiro"]
    palavras = len(texto.split())
    problemas = []
    if not 85 <= palavras <= 125:
        problemas.append(f"{palavras} palavras fora de 85-125")
    if texto.count("Comenta a palavra") != 1:
        problemas.append("CTA nao e unico")
    if "sim ou não" in texto.lower():
        problemas.append("frase pronta proibida")
    if "?" not in texto:
        problemas.append("sem pergunta especifica")
    if problemas:
        raise RuntimeError("roteiro reprovado: " + "; ".join(problemas))
    return {**roteiro, "palavras": palavras, "aprovado": True}


def cortar(filme, destino: Path, segundos=52, teto=300, roteiro=None):
    """Melhores partes do filme, cena a cena, em 9:16.

    Nada de inicio fixo: melhores.selecionar mede movimento, nitidez,
    contraste e rosto/acao, reprova solido/cartao/creditos e casa cada
    cena do roteiro com o trecho. Sem trecho bom, erro alto aqui -
    filme fora do tema nao chega na fila.
    """
    if not filme.get("aprovado"):
        raise RuntimeError("corte: filme nao aprovado")
    selecao = melhores.selecionar(
        filme["arquivo"], filme["duracao_s"], segundos,
        roteiro=roteiro, teto=teto)
    entradas, filtros = [], []
    for i, trecho in enumerate(selecao["trechos"]):
        entradas += ["-ss", str(trecho["inicio_s"]), "-t",
                     str(trecho["duracao_s"]), "-i", filme["arquivo"]]
        filtros.append(
            f"[{i}:v]crop='min(iw,ih*9/16)':ih,scale=720:1280,fps=30,"
            f"setsar=1[v{i}]")
    filtros.append("".join(f"[v{i}]" for i in range(len(selecao["trechos"])))
                   + f"concat=n={len(selecao['trechos'])}:v=1:a=0[vout]")
    rodar(["ffmpeg", "-y", "-v", "error"] + entradas +
          ["-filter_complex", ";".join(filtros), "-map", "[vout]",
           "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
           "-threads", "2", str(destino)], teto, "corte")
    # Movimento provado no corte final: sem congelamento >=2s.
    r = subprocess.run(
        ["ffmpeg", "-i", str(destino), "-vf", "freezedetect=n=-50dB:d=2",
         "-f", "null", "-"], capture_output=True, text=True, timeout=180)
    paradas = r.stderr.count("freeze_start")
    if paradas:
        raise RuntimeError(f"corte reprovado: {paradas} congelamento(s)")
    return {"arquivo": str(destino), "duracao_s": duracao(destino),
            "trechos": selecao["trechos"],
            "janelas_aprovadas": selecao["janelas_aprovadas"],
            "congelamentos": 0, "aprovado": True}


def _python_piper():
    candidatos = [sys.executable,
                  str(Path.home() / "workspace/projects/.venv-pracinha/bin/python")]
    for py in candidatos:
        r = subprocess.run([py, "-c", "import piper"], capture_output=True, timeout=60)
        if r.returncode == 0:
            return py
    raise RuntimeError("voz: piper nao encontrado")


def _narrar_edge(roteiro, destino: Path, teto=180):
    """Voz de veterano pelo edge-tts (já vinha nas dependências do motor).

    Sem PIPER_MODEL na máquina, é este o caminho: nada pro dono
    configurar. Ajusta a velocidade rumo a 42s, igual ao Piper.
    """
    destino_mp3 = destino.with_suffix(".mp3")
    taxa = 0
    for _ in range(3):
        sinal = f"+{taxa}%" if taxa >= 0 else f"{taxa}%"
        r = subprocess.run(
            [sys.executable, "-m", "edge_tts", "--voice",
             "pt-BR-AntonioNeural", f"--rate={sinal}",
             "--text", roteiro["roteiro"], "--write-media", str(destino_mp3)],
            capture_output=True, text=True, timeout=teto)
        if r.returncode != 0:
            raise RuntimeError(f"voz edge: {r.stderr.strip()[-300:]}")
        rodar(["ffmpeg", "-y", "-v", "error", "-i", str(destino_mp3),
               "-ar", "22050", "-ac", "1", str(destino)], 120, "voz-wav")
        d = duracao(destino)
        if 35 <= d + 0.8 <= 50:
            return {"arquivo": str(destino), "duracao_s": d,
                    "escala": taxa, "aprovado": True, "fonte": "edge-tts"}
        taxa = int(min(max(taxa + (d - 42.0) / max(d, 1) * 100, -25), 40))
    raise RuntimeError(f"voz reprovada: {d:.1f}s fora da faixa 35-50s")


def narrar(roteiro, destino: Path, modelo, teto=180):
    if not roteiro.get("aprovado"):
        raise RuntimeError("voz: roteiro nao aprovado")
    if not modelo or not Path(modelo).exists():
        return _narrar_edge(roteiro, destino, teto)
    py = _python_piper()
    escala = 1.0
    for _ in range(3):
        r = subprocess.run(
            [py, "-m", "piper", "-m", str(modelo), "-f", str(destino),
             "--length-scale", str(escala), "--sentence-silence", "0.25"],
            input=roteiro["roteiro"], capture_output=True, text=True, timeout=teto)
        if r.returncode != 0:
            raise RuntimeError(f"voz: {r.stderr.strip()[-300:]}")
        d = duracao(destino)
        if 35 <= d + 0.8 <= 50:
            return {"arquivo": str(destino), "duracao_s": d,
                    "escala": escala, "aprovado": True}
        # ajusta a velocidade rumo a 42s, sem deformar (teto 1.35)
        escala = min(max(escala * 42.0 / max(d, 1), 0.8), 1.35)
    raise RuntimeError(f"voz reprovada: {d:.1f}s fora da faixa 35-50s")


def legenda(roteiro, voz, nome_serie, destino: Path):
    if not voz.get("aprovado"):
        raise RuntimeError("legenda: voz nao aprovada")
    palavras = roteiro["roteiro"].split()
    trechos = [" ".join(palavras[i:i + 5]) for i in range(0, len(palavras), 5)]
    total = voz["duracao_s"]
    linhas = [
        "[Script Info]", "ScriptType: v4.00+", "PlayResX: 720", "PlayResY: 1280", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV",
        "Style: Legenda,DejaVu Sans,32,&H00FFFFFF,&H00000000,&H00000000,1,1,2,0,2,30,30,60",
        "Style: Serie,DejaVu Sans,26,&H00FFFFFF,&H00000000,&H00000000,1,1,2,0,8,30,30,40",
        "", "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        f"Dialogue: 0,0:00:00.00,{_tempo(total + 0.8)},Serie,,0,0,0,,{nome_serie}",
    ]
    feita = 0
    for trecho in trechos:
        fim = feita + total * len(trecho.split()) / len(palavras)
        linhas.append(f"Dialogue: 0,{_tempo(feita + 0.05)},{_tempo(fim + 0.05)},Legenda,,0,0,0,,{trecho}")
        feita = fim
    destino.write_text("\n".join(linhas), encoding="utf-8")
    return {"arquivo": str(destino), "trechos": len(trechos), "aprovado": True}


def _tempo(s):
    m, seg = divmod(s, 60)
    return f"0:{int(m):02d}:{seg:05.2f}"


def _musica(destino: Path, teto=120):
    if destino.exists() and destino.stat().st_size > 100_000:
        return destino
    req = urllib.request.Request(MUSICA["url"], headers={"User-Agent": "PracinhaNovo/1.0"})
    with urllib.request.urlopen(req, timeout=teto) as r:
        destino.write_bytes(r.read())
    return destino


def montar(corte, voz, leg, destino: Path, pasta: Path, teto=300):
    for nome, parte in (("corte", corte), ("voz", voz), ("legenda", leg)):
        if not parte.get("aprovado"):
            raise RuntimeError(f"montagem: {nome} nao aprovado")
    total = voz["duracao_s"] + 0.8
    if not 35 <= total <= 50:
        raise RuntimeError(f"montagem: total {total:.1f}s fora de 35-50s")
    musica = _musica(pasta / "musica-fonte.mp3")
    stem = pasta / "musica-stem.wav"
    filtro = (
        "[1:a]adelay=50|50,apad=whole_dur={t},asplit=2[voz][vozsc];"
        "[2:a]aloop=loop=-1:size=2e9,atrim=0:{t},volume=-7dB,"
        "afade=t=in:d=1,afade=t=out:st={fade}:d=2[mus];"
        "[mus][vozsc]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=300[musd];"
        "[musd]asplit=2[stem][musmix];"
        "[voz][musmix]amix=inputs=2:duration=first:normalize=0,"
        "loudnorm=I=-14:TP=-1.5:LRA=11[aout]"
    ).format(t=total, fade=max(total - 2, 0))
    rodar(["ffmpeg", "-y", "-v", "error",
           "-i", corte["arquivo"], "-i", voz["arquivo"], "-i", str(musica),
           "-filter_complex",
           f"[0:v]trim=0:{total},subtitles={leg['arquivo']}[vout];" + filtro,
           "-map", "[vout]", "-map", "[aout]",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-threads", "2",
           "-c:a", "aac", "-b:a", "160k", "-shortest", str(destino),
           "-map", "[stem]", "-c:a", "pcm_s16le", str(stem)], teto, "montagem")
    return {"arquivo": str(destino), "duracao_s": duracao(destino),
            "musica": MUSICA, "stem": str(stem),
            "trechos_aprovados": bool(corte.get("trechos")),
            "aprovado": True}


def capa(corte, montagem, destino: Path, teto=120):
    """Quadro bom do próprio vídeo, sem arte/texto."""
    meio = min(montagem["duracao_s"] / 3, 10)
    rodar(["ffmpeg", "-y", "-v", "error", "-ss", str(meio),
           "-i", corte["arquivo"], "-frames:v", "1", "-q:v", "3", str(destino)],
          teto, "capa")
    return {"arquivo": str(destino), "segundo": meio, "aprovado": True}


def _silencio_inicial(arquivo):
    """Segundos de silencio antes do primeiro som (gancho atrasado)."""
    r = subprocess.run(
        ["ffmpeg", "-i", str(arquivo), "-af",
         "silencedetect=noise=-45dB:d=0.05", "-f", "null", "-"],
        capture_output=True, text=True, timeout=120)
    m = re.search(r"silence_start:\s*0(?:\.0+)?\b.*?silence_end:\s*([\d.]+)",
                  r.stderr, re.S)
    return float(m.group(1)) if m else 0.0


def _media_db(arquivo):
    r = subprocess.run(["ffmpeg", "-i", str(arquivo), "-af", "volumedetect",
                        "-f", "null", "-"], capture_output=True, text=True, timeout=120)
    m = re.search(r"mean_volume:\s*(-?[\d.]+) dB", r.stderr)
    return float(m.group(1)) if m else -99.0


def conferir(roteiro, filme, montagem, cap, destino_quadros: Path):
    """Conferência item a item; reprova alto se qualquer item falhar."""
    arquivo = montagem["arquivo"]
    r = rodar(["ffprobe", "-v", "error", "-show_entries",
               "stream=codec_type,width,height", "-show_entries", "format=duration",
               "-of", "json", arquivo], 60, "conferencia")
    dados = json.loads(r.stdout)
    video = next((s for s in dados["streams"] if s["codec_type"] == "video"), {})
    trilhas_audio = sum(1 for s in dados["streams"]
                        if s["codec_type"] == "audio")
    tem_audio = trilhas_audio >= 1
    silencio_inicial = _silencio_inicial(arquivo)
    d = float(dados["format"]["duration"])
    stem_db = _media_db(montagem["stem"])
    itens = {
        "duracao_35_50": 35 <= d <= 50,
        "resolucao_720x1280": (video.get("width"), video.get("height")) == (720, 1280),
        "audio_presente": tem_audio,
        "uma_trilha_audio_mixada": trilhas_audio == 1,
        "sem_silencio_inicial": silencio_inicial < 0.25,
        "trechos_melhores_aprovados": bool(
            montagem.get("trechos_aprovados")),
        "filme_do_tema": bool(filme.get("tema_aprovado")),
        "musica_audivel_stem": stem_db > -40,
        "roteiro_aprovado": bool(roteiro.get("aprovado")),
        "filme_com_licenca": bool(filme.get("licenca")),
        "capa_do_video": Path(cap["arquivo"]).exists(),
    }
    rodar(["ffmpeg", "-y", "-v", "error", "-i", arquivo,
           "-vf", "fps=1/8,scale=180:320,tile=5x1", "-frames:v", "1",
           str(destino_quadros)], 120, "quadros")
    aprovado = all(itens.values())
    resultado = {"itens": itens, "duracao_s": d, "stem_musica_db": stem_db,
                 "trilhas_audio": trilhas_audio,
                 "silencio_inicial_s": round(silencio_inicial, 2),
                 "quadros": str(destino_quadros), "aprovado": aprovado}
    if not aprovado:
        raise RuntimeError("conferencia reprovou: " +
                           ", ".join(k for k, v in itens.items() if not v))
    return resultado
