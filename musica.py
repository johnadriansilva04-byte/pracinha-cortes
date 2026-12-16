"""Música clássica de domínio público para as peças do canal.

Só entra gravação cuja licença permite uso comercial: composição em domínio
público não basta se a gravação for nova. Cada faixa carrega a licença e a fonte,
e a lista de uso nasce só com CC0/domínio público.
"""

import json
from datetime import datetime
from pathlib import Path

import httpx

PASTA = Path("musicas")
ARQUIVO = "musicas.json"
LICENCAS_LIVRES = ("dominio_publico", "cc0", "public_domain", "pdm")

CATALOGO = (
    {
        "titulo": "Claro de Lua",
        "autor": "Claude Debussy",
        "obra": "Suite bergamasque, L. 75",
        "licenca": "dominio_publico",
        "fonte": "Musopen",
        "url": "https://musopen.org/music/1235-clair-de-lune/",
        "uso": "abertura de série e peça de memória",
    },
    {
        "titulo": "Gymnopédie nº 1",
        "autor": "Erik Satie",
        "obra": "Trois Gymnopédies",
        "licenca": "dominio_publico",
        "fonte": "Musopen",
        "url": "https://musopen.org/music/1292-3-gymnopedies/",
        "uso": "intervalo comercial, fundo de leitura de documento",
    },
    {
        "titulo": "Prelúdio em Dó maior, BWV 846",
        "autor": "Johann Sebastian Bach",
        "obra": "O Cravo Bem Temperado, livro I",
        "licenca": "dominio_publico",
        "fonte": "Musopen",
        "url": "https://musopen.org/music/1204-the-well-tempered-clavier-book-1/",
        "uso": "abertura do dia e assinatura do canal",
    },
    {
        "titulo": "Noturno em Mi bemol maior, op. 9 nº 2",
        "autor": "Frédéric Chopin",
        "obra": "Três noturnos, op. 9",
        "licenca": "dominio_publico",
        "fonte": "Musopen",
        "url": "https://musopen.org/music/1076-nocturnes-op-9/",
        "uso": "fecho de episódio e pedido de informação",
    },
    {
        "titulo": "Adágio para cordas",
        "autor": "Samuel Barber",
        "obra": "Adagio for Strings, op. 11",
        "licenca": "protegida",
        "fonte": "—",
        "url": "",
        "uso": "não usar: obra ainda protegida, fica na lista só como aviso",
    },
)


def _carregar() -> list[dict]:
    try:
        with open(ARQUIVO, encoding="utf-8") as arquivo:
            dados = json.load(arquivo)
            if isinstance(dados, list) and dados:
                return dados
    except Exception:
        pass
    return [dict(item) for item in CATALOGO]


def listar(somente_livres: bool = True) -> list[dict]:
    itens = _carregar()
    if somente_livres:
        itens = [i for i in itens if (i.get("licenca") or "").lower() in LICENCAS_LIVRES]
    return itens


def pode_usar(faixa: dict) -> bool:
    return (faixa.get("licenca") or "").lower() in LICENCAS_LIVRES


def escolher(indice: int = 0) -> dict | None:
    itens = listar()
    return itens[indice % len(itens)] if itens else None


def faixa_do_slot(hora: str = "") -> dict | None:
    """A faixa do intervalo: roda em ordem, mudando a cada dia."""
    itens = listar()
    if not itens:
        return None
    dia = datetime.now().timetuple().tm_yday
    return itens[(dia + len(hora)) % len(itens)]


def _slug(texto: str) -> str:
    limpo = "".join(c if c.isalnum() else "-" for c in texto.lower())
    return "-".join(parte for parte in limpo.split("-") if parte)


def arquivo_local(faixa: dict | None) -> Path | None:
    """O arquivo baixado, se já estiver na pasta de músicas."""
    if not faixa:
        return None
    alvo = PASTA / f"{_slug(faixa['titulo'])}.mp3"
    return alvo if alvo.exists() else None


def baixar(faixa: dict, destino: Path | None = None) -> Path | None:
    """Baixa quando a fonte entrega link direto e a licença permite."""
    if not faixa or not pode_usar(faixa) or not faixa.get("url", "").endswith((".mp3", ".ogg", ".flac")):
        return None
    destino = destino or PASTA / f"{_slug(faixa['titulo'])}.mp3"
    destino.parent.mkdir(parents=True, exist_ok=True)
    try:
        with httpx.stream("GET", faixa["url"], timeout=120, follow_redirects=True) as resposta:
            if resposta.status_code >= 300:
                return None
            with open(destino, "wb") as arquivo:
                for pedaco in resposta.iter_bytes():
                    arquivo.write(pedaco)
    except Exception:
        return None
    return destino


def contexto() -> str:
    itens = listar()
    if not itens:
        return ""
    linhas = [f"- {i['titulo']} ({i['autor']}) · {i['uso']}" for i in itens]
    return (
        "MÚSICA CLÁSSICA DE USO LIVRE (domínio público; cite a faixa, nunca invente "
        "título nem autor):\n" + "\n".join(linhas)
    )
