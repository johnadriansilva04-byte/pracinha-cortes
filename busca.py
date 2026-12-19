"""Cada série procura o próprio assunto no archive.org.

Ninguém escolhe filme à mão: a série de guerra busca guerra, a de engenharia
busca engenharia, e o resultado entra no catálogo como qualquer outro filme.

Cópia adaptada da busca do bot: a arquitetura é separada de propósito e o
motor não pode depender de módulo que só existe no outro repositório —
cinema.py importava `busca` e morria com ModuleNotFoundError na máquina
do dono. Sem segredo nenhum: só consulta pública ao acervo.

Lei do dono: tempo em toda requisição. Cada chamada tem timeout e a
procura inteira tem deadline (BUSCA_TETO_SEG): estourou, pula pra próxima
com o que já achou, erro alto nunca silêncio.
"""

from __future__ import annotations

import os
import re
import time

import httpx

ACERVO = "https://archive.org"
VALIDADE = 3 * 24 * 3600
ANO_NO_TITULO = re.compile(r"\((1[89]\d{2}|20\d{2})\)")
CACHE: dict[str, tuple[float, list[dict]]] = {}
# Deadline da procura inteira: página lenta não soma com a próxima até
# segurar a trava de render. Cada chamada recebe o que sobra do teto.
TETO_PROCURA_SEG = 60.0

DATA_CLASSICA = "date:[1900-01-01 TO 1979-12-31]"
FILTRO_DE_EPOCA = (
    f"mediatype:movies AND {DATA_CLASSICA} "
    "AND -collection:(youtube OR soundcloud OR twitter OR feature_films OR exploitation)"
)

# Cada assunto vira uma busca no título: palavra solta no metadata traz lixo.
TERMOS = {
    "guerra": [
        f'title:(slavery OR slaves OR abolition OR "slave trade") AND {FILTRO_DE_EPOCA}',
        f'title:(Brazil OR Brasil OR Amazon) AND {FILTRO_DE_EPOCA}',
        'title:(eugenics OR hygiene OR heredity OR sterilization) AND mediatype:movies AND date:[1915-01-01 TO 1959-12-31]',
        'title:("World War" OR combat OR battle OR invasion) AND mediatype:movies AND date:[1939-01-01 TO 1949-12-31]',
    ],
    "cinema": [
        f'title:(Brazil OR Brasil OR Amazon) AND {FILTRO_DE_EPOCA}',
        f'title:(coffee OR rubber OR plantation OR indians) AND {FILTRO_DE_EPOCA}',
    ],
    "brasil": [
        f'title:(Brazil OR Brasil) AND {FILTRO_DE_EPOCA}',
        f'title:(industry OR workers OR city) AND {FILTRO_DE_EPOCA}',
    ],
    "reversa": [
        f'title:(machine OR machinery OR engine OR factory) AND {FILTRO_DE_EPOCA}',
        f'title:(engineering OR construction OR bridge) AND {FILTRO_DE_EPOCA}',
    ],
    "replica": [
        f'title:(propaganda OR newsreel OR "public opinion") AND {FILTRO_DE_EPOCA}',
    ],
    "questao": [
        f'title:(telephone OR radio OR television OR computer) AND {FILTRO_DE_EPOCA}',
        f'title:(newsreel OR report OR interview) AND {FILTRO_DE_EPOCA}',
    ],
    "maquinas": [
        f'title:(machine OR robot OR automation OR factory) AND {FILTRO_DE_EPOCA}',
        f'title:(electric OR electricity OR power OR motor) AND {FILTRO_DE_EPOCA}',
    ],
    "eugenia": [
        f'title:(eugenics OR hygiene OR heredity OR sterilization) AND {FILTRO_DE_EPOCA}',
        f'title:(hospital OR medicine OR disease) AND {FILTRO_DE_EPOCA}',
    ],
}

DESCARTAR = ("youtube-", "soundcloud-", "twitter-", "archiveteam_")
TITULOS_PROIBIDOS = (
    "bondage", "nude", "naked", "erotic", "sex ", "girls", "trailer", "le fay",
    # lixo de encode/release que passa no filtro de título mas não é arquivo de época
    "commercial", "folgers", "hindi", "web-dl", "web. dl", "avc.x", "x264",
    "x265", "esubs", "480p", "720p", "1080p", "br rip", "brrip", "dvdrip",
    "hdrip", "bluray", "blu-ray", "hdtv", "dvdscr", "cam.", "telesync",
)


def _teto() -> float:
    try:
        return max(1.0, float(os.environ.get("BUSCA_TETO_SEG") or TETO_PROCURA_SEG))
    except ValueError:
        return TETO_PROCURA_SEG


def _pedir(termo: str, limite: int, pagina: int = 1, teto: float = 15.0) -> list[dict]:
    parametros = {
        "q": termo,
        "fl[]": ["identifier", "title", "year"],
        "rows": limite,
        "page": pagina,
        "output": "json",
        "sort[]": "downloads desc",
    }
    with httpx.Client(timeout=max(0.2, min(15.0, teto))) as http:
        dados = http.get(f"{ACERVO}/advancedsearch.php", params=parametros).json()
    return (dados.get("response") or {}).get("docs") or []


def _ano(titulo: str, bruto: str = "") -> int:
    achado = str(bruto)[:4]
    if achado.isdigit():
        return int(achado)
    no_titulo = ANO_NO_TITULO.search(titulo)
    return int(no_titulo.group(1)) if no_titulo else 0


def _montar(identificador: str, titulo: str, ano: str, serie: str) -> dict:
    """O filme procurado precisa dos mesmos campos do catálogo fixo, senão a legenda quebra."""
    return {
        "id": identificador,
        "titulo": titulo,
        "ano": _ano(titulo, ano),
        "acervo": "ARQUIVO",
        "direito": "domínio público",
        "serie": serie,
        "procurado": True,
        "gancho": f"Cena de arquivo sobre {serie}.",
        "fato": f"O acervo guarda {titulo} em domínio público.",
        "dica": "Arquivo também é propaganda: escolher o que filmar já é escolher o que exaltar.",
    }


def _da_resposta(docs: list[dict], serie: str) -> list[dict]:
    """Converte o que o archive.org devolve no formato que o resto do código já entende."""
    filmes = []
    for doc in docs:
        identificador = str(doc.get("identifier") or "").strip()
        if not identificador or any(marca in identificador.lower() for marca in DESCARTAR):
            continue
        if any(palavra in str(doc.get("title") or "").lower() for palavra in TITULOS_PROIBIDOS):
            continue
        titulo = doc.get("title")
        if isinstance(titulo, list):
            titulo = titulo[0] if titulo else ""
        filmes.append(_montar(identificador, str(titulo or identificador), str(doc.get("year") or ""), serie))
    return filmes


def procurar(serie: str, limite: int = 8) -> list[dict]:
    """Filmes do assunto da série, com cache de três dias para não martelar o acervo."""
    if (os.environ.get("BUSCA_DESLIGADA") or "").strip() == "1":
        return []
    guardado = CACHE.get(serie)
    if guardado and time.time() - guardado[0] < VALIDADE:
        return guardado[1]
    termos = TERMOS.get(serie, [])
    por_assunto = max(1, limite // max(1, len(termos)))
    # Cavar além da página 1: os mais baixados já foram usados e banidos;
    # a página funda do acervo é onde mora o filme que ninguém gastou.
    alvo_por_termo = por_assunto * 4
    achados: list[dict] = []
    vistos: set[str] = set()
    fim = time.monotonic() + _teto()
    for termo in termos:
        entraram = 0
        for pagina in range(1, 7):
            restante = fim - time.monotonic()
            if restante <= 0.2:
                print(f"[busca] {serie}: deadline de {_teto():.0f}s estourou; segue com {len(achados)} achados", flush=True)
                break
            try:
                fila = _da_resposta(_pedir(termo, 20, pagina, teto=restante), serie)
            except Exception as exc:  # acervo fora do ar não pode parar a produção
                print(f"[busca] {serie}: {termo[:40]} p{pagina} falhou ({exc})", flush=True)
                break
            for filme in fila:
                if filme["id"] in vistos:
                    continue
                vistos.add(filme["id"])
                achados.append(filme)
                entraram += 1
                if entraram >= alvo_por_termo:
                    break
            if entraram >= alvo_por_termo or not fila:
                break
    # Cache só guarda acerto: acervo fora do ar devolve lista vazia e ela
    # não pode ficar 3 dias envenenando a série (lei 7).
    if achados:
        CACHE[serie] = (time.time(), achados[:limite * 3])
    return (CACHE.get(serie) or (0, achados))[1][:limite * 3]


def filme(serie: str, identificador: str) -> dict | None:
    """Confere se o filme existe no acervo e devolve no formato do catálogo."""
    for achado in procurar(serie):
        if achado["id"] == identificador:
            return achado
    try:
        with httpx.Client(timeout=15) as http:
            meta = http.get(f"{ACERVO}/metadata/{identificador}").json()
    except Exception as exc:
        print(f"[busca] metadata de {identificador} falhou: {exc}", flush=True)
        return None
    if not meta or meta.get("is_dark"):
        return None
    dados = meta.get("metadata") or {}
    return _montar(
        identificador,
        str(dados.get("title") or identificador),
        str(dados.get("year") or dados.get("date") or ""),
        serie,
    )
