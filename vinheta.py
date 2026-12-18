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

import fontes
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
    fonte = fontes._fonte("DejaVuSans-Bold.ttf", 20)
    aceso, medio, fundo = _rgba(VERDE_CLARO)[:3], _rgba(VERDE)[:3], _rgba("#043d1c")[:3]
    for x in range(4, LARGURA, 24):
        y = rnd.randint(-altura // 2, 0)
        while y < altura:
            tamanho = rnd.randint(8, 26)
            for i in range(tamanho):
                queda = i / tamanho
                if queda < 0.12:
                    cor = aceso
                else:
                    cor = tuple(int(medio[c] * (1 - queda) + fundo[c] * queda) for c in range(3))
                desenho.text((x, y + i * 22), rnd.choice(GRAFOS), font=fonte, fill=cor)
            y += tamanho * 22 + rnd.randint(50, 220)
    brilho = imagem.filter(ImageFilter.GaussianBlur(6))
    return Image.blend(imagem, brilho, 0.55)


def _gradiente_azul(largura: int, altura: int) -> Image.Image:
    """O azul do personagem oficial: fundo escuro, meio vivo, ponta clara."""
    paradas = [(0.0, (10, 42, 143)), (0.55, (30, 123, 255)), (1.0, (123, 231, 255))]
    faixa = Image.new("RGB", (largura, 1))
    for x in range(largura):
        t = x / max(largura - 1, 1)
        for (t0, c0), (t1, c1) in zip(paradas, paradas[1:]):
            if t0 <= t <= t1:
                f = (t - t0) / (t1 - t0)
                faixa.putpixel((x, 0), tuple(int(c0[i] + (c1[i] - c0[i]) * f) for i in range(3)))
                break
    return faixa.resize((largura, altura))


def _marca(serie: str, titulo: str = "") -> Image.Image:
    """O personagem oficial, igual à foto de perfil: olhos lâmina azuis com
    núcleo claro, sorriso crescente segmentado, Cruzeiro do Sul miúdo e a
    fumacinha da cobra — sobre a chuva de código. Nome da série pequeno em
    cima, sem tarja e sem texto grande tampando."""
    import series

    escala = 2  # desenha grande e reduz: borda lisa, sem serrilhado
    L, A = LARGURA * escala, ALTURA * escala
    camada = Image.new("RGBA", (L, A), (0, 0, 0, 0))
    desenho = ImageDraw.Draw(camada)

    # rosto centrado um pouco acima do meio, largo como no vetor oficial
    # (marca/pracinha.svg, viewBox 512): coordenadas do vetor escaladas
    largura_rosto = int(L * 0.92)
    k = largura_rosto / 512
    ox = (L - largura_rosto) // 2
    oy = int(A * 0.40) - int(256 * k)

    def pt(x: float, y: float) -> tuple[float, float]:
        return (ox + x * k, oy + y * k)

    # Cruzeiro do Sul miúdo, dourado, acima dos olhos (referência FEB)
    for cx, cy, r in ((256, 96, 6), (256, 140, 6), (226, 120, 5), (286, 120, 5), (270, 128, 4)):
        x, y = pt(cx, cy)
        desenho.ellipse([x - r * k, y - r * k, x + r * k, y + r * k], fill=(255, 204, 102, 235))

    # olhos lâmina inclinados pra dentro, gradiente azul + núcleo claro
    olhos = [
        [(232, 252), (150, 214), (44, 178), (96, 244), (176, 262)],
        [(280, 252), (362, 214), (468, 178), (416, 244), (336, 262)],
    ]
    nucleos = [
        [(196, 240), (120, 216), (176, 248)],
        [(316, 240), (392, 216), (336, 248)],
    ]
    mascara = Image.new("L", (L, A), 0)
    pincel_mascara = ImageDraw.Draw(mascara)
    for olho in olhos:
        pincel_mascara.polygon([pt(x, y) for x, y in olho], fill=255)
    gradiente = _gradiente_azul(L, A).convert("RGBA")
    camada.paste(gradiente, (0, 0), mascara)
    desenho = ImageDraw.Draw(camada)
    for olho in olhos:
        desenho.line([pt(x, y) for x, y in olho] + [pt(*olho[0])],
                     fill=(140, 230, 255, 255), width=max(2, int(3 * k)), joint="curve")
    for nucleo in nucleos:
        desenho.polygon([pt(x, y) for x, y in nucleo], fill=(210, 245, 255, 235))

    # sorriso largo em crescente, segmentado: blocos de arco com respiro
    caixa = [pt(92, 318 - 134), pt(420, 318 + 134)]
    caixa = [caixa[0][0], caixa[0][1], caixa[1][0], caixa[1][1]]
    grossura = int(52 * k)
    segmentos = 9
    inicio, fim = 18, 162
    passo = (fim - inicio) / segmentos
    for i in range(segmentos):
        a0 = inicio + i * passo + 1.1
        a1 = inicio + (i + 1) * passo - 1.1
        # ponta do crescente afina: segmento da beirada é mais fino
        beirada = min(i, segmentos - 1 - i)
        desenho.arc(caixa, start=a0, end=a1, fill=(30, 140, 255, 255),
                    width=max(int(grossura * (0.45 + 0.18 * beirada)), 4))
    # fio de luz por cima do sorriso
    caixa_luz = [caixa[0] + grossura * 0.32, caixa[1] + grossura * 0.32,
                 caixa[2] - grossura * 0.32, caixa[3] - grossura * 0.32]
    desenho.arc(caixa_luz, start=30, end=150, fill=(210, 245, 255, 200),
                width=max(2, int(5 * k)))

    # fumacinha da cobra fumando, discreta, saindo da ponta do sorriso
    import math

    fumaca = [
        pt(400 + 16 * math.sin(t * 2.4), 352 - 118 * t) for t in
        (i / 40 for i in range(41))
    ]
    desenho.line(fumaca, fill=(220, 255, 235, 70), width=max(2, int(6 * k)), joint="curve")

    # nome da série pequeno em cima; embaixo só a assinatura miúda
    ficha = series.dados(serie)
    topo = (ficha.get("kicker") or ficha.get("nome") or "PRACINHA").upper()
    fonte_topo = fontes._fonte_do_titulo(desenho, topo, int(L * 0.8), 30 * escala)
    largura = desenho.textlength(topo, font=fonte_topo)
    desenho.text(((L - largura) / 2, int(A * 0.055)), topo, font=fonte_topo,
                 fill=(235, 255, 245, 235))
    # risquinho verde sob o nome, assinatura da série
    meio = L // 2
    desenho.line([(meio - 34 * escala, int(A * 0.055) + 46 * escala),
                  (meio + 34 * escala, int(A * 0.055) + 46 * escala)],
                 fill=_rgba(VERDE), width=3 * escala)
    assinatura = "P R A C I N H A"
    fonte_base = fontes._fonte("DejaVuSans-Bold.ttf", 17 * escala)
    largura = desenho.textlength(assinatura, font=fonte_base)
    desenho.text(((L - largura) / 2, int(A * 0.90)), assinatura, font=fonte_base,
                 fill=(180, 255, 215, 200))

    camada = camada.resize((LARGURA, ALTURA), Image.LANCZOS)
    brilho = camada.filter(ImageFilter.GaussianBlur(16))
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
    fonte = fontes._fonte_do_titulo(desenho, titulo, LARGURA - 140, 96)
    while desenho.textlength(titulo, font=fonte) > LARGURA - 140 and fonte.size > 40:
        fonte = fontes._fonte("DejaVuSans-Bold.ttf", fonte.size - 4)
    largura = desenho.textlength(titulo, font=fonte)
    desenho.text(((LARGURA - largura) / 2, ALTURA / 2 - fonte.size * 1.1), titulo, font=fonte, fill=TITULO)

    bordao = "Clica e vê os melhores preços do mercado." if serie == "comercial" else dados["bordao"]
    fonte_bordao = fontes._fonte("DejaVuSans.ttf", 30)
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
            "-c:v", "libx264", "-preset", "faster", "-crf", "20", str(destino),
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
            "-c:v", "libx264", "-preset", "faster", "-crf", "20", str(destino),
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
                "-c:v", "libx264", "-preset", "faster", "-crf", "20",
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
                "-map", "[v]", "-c:v", "libx264", "-preset", "faster", "-crf", "20", "-movflags", "+faststart", str(destino),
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
