"""Texto falado: pronúncia corrida, nunca soletração.

Defeito nomeado pelo dono (19/12/2026): a voz fala soletrando e
erra palavras. Causas: sigla em caixa alta (FEB, DPU), número cru
(1930, 25 mil, 5h32), palavra estrangeira (direct, timeout) e
roteiro sem acento (camera, dominio publico) — o Piper lê o que
está escrito, então quem corrige é o texto que entra na voz.

Regra: sigla vira nome por extenso, número vira palavra, estrangeira
vira português ou grafia fonética, caixa alta vira palavra comum.
A legenda continua com o roteiro original; só a fala muda.
"""
import re

SIGLAS = {
    "FEB": "Força Expedicionária Brasileira",
    "DPU": "Defensoria Pública da União",
    "DPE": "Defensoria Pública do Estado",
    "MPF": "Ministério Público Federal",
    "ANPP": "acordo de não persecução penal",
    "INPI": "Instituto Nacional da Propriedade Industrial",
    "INCE": "Instituto Nacional de Cinema Educativo",
    "JFPR": "Justiça Federal do Paraná",
    "TJSC": "Tribunal de Justiça de Santa Catarina",
    "TRF4": "Tribunal Regional Federal da quarta região",
    "PSC": "prestação de serviços à comunidade",
    "BO": "boletim de ocorrência",
    "EUA": "Estados Unidos",
    "ONU": "Organização das Nações Unidas",
    "IA": "inteligência artificial",
    "DOI": "identificador de objeto digital",
    "ORCID": "identificador de pesquisador",
    "CTA": "chamada para ação",
    "NASA": "Nasa",
    "UNIVAC": "Univac",
    "PIX": "pix",
    "CPF": "cadastro de pessoa física",
    "CNPJ": "cadastro nacional de pessoa jurídica",
    "MEI": "microempreendedor individual",
    "EDA": "Escritório de Direitos Autorais",
    "FBN": "Fundação Biblioteca Nacional",
    "CBL": "Câmara Brasileira do Livro",
    "ISBN": "número internacional do livro",
    "TV": "televisão",
    "PC": "computador",
}

# Estrangeira soletrada ou lida errada vira português/grafia fonética.
ESTRANGEIRAS = {
    "direct": "privado",
    "timeout": "tempo esgotado",
    "retry": "recomeço",
    "online": "na internet",
    "site": "página",
    "link": "endereço",
    "feedback": "retorno",
    "software": "programa",
    "hardware": "equipamento",
    "download": "baixar",
    "upload": "enviar",
    "streaming": "transmissão",
    "ford": "Fórde",
    "turing": "Tiúring",
    # Nomes do subtítulo Mesmo Mundo (dono 01/01/2027): a grafia
    # inglesa fazia a voz tropeçar. Legenda mantém Epstein/Trump;
    # só a fala lê Épstin/Trâmp.
    "epstein": "Épstin",
    "trump": "Trâmp",
    "ghislaine": "Jisléin",
    "maxwell": "Méksuel",
    "meliès": "Meliés",
    "melies": "Meliés",
    "youtube": "iutube",
    "instagram": "instagram",
    "facebook": "feicebuque",
    "whatsapp": "uatizape",
    "google": "gugou",
    "archive": "arquivo",
    "bis": "bis", "belo": "Bélo", "arraial": "povoado",
}

# Roteiro sem acento faz a voz errar a sílaba tônica.
ACENTOS = {
    "camera": "câmera", "dominio": "domínio", "publico": "público",
    "publica": "pública", "maquina": "máquina", "maquinas": "máquinas",
    "historia": "história", "memoria": "memória", "territorio": "território",
    "pais": "país", "nao": "não", "ja": "já", "tambem": "também",
    "ate": "até", "so": "só", "voce": "você", "tapajos": "Tapajós",
    "caminhao": "caminhão", "aviao": "avião", "coracao": "coração",
    "questao": "questão", "atencao": "atenção", "programacao": "programação",
    "automacao": "automação", "informacao": "informação",
    "instituicao": "instituição", "decisao": "decisão",
    "execucao": "execução", "peticao": "petição",
    "proprio": "próprio", "propria": "própria", "ultimo": "último",
    "proximo": "próximo", "proxima": "próxima", "numero": "número",
    "serie": "série", "series": "séries", "video": "vídeo",
    "videos": "vídeos", "musica": "música", "legenda": "legenda",
    "inicio": "início", "silencio": "silêncio", "exercito": "exército",
    "seculo": "século", "arvore": "árvore", "arvores": "árvores",
}

_UNIDADES = ["zero", "um", "dois", "três", "quatro", "cinco", "seis",
             "sete", "oito", "nove", "dez", "onze", "doze", "treze",
             "quatorze", "quinze", "dezesseis", "dezessete", "dezoito",
             "dezenove"]
_DEZENAS = ["", "", "vinte", "trinta", "quarenta", "cinquenta",
            "sessenta", "setenta", "oitenta", "noventa"]
_CENTENAS = ["", "cento", "duzentos", "trezentos", "quatrocentos",
             "quinhentos", "seiscentos", "setecentos", "oitocentos",
             "novecentos"]


def numero_por_extenso(n):
    """Inteiro 0..999.999.999 em português falado."""
    n = int(n)
    if n < 0:
        return "menos " + numero_por_extenso(-n)
    if n < 20:
        return _UNIDADES[n]
    if n < 100:
        d, u = divmod(n, 10)
        return _DEZENAS[d] + (f" e {_UNIDADES[u]}" if u else "")
    if n == 100:
        return "cem"
    if n < 1000:
        c, resto = divmod(n, 100)
        return _CENTENAS[c] + (f" e {numero_por_extenso(resto)}" if resto else "")
    if n < 1_000_000:
        mil, resto = divmod(n, 1000)
        cabeca = "mil" if mil == 1 else f"{numero_por_extenso(mil)} mil"
        if not resto:
            return cabeca
        ligacao = " e " if resto < 100 or resto % 100 == 0 else " "
        return cabeca + ligacao + numero_por_extenso(resto)
    milhoes, resto = divmod(n, 1_000_000)
    cabeca = ("um milhão" if milhoes == 1
              else f"{numero_por_extenso(milhoes)} milhões")
    return cabeca + (f" e {numero_por_extenso(resto)}" if resto else "")


_ORDINAIS = {1: "primeiro", 2: "segundo", 3: "terceiro", 4: "quarto",
             5: "quinto", 6: "sexto", 7: "sétimo", 8: "oitavo",
             9: "nono", 10: "décimo"}


def _troca_palavra(texto, mapa, caixa_alta=False):
    def sub(m):
        palavra = m.group(0)
        chave = palavra if caixa_alta else palavra.lower()
        if chave not in mapa:
            return palavra
        novo = mapa[chave]
        if palavra[:1].isupper() and not caixa_alta:
            novo = novo[:1].upper() + novo[1:]
        return novo
    padrao = r"\b[A-ZÁÉÍÓÚÂÊÔÃÕÇ]{2,}\b" if caixa_alta else \
        r"\b[A-Za-zÁÉÍÓÚÂÊÔÃÕÇáéíóúâêôãõç]+\b"
    return re.sub(padrao, sub, texto)


def normalizar(texto, cta=""):
    """Roteiro -> texto que a voz lê corrido, sem soletrar nada."""
    texto = " " + (texto or "") + " "
    texto = texto.replace("Curral del-Rei", "Curral do Rei")
    texto = re.sub(r"https?://\S+|www\.\S+", " endereço na internet ", texto)
    texto = re.sub(r"#(\w+)", r"\1", texto)
    texto = texto.replace("_", " ").replace("—", ", ").replace("–", ", ")
    # Hora: 5h32, 21h, 07:00.
    texto = re.sub(
        r"\b(\d{1,2})h(\d{2})\b",
        lambda m: (f"{numero_por_extenso(m.group(1))} horas e "
                   f"{numero_por_extenso(m.group(2))} minutos"), texto)
    texto = re.sub(r"\b(\d{1,2})h\b",
                   lambda m: f"{numero_por_extenso(m.group(1))} horas", texto)
    texto = re.sub(
        r"\b(\d{1,2}):(\d{2})\b",
        lambda m: (f"{numero_por_extenso(m.group(1))} horas"
                   + (f" e {numero_por_extenso(m.group(2))} minutos"
                      if int(m.group(2)) else "")), texto)
    # Dinheiro, porcentagem, ordinal, decimal, milhar com ponto.
    texto = re.sub(r"R\$\s*([\d.]+)(?:,(\d{2}))?",
                   lambda m: (numero_por_extenso(m.group(1).replace(".", ""))
                              + " reais"), texto)
    texto = re.sub(r"(\d+(?:[.,]\d+)?)\s*%",
                   lambda m: _decimal(m.group(1)) + " por cento", texto)
    def _ordinal(m):
        base = _ORDINAIS.get(int(m.group(1)),
                             numero_por_extenso(m.group(1)))
        if m.group(2) == "ª" and base.endswith("o"):
            base = base[:-1] + "a"
        return base
    texto = re.sub(r"\b(\d+)([ºª])", _ordinal, texto)
    texto = re.sub(r"\b\d{1,3}(?:\.\d{3})+\b",
                   lambda m: numero_por_extenso(m.group(0).replace(".", "")),
                   texto)
    texto = re.sub(r"\b\d+,\d+\b", lambda m: _decimal(m.group(0)), texto)
    # Número colado em palavra (14-bis, TRF4 já virou sigla acima).
    texto = re.sub(r"\b(\d+)-([A-Za-zÁ-ú]+)\b",
                   lambda m: f"{numero_por_extenso(m.group(1))} {m.group(2)}",
                   texto)
    # Rodovia e sigla com numero: BR-230 nao vira soletracao.
    texto = re.sub(r"\bBR-(\d+)\b",
                   lambda m: "rodovia federal " + numero_por_extenso(m.group(1)),
                   texto)
    texto = re.sub(r"\b([A-Z]{2,})-(\d+)\b",
                   lambda m: (SIGLAS.get(m.group(1), m.group(1).capitalize())
                              + " " + numero_por_extenso(m.group(2))), texto)
    texto = re.sub(r"\b([A-Z]{2,})(\d+)\b",
                   lambda m: (SIGLAS.get(m.group(1) + m.group(2))
                              or SIGLAS.get(m.group(1), m.group(1).capitalize())
                              + " " + numero_por_extenso(m.group(2))), texto)
    texto = re.sub(r"\b\d+\b",
                   lambda m: numero_por_extenso(m.group(0)), texto)
    # Sigla conhecida vira nome; estrangeira e acento em seguida.
    texto = _troca_palavra(texto, SIGLAS, caixa_alta=True)
    texto = _troca_palavra(texto, ESTRANGEIRAS)
    texto = _troca_palavra(texto, ACENTOS)
    # Caixa alta que sobrou é palavra comum, não soletração: o CTA
    # (RIO, TRINCHEIRA) e qualquer destaque viram palavra corrida.
    def _caixa(m):
        palavra = m.group(0)
        if cta and palavra == cta.upper():
            return palavra.capitalize()
        return palavra.capitalize() if palavra.isupper() else palavra
    texto = re.sub(r"\b[A-ZÁÉÍÓÚÂÊÔÃÕÇ]{2,}\b", _caixa, texto)
    texto = re.sub(r"\s+", " ", texto)
    texto = re.sub(r"\s+([,.!?;:])", r"\1", texto)
    return texto.strip()


def _decimal(bruto):
    inteiro, _, fracao = bruto.replace(".", ",").partition(",")
    if not fracao:
        return numero_por_extenso(inteiro)
    return (numero_por_extenso(inteiro) + " vírgula "
            + " ".join(numero_por_extenso(d) for d in fracao))


def problemas(texto_falado):
    """O que ainda faria a voz soletrar ou tropeçar. Vazio = aprovado."""
    achados = []
    if re.search(r"\d", texto_falado):
        achados.append("numero cru na fala")
    if re.search(r"\b[A-ZÁÉÍÓÚÂÊÔÃÕÇ]{2,}\b", texto_falado):
        achados.append("caixa alta soletrável na fala")
    for palavra in re.findall(r"\b[A-Za-z]+\b", texto_falado):
        if palavra.lower() in ESTRANGEIRAS and palavra.lower() not in (
                "instagram", "bis"):
            achados.append(f"estrangeira sem traducao: {palavra}")
            break
    return achados
