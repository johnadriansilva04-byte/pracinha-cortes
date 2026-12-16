"""O arco do dia: onze slots que contam uma história só e fecham no funil.

Sete da manhã abre o fio, cada horário continua o anterior, e o último horário
vende. A área de estudo do dia entra no meio do texto, sem virar aula: segunda é
matemática, terça filosofia, quarta história, quinta direito, sexta ciência,
sábado arte, domingo música.
"""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

FUSO = ZoneInfo("America/Sao_Paulo")
# O fio do dia só fecha de madrugada: 00:00 e 02:00 ainda são o dia que começou às 7h.
CORTE = 3

# Cinco publicações por dia: o Instagram não aguenta mais que isso sem perder alcance.
# A grade vive em grade.py; aqui ficam os papéis de cada horário no fio do dia.
HORARIOS = ("09:00", "12:00", "15:00", "18:00", "21:00")

PAPEIS = (
    ("a abertura", "abre o fio do dia com o fato mais duro da manhã; quem lê aqui precisa querer saber o resto"),
    ("o intervalo", "vende uma coisa só, com o preço e o link prontos, no meio do dia"),
    ("o caso", "desce do geral para o caso concreto, com nome de documento e data"),
    ("o erro", "aponta o erro de cronologia ou de rito, com a data que não fecha"),
    ("o fecho", "reúne o que passou na grade do dia e liga tudo ao estudo de caso"),
)

# Cada dia tem UMA área, e a área entra de três jeitos diferentes ao longo do fio:
# contar, comparar e apostar. O mesmo dia nunca publica duas áreas.
AREAS = {
    0: ("matemática", (
        "conte: quantos dias, quantos autos, quantas horas entre o fato e a resposta",
        "compare: o prazo que a lei manda com o prazo que aconteceu, lado a lado",
        "aposte: qual a chance de aquilo se repetir com a próxima pessoa",
    )),
    1: ("filosofia", (
        "separe: quem decide e quem obedece, e por que os dois chamam isso de normal",
        "pergunte: o que sobra da culpa quando ninguém assina a ordem",
        "feche: o que é justo aqui, sem citar autor de enfeite",
    )),
    2: ("história", (
        "date: o mesmo procedimento em outro ano, com nome e lei da época",
        "compare: o que mudou de lá para cá, e o que não mudou nada",
        "conclua: de onde vem esse hábito de triar gente",
    )),
    3: ("direito", (
        "cite: o artigo, o inciso e o que ele exige na prática",
        "confronte: o que a norma pede e o que o documento mostra",
        "diga: qual o efeito jurídico de descumprir isso",
    )),
    4: ("ciência", (
        "meça: o que foi contado, com número e período",
        "teste: o que a hipótese previa e o que o dado mostrou",
        "admita: o que ficou sem resposta e por quê",
    )),
    5: ("arte", (
        "mostre: a imagem, o filme ou a música que diz o mesmo sem palavra técnica",
        "aproxime: o que aquela cena tem a ver com o documento de hoje",
        "corte: o que a arte vê e o relatório não vê",
    )),
    6: ("música", (
        "escute: o que a trilha diz quando a fala para",
        "marque: o compasso do dia — quando acelera e quando cala",
        "feche: o silêncio que ficou depois do anúncio",
    )),
}

TESE = (
    "O fio do dia inteiro serve à tese: a seleção estatal que vira triagem burocrática, "
    "o Estado escolhendo quem entra e quem espera. A área é ferramenta de leitura, nunca o assunto."
)

FUNIL = (
    "Fecha o dia chamando para o manual: Método Pracinha, nove páginas de caso real, "
    "R$ 49,99 no Pix ou cartão. Sem promessa de milagre e sem prazo inventado."
)


def agora() -> datetime:
    return datetime.now(FUSO)


def _dia(dia: date | None = None) -> date:
    """O dia do arco, no fuso de Brasília, com a madrugada ainda pertencendo ao dia anterior."""
    if dia:
        return dia
    momento = agora()
    if momento.hour < CORTE:
        return momento.date() - timedelta(days=1)
    return momento.date()


def area_do_dia(dia: date | None = None) -> tuple[str, tuple[str, ...]]:
    """A área daquele dia da semana: uma só por dia, com três jeitos de entrar."""
    return AREAS[_dia(dia).weekday()]


def plano(dia: date | None = None) -> list[dict]:
    """Os onze slots do dia, com papel, área e se fecham o funil."""
    nome_area, movimentos = area_do_dia(dia)
    itens = []
    for indice, (hora, (papel, objetivo)) in enumerate(zip(HORARIOS, PAPEIS), start=1):
        como = movimentos[(indice - 1) % len(movimentos)]
        itens.append({
            "hora": hora,
            "indice": indice,
            "papel": papel,
            "objetivo": objetivo,
            "area": nome_area,
            "como_ensinar": como,
            "movimento": (indice - 1) % len(movimentos),
            "funil": papel == "o fecho",
        })
    return itens


def na_janela(hora: str, agora: datetime | None = None, minutos: int = 30) -> bool:
    """O slot é desta hora? Fora da janela, o tique não mexe: evita backfill de dia inteiro."""
    agora = agora or datetime.now(FUSO)
    try:
        h, m = (int(parte) for parte in hora.split(":"))
    except (ValueError, AttributeError):
        return False
    alvo = agora.replace(hour=h, minute=m, second=0, microsecond=0)
    return abs((agora - alvo).total_seconds()) <= minutos * 60


def slots(dia: date | None = None) -> list[dict]:
    """As cinco publicações do dia, na ordem do relógio.

    Três horários são das séries de tema (rodízio por voto), um é o comercial e
    o último é o Estudo de Caso da Eugenia, que fecha o dia ligando tudo.
    """
    import grade

    try:
        import eugenia

        if eugenia.em_ausencia():
            # ausência: o Estudo de Caso da Eugenia assume a grade e as demais séries
            # ficam suspensas (sem apagar nada: os agendamentos originais continuam lá)
            return eugenia.slots_de_ausencia()
    except Exception as exc:
        print(f"[arco] ausência não conferida: {exc}", flush=True)

    hoje = dia or _dia(agora())
    area = AREAS[hoje.weekday()][0]
    itens = []
    for item, (papel, _objetivo) in zip(grade.do_dia(hoje), PAPEIS):
        serie = item["serie"]
        numero = 0
        if serie != "comercial":
            try:
                import series

                numero = series.episodio_do_dia(serie, hoje)
            except Exception:
                numero = 0
        itens.append(
            {
                "hora": item["hora"],
                "serie": serie,
                "papel": papel,
                "area": area,
                "episodio": numero,
            }
        )
    return itens


def _do_slot(hora: str) -> dict | None:
    for item in plano():
        if item["hora"] == hora:
            return item
    return None


def _anterior(hora: str) -> dict | None:
    anterior = None
    for item in plano():
        if item["hora"] == hora:
            return anterior
        anterior = item
    return None


def contexto(hora: str = "", serie: str = "") -> str:
    """Bloco para o prompt: onde esta peça está no fio do dia."""
    item = _do_slot(hora)
    if not item:
        return ""
    antes = _anterior(hora)
    linhas = [
        f"ARCO DO DIA: esta é a peça {item['indice']} de {len(HORARIOS)}, às {hora}.",
        f"Papel desta peça: {item['papel']} — {item['objetivo']}.",
    ]
    if antes:
        linhas.append(
            f"Ela continua a peça das {antes['hora']} ({antes['papel']}). Retome o fio em uma frase, "
            "sem repetir o texto anterior e sem começar assunto novo."
        )
    else:
        linhas.append("Esta é a abertura do dia: ela começa o fio, então nada de retomar.")
    linhas.append(
        f"Área de estudo de hoje: {item['area']}, e a de hoje é só essa. "
        f"Nesta peça a área entra assim: {item['como_ensinar']}. "
        "Ensine dentro do texto, sem virar aula e sem citar outra área."
    )
    linhas.append(TESE)
    if item["funil"]:
        linhas.append(f"Esta peça fecha o dia: {FUNIL}")
    return "\n".join(linhas)


def resumo(dia: date | None = None) -> str:
    """A grade do dia em texto: horário, série e o papel da peça no fio."""
    linhas = []
    for slot, item in zip(slots(dia), plano(dia)):
        marca = " · fecha o dia" if item["funil"] else ""
        linhas.append(f"{slot['hora']} · {slot['serie']} · {item['papel']} ({item['area']}){marca}")
    return "\n".join(linhas)


def _minutos(hora: str) -> int:
    """Minuto do fio do dia: meia-noite e 2 da manhã contam depois das 22h."""
    try:
        h, m = (int(parte) for parte in hora.split(":"))
    except (ValueError, AttributeError):
        return -1
    return (h + 24 if h < 7 else h) * 60 + m


def confere(dia: date | None = None) -> list[str]:
    """Problemas do arco: horário repetido, área duplicada, dia sem funil."""
    problemas = []
    itens = plano(dia)
    if len({i["hora"] for i in itens}) != len(itens):
        problemas.append("tem horário repetido no arco")
    if len({i["area"] for i in itens}) != 1:
        problemas.append("o dia misturou mais de uma área")
    if sum(1 for i in itens if i["funil"]) != 1:
        problemas.append("o dia precisa fechar com um funil só")
    minutos = [_minutos(i["hora"]) for i in itens]
    if minutos != sorted(minutos):
        problemas.append("o arco está fora de ordem")
    return problemas
