"""Cinema de Arquivo: uma temporada de cortes de filmes brasileiros em domínio público.

A temporada é numerada e tem fio: cada episódio puxa o anterior. O sistema guarda
qual episódio já foi para a fila, então não sai dois episódios diferentes no mesmo
dia nem repete filme.

Só entra no catálogo o que tem acervo e direito conferidos: os filmes do INCE
(Instituto Nacional de Cinema Educativo) vêm com marca de domínio público.
"""

from pathlib import Path

import httpx

import cofre

COFRE, OBJETO = "docs", "cinema.json"
ACERVO = "https://archive.org"

FILMES = (
    {
        "id": "modulo-19-aranhas-1938-ince-mudo",
        "titulo": "Aranhas",
        "ano": 1938,
        "acervo": "INCE",
        "direito": "Marca de domínio público (Creative Commons)",
        "gancho": "O Brasil de 1938 aprendia ciência no cinema antes da televisão.",
        "fato": "O INCE levava filmes científicos às escolas por caminhão, sem som.",
        "dica": "Documentário antigo é prova do que o país ensinava — e do que calava.",
        "brasil": {
            "gancho": "Em 1938 o país filmava ciência para ensinar criança onde não havia escola.",
            "fato": "Levavam projetor de caminhão: o Brasil levava conhecimento a quem o Estado esquecia.",
            "dica": "Um país que ensina o próprio povo não precisa vender a própria história.",
        },
    },
    {
        "id": "modulo-19-orchidas-1937-ince",
        "titulo": "Orquídeas",
        "ano": 1937,
        "acervo": "INCE",
        "direito": "Marca de domínio público (Creative Commons)",
        "gancho": "Depois do microscópio, a câmera foi para o que só nascia aqui.",
        "fato": "Orquídea brasileira virou aula filmada para escola de todo o país.",
        "dica": "Quando o país filma a própria flora, ele diz o que considera riqueza.",
        "brasil": {
            "gancho": "A flora brasileira virou aula filmada: o país se olhando no espelho.",
            "fato": "O que nascia aqui era mostrado como riqueza nacional, não como estoque de exportação.",
            "dica": "Toda vez que o Brasil mostra o que tem, alguém decide se aquilo é nosso ou do mercado.",
        },
    },
    {
        "id": "modulo-19-victoria-regia-1937-ince",
        "titulo": "Vitória-Régia",
        "ano": 1937,
        "acervo": "INCE",
        "direito": "Marca de domínio público (Creative Commons)",
        "gancho": "A planta-símbolo da Amazônia entrou na tela como orgulho nacional.",
        "fato": "O filme mostra a vitória-régia como prova de que o Brasil tinha ciência própria.",
        "dica": "Arquivo também é propaganda: escolher o que filmar já é escolher o que exaltar.",
        "brasil": {
            "gancho": "A Amazônia entrou na tela como orgulho, não como mercadoria.",
            "fato": "Em 1937 a vitória-régia era símbolo nacional filmado para escola de todo o país.",
            "dica": "A pergunta de hoje é a mesma de 1937: a floresta é nossa ou está à venda?",
        },
    },
    {
        "id": "modulo-19-flores-do-campo-1943-ince",
        "titulo": "Flores do Campo",
        "ano": 1943,
        "acervo": "INCE",
        "direito": "Marca de domínio público (Creative Commons)",
        "gancho": "Da estufa para o campo: a câmera saiu da cidade para ver quem planta.",
        "fato": "Em 1943 o cinema educativo mostrava o trabalho rural como espetáculo.",
        "dica": "Quem aparece no filme e quem segura a câmera contam histórias diferentes.",
        "brasil": {
            "gancho": "A câmera saiu da cidade e foi ver quem planta.",
            "fato": "O cinema educativo de 1943 mostrou o trabalho rural que ninguém filmava.",
            "dica": "Quem planta segura o país; quem filma decide se ele aparece.",
        },
    },
    {
        "id": "modulo-19-jornada-kamayura-1962-ince",
        "titulo": "Jornada Kamayurá",
        "ano": 1966,
        "acervo": "INCE",
        "direito": "Marca de domínio público (Creative Commons)",
        "gancho": "Fechando a temporada, o país filmou o outro: o indígena como personagem.",
        "fato": "O filme sobre os Kamayurá é de 1966, quando o INCE já filmava há trinta anos.",
        "dica": "Arquivo é prova, mas também é ponto de vista: pergunte quem filmou e para quem.",
        "brasil": {
            "gancho": "No fim da temporada, o país filmou o próprio povo originário.",
            "fato": "O filme de 1966 registrou os Kamayurá na época em que a política era integrar à força.",
            "dica": "O Brasil que podia ser começava por não apagar quem já estava aqui.",
        },
    },
)

# O fio da temporada: cada episódio continua o anterior.
FIOS_CINEMA = {
    1: "Episódio 1: o país descobre que pode filmar o que ninguém vê a olho nu.",
    2: "No episódio passado, a câmera olhou o microscópico. Agora olha o que nasce no Brasil.",
    3: "No episódio passado, a orquídea virou aula. Hoje a planta é maior: é a Amazônia na tela.",
    4: "No episódio passado, a câmera estava na água. Agora ela vai ao campo, ver quem planta.",
    5: "No episódio passado, o campo virou espetáculo. No último, o país filma o próprio povo.",
}

FIOS_BRASIL = {
    1: "Episódio 1: o país descobre que sabe ensinar. O que fizeram com esse saber?",
    2: "No episódio passado, o Brasil filmou a própria ciência. Agora filma o que só nasce aqui.",
    3: "No episódio passado, a orquídea virou aula. Hoje a tela vai à Amazônia.",
    4: "No episódio passado, a água mostrou a Amazônia. Agora a câmera vai ao campo.",
    5: "No episódio passado, o campo apareceu. No último, o país filma quem já estava aqui.",
}

FIOS = {"cinema": FIOS_CINEMA, "brasil": FIOS_BRASIL}

# Como a narração fecha cada série.
FECHOS = {
    "cinema": "Olha a cena. Isso é o Brasil de antes da televisão, filmado para durar.",
    "brasil": "Quem poderia ser o Brasil? Responde embaixo.",
}

OBJETOS = {"cinema": "cinema.json", "brasil": "brasil.json"}




def _ler(serie: str = "cinema") -> dict:
    return cofre.ler(COFRE, OBJETOS.get(serie, OBJETO), dict)




def _gravar(dados: dict, serie: str = "cinema") -> None:
    cofre.gravar(COFRE, OBJETOS.get(serie, OBJETO), dados)




def filme_com_angulo(filme: dict, serie: str = "cinema") -> dict:
    """O mesmo filme contado pelo ângulo da série (o Cinema de Arquivo ou o Brasil que podia ser)."""
    angulo = filme.get(serie) if serie != "cinema" else None
    return {**filme, **angulo} if angulo else filme


SERIES_QUE_PROCURAM = {"guerra", "reversa", "replica"}


def filmes(serie: str = "cinema") -> list[dict]:
    """Catálogo fixo mais o que a busca do assunto da série encontrar."""
    fixos = [filme_com_angulo(filme, serie) for filme in FILMES]
    try:
        import busca

        procurados = busca.procurar(serie) if serie in busca.TERMOS else []
    except Exception as exc:
        # busca fora do ar não para a produção, mas nunca em silêncio
        print(f"[cinema] busca do assunto {serie} falhou: {exc}; só catálogo fixo", flush=True)
        procurados = []
    if serie in SERIES_QUE_PROCURAM:
        return procurados + fixos
    return fixos + procurados


def filme_por_id(serie: str, filme_id: str) -> dict | None:
    """Catálogo fixo primeiro; se não estiver lá, o assunto da série é procurado no acervo."""
    achado = next((f for f in filmes(serie) if f["id"] == filme_id), None)
    if achado:
        return achado
    try:
        import busca

        return busca.filme(serie, filme_id)
    except Exception as exc:
        print(f"[cinema] busca do filme {filme_id} ({serie}) falhou: {exc}", flush=True)
        return None


def dossie(filme: dict, serie: str = "") -> dict:
    """O que o pesquisador entrega ao roteirista: fato datado, instituição e a dica do acervo."""
    ano = filme.get("ano")
    instituicao = str(filme.get("acervo") or "").strip()
    fato = str(filme.get("fato") or "").strip()
    gancho = str(filme.get("gancho") or "").strip()
    dica = str(filme.get("dica") or "").strip()
    fatos = []
    if fato:
        fatos.append(
            {
                "fato": f"Em {ano}, {fato[0].lower() + fato[1:]}" if ano else fato,
                "fonte": instituicao or "o filme",
            }
        )
    if gancho:
        fatos.append({"fato": gancho, "fonte": instituicao or "o filme"})
    if dica:
        fatos.append({"fato": dica, "fonte": instituicao or "o filme"})
    return {
        "tema": f"{filme.get('titulo')} ({ano})",
        "resumo": " ".join(p for p in (gancho, fato) if p),
        "fatos": fatos,
        "tese": dica,
        "contra": [],
        "veredito": "",
        "ganchos": [gancho],
        "serie": serie,
    }


def fio(serie: str, numero: int) -> str:
    return (FIOS.get(serie) or {}).get(numero, "")


def fecho(serie: str) -> str:
    return FECHOS.get(serie, FECHOS["cinema"])


def temporada(serie: str = "cinema") -> list[dict]:
    """A temporada inteira, na ordem: episódio, filme e o fio que liga ao anterior."""
    return [
        {"episodio": numero, "filme": filme, "fio": fio(serie, numero)}
        for numero, filme in enumerate(filmes(serie), start=1)
    ]


def proximo_episodio(serie: str = "cinema") -> dict | None:
    """Próximo episódio que ainda não foi para a fila."""
    feitos = set(_ler(serie).get("episodios") or [])
    for passo in temporada(serie):
        if passo["episodio"] not in feitos:
            return passo
    return None


def marcar_episodio(numero: int, serie: str = "cinema") -> None:
    dados = _ler(serie)
    feitos = [n for n in (dados.get("episodios") or []) if n != numero]
    feitos.append(numero)
    dados["episodios"] = sorted(feitos)
    dados["usados"] = [
        f["id"] for f in filmes(serie) if f["id"] in {t["filme"]["id"] for t in temporada(serie) if t["episodio"] in dados["episodios"]}
    ]
    _gravar(dados, serie)


def arquivo(filme: dict) -> str:
    """URL direta do mp4 dentro do acervo do archive.org."""
    with httpx.Client(timeout=30) as http:
        meta = http.get(f"{ACERVO}/metadata/{filme['id']}").json()
    for item in meta.get("files") or []:
        nome = item.get("name") or ""
        if nome.lower().endswith(".mp4") and not nome.endswith(".ia.mp4"):
            return f"{ACERVO}/download/{filme['id']}/{nome.replace(' ', '%20')}"
    raise RuntimeError(f"o acervo não tem mp4 para {filme['id']}")


def dados_do_arquivo(filme: dict, timeout: float = 30.0) -> tuple[str, float]:
    """URL do mp4 e duração em segundos, sem baixar o filme inteiro."""
    with httpx.Client(timeout=timeout) as http:
        meta = http.get(f"{ACERVO}/metadata/{filme['id']}").json()
    for item in meta.get("files") or []:
        nome = item.get("name") or ""
        if nome.lower().endswith(".mp4") and not nome.endswith(".ia.mp4"):
            url = f"{ACERVO}/download/{filme['id']}/{nome.replace(' ', '%20')}"
            return url, float(item.get("length") or 0)
    raise RuntimeError(f"o acervo não tem mp4 para {filme['id']}")


def baixar(filme: dict, destino: Path) -> Path:
    destino.parent.mkdir(parents=True, exist_ok=True)
    # timeout do httpx é por leitura: gotejamento lento segurava o render
    # sem teto total; aqui o download inteiro tem deadline
    import time

    fim = time.monotonic() + 240
    with httpx.stream("GET", arquivo(filme), timeout=60, follow_redirects=True) as resposta:
        resposta.raise_for_status()
        with destino.open("wb") as saida:
            for pedaco in resposta.iter_bytes(1 << 20):
                if time.monotonic() > fim:
                    raise RuntimeError("download do filme estourou o teto de 240s")
                saida.write(pedaco)
    return destino


def pergunta(filme: dict) -> str:
    ano = filme.get("ano") or 0
    if not ano:
        return f"Você sabia que o acervo guarda {filme['titulo'].lower()}?"
    return f"Você sabia que o Brasil de {ano} já filmava {filme['titulo'].lower()}?"


def legenda(filme: dict, episodio: int, cta: str, fio: str = "", voto: str = "") -> str:
    corpo = "\n".join(
        parte
        for parte in (
            fio or f"Episódio {episodio} do Cinema de Arquivo.",
            f"{filme['titulo']} ({filme['ano']}, acervo {filme['acervo']}). {filme['gancho']}",
            filme["fato"],
            filme["dica"],
        )
        if parte
    )
    fecho = "\n".join(parte for parte in (cta, voto) if parte)
    return f"{corpo}\n\n{fecho}" if fecho else corpo
