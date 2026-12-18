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
    try:
        resultado = subprocess.run(
            [_ffmpeg(), "-y", *argumentos], capture_output=True, text=True, timeout=180
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("ffmpeg demorou demais e foi interrompido") from exc
    if resultado.returncode != 0:
        raise RuntimeError(resultado.stderr[-400:] or "ffmpeg falhou")


GRAFOS = "01<>[]{}/\\|=+-*#$%&@アカサタナハマヤラワイキシチニヒミリギジヂビピ"
VERDE = "#12ff62"
VERDE_CLARO = "#d8ffe8"
AZUL = "#35c8ff"


def _rgba(cor: str, alfa: int = 255) -> tuple[int, int, int, int]:
    return (*Image.new("RGB", (1, 1), cor).getpixel((0, 0)), alfa)


def _png(imagem: Image.Image) -> bytes:
    saida = io.BytesIO()
    imagem.save(saida, format="PNG", optimize=True)
    return saida.getvalue()


def _campo(semente: int) -> Image.Image:
    """Tela preta e colunas de código verde caindo, com a cabeça acesa."""
    rnd = random.Random(semente)
    altura = ALTURA * 3
    imagem = Image.new("RGB", (LARGURA, altura), "#02060a")
    desenho = ImageDraw.Draw(imagem)
    fonte = questao._fonte("DejaVuSans-Bold.ttf", 24)
    aceso, medio, fundo = _rgba(VERDE_CLARO)[:3], _rgba(VERDE)[:3], _rgba("#043d1c")[:3]
    for x in range(6, LARGURA, 32):
        y = rnd.randint(-altura // 2, 0)
        while y < altura:
            tamanho = rnd.randint(8, 26)
            for i in range(tamanho):
                queda = i / tamanho
                if queda < 0.12:
                    cor = aceso
                else:
                    cor = tuple(int(medio[c] * (1 - queda) + fundo[c] * queda) for c in range(3))
                desenho.text((x, y + i * 26), rnd.choice(GRAFOS), font=fonte, fill=cor)
            y += tamanho * 26 + rnd.randint(80, 320)
    brilho = imagem.filter(ImageFilter.GaussianBlur(6))
    return Image.blend(imagem, brilho, 0.55)


def _marca(serie: str, titulo: str = "") -> Image.Image:
    """O robô e o título: camada parada por cima do código que cai."""
    import series

    camada = Image.new("RGBA", (LARGURA, ALTURA), (0, 0, 0, 0))
    desenho = ImageDraw.Draw(camada)
    olho = _rgba(AZUL)
    meio_x, meio_y = LARGURA // 2, int(ALTURA * 0.45)
    for lado in (-1, 1):
        x = meio_x + lado * 128
        # olho em cunha: grosso na ponta de fora, fino no canto do nariz
        cunha = [
            (x + lado * 78, meio_y - 34), (x + lado * 86, meio_y - 14),
            (x - lado * 62, meio_y + 26), (x - lado * 70, meio_y + 10),
        ]
        desenho.polygon(cunha, fill=olho)
        desenho.line([(x - lado * 54, meio_y + 20), (x + lado * 72, meio_y - 26)], fill=_rgba("#eaf9ff"), width=4)
    desenho.arc([meio_x - 148, meio_y + 58, meio_x + 148, meio_y + 244], start=28, end=152, fill=olho, width=17)
    desenho.arc([meio_x - 138, meio_y + 66, meio_x + 138, meio_y + 234], start=32, end=148, fill=_rgba("#eaf9ff"), width=4)

    # o título em cima e embaixo: a moldura é sempre a mesma em toda peça
    ficha = series.dados(serie)
    topo = (ficha.get("kicker") or ficha.get("nome") or "PRACINHA").upper()
    base = (titulo or "PRACINHA").upper()
    faixa = Image.new("RGBA", (LARGURA, ALTURA), (0, 0, 0, 0))
    pincel = ImageDraw.Draw(faixa)
    pincel.rectangle([0, 40, LARGURA, 170], fill=(0, 0, 0, 130))
    pincel.rectangle([0, ALTURA - 190, LARGURA, ALTURA - 60], fill=(0, 0, 0, 130))
    camada = Image.alpha_composite(camada, faixa)
    desenho = ImageDraw.Draw(camada)
    for texto, altura_alvo, tamanho in ((topo, 82, 44), (base, ALTURA - 168, 46)):
        fonte = questao._fonte_do_titulo(desenho, texto, LARGURA - 110, tamanho)
        largura = desenho.textlength(texto, font=fonte)
        desenho.text(((LARGURA - largura) / 2, altura_alvo), texto, font=fonte, fill=_rgba("#ffffff"))

    brilho = camada.filter(ImageFilter.GaussianBlur(14))
    return Image.alpha_composite(brilho, camada)


def quadro(serie: str, semente: int = 0, titulo: str = "") -> bytes:
    """A capa parada: um quadro do código com o robô e o título por cima."""
    campo = _campo(semente % 9973)
    topo = (semente * 137) % (campo.height - ALTURA)
    arte = campo.crop((0, topo, LARGURA, topo + ALTURA)).convert("RGBA")
    arte = Image.alpha_composite(arte, _marca(serie, titulo)).convert("RGB")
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


def gerar(serie: str, pasta: Path | None = None, semente: int = 0, titulo: str = "") -> Path:
    """Grava a capa animada: a arte respira, a luz corre, o vídeo abre."""
    pasta = pasta or Path(tempfile.gettempdir()) / "vinhetas"
    pasta.mkdir(parents=True, exist_ok=True)
    marca = semente % 97
    destino = pasta / f"{serie}-{marca}-{abs(hash(titulo)) % 97}.mp4"
    if destino.exists():
        return destino

    cartao = pasta / f"{serie}-{marca}-campo.png"
    cartao.write_bytes(_png(_campo(semente % 9973)))
    marca_png = pasta / f"{serie}-{marca}-marca.png"
    marca_png.write_bytes(_png(_marca(serie, titulo)))
    # o código cai, a tela pisca e o robô fica: a capa ganha vida
    filtro = (
        f"[0:v]crop={LARGURA}:{ALTURA}:0:'(in_h-{ALTURA})*(1-t/{DURACAO:.2f})',fps={FPS},"
        f"eq=brightness='-0.05*sin(2*PI*t*3)':saturation=1.15[v0];"
        f"[v0][1:v]overlay=0:0,fade=t=in:st=0:d=0.35,"
        f"fade=t=out:st={DURACAO - 0.5:.2f}:d=0.5,format=yuv420p[v]"
    )
    _rodar(
        [
            "-loop", "1", "-i", str(cartao), "-loop", "1", "-i", str(marca_png), "-t", f"{DURACAO}",
            "-filter_complex", filtro, "-map", "[v]",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", str(destino),
        ]
    )
    return destino


def gerar_com_foto(foto: Path, pasta: Path | None = None) -> Path:
    """Capa é a foto da caixa, inteira e sem texto gerado por cima."""
    pasta = pasta or Path(tempfile.gettempdir()) / "vinhetas"
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / f"capa-{hashlib.md5(foto.read_bytes()).hexdigest()[:12]}.mp4"
    if destino.exists():
        return destino
    quadros = int(DURACAO * FPS)
    _rodar(
        [
            "-loop", "1", "-i", str(foto), "-t", f"{DURACAO}",
            "-vf",
            f"scale={LARGURA}:{ALTURA}:force_original_aspect_ratio=increase,crop={LARGURA}:{ALTURA},"
            f"zoompan=z='min(zoom+0.0008,1.08)':d={quadros}:s={LARGURA}x{ALTURA}:fps={FPS},"
            "fade=t=in:st=0:d=0.35,fade=t=out:st=2.3:d=0.5,format=yuv420p",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", str(destino),
        ]
    )
    return destino


def aplicar(
    conteudo: Path, serie: str, destino: Path, titulo: str = "", capa: Path | None = None
) -> Path:
    """Põe a abertura na frente do vídeo: foto da caixa, se tiver; senão a arte da série."""
    if capa is not None and Path(capa).exists():
        vinheta = gerar_com_foto(Path(capa))
    else:
        semente = int(hashlib.md5(conteudo.read_bytes()[:2_000_000]).hexdigest()[:6], 16)
        vinheta = gerar(serie, semente=semente, titulo=titulo)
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
                "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", str(destino),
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
                "-map", "[v]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "26", "-movflags", "+faststart", str(destino),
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
