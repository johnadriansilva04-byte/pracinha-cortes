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
import re
import subprocess
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

from . import disco

# Material gasto nomeado. "ince" generico saiu: banir o catalogo
# inteiro foi largo demais (correcao do dono 19/12); banido de
# verdade e o id no registro material-banido.json do cofre, que
# sobrevive a reset e e lido em carregar_banidos().
BANIDOS = ("aranhas", "orchidas", "orquideas", "victoria-regia",
           "vitoria-regia", "kamayura", "flores-do-campo",
           # Compilacao de cartoes/creditos disfarçada de filme
           # industrial: passou na conferencia (medir nao ve credito
           # esparso) e so o literal barrou (01/01/2027). Fica aqui
           # tambem porque o cofre pode voltar pro principal com a
           # lista velha quando a cota voltar.
           "0066_typesetting_linotype_02_25_45_00")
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


# Termo generico casa com meio acervo: "scientist/laboratory/
# experiment" aprovou filme de golfinho com LSD pro Oswaldo Cruz
# (29/12), "modern" aprovou cafe/atletas pro Brasil do radio e
# entrevista generica pra Voz das Maquinas. Generico pontua pra
# ordenar, nunca aprova sozinho: aprovacao exige termo FORTE do
# tema (nome, objeto, lugar, acao especifica) no titulo/descricao.
GENERICOS = frozenset("""
modern moderno moderna people person pessoa pessoas man woman men women
homem mulher working work worker workers trabalho cidade city street rua
traffic transito office escritorio history historia historical historico
science ciencia scientist cientista laboratory laboratorio research pesquisa
experiment experimento brazil brasil brazilian brasileiro brasileira video
film filme footage documentary documentario interview entrevista talking
story famous famoso famosa first primeiro primeira new novo nova old
vintage archive arquivo public publico domain free world mundo country
pais culture cultura society sociedade education escola school students
alunos life vida day dia time tempo year years ano anos century seculo
war guerra battle batalha technology tecnologia digital future futuro
data dados group grupo team equipe young happy smiling walking sitting
standing view aerial closeup
""".split())

# Serie com objeto obrigatorio no quadro: Voz das Maquinas sem
# robo/maquina no titulo/descricao/tag e entrevista generica
# disfarcada (29/12) — reprova mesmo se outro termo casar.
TERMOS_SERIE = {
    "maquinas": ("robot", "robo", "machine", "maquina",
                 "artificial intelligence", "inteligencia artificial",
                 "computer", "computador", "server", "servidor",
                 "automation", "automacao", "android", "cyborg", "ai"),
    "voz": ("robot", "robo", "machine", "maquina",
            "artificial intelligence", "inteligencia artificial",
            "computer", "computador", "server", "servidor",
            "automation", "automacao", "android", "cyborg", "ai"),
}


def _tokens(texto):
    """Minuscula sem acento, so palavra inteira: 'radio' nao casa
    'radiology', 'cruz' nao casa dentro de outra palavra."""
    limpo = unicodedata.normalize("NFKD", str(texto or "").lower())
    limpo = "".join(c for c in limpo if not unicodedata.combining(c))
    return re.findall(r"[a-z0-9]+", limpo)


def _casa(termo, tokens):
    """Termo (palavra ou frase) presente como palavra(s) inteira(s),
    com plural simples: vaccine~vaccines, robo~robos."""
    alvo = _tokens(termo)
    if not alvo:
        return False
    if len(alvo) == 1:
        t = alvo[0]
        formas = {t, t + "s", t + "es"}
        if t.endswith("s"):
            formas.add(t[:-1])
        return any(tok in formas for tok in tokens)
    n = len(alvo)
    return any(tokens[i:i + n] == alvo
               for i in range(len(tokens) - n + 1))


def _termos_roteiro(roteiro):
    termos = [str(t).strip() for t in roteiro.get("termos") or []
              if str(t).strip()]
    if not termos:
        # Sem termos declarados, deriva das palavras da busca/tema:
        # roteiro sem vocabulario do tema nao aprova candidato nenhum
        # por inercia (era pontos>0 com substring de palavra solta).
        vistos = []
        for fonte in list(roteiro.get("busca") or []) + \
                [roteiro.get("tema") or ""]:
            for tok in _tokens(fonte):
                if len(tok) > 3 and tok not in vistos:
                    vistos.append(tok)
        termos = vistos
    return termos


def avaliar_tema(roteiro, texto, serie=""):
    """Casamento filme x tema, provado no titulo/descricao/tag.

    Devolve (aprovado, pontos, casados, motivo). Aprovacao exige:
    nenhum termo_proibido; termo_obrigatorio presente quando
    declarado; objeto da serie presente (Voz: robo/maquina); e
    pelo menos um termo FORTE do roteiro casado — generico
    (modern/scientist/city...) so ordena, nunca aprova. Roteiro
    so com termos genericos e defeito do roteiro: ai exige 2+
    casados e o motivo registra, em vez de aprovar com 1 palavra.
    """
    tokens = _tokens(texto)
    proibidos = [t for t in roteiro.get("termos_proibidos") or []
                 if _casa(t, tokens)]
    if proibidos:
        return False, 0, [], f"termo proibido: {proibidos[0]}"
    obrigatorios = [str(t) for t in
                    roteiro.get("termos_obrigatorios") or []]
    if obrigatorios and not any(_casa(t, tokens) for t in obrigatorios):
        return False, 0, [], ("sem termo obrigatorio "
                              f"({', '.join(obrigatorios[:3])})")
    serie_norm = "-".join(_tokens(serie or roteiro.get("serie") or ""))
    exigidos = TERMOS_SERIE.get(serie_norm) or (
        TERMOS_SERIE["maquinas"] if "maquina" in serie_norm else ())
    if exigidos and not any(_casa(t, tokens) for t in exigidos):
        return False, 0, [], f"serie {serie_norm} sem robo/maquina"
    termos = _termos_roteiro(roteiro)
    casados = [t for t in termos if _casa(t, tokens)]
    fortes = [t for t in termos
              if not all(tok in GENERICOS for tok in _tokens(t))]
    fortes_casados = [t for t in casados if t in fortes]
    pontos = 10 * len(fortes_casados) + 2 * (len(casados)
                                             - len(fortes_casados))
    obrigatorios_fortes = [
        t for t in obrigatorios
        if not all(tok in GENERICOS for tok in _tokens(t))]
    if any(_casa(t, tokens) for t in obrigatorios_fortes):
        # Obrigatorio FORTE casado e declaracao explicita do tema
        # pelo roteiro: ele mesmo e o termo forte. Obrigatorio
        # generico (science/brazil) NAO fura a regra: era o furo
        # que aprovava filme fora do tema so com
        # science/experiment/laboratory casados (01/01/2027).
        pontos += 10
        return True, pontos, casados, ""
    if not fortes and not obrigatorios_fortes and any(
            _casa(t, tokens) for t in obrigatorios):
        # Roteiro sem nenhum termo forte declarado: o obrigatorio
        # generico E o tema (Brasil e o lugar). So nao vale furar
        # termo forte declarado que nao casou, acima.
        pontos += 10
        return True, pontos, casados, ""
    if fortes and not fortes_casados:
        return False, pontos, casados, (
            "so termo generico casou "
            f"({', '.join(casados) or 'nenhum'}); falta termo forte "
            f"do tema ({', '.join(fortes[:4])})")
    casados_total = set(casados) | {
        t for t in obrigatorios if _casa(t, tokens)}
    if not fortes and len(casados_total) < 2:
        return False, pontos, casados, (
            "roteiro sem termo forte e menos de 2 termos casados")
    return True, pontos, casados, ""


def _tema_confere(roteiro, texto, serie=""):
    return avaliar_tema(roteiro, texto, serie=serie)[0]


def carregar_banidos(cfg, registro):
    """Ids banidos do cofre (material-banido.json). Fail-closed:
    cofre ligado e registro ilegivel = erro alto, nao libera.

    Vai por cofre.ler (nao urllib cru): e ele quem sabe desviar pra
    reserva semeada e pro espelho local quando o principal esta em
    402 — o urllib direto morria no 402 e o motor parava de produzir
    inteiro por causa de uma lista de banidos (01/01/2027)."""
    if not cfg.cofre_ligado:
        return []
    import cofre
    dados = cofre.ler("docs", "material-banido.json", dict,
                      estrito=True)
    ids = dados.get("ids") or []
    registro.gravar("fontes", "BANIDOS", f"{len(ids)} ids do cofre")
    return [str(i).lower() for i in ids if i]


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
    "mundo": ["archive documents research", "old newspaper archive",
              "people walking city street", "historical archive film"],
    "metamorfose": ["archive documents research", "government building people",
                    "old newspaper archive"],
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
                     + str(doc.get("description") or ""))
            if ident.lower() in set(banidos_ids):
                continue
            if any(b in texto.lower() for b in BANIDOS):
                continue
            if any(p in texto.lower() for p in PARADO):
                continue
            lic = _licenca(doc)
            if not lic:
                continue
            aprovado, pontos, casados, _motivo = avaliar_tema(
                roteiro, texto, serie=serie)
            if not aprovado:
                continue
            doc["licenca"] = lic
            doc["pontos"] = max(pontos, candidatos.get(ident, {}).get("pontos", 0))
            doc["texto_tema"] = texto
            doc["termos_casados"] = casados
            doc["tema_aprovado"] = True
            candidatos[ident] = doc
    for termo in buscas:
        _candidatos_pexels(termo, roteiro, registro, banidos_ids,
                           candidatos, serie=serie)
        _candidatos_pixabay(termo, roteiro, registro, banidos_ids,
                            candidatos, serie=serie)
        _candidatos_youtube(termo, roteiro, registro, banidos_ids,
                            candidatos, serie=serie)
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


def _candidatos_pexels(termo, roteiro, registro, banidos_ids, saida, serie=""):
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
        aprovado, pontos, casados, _motivo = avaliar_tema(
            roteiro, texto, serie=serie)
        if not aprovado:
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
            "texto_tema": texto,
            "termos_casados": casados,
            "tema_aprovado": True,
            "aprovado": True,
        }


def _candidatos_pixabay(termo, roteiro, registro, banidos_ids, saida, serie=""):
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
        aprovado, pontos, casados, _motivo = avaliar_tema(
            roteiro, texto, serie=serie)
        if not aprovado:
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
            "texto_tema": texto,
            "termos_casados": casados,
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


def _candidatos_youtube(termo, roteiro, registro, banidos_ids, saida, serie=""):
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
        if any(p in texto for p in PARADO):
            continue
        aprovado, pontos, casados, _motivo = avaliar_tema(
            roteiro, texto, serie=serie)
        if not aprovado:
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
            "texto_tema": texto,
            "termos_casados": casados,
            "tema_aprovado": True,
            "aprovado": True,
        }


def _provar_tema(candidato, roteiro, texto_extra=""):
    """Reavalia o tema no download: candidato escolhido a mao ou
    cache velho nao entra com carimbo tema_aprovado fixo (29/12:
    golfinho/cafe/entrevista aprovados sem relacao). Sem roteiro,
    vale a prova que a busca gravou no candidato."""
    texto = " ".join(str(x or "") for x in (
        candidato.get("texto_tema"), candidato.get("title"),
        candidato.get("titulo"), texto_extra))
    if roteiro is None:
        return texto, list(candidato.get("termos_casados") or [])
    aprovado, _pontos, casados, motivo = avaliar_tema(
        roteiro, texto, serie=str(roteiro.get("serie") or ""))
    if not aprovado:
        raise RuntimeError(
            f"{candidato.get('identifier')}: filme fora do tema "
            f"({motivo}) - reprovado antes de baixar")
    return texto, casados


def _baixar_youtube(candidato, destino_dir: Path, registro, teto=240,
                    roteiro=None):
    """Baixa via yt-dlp (já é dependência do motor). Sem licença
    confirmada não baixa: creativeCommon foi filtrado na busca e o
    status.license é reconferido aqui antes de gastar banda."""
    ident = candidato["identifier"]
    texto_tema, casados = _provar_tema(candidato, roteiro)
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
        "texto_tema": texto_tema,
        "termos_casados": casados,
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
    """Stock recheca tema pelo texto gravado na busca (url/tags):
    sem termo forte casado, nem baixa. Depois prova o stream."""
    ident = candidato["identifier"]
    texto_tema, casados = _provar_tema(candidato, roteiro)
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
        "texto_tema": texto_tema,
        "termos_casados": casados,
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
    md = meta.get("metadata") or {}
    texto_tema, casados = _provar_tema(
        candidato, roteiro,
        texto_extra=(ident + " " + str(md.get("title") or "") + " "
                     + str(md.get("description") or "")))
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
        "texto_tema": texto_tema,
        "termos_casados": casados,
        "tema_aprovado": True,
        "aprovado": True,
    }
