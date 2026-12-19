"""Material livre de fora: Wikimedia Commons, NASA e Openverse, sem chave.

Amplia o catálogo além do archive.org para o vídeo não repetir filme.
Só material de licença livre/domínio público, com crédito guardado.
"""

import httpx

# fonte instável não pode segurar a cena: teto curto por item e
# user-agent identificável (política de robô do Wikimedia pede contato)
TIMEOUT = 10.0
CABECALHO = {"User-Agent": "Pracinha/1.0 (https://pracinha.online; pesquisa independente)"}


def buscar_commons(termo: str, limite: int = 8) -> list[dict]:
    """Vídeos livres do Wikimedia Commons para um termo."""
    resposta = httpx.get(
        "https://commons.wikimedia.org/w/api.php",
        params={
            "action": "query", "format": "json", "generator": "search",
            "gsrsearch": f"filetype:video {termo}", "gsrnamespace": 6,
            "gsrlimit": limite, "prop": "imageinfo",
            "iiprop": "url|size|mime|extmetadata",
        },
        headers=CABECALHO, timeout=TIMEOUT,
    )
    resposta.raise_for_status()
    paginas = (resposta.json().get("query") or {}).get("pages") or {}
    achados = []
    for pagina in paginas.values():
        info = (pagina.get("imageinfo") or [{}])[0]
        if not str(info.get("mime", "")).startswith("video/"):
            continue
        meta = info.get("extmetadata") or {}
        achados.append({
            "titulo": pagina.get("title", ""),
            "url": info.get("url", ""),
            "fonte": "Wikimedia Commons",
            "licenca": (meta.get("LicenseShortName") or {}).get("value", ""),
            "credito": (meta.get("Artist") or {}).get("value", ""),
        })
    return [a for a in achados if a["url"]]


def buscar_nasa(termo: str, limite: int = 8) -> list[dict]:
    """Vídeos da biblioteca de imagens da NASA (domínio público)."""
    resposta = httpx.get(
        "https://images-api.nasa.gov/search",
        params={"q": termo, "media_type": "video", "page_size": limite},
        headers=CABECALHO, timeout=TIMEOUT,
    )
    resposta.raise_for_status()
    itens = ((resposta.json().get("collection") or {}).get("items")) or []
    achados = []
    for item in itens:
        dados = (item.get("data") or [{}])[0]
        achados.append({
            "titulo": dados.get("title", ""),
            "url": item.get("href", ""),
            "fonte": "NASA",
            "licenca": "domínio público",
            "credito": dados.get("center", "NASA"),
            "nasa_id": dados.get("nasa_id", ""),
        })
    return [a for a in achados if a["url"]]


def buscar_archive(termo: str, limite: int = 8) -> list[dict]:
    """Filmes do archive.org pelo assunto: título e descrição pra pontuar."""
    resposta = httpx.get(
        "https://archive.org/advancedsearch.php",
        params={
            "q": f"({termo}) AND mediatype:(movies)",
            "fl[]": ["identifier", "title", "description"],
            "rows": limite, "output": "json",
        },
        headers=CABECALHO, timeout=TIMEOUT,
    )
    resposta.raise_for_status()
    docs = ((resposta.json().get("response") or {}).get("docs")) or []
    achados = []
    for doc in docs:
        descricao = doc.get("description") or ""
        if isinstance(descricao, list):
            descricao = " ".join(descricao)
        achados.append({
            "id": doc.get("identifier", ""),
            "titulo": doc.get("title", ""),
            "descricao": str(descricao)[:400],
            "url": f"https://archive.org/details/{doc.get('identifier', '')}",
            "fonte": "archive.org",
            "licenca": "acervo público",
            "credito": "archive.org",
        })
    return [a for a in achados if a["id"]]


def buscar_fotos_commons(termo: str, limite: int = 8) -> list[dict]:
    """Fotos livres do Wikimedia Commons pelo assunto (reserva temática)."""
    resposta = httpx.get(
        "https://commons.wikimedia.org/w/api.php",
        params={
            "action": "query", "format": "json", "generator": "search",
            "gsrsearch": f"filetype:bitmap {termo}", "gsrnamespace": 6,
            "gsrlimit": limite, "prop": "imageinfo",
            "iiprop": "url|size|mime|extmetadata",
        },
        headers=CABECALHO, timeout=TIMEOUT,
    )
    resposta.raise_for_status()
    paginas = (resposta.json().get("query") or {}).get("pages") or {}
    achados = []
    for pagina in paginas.values():
        info = (pagina.get("imageinfo") or [{}])[0]
        if not str(info.get("mime", "")).startswith("image/"):
            continue
        meta = info.get("extmetadata") or {}
        achados.append({
            "titulo": pagina.get("title", ""),
            "url": info.get("url", ""),
            "fonte": "Wikimedia Commons (foto)",
            "licenca": (meta.get("LicenseShortName") or {}).get("value", ""),
            "credito": (meta.get("Artist") or {}).get("value", ""),
        })
    return [a for a in achados if a["url"]]


def buscar_fotos_openverse(termo: str, limite: int = 8) -> list[dict]:
    """Fotos CC do Openverse (Flickr, museus etc.), sem chave."""
    resposta = httpx.get(
        "https://api.openverse.org/v1/images/",
        params={"q": termo, "page_size": limite, "license_type": "all"},
        headers=CABECALHO, timeout=TIMEOUT,
    )
    resposta.raise_for_status()
    achados = []
    for item in (resposta.json().get("results")) or []:
        url = item.get("url") or ""
        if not url.startswith("http"):
            continue
        largura, altura = item.get("width") or 0, item.get("height") or 0
        if largura and altura and min(largura, altura) < 600:
            continue
        achados.append({
            "titulo": item.get("title") or "",
            "url": url,
            "fonte": "Openverse",
            "licenca": item.get("license") or "",
            "credito": item.get("creator") or item.get("provider") or "",
        })
    return achados


def _primeira_que_render(fontes, termo: str) -> list[dict]:
    """Fallback rápido: a próxima fonte só entra se a anterior falhar/vier vazia.

    Esperar todas as fontes em sequência somava timeout sobre timeout e a
    cena caía em cartão sólido; quem rendeu primeiro já alimenta a escolha.
    """
    for fonte in fontes:
        try:
            achados = fonte(termo)
        except Exception as exc:
            print(f"[material] fonte falhou ({fonte.__name__}): {exc}", flush=True)
            continue
        if achados:
            return achados
    return []


def buscar(termo: str) -> list[dict]:
    """Commons primeiro, NASA de reserva; falha de uma não derruba a outra."""
    return _primeira_que_render((buscar_commons, buscar_nasa), termo)


def buscar_fotos(termo: str) -> list[dict]:
    """Foto temática: Commons primeiro, Openverse de reserva, sem somar espera."""
    return _primeira_que_render((buscar_fotos_commons, buscar_fotos_openverse), termo)
