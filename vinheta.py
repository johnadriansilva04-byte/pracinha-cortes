"""Vinheta: toda peça de vídeo abre do mesmo jeito.

A tela torce, o título da série entra, o bordão aparece embaixo, e aí o vídeo começa.
Vale para o reel das séries e para o corte do Cinema de Arquivo.
"""

import hashlib
import io
import subprocess
import tempfile
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageDraw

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


def _veu(imagem: Image.Image) -> Image.Image:
    """Grão e vinheta: a capa deixa de ser um retângulo chapado."""
    grao = Image.effect_noise((LARGURA, ALTURA), 18).convert("L")
    imagem = Image.composite(imagem, imagem.point(lambda v: int(v * 0.94)), grao)
    mascara = Image.radial_gradient("L").resize((LARGURA, ALTURA)).point(lambda v: 255 - int(v * 0.55))
    escuro = Image.new("RGB", (LARGURA, ALTURA), "#000000")
    return Image.composite(imagem, escuro, mascara)


def _faixa(imagem: Image.Image, acento: str, semente: int) -> Image.Image:
    """Uma faixa de luz atravessa a capa: o olho encontra a peça no feed."""
    camada = Image.new("RGBA", (LARGURA, ALTURA), (0, 0, 0, 0))
    desenho = ImageDraw.Draw(camada)
    deslocamento = (semente % 7) * 90 - 260
    desenho.polygon(
        [
            (deslocamento, 0), (deslocamento + 210, 0),
            (deslocamento + 210 - 520, ALTURA), (deslocamento - 520, ALTURA),
        ],
        fill=(*Image.new("RGB", (1, 1), acento).getpixel((0, 0)), 46),
    )
    return Image.alpha_composite(imagem.convert("RGBA"), camada).convert("RGB")


def quadro(serie: str, semente: int = 0) -> bytes:
    """A capa: arte gerada, sem uma palavra escrita. Muda a cada peça."""
    import capas
    import fundo

    acento, escuro = capas._cores(serie)
    arte = fundo.psicodelico(LARGURA, ALTURA, semente % 9973, veu=0.34)
    # o tom da série doma o arco-íris: arte, não carnaval
    arte = Image.blend(arte, Image.new("RGB", (LARGURA, ALTURA), escuro), 0.38)
    arte = _faixa(arte, acento, semente)
    arte = _veu(arte)
    desenho = ImageDraw.Draw(arte)
    # só a marca, sem título nem bordão: quem lê a legenda sabe a série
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

    cartao = pasta / f"{serie}-{marca}.png"
    cartao.write_bytes(quadro(serie, semente))
    quadros = int(DURACAO * FPS)
    torcao = "0.35*sin(2.0*t)*max(0,1-t/1.0)"
    filtro = (
        f"zoompan=z='min(zoom+0.0013,1.16)':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
        f":s={LARGURA}x{ALTURA}:fps={FPS},"
        f"rotate=a='{torcao}':fillcolor=black,"
        f"fade=t=in:st=0:d=0.35,fade=t=out:st={DURACAO - 0.5:.2f}:d=0.5,format=yuv420p"
    )
    _rodar(
        [
            "-loop", "1", "-i", str(cartao), "-t", f"{DURACAO}",
            "-vf", filtro, "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", str(destino),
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
