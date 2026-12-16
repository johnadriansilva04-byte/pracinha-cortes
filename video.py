"""Reels de 20 segundos: quatro cenas, voz do Pracinha e o card da questão."""

import asyncio
import io
import re
import subprocess
import tempfile
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFilter

import fundo
import questao
import vinheta

LARGURA, ALTURA = 720, 1280
FPS = 30
VOZ = "pt-BR-AntonioNeural"
MINIMO = 18.0
CENA_MINIMA = 3.2
CTA = "Comente a frase da série"


def _ffmpeg() -> str:
    return imageio_ffmpeg.get_ffmpeg_exe()


def _rodar(argumentos: list[str]) -> str:
    resultado = subprocess.run([_ffmpeg(), "-y", *argumentos], capture_output=True, text=True)
    if resultado.returncode != 0:
        raise RuntimeError(f"ffmpeg falhou: {resultado.stderr[-400:]}")
    return resultado.stderr


def _duracao(caminho: Path) -> float:
    saida = subprocess.run([_ffmpeg(), "-i", str(caminho)], capture_output=True, text=True).stderr
    achado = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", saida)
    if not achado:
        return 0.0
    hora, minuto, segundo = achado.groups()
    return int(hora) * 3600 + int(minuto) * 60 + float(segundo)


PALETAS = (
    {"fundo": "#0b0f0c", "borda": "#1f7a44", "kicker": "#3ddc84", "texto": "#f4f7f5", "rodape": "#8a9a90"},
    {"fundo": "#f5f1e6", "borda": "#1f7a44", "kicker": "#1f7a44", "texto": "#14140f", "rodape": "#6b6455"},
    {"psico": True, "borda": "#ffffff", "kicker": "#b6ffd2", "texto": "#ffffff", "rodape": "#eaf3ec"},
)


def _cena(kicker: str, texto: str, rodape: str, estilo: int = 0, semente: int = 0) -> bytes:
    cor = PALETAS[estilo % len(PALETAS)]
    if cor.get("psico"):
        imagem = fundo.psicodelico(LARGURA, ALTURA, semente, veu=0.72)
    else:
        imagem = Image.new("RGB", (LARGURA, ALTURA), cor["fundo"])
    desenho = ImageDraw.Draw(imagem)

    margem, util = 80, LARGURA - 160
    tamanho = 84
    while tamanho > 52:
        fonte = questao._fonte("DejaVuSans-Bold.ttf", tamanho)
        linhas = questao._quebrar(texto, fonte, util, desenho)
        if len(linhas) <= 6:
            break
        tamanho -= 6
    altura_linha = int(tamanho * 1.24)
    y = (ALTURA - altura_linha * len(linhas)) // 2

    if cor.get("psico"):
        # fundo colorido atrapalha a leitura: um véu escuro desfocado atrás do texto
        veu = Image.new("L", (LARGURA, ALTURA), 0)
        ImageDraw.Draw(veu).rectangle([40, y - 50, LARGURA - 40, y + altura_linha * len(linhas) + 50], fill=205)
        imagem = Image.composite(Image.new("RGB", (LARGURA, ALTURA), (8, 11, 14)), imagem, veu.filter(ImageFilter.GaussianBlur(30)))
        desenho = ImageDraw.Draw(imagem)

    desenho.rectangle([30, 30, LARGURA - 30, ALTURA - 30], outline=cor["borda"], width=4)
    fonte_kicker = questao._fonte_do_titulo(desenho, kicker.upper(), LARGURA - 160, 38)
    desenho.text((margem, 190), kicker.upper(), font=fonte_kicker, fill=cor["kicker"])

    for linha in linhas:
        desenho.text((margem, y), linha, font=fonte, fill=cor["texto"])
        y += altura_linha

    fonte_rodape = questao._fonte("DejaVuSans.ttf", 28)
    desenho.text((margem, ALTURA - 190), rodape, font=fonte_rodape, fill=cor["rodape"])

    saida = io.BytesIO()
    imagem.save(saida, format="PNG", optimize=True)
    return saida.getvalue()


async def _voz(texto: str, destino: Path) -> bool:
    try:
        import edge_tts

        await edge_tts.Communicate(texto, VOZ, rate="-4%").save(str(destino))
        return destino.exists() and destino.stat().st_size > 1000
    except Exception:
        return False


def _curto(texto: str, limite: int = 100) -> str:
    """Card de reel se lê em três segundos: cabe a frase inteira, nunca palavra cortada."""
    texto = " ".join((texto or "").split())
    if len(texto) <= limite:
        return texto
    frases = re.findall(r"[^.!?]+[.!?]+|[^.!?]+$", texto)
    escolhidas = ""
    for frase in frases:
        if len((escolhidas + frase).strip()) > limite:
            break
        escolhidas = (escolhidas + " " + frase).strip()
    if escolhidas:
        return escolhidas
    # frase única e longa: corta na última vírgula, que é onde o sentido respira
    corte = texto[:limite]
    virgula = corte.rfind(", ")
    if virgula > 40:
        return corte[:virgula] + "."
    return corte.rsplit(" ", 1)[0] + "."


def _gancho(pronto: dict) -> str:
    """A primeira cena é o dedo no scroll: pergunta curta e seca."""
    pergunta = " ".join((pronto.get("pergunta") or "").split())
    for marca in ("?", "."):
        if marca in pergunta:
            pergunta = pergunta.split(marca)[0] + marca
            break
    return _curto(pergunta, 62)


def roteiro(
    pronto: dict, edicao: int = 1, kicker: str = "A questão do dia", bordao: str = ""
) -> list[tuple[str, str]]:
    pergunta = pronto.get("pergunta") or ""
    fato = pronto.get("fato") or ""
    dica = pronto.get("dica") or ""
    return [
        ("Olha isso", _gancho(pronto)),
        (f"{kicker} · episódio {edicao}", _curto(pergunta)),
        ("O caso", _curto(fato or pergunta)),
        ("O que muda pra você", _curto(dica or pergunta)),
        ("Sua vez", _curto(f"{bordao} Responde aqui embaixo: sim ou não?".strip(), 90)),
    ]


def _memoria_livre_mb() -> int:
    try:
        for linha in Path("/proc/meminfo").read_text().splitlines():
            if linha.startswith("MemAvailable:"):
                return int(linha.split()[1]) // 1024
    except Exception:
        pass
    return 4096


def montar(
    pronto: dict,
    destino: Path,
    voz: bool = True,
    estilo: int = 0,
    edicao: int = 1,
    kicker: str = "A questão do dia",
    bordao: str = "",
    vinheta_serie: str = "",
) -> Path:
    # O Render free tem 512 MB: sem folga o processo é morto no meio da gravação.
    if _memoria_livre_mb() < 220:
        raise RuntimeError("memória curta para gravar o reel agora")
    cenas = roteiro(pronto, edicao, kicker, bordao)
    falas = " ".join(texto for _, texto in cenas)

    with tempfile.TemporaryDirectory() as pasta:
        pasta = Path(pasta)
        audio = pasta / "voz.mp3"
        tem_audio = asyncio.run(_voz(falas, audio)) if voz else False

        total = _duracao(audio) + 0.8 if tem_audio else 0.0
        # O Reels precisa passar dos 15 segundos; abaixo disso a entrega cai.
        if total < MINIMO:
            total = MINIMO
        pesos = [max(len(texto), 20) for _, texto in cenas]
        soma = sum(pesos)
        duracoes = [max(CENA_MINIMA, total * peso / soma) for peso in pesos]

        pedacos = []
        for indice, ((kicker, texto), duracao) in enumerate(zip(cenas, duracoes), start=1):
            imagem = pasta / f"cena{indice}.png"
            imagem.write_bytes(_cena(kicker, texto, bordao or kicker, estilo + indice, estilo * 13 + indice))
            pedaco = pasta / f"cena{indice}.mp4"
            quadros = int(duracao * FPS)
            _rodar(
                [
                    "-loop", "1", "-i", str(imagem), "-t", f"{duracao:.2f}",
                    "-vf", f"zoompan=z='min(zoom+0.0005,1.07)':d={quadros}:s={LARGURA}x{ALTURA}:fps={FPS},format=yuv420p",
                    "-c:v", "libx264", "-preset", "ultrafast", "-crf", "30",
                    "-threads", "1", str(pedaco),
                ]
            )
            pedacos.append(pedaco)

        lista = pasta / "lista.txt"
        lista.write_text("".join(f"file '{p}'\n" for p in pedacos), encoding="utf-8")
        mudo = pasta / "mudo.mp4"
        _rodar(["-f", "concat", "-safe", "0", "-i", str(lista), "-c", "copy", str(mudo)])

        if tem_audio:
            _rodar(
                [
                    "-i", str(mudo), "-i", str(audio),
                    "-filter_complex", "[1:a]apad[a]",
                    "-map", "0:v", "-map", "[a]",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-shortest", str(destino),
                ]
            )
        else:
            _rodar(["-i", str(mudo), "-c", "copy", str(destino)])
    if vinheta_serie:
        com_vinheta = destino.with_name(destino.stem + "-vinheta.mp4")
        vinheta.aplicar(destino, vinheta_serie, com_vinheta)
        destino = com_vinheta
    return destino
