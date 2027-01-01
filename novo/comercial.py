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
    # Pauta única também no comercial: abertura, retorno e CTA
    # seguir/comentar MUNDO, mesmo se o pedido veio no padrão velho.
    import re as _re
    narracao = _re.sub(r"\s*(?:Segue aqui e\s+)?[Cc]omenta\b.*$",
                       "", " ".join(narracao.split())).strip()
    if not narracao.startswith("Você sabe o que aconteceu?"):
        narracao = "Você sabe o que aconteceu? " + narracao
    if narracao and narracao[-1] not in ".?!":
        narracao += "."
    narracao = midia.aplicar_fecho(
        narracao, str(pedido.get("titulo") or narracao))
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



# Versão do comercial: 2 = conferência chiado/capa/marca/freeze
# (28/12). Cache resultado.json de versão velha (pré-7847083, com
# aprovado fixo e sem conferência) nunca reaproveita direto: ou o
# vídeo local reconfere limpo, ou regera.
VERSAO = 5  # 5 = vinheta inteira+titulo sangue/azul+segura


def conferir(destino: Path, stem: Path, capa: Path, narracao: str = "", vinheta_s: float = 0.0, identidade: dict | None = None) -> dict:
    """Conferência do comercial no arquivo FINAL, item a item.

    Antes `gerar` devolvia aprovado=True fixo sem medir nada: chiado,
    foto parada, capa sólida e áudio torto publicavam direto pelo
    achadinho. Reprova alto antes de qualquer upload."""
    import json as _json
    r = midia.rodar(
        ["ffprobe", "-v", "error", "-show_entries",
         "stream=codec_type,width,height,sample_rate,channels",
         "-show_entries", "format=duration", "-of", "json",
         str(destino)], 60, "conferencia-comercial")
    dados = _json.loads(r.stdout)
    video = next((s for s in dados["streams"]
                  if s["codec_type"] == "video"), {})
    audio = next((s for s in dados["streams"]
                  if s["codec_type"] == "audio"), {})
    trilhas = sum(1 for s in dados["streams"]
                  if s["codec_type"] == "audio")
    d = float(dados["format"]["duration"])
    stem_db = midia._media_db(stem)
    loud = midia._loudness(destino)
    chiado = midia._medir_chiado(destino, stem, stem_musica=True,
                                 inicio=vinheta_s)
    marca = midia._sem_marca_fonte(destino, inicio=vinheta_s,
                                   brasao_caixa=(identidade or {}).get("brasao_caixa"))
    congelamento = midia._congelamento(destino, inicio=vinheta_s)
    movimento = midia._movimento(destino, inicio=vinheta_s)
    # Foto de produto desliza (não é filme): movimento real aqui é
    # deslize mensurável + nenhum freeze, não o limiar do filme.
    foto_mexendo = (movimento["mediana"] >= 0.6
                    and movimento["fracao_movendo"] >= 0.3)
    capa_ok = capa.exists() and capa.stat().st_size > 0
    itens = {
        "duracao_ok": d >= 8.0,
        "resolucao_720x1280": (video.get("width"),
                               video.get("height")) == (720, 1280),
        "audio_presente": trilhas >= 1,
        "uma_trilha_audio_mixada": trilhas == 1,
        "audio_estereo_48k": (str(audio.get("sample_rate")) == "48000"
                              and int(audio.get("channels") or 0) == 2),
        "audio_lufs_-14_aprox": -16.5 <= loud["lufs"] <= -11.5,
        "pico_sem_clipping": loud["pico_tp"] <= -0.3,
        "musica_audivel_stem": stem_db > -40,
        "musica_stem_teto": stem_db <= midia.STEM_MUSICA_TETO_DB,
        "sem_chiado": chiado["aprovado"],
        "sem_marca_fonte": marca["aprovado"],
        "sem_congelamento": congelamento["aprovado"],
        "filme_movimento_real": foto_mexendo,
        "capa_do_video": capa_ok,
        "vinheta_mundo": 5.2 <= vinheta_s <= 6.2,
        "subtitulo_vinheta_narrado": bool(
            (identidade or {}).get("subtitulo_narrado")),
        "brasao_pracinha": bool((identidade or {}).get("brasao_pracinha")),
        "transicao_suave": bool((identidade or {}).get("transicao_suave")),
        "vinheta_fecho": bool((identidade or {}).get("vinheta_fecho")),
        "fecho_mesmo_mundo": bool(midia.fecho_de(narracao)),
        "pauta_mesmo_mundo": (
            narracao.startswith("Você sabe o que aconteceu?")
            and "Estamos no mesmo mundo?" in narracao
            and "Segue aqui e comenta a palavra MUNDO" in narracao),
    }
    aprovado = all(itens.values())
    resultado = {"versao": midia.CONFERENCIA_VERSAO,
                 "formato": "comercial", "itens": itens,
                 "duracao_s": d, "stem_musica_db": stem_db,
                 "lufs": loud["lufs"], "pico_tp": loud["pico_tp"],
                 "chiado": chiado, "marca_fonte": marca,
                 "congelamento": congelamento, "movimento": movimento,
                 "aprovado": aprovado}
    if not aprovado:
        raise RuntimeError(
            "conferencia comercial reprovou: "
            + ", ".join(k for k, v in itens.items() if not v)
            + f" (chiado_pausas={chiado['fracao_pausas']}, "
              f"chiado_stem={chiado['fracao_stem']}, "
              f"stem_db={stem_db}, freeze={congelamento['maior_s']}s, "
              f"movimento={movimento})")
    return resultado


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
        if salvo.get("video") and salvo.get("versao") == VERSAO \
                and (salvo.get("conferencia") or {}).get("aprovado"):
            registro.gravar("comercial", "REAPROVEITOU",
                            f"{chave} já saiu", chave)
            return salvo
        if salvo.get("video"):
            # Cache velho (pré-conferência): reconfere o arquivo
            # local; limpo reaproveita com versão nova, torto ou
            # sem arquivo local regera — nunca publica o torto.
            local, stem_local, capa_local = (pasta / "video.mp4",
                                             pasta / "musica-stem.wav",
                                             pasta / "capa.jpg")
            if local.exists() and stem_local.exists() \
                    and capa_local.exists():
                try:
                    conferencia = conferir(local, stem_local, capa_local)
                except Exception as exc:
                    registro.gravar(
                        "comercial", "CACHE_REPROVOU",
                        f"{chave}: {exc} — regerando", chave)
                else:
                    salvo = {**salvo, "versao": VERSAO,
                             "aprovado": True,
                             "conferencia": conferencia}
                    pronto.write_text(
                        json.dumps(salvo, ensure_ascii=False, indent=1),
                        encoding="utf-8")
                    registro.gravar("comercial", "REAPROVEITOU",
                                    f"{chave} reconferido limpo", chave)
                    return salvo
            else:
                registro.gravar(
                    "comercial", "CACHE_VELHO",
                    f"{chave} sem versão/conferência e sem arquivo "
                    "local pra reconferir — regerando", chave)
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
    # Sobra sem foto parada: tpad clonava o último quadro (freeze
    # no fim). Repete o rabo do último clip deslizando até cobrir.
    if sobra > 0.05:
        inicio_rabo = max(0.0, soma - sobra)
        video_base = (
            f"{vrefs}concat=n={n}:v=1:a=0,format=yuv420p,"
            "split=2[vmain][vrab];"
            f"[vrab]trim={inicio_rabo:.3f}:{soma:.3f},"
            "setpts=PTS-STARTPTS[vextra];"
            "[vmain][vextra]concat=n=2:v=1:a=0,")
    else:
        video_base = f"{vrefs}concat=n={n}:v=1:a=0,format=yuv420p,"
    # Mesma limpeza do curto (midia.montar): o comercial ficou pra
    # trás com música crua a 0.45 e chiado de 78 rpm audível atrás
    # da voz (reclamação do dono 28/12, medido 2-8 kHz nas pausas).
    musica_gain = midia._gain_musica(musica)
    filtro = (
        f"{video_base}"
        f"subtitles='{ass.as_posix()}'[vout];"
        f"[{n}:a]afftdn=nr=10:nf=-38,"
        "agate=threshold=0.006:ratio=2:range=0.04,"
        "aformat=sample_rates=48000:channel_layouts=stereo,"
        "asplit=2[vozduck][voz];"
        f"[{n + 1}:a]aloop=loop=-1:size=2e9,"
        f"atrim=0:{soma + sobra:.3f},volume={musica_gain:.3f},"
        "afftdn=nr=20:nf=-45,highpass=f=70,lowpass=f=1000,lowpass=f=1000,"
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

    vinheta = midia.prepend_vinheta(destino, destino, pasta,
                                    teto=cfg.teto_render * 2,
                                    semente=chave,
                                    subtitulo=limpo["titulo"],
                                    modelo=cfg.piper_model,
                                    clima="boa")
    capa = pasta / "capa.jpg"
    meio = vinheta["vinheta_s"] + max(
        0.0, midia.duracao(destino) - vinheta["vinheta_s"]) * 0.15
    midia.rodar(["ffmpeg", "-y", "-v", "error", "-ss", f"{meio:.2f}",
                 "-i", str(destino), "-frames:v", "1", "-q:v", "2",
                 str(capa)], 120, "capa-comercial")

    conferencia = conferir(destino, stem, capa, narracao=limpo["narracao"], vinheta_s=vinheta["vinheta_s"], identidade=vinheta)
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
        "versao": VERSAO,
        "vinheta_mundo": True, "vinheta": vinheta["vinheta"],
        "subtitulo_vinheta": vinheta.get("subtitulo_vinheta"),
        "brasao_pracinha": True,
        "conferencia": conferencia,
        "aprovado": conferencia["aprovado"],
    }
    pronto.write_text(json.dumps(resultado, ensure_ascii=False, indent=1),
                      encoding="utf-8")
    registro.gravar("comercial", "PRONTO",
                    f"{chave} {resultado['duracao_s']:.0f}s "
                    f"{video_url[:80]}", chave)
    return resultado
