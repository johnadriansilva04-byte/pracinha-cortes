"""Casamento filme x tema: o fundo tem que ser do assunto do episódio.

Antes a coleta sorteava um filme do catálogo fixo (5 filmes do INCE:
aranhas, orquídeas, vitória-régia, flores, Kamayurá) para qualquer
série — episódio de IA saía com flor em preto e branco. Aqui o tema do
roteiro vira palavras de busca e cada candidato é pontuado pelo título
e pela descrição: só entra material que casa com o assunto.
"""

import re
import unicodedata

# assunto -> (gatilhos no roteiro, termos de busca nas fontes livres)
ASSUNTOS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "inteligencia artificial": (
        ("inteligencia artificial", " ia ", "algoritmo", "robo", "automacao", "chatbot"),
        ("artificial intelligence", "robot", "computer laboratory", "technology"),
    ),
    "tecnologia": (
        ("tecnologia", "celular", "computador", "internet", "aplicativo", "dados", "privacidade", "golpe", "pix"),
        ("computer", "technology", "smartphone", "data center"),
    ),
    "guerra": (
        ("guerra", "batalha", "trincheira", "soldado", "exercito", "conflito armado", "westfalia"),
        ("world war", "soldiers", "trench", "war", "battle"),
    ),
    "documento": (
        ("documento", "processo", "peticao", "protocolo", "cartorio", "registro civil", "burocracia", "eugenia", "arquivo"),
        ("documents", "archive", "office paperwork", "courthouse", "old papers"),
    ),
    "dinheiro": (
        ("dinheiro", "banco", "preco", "mercado", "compra", "venda", "pix", "economia"),
        ("money", "bank", "market", "shopping"),
    ),
    "natureza": (
        ("floresta", "amazonia", "planta", "rio", "natureza", "clima", "chuva"),
        ("forest", "amazon river", "nature", "rain"),
    ),
    "cidade": (
        ("cidade", "rua", "transito", "bairro", "predio"),
        ("city street", "traffic", "buildings"),
    ),
    "saude": (
        ("saude", "hospital", "medico", "doenca", "exame"),
        ("hospital", "doctor", "medicine"),
    ),
    "educacao": (
        ("escola", "educacao", "ensino", "professor", "aluno"),
        ("school", "classroom", "education"),
    ),
    "espaco": (
        ("espaco", "lua", "foguete", "satelite", "planeta"),
        ("space", "rocket", "moon", "satellite"),
    ),
    "cinema": (
        ("cinema", "filme", "camera", "projecao"),
        ("old film", "cinema projector", "film camera"),
    ),
}

# série -> assunto padrão quando o roteiro não entrega gatilho claro
POR_SERIE = {
    "maquinas": "inteligencia artificial",
    "questao": "tecnologia",
    "reversa": "tecnologia",
    "guerra": "guerra",
    "eugenia": "documento",
    "replica": "documento",
    "cinema": "cinema",
    "brasil": "natureza",
    "comercial": "dinheiro",
    "social": "tecnologia",
}


def normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", (texto or "").lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", texto)


def assuntos_do_episodio(serie: str, texto: str = "") -> list[str]:
    """Assuntos do episódio, do mais específico ao padrão da série."""
    corpo = f" {normalizar(texto)} "
    achados = [
        assunto
        for assunto, (gatilhos, _) in ASSUNTOS.items()
        if any(gatilho in corpo for gatilho in gatilhos)
    ]
    padrao = POR_SERIE.get(serie)
    if padrao and padrao not in achados:
        achados.append(padrao)
    return achados or ["documento"]


def termos_de_busca(serie: str, texto: str = "") -> list[str]:
    """Termos para archive.org/Commons/NASA, na ordem dos assuntos."""
    termos: list[str] = []
    for assunto in assuntos_do_episodio(serie, texto):
        for termo in ASSUNTOS[assunto][1]:
            if termo not in termos:
                termos.append(termo)
    return termos


# Material que casa a palavra e erra o assunto: "battle" trouxe Tecmo
# Football, anime e oceanos pra episódio de guerra. Termo negativo no
# título/descrição zera o candidato, sem exceção.
NEGATIVOS = (
    "football", "soccer", "baseball", "basketball", "game", "videogame",
    "anime", "cartoon", "toy", "ocean",
)


def pontuar(candidato: dict, serie: str, texto: str = "") -> int:
    """Quanto o título/descrição do material casa com o tema. 0 = nada a ver."""
    alvo = normalizar(
        " ".join(
            str(candidato.get(campo) or "")
            for campo in ("titulo", "title", "descricao", "description", "id", "gancho", "fato")
        )
    )
    if not alvo:
        return 0
    if any(re.search(rf"\b{negativo}s?\b", alvo) for negativo in NEGATIVOS):
        return 0
    nota = 0
    for assunto in assuntos_do_episodio(serie, texto):
        for termo in ASSUNTOS[assunto][1]:
            for palavra in normalizar(termo).split():
                if len(palavra) > 3 and palavra in alvo:
                    nota += 2
        for gatilho in ASSUNTOS[assunto][0]:
            if len(gatilho.strip()) > 3 and normalizar(gatilho).strip() in alvo:
                nota += 3
    return nota


def escolher(
    candidatos: list[dict], serie: str, texto: str = "", usados: set[str] | None = None
) -> list[dict]:
    """Candidatos que casam com o tema, melhor primeiro, sem repetir usado."""
    usados = usados or set()
    pontuados = []
    for candidato in candidatos:
        chave = str(candidato.get("id") or candidato.get("url") or candidato.get("titulo") or "")
        if chave in usados:
            continue
        nota = pontuar(candidato, serie, texto)
        if nota > 0:
            pontuados.append((nota, candidato))
    pontuados.sort(key=lambda par: -par[0])
    return [candidato for _, candidato in pontuados]
