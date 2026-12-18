"""Material livre de fora: Wikimedia Commons e NASA, sem chave.

Amplia o catálogo além do archive.org para o vídeo não repetir filme.
Só material de licença livre/domínio público, com crédito guardado.
"""

import httpx

TIMEOUT = 30.0
CABECALHO = {"User-Agent": "Pracinha/1.0 (pesquisa; contato pelo site)"}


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


def buscar(termo: str) -> list[dict]:
    """Commons primeiro, NASA depois; falha de uma fonte não derruba a outra."""
    achados: list[dict] = []
    for fonte in (buscar_commons, buscar_nasa):
        try:
            achados.extend(fonte(termo))
        except Exception as exc:
            print(f"[material] fonte falhou ({fonte.__name__}): {exc}", flush=True)
    return achados
