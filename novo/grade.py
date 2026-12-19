"""Grade fixa: 7 séries, 7 vídeos por dia. Não muda."""
from datetime import datetime, timedelta, timezone

FUSO = timezone(timedelta(hours=-3))

# (id, nome na tela, hora) — ordem do dia
SERIES = [
    ("brasil", "BRASIL", "07:00"),
    ("personagens", "PERSONAGENS", "09:00"),
    ("guerra", "GUERRA", "12:00"),
    ("comercial", "COMERCIAL", "15:00"),
    ("memes", "MEMES", "18:00"),
    ("leis", "LEIS DA PROGRAMAÇÃO", "20:00"),
    ("maquinas", "VOZ DAS MÁQUINAS", "21:00"),
]
NOME = {s: n for s, n, _ in SERIES}
HORA = {s: h for s, _, h in SERIES}


def vagas(agora: datetime, dias=4):
    """Vagas futuras em ordem, vaga mais próxima primeiro."""
    saida = []
    for d in range(dias):
        dia = (agora + timedelta(days=d)).date()
        for serie, nome, hora in SERIES:
            h, m = map(int, hora.split(":"))
            quando = datetime(dia.year, dia.month, dia.day, h, m, tzinfo=FUSO)
            if quando > agora:
                saida.append({"serie": serie, "nome": nome,
                              "quando": quando.isoformat()})
    return sorted(saida, key=lambda v: v["quando"])


def chave_episodio(serie: str, quando: str) -> str:
    """Chave única e estável do episódio (Lei 1): mesma em toda retentativa."""
    return f"{serie}-{quando[:10]}-{quando[11:16].replace(':', '')}"
