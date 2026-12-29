"""Pesquisador busca fontes pelo tema: filme livre, sem banido.

Duas fontes licenciadas: archive.org (filmes de domínio público) e
bancos de stock (Pexels/Pixabay, licença livre declarada — serve
futebol, esporte, cotidiano, o que o acervo não cobre). Sem licença,
não entra. Banido nunca volta. Teto de tempo em tudo (Lei 1).

Chaves de stock no env: PEXELS_KEY e/ou PIXABAY_KEY (grátis nos
sites dos bancos). Sem chave, a fonte simplesmente não entra —
archive.org continua valendo sozinho.
"""
import json
import os
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path

from . import disco

# Material gasto nomeado. "ince" generico saiu: banir o catalogo
# inteiro foi largo demais (correcao do dono 19/12); banido de
# verdade e o id no registro material-banido.json do cofre, que
# sobrevive a reset e e lido em carregar_banidos().
BANIDOS = ("aranhas", "orchidas", "orquideas", "victoria-regia",
           "vitoria-regia", "kamayura", "flores-do-campo")
COLECOES_PD = {"prelinger", "prelingerhomemovies", "usgovfilms", "FedFlix"}
UA = {"User-Agent": "PracinhaNovo/1.0"}

LICENCA_PEXELS = "pexels (licenca livre pexels.com/license)"
LICENCA_PIXABAY = "pixabay (licenca livre pixabay.com/service/license-summary)"
LICENCA_YOUTUBE = "youtube creative commons (licenca declarada pelo autor)"
YT_API = "https://www.googleapis.com/youtube/v3"


def _get_json(url, teto=30):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=teto) as r:
        return json.load(r)


def _licenca(doc):
    lic = doc.get("licenseurl") or ""
    if lic:
        return lic
    cols = doc.get("collection") or []
    if isinstance(cols, str):
        cols = [cols]
    if COLECOES_PD & set(cols):
        return "dominio_publico (colecao " + ",".join(sorted(COLECOES_PD & set(cols))) + ")"
    return ""


def _tema_confere(roteiro, texto):
    """Filme fora do tema reprova aqui, antes de baixar/enfileirar.

    termos_obrigatorios: pelo menos um tem que estar no titulo ou na
    descricao. termos_proibidos: nenhum pode estar. Sem os campos,
    vale o casamento de termos de sempre (pontos > 0 em buscar).
    """
    obrigatorios = [t.lower() for t in roteiro.get("termos_obrigatorios") or []]
    proibidos = [t.lower() for t in roteiro.get("termos_proibidos") or []]
    if obrigatorios and not any(t in texto for t in obrigatorios):
        return False
    return not any(t in texto for t in proibidos)


def carregar_banidos(cfg, registro):
    """Ids banidos do cofre (material-banido.json). Fail-closed:
    cofre ligado e registro ilegivel = erro alto, nao libera."""
    if not cfg.cofre_ligado:
        return []
    url = (f"{cfg.supabase_url}/storage/v1/object/docs/"
           "material-banido.json")
    req = urllib.request.Request(url, headers={
        "apikey": cfg.supabase_key,
        "Authorization": f"Bearer {cfg.supabase_key}"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            dados = json.loads(r.read().decode("utf-8"))
    except Exception as exc:
        raise RuntimeError(
            f"fontes: registro de banidos ilegivel, nao produzo "
            f"as cegas: {exc}")
    ids = [str(i).lower() for i in dados.get("ids") or [] if i]
    registro.gravar("fontes", "BANIDOS", f"{len(ids)} ids do cofre")
    return ids


# Ordem do dono em 25/12/2026: filme em movimento ATUAL, nao foto
# nem arquivo velho como escolha. Cada serie ganha buscas atuais em
# ingles (stock entende melhor) alem das do roteiro.
TERMOS_ATUAIS = {
    "guerra": ["modern military soldiers training", "army tank driving",
               "fighter jet takeoff", "navy ship sailing"],
    "comercial": ["robot arm factory working", "modern robot automation",
                  "programmer coding computer", "data center servers"],
    "maquinas": ["robot arm factory working", "industrial machine working",
                 "modern computer server room", "artificial intelligence robot"],
    "ciencia": ["scientist laboratory experiment", "modern laboratory research",
                "microscope scientist working"],
    "brasil": ["modern city street traffic", "city aerial drone",
               "people walking city street"],
    "personagens": ["people working modern office", "scientist working laboratory",
                    "engineer working factory"],
}
# Video parado disfarcado de filme (ilustracao em loop, wallpaper,
# slideshow): o Comercial de 25/12 nasceu assim. Nem entra.
PARADO = ("wallpaper", "slideshow", "static image", "still image",
          "loop background", "animated wallpaper", "lofi", "ambience")


def buscar(roteiro, registro, banidos_ids=(), serie=""):
    """Candidatos pontuados pelo tema; fora do tema nem entra."""
    candidatos = {}
    buscas = list(roteiro["busca"]) + TERMOS_ATUAIS.get(serie, [])
    for termo in buscas:
        q = urllib.parse.urlencode(
            {"q": f"{termo} AND mediatype:movies",
             "fl[]": ["identifier", "title", "description", "licenseurl", "collection", "date"],
             "rows": 25, "output": "json"}, doseq=True)
        try:
            docs = _get_json(f"https://archive.org/advancedsearch.php?{q}")["response"]["docs"]
        except Exception as exc:
            registro.gravar("fontes", "ERRO", f"busca '{termo}': {exc}")
            continue
        for doc in docs:
            ident = doc.get("identifier", "")
            texto = (ident + " " + (doc.get("title") or "") + " "
                     + str(doc.get("description") or "")).lower()
            if not _tema_confere(roteiro, texto):
                continue
            if ident.lower() in set(banidos_ids):
                continue
            if any(b in texto for b in BANIDOS):
                continue
            lic = _licenca(doc)
            if not lic:
                continue
            pontos = sum(5 for t in roteiro["termos"] if t in texto)
            if pontos <= 0:
                continue
            doc["licenca"] = lic
            doc["pontos"] = max(pontos, candidatos.get(ident, {}).get("pontos", 0))
            candidatos[ident] = doc
    for termo in buscas:
        _candidatos_pexels(termo, roteiro, registro, banidos_ids, candidatos)
        _candidatos_pixabay(termo, roteiro, registro, banidos_ids, candidatos)
        _candidatos_youtube(termo, roteiro, registro, banidos_ids, candidatos)
    ordenados = sorted(candidatos.values(), key=lambda d: -d["pontos"])
    registro.gravar("fontes", "OK", f"{len(ordenados)} candidatos com licenca")
    return ordenados


def _get_json_stock(url, headers=None, teto=30):
    cab = {**UA, **(headers or {})}
    req = urllib.request.Request(url, headers=cab)
    with urllib.request.urlopen(req, timeout=teto) as r:
        return json.load(r)


def _arquivo_pexels(video):
    """Melhor mp4 do vídeo Pexels: hd pronto, sem file_type estranho."""
    arquivos = [f for f in video.get("video_files") or []
                if (f.get("file_type") or "") == "video/mp4"
                and f.get("link")]
    if not arquivos:
        return ""
    # prefere ~720p pra cima; dentro disso, o menor arquivo que sirva
    hd = [f for f in arquivos if 600 <= int(f.get("height") or 0) <= 1200]
    alvo = hd or arquivos
    return min(alvo, key=lambda f: int(f.get("width") or 0)
               * int(f.get("height") or 0)).get("link", "")


def _candidatos_pexels(termo, roteiro, registro, banidos_ids, saida):
    chave = (os.environ.get("PEXELS_KEY") or "").strip()
    if not chave:
        return
    q = urllib.parse.urlencode({"query": termo, "per_page": 10,
                                "orientation": "landscape"})
    try:
        dados = _get_json_stock(
            f"https://api.pexels.com/videos/search?{q}",
            {"Authorization": chave})
    except Exception as exc:
        registro.gravar("fontes", "ERRO", f"pexels '{termo}': {exc}")
        return
    for video in dados.get("videos") or []:
        ident = f"pexels:{video.get('id')}"
        texto = (ident + " " + str(video.get("url") or "") + " "
                 + " ".join(video.get("tags") or [])).lower()
        if ident.lower() in set(banidos_ids) or any(
                b in texto for b in BANIDOS):
            continue
        if not _tema_confere(roteiro, texto):
            continue
        pontos = sum(5 for t in roteiro["termos"] if t in texto)
        if any(palavra in texto for palavra in termo.lower().split() if len(palavra) > 3):
            pontos = max(pontos, 5)
        if pontos <= 0:
            continue
        duracao = float(video.get("duration") or 0)
        arquivo = _arquivo_pexels(video)
        if not arquivo:
            continue
        # clipe curto demais não rende 35-50s de montagem: bonifica
        # duração, não elimina (o corte escolhe janelas do que houver)
        if duracao >= 20:
            pontos += 3
        pontos += 8  # stock atual em movimento na frente do arquivo
        saida[ident] = {
            "identifier": ident,
            "fonte": "stock",
            "title": video.get("url"),
            "url_item": video.get("url"),
            "arquivo_url": arquivo,
            "duracao_s": duracao,
            "licenca": LICENCA_PEXELS,
            "pontos": max(pontos, saida.get(ident, {}).get("pontos", 0)),
            "tema_aprovado": True,
            "aprovado": True,
        }


def _candidatos_pixabay(termo, roteiro, registro, banidos_ids, saida):
    chave = (os.environ.get("PIXABAY_KEY") or "").strip()
    if not chave:
        return
    q = urllib.parse.urlencode({"key": chave, "q": termo, "per_page": 10,
                                "safesearch": "true", "video_type": "film"})
    try:
        dados = _get_json_stock(
            f"https://pixabay.com/api/videos/?{q}")
    except Exception as exc:
        registro.gravar("fontes", "ERRO", f"pixabay '{termo}': {exc}")
        return
    for video in dados.get("hits") or []:
        ident = f"pixabay:{video.get('id')}"
        texto = (ident + " " + str(video.get("pageURL") or "") + " "
                 + str(video.get("tags") or "")).lower()
        if ident.lower() in set(banidos_ids) or any(
                b in texto for b in BANIDOS):
            continue
        if not _tema_confere(roteiro, texto):
            continue
        pontos = sum(5 for t in roteiro["termos"] if t in texto)
        if any(palavra in texto for palavra in termo.lower().split() if len(palavra) > 3):
            pontos = max(pontos, 5)
        if pontos <= 0:
            continue
        duracao = float(video.get("duration") or 0)
        videos = video.get("videos") or {}
        # large -> medium -> small: primeiro mp4 que existir
        arquivo = ""
        for faixa in ("large", "medium", "small"):
            item = videos.get(faixa) or {}
            if item.get("url"):
                arquivo = item["url"]
                break
        if not arquivo:
            continue
        if duracao >= 20:
            pontos += 3
        pontos += 8
        saida[ident] = {
            "identifier": ident,
            "fonte": "stock",
            "title": video.get("tags"),
            "url_item": video.get("pageURL"),
            "arquivo_url": arquivo,
            "duracao_s": duracao,
            "licenca": LICENCA_PIXABAY,
            "pontos": max(pontos, saida.get(ident, {}).get("pontos", 0)),
            "tema_aprovado": True,
            "aprovado": True,
        }


def _duracao_iso8601(texto):
    """PT1M30S -> 90.0; lixo -> 0."""
    import re
    achado = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", str(texto or ""))
    if not achado:
        return 0.0
    h, m, s = (int(g or 0) for g in achado.groups())
    return float(h * 3600 + m * 60 + s)


def _candidatos_youtube(termo, roteiro, registro, banidos_ids, saida):
    """YouTube Data API v3: só videoLicense=creativeCommon — o mesmo
    filtro de licença declarada das outras fontes. A chave é de API
    (busca pública), não OAuth."""
    chave = (os.environ.get("YOUTUBE_KEY") or "").strip()
    if not chave:
        return
    q = urllib.parse.urlencode({
        "key": chave, "part": "snippet", "type": "video",
        "videoLicense": "creativeCommon", "videoDuration": "medium",
        "order": "relevance", "maxResults": 10, "q": termo})
    try:
        dados = _get_json_stock(f"{YT_API}/search?{q}")
    except Exception as exc:
        registro.gravar("fontes", "ERRO", f"youtube '{termo}': {exc}")
        return
    ids = [((i.get("id") or {}).get("videoId"))
           for i in dados.get("items") or []]
    ids = [i for i in ids if i]
    if not ids:
        return
    # segunda chamada barata: duração e licença confirmada por vídeo
    q2 = urllib.parse.urlencode({
        "key": chave, "part": "contentDetails,status,snippet",
        "id": ",".join(ids[:50]), "maxResults": 50})
    try:
        infos = _get_json_stock(f"{YT_API}/videos?{q2}")
    except Exception as exc:
        registro.gravar("fontes", "ERRO", f"youtube videos '{termo}': {exc}")
        return
    for info in infos.get("items") or []:
        vid = info.get("id") or ""
        ident = f"youtube:{vid}"
        snippet = info.get("snippet") or {}
        status = info.get("status") or {}
        if str(status.get("license") or "") != "creativeCommon":
            continue
        texto = (ident + " " + str(snippet.get("title") or "") + " "
                 + str(snippet.get("description") or "") + " "
                 + str(snippet.get("channelTitle") or "")).lower()
        if ident.lower() in set(banidos_ids) or any(
                b in texto for b in BANIDOS):
            continue
        if not _tema_confere(roteiro, texto):
            continue
        if any(p in texto for p in PARADO):
            continue
        pontos = sum(5 for t in roteiro["termos"] if t in texto)
        if pontos <= 0:
            continue
        duracao = _duracao_iso8601(
            (info.get("contentDetails") or {}).get("duration"))
        if duracao < 30:
            continue
        if duracao >= 60:
            pontos += 3
        saida[ident] = {
            "identifier": ident,
            "fonte": "youtube",
            "title": snippet.get("title"),
            "canal": snippet.get("channelTitle"),
            "url_item": f"https://www.youtube.com/watch?v={vid}",
            "duracao_s": duracao,
            "licenca": LICENCA_YOUTUBE,
            "pontos": max(pontos, saida.get(ident, {}).get("pontos", 0)),
            "tema_aprovado": True,
            "aprovado": True,
        }


def _baixar_youtube(candidato, destino_dir: Path, registro, teto=240,
                    roteiro=None):
    """Baixa via yt-dlp (já é dependência do motor). Sem licença
    confirmada não baixa: creativeCommon foi filtrado na busca e o
    status.license é reconferido aqui antes de gastar banda."""
    ident = candidato["identifier"]
    vid = ident.split(":", 1)[-1]
    chave = (os.environ.get("YOUTUBE_KEY") or "").strip()
    if chave:
        try:
            q = urllib.parse.urlencode({
                "key": chave, "part": "status", "id": vid})
            info = _get_json_stock(f"{YT_API}/videos?{q}")
            lic = ((info.get("items") or [{}])[0].get("status") or {}) \
                .get("license")
            if lic != "creativeCommon":
                raise RuntimeError(
                    f"{ident}: licença mudou para {lic or 'padrão'} — "
                    "fora da regra, não baixo")
        except RuntimeError:
            raise
        except Exception as exc:
            registro.gravar("fontes", "ERRO",
                            f"youtube licença {ident}: {exc}")
    destino_dir.mkdir(parents=True, exist_ok=True)
    destino = destino_dir / f"{ident.replace(':', '_')}.mp4"
    if not destino.exists():
        import yt_dlp
        opcoes = {
            # mp4 combinado primeiro (não precisa de ffmpeg); se o
            # vídeo só tiver DASH, merge de melhor vídeo+m4a — o
            # container do motor tem ffmpeg.
            "format": ("best[ext=mp4][height<=720]/best[height<=720]"
                       "/bestvideo[ext=mp4][height<=720]+bestaudio[ext=m4a]"
                       "/bestvideo[height<=720]+bestaudio/best"),
            "merge_output_format": "mp4",
            "outtmpl": str(destino.with_suffix("")) + ".%(ext)s",
            "quiet": True, "no_warnings": True, "noplaylist": True,
            "socket_timeout": 60, "retries": 2,
        }
        try:
            with yt_dlp.YoutubeDL(opcoes) as ydl:
                ydl.download([candidato["url_item"]])
        except Exception as exc:
            raise RuntimeError(f"{ident}: yt-dlp falhou: {exc}") from exc
    if not destino.exists():
        # yt-dlp pode ter gravado com outro nome/extensão
        achados = sorted(destino_dir.glob(f"{ident.replace(':', '_')}.*"),
                         key=lambda p: -p.stat().st_size)
        if not achados:
            raise RuntimeError(f"{ident}: yt-dlp não gerou arquivo")
        destino = achados[0]
    duracao = _provar_video(destino, registro, ident)
    registro.gravar("fontes", "OK",
                    f"{ident} {destino.stat().st_size} bytes")
    return {
        "identificador": ident,
        "titulo": candidato.get("title"),
        "canal": candidato.get("canal"),
        "licenca": candidato["licenca"],
        "url_item": candidato["url_item"],
        "arquivo": str(destino),
        "duracao_s": duracao,
        "pontos": candidato["pontos"],
        "tema_aprovado": True,
        "aprovado": True,
    }


def _provar_video(destino, registro, identificador):
    prova = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height,codec_name",
         "-show_entries", "format=duration", "-of", "json", str(destino)],
        capture_output=True, text=True, timeout=60)
    dados = json.loads(prova.stdout or "{}")
    if not dados.get("streams"):
        raise RuntimeError(f"{identificador}: sem stream de video")
    return float(dados["format"]["duration"])


def _baixar_stock(candidato, destino_dir: Path, registro, teto=240,
                  roteiro=None):
    """Stock não tem metadado pra rechecar tema: a licença já veio
    declarada e os termos casaram na busca. Baixa e prova o stream."""
    ident = candidato["identifier"]
    destino_dir.mkdir(parents=True, exist_ok=True)
    destino = destino_dir / f"{ident.replace(':', '_')}.mp4"
    if not destino.exists():
        disco.baixar(candidato["arquivo_url"], destino, cabecalhos=UA,
                     timeout=teto, cache=True)
    duracao = _provar_video(destino, registro, ident)
    registro.gravar("fontes", "OK",
                    f"{ident} {destino.stat().st_size} bytes")
    return {
        "identificador": ident,
        "titulo": candidato.get("title"),
        "licenca": candidato["licenca"],
        "url_item": candidato.get("url_item"),
        "arquivo": str(destino),
        "duracao_s": duracao,
        "pontos": candidato["pontos"],
        "tema_aprovado": True,
        "aprovado": True,
    }


def baixar(candidato, destino_dir: Path, registro, teto=240, roteiro=None):
    """Baixa a fonte do candidato e prova stream com ffprobe."""
    if candidato.get("fonte") == "stock":
        return _baixar_stock(candidato, destino_dir, registro,
                             teto=teto, roteiro=roteiro)
    if candidato.get("fonte") == "youtube":
        return _baixar_youtube(candidato, destino_dir, registro,
                               teto=teto, roteiro=roteiro)
    return _baixar_archive(candidato, destino_dir, registro,
                           teto=teto, roteiro=roteiro)


def _baixar_archive(candidato, destino_dir: Path, registro, teto=240,
                    roteiro=None):
    """Baixa o menor mp4 do item; prova stream com ffprobe."""
    ident = candidato["identifier"]
    meta = _get_json(f"https://archive.org/metadata/{ident}", teto=30)
    if roteiro is not None:
        md = meta.get("metadata") or {}
        texto = (ident + " " + str(md.get("title") or "") + " "
                 + str(md.get("description") or "") + " "
                 + str(candidato.get("title") or "")).lower()
        if not _tema_confere(roteiro, texto):
            raise RuntimeError(
                f"{ident}: filme fora do tema (titulo/descricao nao "
                "casam com o roteiro) - reprovado antes de baixar")
    # Rosalind 29/12 cena 6: menor mp4 passava de 600 MB e o
    # download morria no teto do disco. Arquivo acima do teto nem
    # tenta: pula a fonte na hora e a cena busca a proxima.
    teto_bytes = disco.TETO_MB * 1024 * 1024
    mp4s = [f for f in meta.get("files", [])
            if f["name"].lower().endswith(".mp4")
            and 100_000 < int(f.get("size") or 0) <= teto_bytes]
    if not mp4s:
        raise RuntimeError(
            f"{ident}: sem mp4 aproveitavel ate {disco.TETO_MB} MB")
    arquivo = min(mp4s, key=lambda f: int(f.get("size") or 0))
    destino_dir.mkdir(parents=True, exist_ok=True)
    destino = destino_dir / f"{ident}.mp4"
    if not destino.exists() or destino.stat().st_size != int(arquivo.get("size") or -1):
        url = f"https://archive.org/download/{ident}/{urllib.parse.quote(arquivo['name'])}"
        disco.baixar(url, destino, cabecalhos=UA, timeout=teto, cache=True)
    prova = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height,codec_name",
         "-show_entries", "format=duration", "-of", "json", str(destino)],
        capture_output=True, text=True, timeout=60)
    dados = json.loads(prova.stdout or "{}")
    if not dados.get("streams"):
        raise RuntimeError(f"{ident}: sem stream de video")
    registro.gravar("fontes", "OK", f"{ident} {destino.stat().st_size} bytes")
    return {
        "identificador": ident,
        "titulo": candidato.get("title"),
        "licenca": candidato["licenca"],
        "url_item": f"https://archive.org/details/{ident}",
        "arquivo": str(destino),
        "duracao_s": float(dados["format"]["duration"]),
        "pontos": candidato["pontos"],
        "tema_aprovado": True,
        "aprovado": True,
    }
