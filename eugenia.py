"""O Estudo de Caso da Eugenia: investigação documental contínua do processo.

A série não é uma sequência de vídeos: é uma linha de investigação que anda
sozinha. Cada episódio sai de um documento do acervo, diz o nome do documento e
a data, e só afirma o que está escrito nele.

Três temporadas, nesta ordem:

1. A história completa do processo — reconstrução cronológica dos autos.
2. A auditoria do próprio processo — o que os autos dizem e onde não fecham.
3. As consequências — o que as inconsistências produziram e o que ainda falta.

Terminada a terceira, a série abre uma nova frente a partir das descobertas
anteriores. Nada é apagado: o estado guarda cada episódio, documento e pendência.
"""

import json
import os
import itertools
import re
import uuid
from datetime import datetime
from pathlib import Path

import httpx

SERIE = "eugenia"
KICKER = "O ESTUDO DE CASO DA EUGENIA"
PALAVRA = "EUGENIA"
HORARIO = "00:00"  # fecha o dia: fica no ar até a abertura das 7
HORARIOS_DE_AUSENCIA = ("07:00", "10:00", "13:00", "16:00", "19:00")
ARQUIVO = Path(os.environ.get("EUGENIA_ESTADO") or "eugenia.json")
COFRE, OBJETO = "docs", "eugenia.json"  # o disco do Render é temporário: a memória mora no Supabase
LIMITE_DO_TEXTO = 1100

TEMPORADAS = {
    1: "A história completa do processo",
    2: "A auditoria do próprio processo",
    3: "As consequências e as novas descobertas",
}

# Temporada 1: a ordem em que a história é contada, sem pular etapa.
ETAPAS_DA_HISTORIA = (
    {
        "etapa": "a origem do caso",
        "titulo": "Onde o processo começa",
        "fontes": ("autos_full", "decisao"),
        "pergunta": "Que documento marca o começo e o que ele registra?",
    },
    {
        "etapa": "os primeiros acontecimentos",
        "titulo": "Os primeiros fatos registrados",
        "fontes": ("autos_full", "oficio"),
        "pergunta": "Qual foi o primeiro ato do Estado e quem o praticou?",
    },
    {
        "etapa": "as primeiras petições",
        "titulo": "As primeiras petições e manifestações",
        "fontes": ("DPU", "oficio"),
        "pergunta": "O que a defesa pediu, em que data e a quem?",
    },
    {
        "etapa": "as decisões judiciais",
        "titulo": "O que foi decidido",
        "fontes": ("decisao",),
        "pergunta": "Qual decisão mudou o rumo do processo?",
    },
    {
        "etapa": "as movimentações processuais",
        "titulo": "O processo andando",
        "fontes": ("DPU-PAJ", "autos_full"),
        "pergunta": "Quanto tempo passou entre o pedido e a resposta?",
    },
    {
        "etapa": "as manifestações institucionais",
        "titulo": "O que os órgãos disseram",
        "fontes": ("dpu_resposta", "mpf"),
        "pergunta": "O que a instituição respondeu por escrito?",
    },
    {
        "etapa": "os acontecimentos posteriores",
        "titulo": "O que veio depois",
        "fontes": ("estelionato", "dpu_seq31"),
        "pergunta": "Que fato novo aparece depois da decisão?",
    },
    {
        "etapa": "as mudanças ao longo do processo",
        "titulo": "O que mudou no caminho",
        "fontes": ("DPU-PAJ", "autos_full", "decisao"),
        "pergunta": "O que o processo mudou de forma ao longo do tempo?",
    },
    {
        "etapa": "a situação mais recente",
        "titulo": "Onde o processo está agora",
        "fontes": (),
        "pergunta": "Qual é o último ato documentado nos autos?",
    },
)

# Temporada 2: cada episódio confronta dois documentos em um eixo de auditoria.
EIXOS_DA_AUDITORIA = (
    {
        "eixo": "cronologia",
        "titulo": "As datas não fecham",
        "pergunta": "As datas de um documento cabem dentro do outro?",
        "confronto": ("decisao", "DPU-PAJ"),
    },
    {
        "eixo": "contradição entre peças",
        "titulo": "Duas peças, dois fatos",
        "pergunta": "O que uma peça afirma que a outra não sustenta?",
        "confronto": ("DPU", "dpu_resposta"),
    },
    {
        "eixo": "afirmação sem lastro",
        "titulo": "O que não tem documento",
        "pergunta": "Qual afirmação dos autos não aponta para documento nenhum?",
        "confronto": ("decisao", "autos_full"),
    },
    {
        "eixo": "omissão",
        "titulo": "O que desapareceu",
        "pergunta": "O que aparece em um documento e some no seguinte?",
        "confronto": ("oficio", "decisao"),
    },
    {
        "eixo": "divergência de manifestação e decisão",
        "titulo": "O pedido e a resposta",
        "pergunta": "A decisão respondeu ao que foi pedido?",
        "confronto": ("DPU-PAJ", "decisao"),
    },
    {
        "eixo": "referência processual",
        "titulo": "O número que não bate",
        "pergunta": "As referências processuais apontam para o mesmo feito?",
        "confronto": ("mpf", "autos_full"),
    },
    {
        "eixo": "autoria e competência",
        "titulo": "Quem assinou o quê",
        "pergunta": "Quem tinha competência para praticar aquele ato?",
        "confronto": ("oficio", "mpf"),
    },
    {
        "eixo": "narrativa posterior",
        "titulo": "Como o fato foi recontado",
        "pergunta": "A versão posterior é a mesma do documento original?",
        "confronto": ("estelionato", "decisao"),
    },
    {
        "eixo": "relações entre documentos",
        "titulo": "O que só aparece junto",
        "pergunta": "Que relação entre dois documentos passaria despercebida?",
        "confronto": ("dpu_seq31", "dpu_resposta"),
    },
)

# Temporada 3: o que as inconsistências produziram.
EIXOS_DAS_CONSEQUENCIAS = (
    {
        "eixo": "efeito processual",
        "titulo": "O efeito dentro dos autos",
        "pergunta": "Que ato processual mudou por causa daquela inconsistência?",
        "confronto": ("decisao", "autos_full"),
    },
    {
        "eixo": "efeito institucional",
        "titulo": "O efeito fora dos autos",
        "pergunta": "O que a instituição fez depois do apontamento?",
        "confronto": ("dpu_resposta", "mpf"),
    },
    {
        "eixo": "direito à informação",
        "titulo": "O que foi negado ao titular",
        "pergunta": "Quais documentos a pessoa teve dificuldade de obter?",
        "confronto": ("DPU-PAJ", "oficio"),
    },
    {
        "eixo": "repetição do padrão",
        "titulo": "O padrão que se repete",
        "pergunta": "O mesmo erro aparece em outro ponto do processo?",
        "confronto": ("autos_full", "estelionato"),
    },
    {
        "eixo": "o que falta investigar",
        "titulo": "A pergunta que sobra",
        "pergunta": "Que documento ainda falta para fechar esta frente?",
        "confronto": ("dpu_seq31", "decisao"),
    },
)

# O acervo do caso é público: a peça é citável, e quem lê a carta confere o que ela diz.
ACERVO = "https://doi.org/10.5281/zenodo.24755871"
EXECUCAO = ACERVO + "/files/JFPR_2025-05_2026-10_execucao-ANPP-9000673-60_processo-inteiro.pdf"
PRECATORIA = ACERVO + "/files/JFPR_2026-05-13_2026-09-24_manifestacao-MPF-precatoria-9000424_ANPP.pdf"

# A história em ordem, do jeito que os documentos contam. Cada linha aponta o
# documento de onde saiu: é daqui que todas as séries citam, sem inventar nada.
HISTORIA = (
    {
        "quando": "05/05/2025",
        "fato": "A Defensoria Pública da União em Curitiba informa ao Ministério Público Federal que o "
                "acordo foi aceito, pelo ofício 8010445/2025, assinado em 08/05/2025.",
        "documento": "ofício da DPU (autos, seq. 1.1)",
    },
    {
        "quando": "22/08/2025",
        "fato": "É autuada a execução do acordo de não persecução penal, com a condição de 360 horas de "
                "prestação de serviços comunitários e fiscalização deprecada à 7ª Vara Federal de "
                "Florianópolis. A autuação é de agosto de 2025, mas o cumprimento só começou por ordem "
                "judicial em fevereiro de 2026: é de fevereiro que o prazo conta.",
        "documento": "capa da execução (autos, mov. 1.0)",
    },
    {
        "quando": "fevereiro de 2026",
        "fato": "O executado passa a ter trabalho formal de segunda a sábado, o que reduz a disponibilidade "
                "para a prestação nos horários da entidade indicada.",
        "documento": "defesa da DPU (seq. 31)",
    },
    {
        "quando": "06/04/2026",
        "fato": "Registro de admissão como motorista entregador; o exame admissional de 13/04/2026 anota "
                "acuidade visual 20/50 em um olho e 20/100 no outro, sem lentes corretivas.",
        "documento": "ficha de exame juntada pela entidade (seq. 63.4)",
    },
    {
        "quando": "02/02, 30/03 e 01/04/2026",
        "fato": "São registradas 5 horas e 32 minutos de prestação, em três dias.",
        "documento": "decisão de 11/11/2026 e manifestação do MPF (seq. 66.1)",
    },
    {
        "quando": "seq. 17",
        "fato": "O executado pede mudança do local para a Biblioteca Pública Central de Florianópolis e "
                "garante que cumpre as 360 horas, desde que em lugar acessível. A oferta de 720 horas de "
                "auditoria e pesquisa aplicada, sem custo para o Estado, é proposta de benefício público "
                "somada ao pedido — não é troca condicionada nem recusa das 360. No mesmo pedido, requer "
                "ciência sobre a exclusão documental do pai.",
        "documento": "petição do executado (autos, seq. 17)",
        "link": EXECUCAO,
    },
    {
        "quando": "12/05/2026",
        "fato": "A entidade comunica que não aceita mais o executado e junta carta escrita por ele, com "
                "firma reconhecida. A carta é manifesto político, assinada com nome de guerra, em que o "
                "autor declara não compactuar com o sistema fascista moderno e pede apuração de denúncias. "
                "Lida a peça, ela não requer a rescisão do acordo: o pedido de rescisão é da decisão que a "
                "interpreta. Quem quiser conferir abre o processo integral no acervo público do caso.",
        "documento": "carta juntada pela entidade (autos, seq. 63.6)",
        "link": EXECUCAO,
    },
    {
        "quando": "13/05/2026",
        "fato": "O Ministério Público Federal em Joinville pede a intimação do executado para justificar o "
                "descumprimento, sob pena de rescisão; o documento é assinado em 14/05 e juntado em 15/05.",
        "documento": "manifestação 4081/2026 (seq. 66.1)",
    },
    {
        "quando": "15/05/2026",
        "fato": "A 7ª Vara Federal de Florianópolis devolve a carta precatória ao juízo deprecante para "
                "análise do prosseguimento da execução.",
        "documento": "decisão da carta precatória (seq. 69.1)",
    },
    {
        "quando": "seq. 31",
        "fato": "A Defensoria sustenta que a carta foi reação pontual a um momento de estresse e de "
                "dificuldade familiar, que houve problema de saúde em abril e que o executado cuida do pai, "
                "pessoa com deficiência; pede nova entidade com horário compatível.",
        "documento": "defesa da DPU (seq. 31)",
    },
    {
        "quando": "11/11/2026",
        "fato": "A 12ª Vara Federal de Curitiba declara rescindido o acordo e determina que se informe a 13ª "
                "Vara para o prosseguimento; a conversão em 720 horas é rejeitada.",
        "documento": "decisão interlocutória de mérito (seq. 34.1)",
    },
    {
        "quando": "16/11/2026",
        "fato": "O Ministério Público Federal em Londrina pede a retomada da ação penal e o recebimento da "
                "denúncia contra o executado.",
        "documento": "manifestação 28912/2026",
    },
)

# O convite que fecha toda peça: em vez de acusar, pede auditoria e entrega o link.
ROTEIRO_DE_AUDITORIA = (
    "O doutor me manda publicar o caso todo dia. Se eu errar uma data, ele fica bravo comigo. "
    "Então confere aí pra mim, por favor.",
    "Abre o processo inteiro, olha folha por folha. Se você achar um erro, me avisa que eu conserto. "
    "Se eu não consertar, aí ele tem razão de ficar bravo.",
    "E se não achar erro nenhum, eu fico tranquilo: o documento tá lá, do jeito que eu falei. "
    "Confere no link: doi.org/10.5281/zenodo.24755871.",
)


# O convite muda de roupa a cada post: o fato é sempre o mesmo, a frase nunca.
CONVITES = (
    "Confere aí, por favor: {link}. Se eu errei, me avisa que eu conserto — o doutor não gosta de erro repetido.",
    "Não acredite em mim. Abre o processo inteiro: {link}. Achou erro? Me diz que eu corrijo antes da próxima.",
    "Tá tudo aberto em {link}. Olha folha por folha e me cobra se eu inventei alguma coisa.",
    "Se eu estiver errado, o documento em {link} vai me desmentir na hora. Vai lá ver.",
    "Quem quiser me pegar no erro: {link}. Eu prefiro que me peguem agora do que o doutor depois.",
    "Eu não peço fé, peço conferência: {link}. Erro achado é erro corrigido no post seguinte.",
    "Abre {link} e confere data por data. Se bater tudo, é porque o documento é assim mesmo.",
    "A prova não é minha palavra, é a peça: {link}. Lê e me diz se eu alucinei.",
)


_rodizio = itertools.count()


def pedido_de_auditoria(usados: str = "") -> str:
    """Um convite diferente a cada vez. O link se repete porque link é informação."""
    link = ACERVO.replace("https://doi.org/", "doi.org/")
    recente = (usados or "").lower()
    livres = [c for c in CONVITES if c.split("{link}")[0].strip().lower()[:28] not in recente]
    opcoes = livres or list(CONVITES)
    escolha = opcoes[next(_rodizio) % len(opcoes)]
    return escolha.format(link=link)


def citacao(fato: dict) -> str:
    """A fonte do fato, com link quando a peça está no acervo público."""
    documento = fato.get("documento") or ""
    link = fato.get("link") or ""
    return f"{documento} — {link}" if link else documento


def fontes() -> list[dict]:
    """Todas as peças citadas, com o link público de cada uma."""
    vistos, itens = set(), []
    for fato in HISTORIA:
        chave = (fato.get("documento"), fato.get("link"))
        if chave in vistos:
            continue
        vistos.add(chave)
        itens.append({"documento": fato.get("documento"), "link": fato.get("link") or ACERVO, "quando": fato.get("quando")})
    return itens


# Frente civil, contada no artigo: os autos dessa frente não estão neste arquivo.
HISTORIA_CIVIL = {
    "quando": "2026",
    "fato": "O pai do pesquisador, pessoa com deficiência visual monocular, tem nome e data de nascimento "
            "divergentes em registros oficiais e pede retificação; a tutela de urgência foi indeferida e o "
            "feito segue na fila comum.",
    "documento": "artigo A eugenia burocrática (a peça do TJSC não está neste arquivo)",
}

PROCESSOS = (
    ("5082258-76.2023.4.04.7000", "inquérito policial de origem, 13ª Vara Federal de Curitiba"),
    ("5024832-38.2025.4.04.7000", "acordo de não persecução penal"),
    ("9000673-60.2025.4.04.7000", "execução do acordo, 12ª Vara Federal de Curitiba"),
    ("9000424-91.2025.4.04.7200", "carta precatória da prestação de serviços, 7ª Vara Federal de Florianópolis"),
    ("5020980-06.2025.4.04.7000", "ação penal retomada, 13ª Vara Federal de Curitiba"),
)

# Primeiro nome e o que cada um assinou, para quem quiser cobrar pelo canal oficial.
FICHAS = (
    ("Cíntia", "procuradora da República em Londrina: assinou o acordo e pediu a retomada da ação penal", "MPF"),
    ("Ivan", "procurador da República em Joinville: pediu a justificativa do descumprimento", "MPF"),
    ("Rita Cristina", "defensora pública federal em Curitiba: informou o aceite e apresentou a defesa", "DPU"),
    ("Bianca", "juíza federal da 12ª Vara de Curitiba: declarou rescindido o acordo em 11/11/2026", "Justiça Federal"),
    ("Micheli", "juíza federal substituta da 7ª Vara de Florianópolis: devolveu a carta precatória", "Justiça Federal"),
)


def historia() -> list[dict]:
    return [dict(item) for item in HISTORIA]


def fato_do_dia(dia=None) -> dict:
    """Um fato por dia, em rodízio: é o que as outras séries podem citar."""
    dia = dia or _agora().date()
    return dict(HISTORIA[dia.toordinal() % len(HISTORIA)])


def bloco_de_contato() -> str:
    """Números e nomes que já estão nos autos. Só entra quando o alarme está ligado."""
    if not HISTORIA:
        return ""
    linhas = ["Processos citados neste arquivo:"]
    linhas += [f"- {numero}: {oque}." for numero, oque in PROCESSOS]
    linhas.append("")
    linhas.append("Quem assinou cada ato, pelo primeiro nome:")
    linhas += [f"- {nome} ({orgao}): {papel}." for nome, papel, orgao in FICHAS]
    linhas.append("")
    linhas.append(
        "Cobre pelo canal oficial, com o número do processo na mão e respeito: é o protocolo que "
        "produz efeito. Ataque pessoal não produz nada e desqualifica o pedido."
    )
    return "\n".join(linhas)

ABERTURA = "Aqui é o Pracinha, e este é o Estudo de Caso da Eugenia."

SEM_CONFIRMACAO = (
    "O que este episódio não afirma: intenção de quem assinou, culpa de ninguém e fato que "
    "não esteja escrito no documento citado. Hipótese aqui é hipótese, e vem marcada."
)

PEDIDO_DO_PUBLICO = (
    "Se você tem documento, número de processo ou peça que não está no arquivo, manda no direct: "
    "informação nova entra na investigação depois de conferida."
)

# Palavras que não viram trecho de documento: cabeçalho, numeração, assinatura solta.
_RUIDO = re.compile(r"^(fls?\.?\s*\d+|p[áa]gina\s*\d+|\d+[.)]?|[A-ZÁÉÍÓÚÂÊÔÃÕÇ\s]{1,12})$")


def _agora() -> datetime:
    from zoneinfo import ZoneInfo

    return datetime.now(ZoneInfo("America/Sao_Paulo"))


def _cfg() -> tuple[str, str]:
    url = (os.environ.get("SUPABASE_URL") or "").strip().rstrip("/")
    chave = (os.environ.get("SUPABASE_KEY") or "").strip()
    return url, chave


def _ler() -> dict:
    url, chave = _cfg()
    if url and chave:
        try:
            resposta = httpx.get(
                f"{url}/storage/v1/object/{COFRE}/{OBJETO}",
                headers={"apikey": chave, "Authorization": f"Bearer {chave}"},
                params={"t": uuid.uuid4().hex},
                timeout=15,
            )
            if resposta.status_code == 200:
                dados = resposta.json()
                if isinstance(dados, dict):
                    return dados
        except Exception as exc:
            print(f"[eugenia] estado remoto não veio: {exc}", flush=True)
    try:
        with open(ARQUIVO, encoding="utf-8") as arquivo:
            dados = json.load(arquivo)
        return dados if isinstance(dados, dict) else {}
    except Exception:
        return {}


def _gravar(dados: dict) -> None:
    texto = json.dumps(dados, ensure_ascii=False)
    url, chave = _cfg()
    if url and chave:
        try:
            resposta = httpx.post(
                f"{url}/storage/v1/object/{COFRE}/{OBJETO}",
                headers={"apikey": chave, "Authorization": f"Bearer {chave}",
                         "Content-Type": "application/json", "x-upsert": "true"},
                content=texto.encode(),
                timeout=15,
            )
            if resposta.status_code < 300:
                return
        except Exception as exc:
            print(f"[eugenia] estado remoto não gravou: {exc}", flush=True)
    try:
        ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
        temporario = ARQUIVO.with_suffix(".tmp")
        with temporario.open("w", encoding="utf-8") as arquivo:
            arquivo.write(texto)
        os.replace(temporario, ARQUIVO)
    except Exception as exc:
        print(f"[eugenia] não gravei o estado: {exc}", flush=True)


def estado() -> dict:
    dados = _ler()
    dados.setdefault("temporada", 1)
    dados.setdefault("episodio", 0)
    dados.setdefault("historico", [])
    dados.setdefault("usados", [])
    dados.setdefault("inconsistencias", [])
    dados.setdefault("pendentes", [])
    dados.setdefault("relatos", [])
    return dados


def em_ausencia() -> bool:
    """A ausência é a mesma do protocolo de presença: a série não tem regra própria."""
    try:
        import presenca

        if presenca.estado().get("estado") == presenca.AUSENTE:
            return True
    except Exception:
        pass
    try:
        import emergencia

        return bool(emergencia.ativo())
    except Exception:
        return False


def horarios_de_ausencia() -> tuple[str, ...]:
    """A grade da ausência; dá para encurtar por variável se a infra não aguentar."""
    bruto = (os.environ.get("EUGENIA_HORARIOS_AUSENCIA") or "").strip()
    if not bruto:
        return HORARIOS_DE_AUSENCIA
    horas = tuple(h.strip() for h in bruto.split(",") if re.fullmatch(r"\d{1,2}:\d{2}", h.strip()))
    return horas[:5] or HORARIOS_DE_AUSENCIA


def slots_de_ausencia() -> list[dict]:
    """Na ausência a série assume a grade: quatro ou cinco horários por dia."""
    return [
        {"hora": hora, "serie": SERIE, "papel": "estudo de caso", "episodio": 0}
        for hora in horarios_de_ausencia()
    ]


def _documentos() -> list[dict]:
    try:
        import caso

        itens = caso.documentos()
    except Exception as exc:
        print(f"[eugenia] acervo indisponível: {exc}", flush=True)
        return []
    return sorted(itens, key=lambda i: (i.get("data") or "", i.get("nome") or ""))


def _por_fonte(fontes: tuple[str, ...], usados: list[str]) -> list[dict]:
    """Documento que sustenta a etapa, preferindo o que ainda não foi usado."""
    itens = _documentos()
    if not itens:
        return []
    if fontes:
        escolhidos = [i for i in itens if any(f.lower() in i["nome"].lower() for f in fontes)]
    else:
        escolhidos = itens
    if not escolhidos:
        escolhidos = itens
    novos = [i for i in escolhidos if i["nome"] not in usados]
    return (novos or escolhidos)[:2]


def _limpar_linha(linha: str) -> str:
    return re.sub(r"\s+", " ", linha or "").strip()


def _prosa(linha: str) -> bool:
    """Linha que se lê como texto, não como etiqueta de sistema."""
    if len(linha) < 60 or _RUIDO.match(linha):
        return False
    etiquetas = len(re.findall(r"\b[A-ZÀ-Ú][\w ]{2,20}:", linha))
    digitos = len(re.findall(r"\d", linha))
    return etiquetas < 3 and digitos < len(linha) * 0.18


def _trecho(texto: str, limite: int = 300) -> str:
    """Pedaço do documento, palavra por palavra: nada é reescrito."""
    for linha in (texto or "").splitlines():
        linha = _limpar_linha(linha)
        if not _prosa(linha):
            continue
        if len(linha) > limite:
            corte = linha[:limite]
            ponto = max(corte.rfind(". "), corte.rfind("; "))
            linha = corte[: ponto + 1] if ponto > 120 else corte
        return linha
    return ""


def _data_do_texto(item: dict) -> str:
    """Data do documento: a do nome do arquivo ou a primeira data do próprio texto."""
    achado = re.search(r"\b(\d{2})/(\d{2})/(\d{4})\b", item.get("texto") or "")
    if not achado:
        return ""
    dia, mes, ano = achado.groups()
    return f"{ano}-{mes}-{dia}"


def _data_legivel(item: dict) -> str:
    data = item.get("data") or _data_do_texto(item)
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", data or ""):
        return "/".join(reversed(data.split("-")))
    return "data não indicada no arquivo"


def proximo_episodio() -> dict:
    """Qual é o próximo episódio, com temporada, etapa e documentos."""
    dados = estado()
    temporada = int(dados.get("temporada") or 1)
    numero = int(dados.get("episodio") or 0) + 1
    if temporada == 1:
        if numero > len(ETAPAS_DA_HISTORIA):
            temporada, numero = 2, 1
            dados["temporada"], dados["episodio"] = temporada, 0
        etapa = ETAPAS_DA_HISTORIA[min(numero, len(ETAPAS_DA_HISTORIA)) - 1]
        guia = {"etapa": etapa["etapa"], "titulo": etapa["titulo"], "pergunta": etapa["pergunta"]}
        fontes = etapa["fontes"]
    elif temporada == 2:
        if numero > len(EIXOS_DA_AUDITORIA):
            temporada, numero = 3, 1
            dados["temporada"], dados["episodio"] = temporada, 0
        eixo = EIXOS_DA_AUDITORIA[min(numero, len(EIXOS_DA_AUDITORIA)) - 1]
        guia = {"etapa": eixo["eixo"], "titulo": eixo["titulo"], "pergunta": eixo["pergunta"]}
        fontes = eixo["confronto"]
    else:
        if numero > len(EIXOS_DAS_CONSEQUENCIAS):
            temporada, numero = temporada + 1, 1
            dados["temporada"], dados["episodio"] = temporada, 0
        eixo = EIXOS_DAS_CONSEQUENCIAS[(numero - 1) % len(EIXOS_DAS_CONSEQUENCIAS)]
        guia = {"etapa": eixo["eixo"], "titulo": eixo["titulo"], "pergunta": eixo["pergunta"]}
        fontes = eixo["confronto"]
    documentos = _por_fonte(tuple(fontes), list(dados.get("usados") or []))
    return {
        "temporada": temporada,
        "episodio": numero,
        "temporada_titulo": TEMPORADAS.get(temporada, f"Temporada {temporada}"),
        "etapa": guia["etapa"],
        "titulo": guia["titulo"],
        "pergunta": guia["pergunta"],
        "documentos": [d["nome"] for d in documentos],
    }


def _cabecalho(ep: dict) -> str:
    return (
        f"Temporada {ep['temporada']}, episódio {ep['episodio']}: {ep['titulo']}.\n"
        f"{ep['temporada_titulo']} · etapa: {ep['etapa']}."
    )


FIO_DO_DIA = (
    "O fio do dia: o que passou na grade hoje é o mesmo problema de sempre — um direito pedido, "
    "um documento que falta, um prazo que passa. É isso que os autos deste caso mostram por escrito, "
    "com data em cada página."
)


def _fio_do_dia() -> str:
    """O que saiu na grade hoje, para o fecho do dia ligar tudo ao caso."""
    try:
        import posts
        import series
    except Exception:
        return ""
    hoje = _agora().date().isoformat()
    linhas = []
    for item in posts.publicados():
        quando = (item.get("publicado_em") or item.get("quando") or "")[:10]
        if quando != hoje:
            continue
        serie = item.get("serie") or ""
        if serie in (SERIE, "comercial", "ausencia", "emergencia"):
            continue
        primeira = _limpar_linha((item.get("legenda") or "").split("\n")[0])
        if not primeira:
            continue
        linhas.append(f"- {series.dados(serie)['kicker'].lower()}: {primeira[:110]}")
    if not linhas:
        return ""
    return "O que passou na grade hoje:\n" + "\n".join(linhas[:4]) + "\n\n" + FIO_DO_DIA


def legenda_do_episodio(
    ep: dict, documentos: list[dict], publico: list[dict] | None = None
) -> tuple[str, list[dict]]:
    """Texto do post: documento, data e o que está escrito, sem inventar nada.

    Devolve o texto e as contribuições do público que entraram de fato, para
    citar cada uma uma vez só. O corte é por bloco, do menos importante para o
    mais: sai o fio do dia, depois as citações extras, depois o público. O aviso
    do que não se afirma e a pergunta do episódio nunca caem.
    """
    citacoes = []
    for item in documentos:
        pedaco = _trecho(item["texto"])
        if pedaco:
            citacoes.append(f"“{pedaco}”\nDocumento: {item['nome']} · {_data_legivel(item)}.")

    publico = list(publico or [])
    cabeca = "O que os autos mostram (trecho transcrito do arquivo):"
    sem_acervo = (
        "O acervo do processo não está disponível para este episódio. "
        "Sem documento, não há afirmação: o episódio fica registrado como pendência."
    )
    fixos = [ABERTURA, _cabecalho(ep), SEM_CONFIRMACAO, f"Pergunta do episódio: {ep['pergunta']}"]
    fio = _fio_do_dia()

    def montar() -> list[str]:
        corpo = [cabeca, *citacoes] if citacoes else [sem_acervo]
        meio = [fio] if fio else []
        do_publico = _bloco_do_publico(publico)
        if do_publico:
            meio.append(do_publico)
        return [fixos[0], fixos[1]] + meio + corpo + fixos[2:]

    def tamanho(blocos: list[str]) -> int:
        return sum(len(b) for b in blocos) + 2 * len(blocos)

    blocos = montar()
    if tamanho(blocos) > LIMITE_DO_TEXTO and fio:
        fio = ""
        blocos = montar()
    while tamanho(blocos) > LIMITE_DO_TEXTO and len(citacoes) > 1:
        citacoes.pop()
        blocos = montar()
    if tamanho(blocos) > LIMITE_DO_TEXTO and publico:
        publico = []
        blocos = montar()
    texto = "\n\n".join(blocos)
    if tamanho(blocos) + len(PEDIDO_DO_PUBLICO) + 2 <= LIMITE_DO_TEXTO:
        texto = f"{texto}\n\n{PEDIDO_DO_PUBLICO}"
    return texto, publico


def _em_frases(texto: str, limite: int = 190, quantas: int = 5) -> list[str]:
    """O corpo do episódio em frases inteiras: é a história que o vídeo conta."""
    partes = [p.strip() for p in re.split(r"(?<=[.!?])\s+", " ".join((texto or "").split()))]
    return [p[:limite] for p in partes if len(p) > 20][:quantas]


def _frases(texto: str, limite: int) -> str:
    """Recorte que termina em ponto: narração não pode morrer no meio da ideia."""
    texto = " ".join((texto or "").split())
    if len(texto) <= limite:
        return texto
    recorte = texto[:limite]
    ponto = max(recorte.rfind(". "), recorte.rfind("! "), recorte.rfind("? "))
    return recorte[: ponto + 1] if ponto > 40 else recorte.rsplit(" ", 1)[0] + "."


def pronto_do_reel(peca: dict) -> dict:
    """O que o vídeo fala: abertura, caso e o que muda. O documento inteiro fica na legenda."""
    blocos = [b.strip() for b in (peca.get("legenda") or "").split("\n\n") if b.strip()]

    def bloco(*comecos: str) -> str:
        for texto in blocos:
            if any(texto.startswith(c) for c in comecos):
                return texto
        return ""

    # o episódio tem começo, prova e ressalva: é isso que a narração conta, nesta ordem
    corpo = bloco("Temporada")
    pergunta = bloco("Pergunta do episódio") or corpo
    ressalva = bloco("O que este episódio não afirma")
    citacoes = [b for b in blocos if b.startswith("“")][:2]
    return {
        "gancho": peca.get("titulo") or "",
        "pergunta": _frases(pergunta, 140),
        "fato": _frases(corpo, 200),
        "dica": _frases(ressalva, 190),
        "dica_titulo": "O que este episódio não afirma",
        "historia": [
            " ".join(bloco.split())[:190]
            for bloco in (corpo, *citacoes, ressalva, pergunta)
            if bloco
        ][:5],
    }


def video_do_slot(peca: dict, destino: Path) -> Path:
    """O estudo de caso em vídeo: cartão, cenas de arquivo, voz e trilha."""
    import musica
    import series
    import video
    import vinheta

    video.montar(
        pronto_do_reel(peca),
        destino,
        True,
        0,
        int(peca.get("episodio") or 1),
        KICKER,
        series.bordao(SERIE),
        SERIE,
    )
    com_musica = destino.with_name(destino.stem + "-musica.mp4")
    if musica.trilha(destino, com_musica, abertura=vinheta.DURACAO):
        return com_musica
    return destino


def post_do_slot(hora: str = HORARIO, publico: list[dict] | None = None) -> dict:
    """A peça do horário, pronta para a fila."""
    ep = proximo_episodio()
    por_nome = {d["nome"]: d for d in _documentos()}
    documentos = [por_nome[nome] for nome in ep["documentos"] if nome in por_nome]
    do_publico = citacoes_do_publico() if publico is None else publico
    legenda, usados = legenda_do_episodio(ep, documentos, do_publico)
    return {
        "titulo": ep["titulo"],
        "legenda": legenda,
        "imagem": None,
        "temporada": ep["temporada"],
        "episodio": ep["episodio"],
        "documentos": ep["documentos"],
        "citados": [c.get("autor") or "anônimo" for c in usados],
        "_usados": usados,
        "hora": hora,
    }


def _chave_do_slot(hora: str, quando: str | None = None) -> str:
    dia = (quando or _agora().date().isoformat())[:10]
    return f"{dia}:{hora}"


def publicar_slot(hora: str = HORARIO, quando: str | None = None) -> dict | None:
    """Monta o episódio, sobe e põe na fila no horário fixo.

    A esteira produz adiantado: a chave é o dia de publicação, não o dia
    em que o episódio foi fabricado.
    """
    import posts
    import questao

    dados = estado()
    chave = _chave_do_slot(hora, quando)
    if chave in (dados.get("slots") or []):
        return None  # este horário já saiu hoje: o relógio bate a cada cinco minutos
    peca = post_do_slot(hora)
    url = ""
    if not (os.environ.get("CORTES_URL") or "").strip():
        try:
            import tempfile

            with tempfile.TemporaryDirectory() as pasta:
                arquivo = Path(pasta) / "eugenia.mp4"
                video_do_slot(peca, arquivo)
                url = questao._subir(arquivo.read_bytes(), "mp4", "video/mp4")
        except Exception as exc:
            print(f"[eugenia] o vídeo do estudo não saiu: {exc}", flush=True)
    if not url:
        try:
            url = questao.montar_aqui(
                {"pergunta": peca["titulo"], "fato": peca.get("resumo") or peca["titulo"], "dica": peca.get("licao") or ""},
                "eugenia",
                (peca["temporada"] + peca["episodio"]) % 5,
                peca["episodio"],
            )
        except Exception as exc:
            print(f"[eugenia] o reel do estudo não saiu: {exc}", flush=True)
            url = ""
    if not url:
        _anotar_pendencia(peca, "card não subiu")
        return None
    posts.agendar(url, peca["legenda"], quando=quando, serie=SERIE)
    if peca.get("_usados"):
        _marcar_citados(peca["_usados"])
    dados = estado()
    item = {
        "temporada": peca["temporada"],
        "episodio": peca["episodio"],
        "etapa": peca["titulo"],
        "documentos": peca["documentos"],
        "citados": peca["citados"],
        "hora": hora,
        "quando": _agora().isoformat(timespec="seconds"),
        "imagem": url,
    }
    dados["slots"] = ((dados.get("slots") or []) + [chave])[-200:]
    dados["temporada"] = peca["temporada"]
    dados["episodio"] = peca["episodio"]
    dados["historico"].append(item)
    dados["usados"] = sorted(set(dados.get("usados") or []) | set(peca["documentos"]))
    _gravar(dados)
    return item


def _anotar_pendencia(peca: dict, motivo: str) -> None:
    """Falha do card vira pendência, uma vez só: o relógio bate a cada cinco minutos."""
    dados = estado()
    for item in dados["pendentes"]:
        if item.get("temporada") == peca["temporada"] and item.get("episodio") == peca["episodio"]:
            return
    dados["pendentes"].append(
        {
            "temporada": peca["temporada"],
            "episodio": peca["episodio"],
            "etapa": peca["titulo"],
            "motivo": motivo,
            "quando": _agora().isoformat(timespec="seconds"),
        }
    )
    _gravar(dados)


def registrar_inconsistencia(texto: str, documentos: list[str], episodio: int | None = None) -> dict:
    """O que a auditoria achou, com o documento que sustenta."""
    dados = estado()
    item = {
        "texto": (texto or "").strip()[:400],
        "documentos": list(documentos or []),
        "episodio": episodio,
        "quando": _agora().isoformat(timespec="seconds"),
        "confirmada": False,
    }
    dados["inconsistencias"].append(item)
    _gravar(dados)
    return item


SINAIS_DE_INFORMACAO = (
    "processo", "autos", "documento", "decisão", "decisao", "acórdão", "acordao", "petição",
    "peticao", "laudo", "perícia", "pericia", "ofício", "oficio", "intimação", "intimacao",
    "sentença", "sentenca", "dpu", "mpf", "vara", "tribunal", "rescisão", "rescisao",
)


def _traz_informacao(texto: str) -> bool:
    """Comentário que ensina alguma coisa, e não só elogia."""
    limpo = (texto or "").strip()
    if len(limpo) < 20:
        return False
    if "?" in limpo:
        return True
    if re.search(r"\d{4}|\d{2}/\d{2}|\d{7}-\d{2}", limpo):
        return True
    baixo = limpo.lower()
    return any(sinal in baixo for sinal in SINAIS_DE_INFORMACAO)


def anotar_do_publico(texto: str, autor: str = "", canal: str = "instagram") -> dict | None:
    """Comentário com informação entra no acervo como relato, para citar no próximo episódio."""
    if not _traz_informacao(texto):
        return None
    return registrar_relato(texto, autor=autor, canal=canal)


def citacoes_do_publico(limite: int = 2) -> list[dict]:
    """Os relatos ainda não citados: o público vira fonte citada, com nome."""
    dados = estado()
    pendentes = [r for r in dados.get("relatos") or [] if not r.get("citado")]
    return pendentes[:limite]


def _marcar_citados(itens: list[dict]) -> None:
    dados = estado()
    for item in itens:
        for guardado in dados.get("relatos") or []:
            if guardado.get("quando") == item.get("quando") and guardado.get("texto") == item.get("texto"):
                guardado["citado"] = _agora().isoformat(timespec="seconds")
    _gravar(dados)


def _bloco_do_publico(itens: list[dict]) -> str:
    """O que o público trouxe, com nome e data, marcado como não verificado."""
    if not itens:
        return ""
    linhas = ["O público trouxe (informação não verificada, entra na fila de conferência):"]
    for item in itens:
        autor = item.get("autor") or "anônimo"
        quando = (item.get("quando") or "")[:10]
        data = "/".join(reversed(quando.split("-"))) if quando else "sem data"
        linhas.append(f"“{item.get('texto', '')[:220]}” — {autor}, {data}.")
    return "\n".join(linhas)


def registrar_relato(texto: str, autor: str = "", canal: str = "") -> dict:
    """Contribuição do público: entra como não verificada até ter documento."""
    dados = estado()
    limpo = (texto or "").strip()[:500]
    for guardado in dados.get("relatos") or []:
        if guardado.get("texto") == limpo and (guardado.get("autor") or "") == (autor or "").strip()[:80]:
            return guardado
    item = {
        "texto": (texto or "").strip()[:500],
        "autor": (autor or "").strip()[:80],
        "canal": (canal or "").strip()[:40],
        "verificado": False,
        "quando": _agora().isoformat(timespec="seconds"),
    }
    dados["relatos"].append(item)
    _gravar(dados)
    return item


def resumo() -> dict:
    """Onde a investigação está: temporada, episódio, documentos e pendências."""
    dados = estado()
    return {
        "serie": SERIE,
        "kicker": KICKER,
        "horario": HORARIO,
        "em_ausencia": em_ausencia(),
        "temporada": int(dados.get("temporada") or 1),
        "temporada_titulo": TEMPORADAS.get(int(dados.get("temporada") or 1), ""),
        "episodio": int(dados.get("episodio") or 0),
        "proximo": proximo_episodio(),
        "episodios": len(dados.get("historico") or []),
        "documentos_no_acervo": len(_documentos()),
        "documentos_usados": len(dados.get("usados") or []),
        "inconsistencias": len(dados.get("inconsistencias") or []),
        "pendentes": len(dados.get("pendentes") or []),
        "relatos": len(dados.get("relatos") or []),
        "historico": (dados.get("historico") or [])[-10:],
    }
