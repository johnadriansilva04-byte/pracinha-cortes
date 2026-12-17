"""Vinheta: toda peça de vídeo abre do mesmo jeito.

A tela torce, o título da série entra, o bordão aparece embaixo, e aí o vídeo começa.
Vale para o reel das séries e para o corte do Cinema de Arquivo.
"""

import hashlib
import io
import random
import subprocess
import tempfile
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFilter

import questao
import series

LARGURA, ALTURA, FPS = 720, 1280, 30
DURACAO = 2.8
FUNDO = "#080b0e"
TITULO = "#f4f7f5"
BORDAO = "#b6ffd2"


def _ffmpeg() -> str:
    return imageio_ffmpeg.get_ffmpeg_exe()


def _rodar(argumentos: list[str]) -> None:
    resultado = subprocess.run([_ffmpeg(), "-y", *argumentos], capture_output=True, text=True)
    if resultado.returncode != 0:
        raise RuntimeError(resultado.stderr[-400:] or "ffmpeg falhou")


GRAFOS = "01<>[]{}/\\|=+-*#$%&@アカサタナハマヤラワイキシチニヒミリギジヂビピ"


def _png(imagem: Image.Image) -> bytes:
    saida = io.BytesIO()
    imagem.save(saida, format="PNG", optimize=True)
    return saida.getvalue()


def _rgba(cor: str, alfa: int = 255) -> tuple[int, int, int, int]:
    return (*Image.new("RGB", (1, 1), cor).getpixel((0, 0)), alfa)


def _campo(acento: str, semente: int) -> Image.Image:
    """Tela preta e colunas de código caindo, na cor da série. Rola como cortina."""
    rnd = random.Random(semente)
    altura = ALTURA * 3
    imagem = Image.new("RGB", (LARGURA, altura), "#04070a")
    desenho = ImageDraw.Draw(imagem)
    fonte = questao._fonte("DejaVuSans-Bold.ttf", 24)
    claro = _rgba("#ffffff")[:3]
    passo = 32
    for x in range(6, LARGURA, passo):
        y = rnd.randint(-altura // 2, 0)
        while y < altura:
            tamanho = rnd.randint(8, 26)
            for i in range(tamanho):
                queda = i / tamanho
                cor = tuple(int(claro[c] * (1 - queda) + _rgba(acento)[c] * queda) for c in range(3))
                desenho.text((x, y + i * 26), rnd.choice(GRAFOS), font=fonte,
                             fill=tuple(max(6, int(c * (1 - queda * 0.75))) for c in cor))
            y += tamanho * 26 + rnd.randint(80, 320)
    return imagem


def _olhos(acento: str) -> Image.Image:
    """O robô olha de volta: dois olhos finos e um sorriso, no neon da série."""
    camada = Image.new("RGBA", (LARGURA, ALTURA), (0, 0, 0, 0))
    desenho = ImageDraw.Draw(camada)
    cor = _rgba(acento)
    meio_x, meio_y = LARGURA // 2, int(ALTURA * 0.44)
    for lado in (-1, 1):
        x = meio_x + lado * 118
        desenho.arc([x - 66, meio_y - 34, x + 66, meio_y + 34], start=200, end=340, fill=cor, width=10)
    desenho.arc([meio_x - 104, meio_y + 34, meio_x + 104, meio_y + 186], start=20, end=160, fill=cor, width=10)
    brilho = camada.filter(ImageFilter.GaussianBlur(16))
    return Image.alpha_composite(brilho, camada)


def quadro(serie: str, semente: int = 0) -> bytes:
    """A capa parada: um quadro da chuva de código com o robô por cima."""
    import capas

    acento, _ = capas._cores(serie)
    campo = _campo(acento, semente % 9973)
    topo = (semente * 137) % (campo.height - ALTURA)
    arte = campo.crop((0, topo, LARGURA, topo + ALTURA)).convert("RGBA")
    arte = Image.alpha_composite(arte, _olhos(acento)).convert("RGB")
    desenho = ImageDraw.Draw(arte)
    desenho.rectangle([0, ALTURA - 6, LARGURA, ALTURA], fill=acento)
    saida = io.BytesIO()
    arte.save(saida, format="PNG", optimize=True)
    return saida.getvalue()


def quadro_antigo(serie: str) -> bytes:
    """O cartão do título: só o nome da série e o bordão, igual em todo vídeo."""
    dados = series.dados(serie)
    imagem = Image.new("RGB", (LARGURA, ALTURA), FUNDO)
    desenho = ImageDraw.Draw(imagem)

    meio = ALTURA / 2
    for linha in range(ALTURA):
        longe = abs(linha - meio) / meio
        tom = int(10 + 16 * (1 - longe) ** 2)
        desenho.line([(0, linha), (LARGURA, linha)], fill=(tom, tom + 3, tom + 6))
    desenho.rectangle([28, 28, LARGURA - 28, ALTURA - 28], outline=BORDAO, width=2)

    # "comercial" não é série de conteúdo: o cartão dela é o intervalo
    titulo = ("INTERVALO COMERCIAL" if serie == "comercial" else dados["kicker"]).upper()
    fonte = questao._fonte_do_titulo(desenho, titulo, LARGURA - 140, 96)
    while desenho.textlength(titulo, font=fonte) > LARGURA - 140 and fonte.size > 40:
        fonte = questao._fonte("DejaVuSans-Bold.ttf", fonte.size - 4)
    largura = desenho.textlength(titulo, font=fonte)
    desenho.text(((LARGURA - largura) / 2, ALTURA / 2 - fonte.size * 1.1), titulo, font=fonte, fill=TITULO)

    bordao = "Clica e vê os melhores preços do mercado." if serie == "comercial" else dados["bordao"]
    fonte_bordao = questao._fonte("DejaVuSans.ttf", 30)
    largura = desenho.textlength(bordao, font=fonte_bordao)
    desenho.text(((LARGURA - largura) / 2, ALTURA / 2 + 40), bordao, font=fonte_bordao, fill=BORDAO)
    desenho.line(
        [(LARGURA / 2 - 90, ALTURA / 2 + 96), (LARGURA / 2 + 90, ALTURA / 2 + 96)],
        fill=BORDAO,
        width=3,
    )

    saida = io.BytesIO()
    imagem.save(saida, format="PNG", optimize=True)
    return saida.getvalue()


def gerar(serie: str, pasta: Path | None = None, semente: int = 0) -> Path:
    """Grava a capa animada: a arte respira, a luz corre, o vídeo abre."""
    pasta = pasta or Path(tempfile.gettempdir()) / "vinhetas"
    pasta.mkdir(parents=True, exist_ok=True)
    marca = semente % 97
    destino = pasta / f"{serie}-{marca}.mp4"
    if destino.exists():
        return destino

    import capas

    acento, _ = capas._cores(serie)
    cartao = pasta / f"{serie}-{marca}-campo.png"
    cartao.write_bytes(_png(_campo(acento, semente % 9973)))
    olhos = pasta / f"{serie}-{marca}-olhos.png"
    olhos.write_bytes(_png(_olhos(acento)))
    # o campo rola para baixo enquanto o robô fica parado: a tela ganha vida
    filtro = (
        f"[0:v]crop={LARGURA}:{ALTURA}:0:'(in_h-{ALTURA})*(1-t/{DURACAO:.2f})',fps={FPS},"
        f"vignette=PI/5[v0];"
        f"[v0][1:v]overlay=0:0,fade=t=in:st=0:d=0.35,"
        f"fade=t=out:st={DURACAO - 0.5:.2f}:d=0.5,format=yuv420p[v]"
    )
    _rodar(
        [
            "-loop", "1", "-i", str(cartao), "-loop", "1", "-i", str(olhos), "-t", f"{DURACAO}",
            "-filter_complex", filtro, "-map", "[v]",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", str(destino),
        ]
    )
    return destino


def aplicar(conteudo: Path, serie: str, destino: Path) -> Path:
    """Põe a vinheta na frente do vídeo; se o vídeo tem voz, entra silêncio no mesmo tamanho."""
    semente = int(hashlib.md5(conteudo.read_bytes()[:2_000_000]).hexdigest()[:6], 16)
    vinheta = gerar(serie, semente=semente)
    tem_audio = bool(_duracao_audio(conteudo))
    if tem_audio:
        _rodar(
            [
                "-i", str(vinheta), "-i", str(conteudo),
                "-f", "lavfi", "-t", f"{DURACAO}", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100",
                "-filter_complex",
                f"[0:v]scale={LARGURA}:{ALTURA}:force_original_aspect_ratio=decrease,"
                f"pad={LARGURA}:{ALTURA}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={FPS}[v0];"
                f"[1:v]scale={LARGURA}:{ALTURA}:force_original_aspect_ratio=decrease,"
                f"pad={LARGURA}:{ALTURA}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={FPS}[v1];"
                "[v0][v1]concat=n=2:v=1:a=0[v];"
                "[2:a]aformat=sample_rates=44100:channel_layouts=stereo[s];"
                "[1:a]aresample=44100,aformat=sample_rates=44100:channel_layouts=stereo[c];"
                "[s][c]concat=n=2:v=0:a=1[a]",
                "-map", "[v]", "-map", "[a]",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "26",
                "-c:a", "aac", "-b:a", "128k", "-shortest", str(destino),
            ]
        )
    else:
        _rodar(
            [
                "-i", str(vinheta), "-i", str(conteudo),
                "-filter_complex",
                f"[0:v]scale={LARGURA}:{ALTURA}:force_original_aspect_ratio=decrease,"
                f"pad={LARGURA}:{ALTURA}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={FPS}[v0];"
                f"[1:v]scale={LARGURA}:{ALTURA}:force_original_aspect_ratio=decrease,"
                f"pad={LARGURA}:{ALTURA}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={FPS}[v1];"
                "[v0][v1]concat=n=2:v=1:a=0[v]",
                "-map", "[v]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "26", str(destino),
            ]
        )
    return destino


def _duracao_audio(arquivo: Path) -> float:
    resultado = subprocess.run(
        [_ffmpeg(), "-i", str(arquivo)],
        capture_output=True,
        text=True,
    )
    for linha in resultado.stderr.splitlines():
        if "Audio:" in linha:
            return 1.0
    return 0.0
