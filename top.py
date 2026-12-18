"""O top da série: abre a temporada contando o mecanismo, e fecha ligando ao caso.

Cada linha do top é presa num documento dos autos. Sem folha e sem data, não entra.
"""

import io
from datetime import datetime, timedelta

from PIL import Image, ImageDraw

import capas
import eugenia
import posts
import questao

LARGURA, ALTURA = 1080, 1920
HORA_DO_TOP = "02:30"

TOPS = {
    "eugenia": {
        "titulo": "COMO A EUGENIA SE PRATICA",
        "lead": "Ela não precisa de lei nova: precisa de laudo, prazo e assinatura.",
        "itens": (
            ("O laudo decide pelo outro", "mede, classifica e conclui sem perguntar"),
            ("O prazo vira prova", "5h32 contadas contra 360 horas"),
            ("A carta é lida por outro", "manifesto virou pedido de rescisão"),
            ("O pedido de mudança vira fuga", "quem pede outro lugar vira quem descumpre"),
            ("A conta volta como ação penal", "o acordo cai e o crime volta a andar"),
        ),
        "fecho": "Cada linha tem folha, data e assinatura. Confere no processo inteiro.",
    },
}

LEGENDAS = {
    "eugenia": (
        "Eugenia não é só ideia de livro antigo: é rotina de balcão.\n"
        "Um laudo que mede, um prazo que aperta, uma carta lida por quem não escreveu.\n"
        "Neste processo os cinco passos aparecem um por um, com data.\n\n"
        "Qual desses cinco você já viu acontecer com alguém?"
    ),
}


def _medir(desenho, plano, escala: float) -> tuple[list[tuple], int]:
    """Monta as linhas do top num tamanho e devolve tudo com a altura total."""
    util = LARGURA - 200
    titulo = questao._fonte("DejaVuSans-Bold.ttf", int(88 * escala))
    lead = questao._fonte("DejaVuSans.ttf", int(40 * escala))
    item = questao._fonte("DejaVuSans-Bold.ttf", int(44 * escala))
    grifo = questao._fonte("DejaVuSans.ttf", int(34 * escala))
    linhas: list[tuple] = []
    y = 0
    for linha in questao._quebrar(plano["titulo"], titulo, util, desenho):
        linhas.append((100, y, linha, titulo, "#ffffff"))
        y += int(104 * escala)
    y += int(18 * escala)
    for linha in questao._quebrar(plano["lead"], lead, util, desenho):
        linhas.append((100, y, linha, lead, "#c9d1cc"))
        y += int(54 * escala)
    y += int(44 * escala)
    for indice, (cabeca, miudo) in enumerate(plano["itens"], start=1):
        linhas.append((100, y, str(indice), titulo, None))
        for linha in questao._quebrar(cabeca, item, util - 90, desenho):
            linhas.append((190, y, linha, item, "#ffffff"))
            y += int(56 * escala)
        for linha in questao._quebrar(miudo, grifo, util - 90, desenho):
            linhas.append((190, y, linha, grifo, "#9aa5a0"))
            y += int(46 * escala)
        y += int(24 * escala)
    return linhas, y


def _desenhar(serie: str, variante: int = 0):
    acento, _ = capas._cores(serie)
    plano = TOPS.get(serie)
    if plano is None:
        raise KeyError(f"sem top para {serie}")
    semente = (abs(hash(serie)) + variante * 31) % 10_000
    imagem = Image.new("RGB", (LARGURA, ALTURA), "#0b0f0c")  # fundo neutro, sem arte colorida gerada
    desenho = ImageDraw.Draw(imagem)

    desenho.rectangle([40, 40, LARGURA - 40, ALTURA - 40], outline=acento, width=5)
    kicker = capas._kicker(serie)
    fonte_kicker = questao._fonte_do_titulo(desenho, kicker, LARGURA - 200, 44)
    desenho.text((100, 104), kicker, font=fonte_kicker, fill=acento)
    desenho.text((100, 166), "TOP 5", font=questao._fonte("DejaVuSans-Bold.ttf", 38), fill="#ffffff")

    limite = ALTURA - 380
    escala = 1.0
    linhas, altura = _medir(desenho, plano, escala)
    while altura > limite - 260 and escala > 0.62:
        escala -= 0.04
        linhas, altura = _medir(desenho, plano, escala)

    topo = 250
    for x, y, texto, fonte, cor in linhas:
        desenho.text((x, topo + y), texto, font=fonte, fill=cor or acento)

    fonte_fecho = questao._fonte("DejaVuSans.ttf", 32)
    linhas_fecho = questao._quebrar(plano["fecho"], fonte_fecho, LARGURA - 200, desenho)
    y_fecho = ALTURA - 250 - len(linhas_fecho) * 42
    for linha in linhas_fecho:
        desenho.text((100, y_fecho), linha, font=fonte_fecho, fill=acento)
        y_fecho += 42

    marca = questao._fonte("DejaVuSans-Bold.ttf", 34)
    desenho.text((100, ALTURA - 150), "Pracinha", font=marca, fill="#ffffff")
    return imagem


def gerar(serie: str = "eugenia", variante: int = 0) -> bytes:
    saida = io.BytesIO()
    _desenhar(serie, variante).save(saida, format="JPEG", quality=88, optimize=True)
    return saida.getvalue()


def legenda(serie: str = "eugenia", usados: str = "") -> str:
    corpo = LEGENDAS.get(serie, "")
    convite = eugenia.pedido_de_auditoria(usados)
    return f"{corpo}\n\n{convite}" if corpo else convite


def proximo(serie: str = "eugenia", hora: str = HORA_DO_TOP) -> str:
    """O próximo 02:30: se já passou, é o de amanhã."""
    agora = posts._agora()
    alvo = agora.replace(hour=int(hora[:2]), minute=int(hora[3:]), second=0, microsecond=0)
    if alvo <= agora:
        alvo += timedelta(days=1)
    return alvo.isoformat(timespec="seconds")


def _marca(serie: str) -> str:
    return (LEGENDAS.get(serie, "") or "")[:48]


def ja_programado(serie: str) -> bool:
    """O top abre a temporada uma vez: reconhece o próprio texto na fila e no publicado."""
    marca = _marca(serie)
    return bool(marca) and any(marca in (item.get("legenda") or "") for item in posts.listar())


def agendar(serie: str = "eugenia", quando: str | None = None) -> dict | None:
    """Sobe a arte e põe o top na fila. Nunca dois iguais na mesma temporada."""
    if ja_programado(serie):
        return None
    endereco = questao._subir(gerar(serie), "jpg", "image/jpeg")
    try:
        return posts.agendar(endereco, legenda(serie), quando or proximo(serie), serie=serie)
    except ValueError:
        return None
