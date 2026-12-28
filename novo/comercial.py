"""Comercial de produto: fotos da vitrine viram vídeo narrado.

Formato dos achadinhos: as fotos do produto inteiras, centradas,
com deslize suave (sem zoom cortando borda), a narração por cima,
preço/oferta na tela e CTA no fim.
O bot escolhe o produto na vitrine e manda tudo pronto; o Muse pode
mandar a narração escrita por ele — aqui é só executar.
"""
import hashlib
import json
import re
import urllib.request
from pathlib import Path

from . import clipes, midia

MAX_IMAGENS = 6
DUR_MINIMA_CENA = 2.2
# Sem zoom: foto do produto INTEIRA (o zoom de 14% sobre crop
# cortava o produto — reclamação do dono 27/12).


def _pedido_invalido(codigo, erro, campo, acao, detalhes=None):
    from . import erros
    return erros.PedidoInvalido(codigo, erro, campo=campo, acao=acao,
                                detalhes=detalhes)


def aprovar(pedido: dict) -> dict:
    """Valida o pedido do comercial; devolve o dict limpo."""
    pedido = pedido or {}
    narracao = str(pedido.get("narracao") or "").strip()
    if not narracao:
        raise _pedido_invalido(
            "NARRACAO_VAZIA", "comercial sem narração",
            campo="narracao",
            acao="escreva o texto que a voz vai falar sobre o produto")
    imagens = [str(u).strip() for u in (pedido.get("imagens") or [])
               if str(u).strip()]
    if not imagens:
        raise _pedido_invalido(
            "IMAGENS_VAZIAS", "comercial sem foto de produto",
            campo="imagens",
            acao="mande ao menos uma URL de imagem do produto")
    textos = pedido.get("textos") or {}
    if not isinstance(textos, dict):
        textos = {}
    return {
        "titulo": str(pedido.get("titulo") or "Achadinho").strip()[:100],
        "narracao": narracao[:4000],
        "imagens": imagens[:MAX_IMAGENS],
        "textos": {k: str(v)[:200] for k, v in textos.items()
                   if str(v).strip()},
        "serie": str(pedido.get("serie") or "achadinhos").strip()[:40],
        "chave": str(pedido.get("chave") or "").strip()[:100],
    }


def _baixar_imagens(urls, pasta: Path, registro) -> list[Path]:
    """Baixa as fotos do produto; foto ruim não derruba o comercial."""
    ok = []
    for i, url in enumerate(urls):
        destino = pasta / f"img-{i:02d}.jpg"
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": "PracinhaNovo/1.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                dados = r.read()
            if len(dados) < 10_000:
                raise RuntimeError("arquivo pequeno demais")
            destino.write_bytes(dados)
            ok.append(destino)
        except Exception as exc:
            registro.gravar("comercial", "FOTO_FALHOU",
                            f"{url[:80]}: {exc}")
    if not ok:
        raise RuntimeError("nenhuma foto de produto baixou")
    return ok


def _clip_imagem(origem: Path, destino: Path, segundos: float,
                 zoom_out: bool, teto: int) -> None:
    """Foto do produto INTEIRA e centrada em 9:16, deslize suave.

    zoom_out fica só por compatibilidade da chamada: não há mais
    zoom — era ele (14% sobre crop de cobertura) que cortava as
    bordas do produto (reclamação do dono 27/12).
    """
    t = f"{segundos:.3f}"
    filtro = ("[0:v]fps=30,format=yuv420p[pin];"
              + clipes.filtro_enquadrar("pin", "vout", prefixo="p",
                                        movimento=True))
    midia.rodar(
        ["ffmpeg", "-y", "-v", "error", "-loop", "1", "-t", t,
         "-i", str(origem), "-filter_complex", filtro,
         "-map", "[vout]",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
         "-an", "-t", t, str(destino)],
        teto, "clip-imagem")


def _ass(textos: dict, total: float, destino: Path) -> Path:
    """Sobreposições do comercial: título em cima, oferta no meio,
    CTA nos últimos segundos. DejaVu Sans como nas legendas."""
    titulo = textos.get("titulo") or ""
    oferta = textos.get("oferta") or ""
    cta = textos.get("cta") or ""
    linhas = [
        "[Script Info]", "ScriptType: v4.00+", "PlayResX: 720",
        "PlayResY: 1280", "ScaledBorderAndShadow: yes", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV",
        "Style: Topo,DejaVu Sans,38,&H00FFFFFF,&H00101010,&H96000000,1,1,2,1,8,28,28,54",
        "Style: Oferta,DejaVu Sans,52,&H0000D7FF,&H00101010,&H96000000,1,1,3,1,5,28,28,300",
        "Style: CTA,DejaVu Sans,44,&H0000FFFF,&H00101010,&H96000000,1,1,3,1,2,28,28,140",
        "", "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    if titulo:
        linhas.append(
            f"Dialogue: 0,0:00:00.00,{midia._tempo(total + 0.5)},"
            f"Topo,,0,0,0,,{{\\fad(120,120)}}{titulo}")
    if oferta:
        ini = total * 0.18
        fim = total * 0.82
        linhas.append(
            f"Dialogue: 0,{midia._tempo(ini)},{midia._tempo(fim)},"
            f"Oferta,,0,0,0,,{{\\fad(200,200)}}{oferta}")
    if cta:
        ini = max(total - 4.0, 0)
        linhas.append(
            f"Dialogue: 0,{midia._tempo(ini)},{midia._tempo(total + 0.5)},"
            f"CTA,,0,0,0,,{{\\fad(150,150)}}{cta}")
    destino.write_text("\n".join(linhas), encoding="utf-8")
    return destino


def gerar(cfg, registro, pedido: dict, subir) -> dict:
    """Produz o comercial e devolve as URLs públicas de vídeo e capa.

    pedido: {titulo?, narracao, imagens:[urls], textos?{titulo,
    oferta, cta}, serie?, chave?}
    subir: callback (arquivo: Path, nome, tipo) -> url pública.
    """
    limpo = aprovar(pedido)
    chave = limpo["chave"] or hashlib.sha256(
        f"{limpo['titulo']}|{limpo['narracao'][:80]}|"
        f"{limpo['imagens'][0]}".encode()).hexdigest()[:16]
    chave = re.sub(r"[^A-Za-z0-9._-]+", "-", chave)[:100].strip("-")
    pasta = cfg.data_dir / "comerciais" / chave
    pasta.mkdir(parents=True, exist_ok=True)
    pronto = pasta / "resultado.json"
    if pronto.exists():
        try:
            salvo = json.loads(pronto.read_text(encoding="utf-8"))
        except Exception:
            salvo = {}
        if salvo.get("video"):
            registro.gravar("comercial", "REAPROVEITOU",
                            f"{chave} já saiu", chave)
            return salvo
    registro.gravar("comercial", "INICIO",
                    f"{limpo['titulo']} ({len(limpo['imagens'])} fotos, "
                    f"{len(limpo['narracao'].split())} palavras)", chave)

    imagens = _baixar_imagens(limpo["imagens"], pasta, registro)
    voz = midia.narrar_longo(limpo["narracao"], pasta / "voz.wav",
                             cfg.piper_model, teto=600)
    total = float(voz["duracao_s"])
    n = len(imagens)
    por_cena = max(total / n, DUR_MINIMA_CENA)

    # Um clip por foto; se as cenas mínimas passarem da voz, a trilha
    # estica junto (o freeze do último quadro cobre a sobra, como no longo).
    soma = por_cena * n
    clips = []
    for i, origem in enumerate(imagens):
        destino = pasta / f"clip-{i:02d}.mp4"
        _clip_imagem(origem, destino, por_cena, zoom_out=(i % 2 == 1),
                     teto=max(120, int(por_cena * 30) + 60))
        clips.append(destino)
        registro.gravar("comercial", "CLIP_OK", f"{i + 1}/{n}", chave)

    ass = _ass(limpo["textos"], soma, pasta / "ofertas.ass")
    trilha = midia._trilha(limpo["serie"] or "achadinhos")
    musica = midia._musica(pasta, trilha, teto=180)
    stem = pasta / "musica-stem.wav"
    destino = pasta / "video.mp4"

    entradas = []
    for clip in clips:
        entradas += ["-i", str(clip)]
    entradas += ["-i", str(voz["arquivo"]), "-i", str(musica)]
    vrefs = "".join(f"[{i}:v]" for i in range(n))
    sobra = max(0.0, total - soma)
    pad = (f",tpad=stop_mode=clone:stop_duration={sobra:.3f}"
           if sobra > 0.05 else "")
    # Mesma limpeza do curto (midia.montar): o comercial ficou pra
    # trás com música crua a 0.45 e chiado de 78 rpm audível atrás
    # da voz (reclamação do dono 28/12, medido 2-8 kHz nas pausas).
    musica_gain = midia._gain_musica(musica)
    filtro = (
        f"{vrefs}concat=n={n}:v=1:a=0,format=yuv420p{pad},"
        f"subtitles='{ass.as_posix()}'[vout];"
        f"[{n}:a]afftdn=nr=10:nf=-38,"
        "agate=threshold=0.006:ratio=2:range=0.04,"
        "aformat=sample_rates=48000:channel_layouts=stereo,"
        "asplit=2[vozduck][voz];"
        f"[{n + 1}:a]aloop=loop=-1:size=2e9,"
        f"atrim=0:{soma + sobra:.3f},volume={musica_gain:.3f},"
        "afftdn=nr=14:nf=-42,highpass=f=70,lowpass=f=5200,"
        "aformat=sample_rates=48000:channel_layouts=stereo[mus];"
        "[mus][vozduck]sidechaincompress=threshold=0.06:ratio=3:"
        "attack=15:release=350[musd];"
        f"[musd]afade=t=out:st={max(soma + sobra - 2.0, 0):.3f}:d=1.5,"
        "asplit=2[stem][musmix];"
        "[voz][musmix]amix=inputs=2:duration=first:normalize=0,"
        "loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000,"
        "aformat=channel_layouts=stereo[aout]")
    midia.rodar(
        ["ffmpeg", "-y", "-v", "error"] + entradas +
        ["-filter_complex", filtro,
         "-map", "[vout]", "-map", "[aout]",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
         "-threads", "2", "-pix_fmt", "yuv420p", "-profile:v", "high",
         "-movflags", "+faststart",
         "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2",
         "-t", f"{soma + sobra + 0.5:.3f}", str(destino),
         "-map", "[stem]", "-c:a", "pcm_s16le", str(stem)],
        cfg.teto_render * 2, "montagem-comercial")

    capa = pasta / "capa.jpg"
    meio = midia.duracao(destino) * 0.15
    midia.rodar(["ffmpeg", "-y", "-v", "error", "-ss", f"{meio:.2f}",
                 "-i", str(destino), "-frames:v", "1", "-q:v", "2",
                 str(capa)], 120, "capa-comercial")

    video_url = subir(destino, f"comercial-{chave}.mp4", "video/mp4")
    capa_url = subir(capa, f"comercial-{chave}-capa.jpg", "image/jpeg")
    resultado = {
        "ok": True,
        "formato": "comercial",
        "chave": chave,
        "titulo": limpo["titulo"],
        "video": video_url,
        "capa": capa_url,
        "duracao_s": midia.duracao(destino),
        "voz_s": round(total, 1),
        "fotos": n,
        "aprovado": True,
    }
    pronto.write_text(json.dumps(resultado, ensure_ascii=False, indent=1),
                      encoding="utf-8")
    registro.gravar("comercial", "PRONTO",
                    f"{chave} {resultado['duracao_s']:.0f}s "
                    f"{video_url[:80]}", chave)
    return resultado
