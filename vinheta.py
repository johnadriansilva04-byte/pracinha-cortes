"""Vinheta: o Pracinha abre toda peça, mas cada série tem a sua cara.

Personagem oficial azul (a marca, igual sempre) sobre a chuva de código
na cor da série, com um quadro do próprio episódio escurecido atrás e
variação sutil por episódio. Vale para o reel das séries e para o corte
do Cinema de Arquivo.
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

# Cada série tem a sua cor de chuva/acento; o personagem continua azul,
# que é a marca. Sem tema conhecido, cai no verde clássico do Pracinha.
TEMAS = {
    "guerra":    {"chuva": "#e8590c", "clara": "#ffe8d6", "fundo": "#3d1404", "tela": "#0a0503", "acento": "#ff922b", "passo": 30},
    "cinema":    {"chuva": "#d9a441", "clara": "#fff3d6", "fundo": "#3a2708", "tela": "#0b0703", "acento": "#e8b84b", "passo": 28},
    "maquinas":  {"chuva": "#12ffc8", "clara": "#d8fff4", "fundo": "#043d33", "tela": "#020a08", "acento": "#12ffc8", "passo": 22},
    "eugenia":   {"chuva": "#9775fa", "clara": "#e5dbff", "fundo": "#2b1650", "tela": "#06030d", "acento": "#b197fc", "passo": 26},
    "brasil":    {"chuva": "#2fbf4f", "clara": "#fff9db", "fundo": "#0b3d1c", "tela": "#031007", "acento": "#ffd43b", "passo": 24},
    "questao":   {"chuva": "#4dabf7", "clara": "#dbeafe", "fundo": "#0b2a4a", "tela": "#030a12", "acento": "#74c0fc", "passo": 24},
    "replica":   {"chuva": "#ff922b", "clara": "#ffe8cc", "fundo": "#4a2403", "tela": "#0d0602", "acento": "#ffa94d", "passo": 20},
    "comercial": {"chuva": "#f06595", "clara": "#ffe3ec", "fundo": "#4a0f28", "tela": "#0d0308", "acento": "#faa2c1", "passo": 24},
}
TEMA_PADRAO = {"chuva": "#12ff62", "clara": "#d8ffe8", "fundo": "#043d1c", "tela": "#02060a", "acento": "#12ff62", "passo": 24}


def tema(serie: str) -> dict:
    """A cor da série; série desconhecida usa o verde clássico."""
    return TEMAS.get((serie or "").strip().lower(), TEMA_PADRAO)


def _rgba(cor: str, alfa: int = 255) -> tuple[int, int, int, int]:
    return (*Image.new("RGB", (1, 1), cor).getpixel((0, 0)), alfa)


def _png(imagem: Image.Image) -> bytes:
    saida = io.BytesIO()
    imagem.save(saida, format="PNG", optimize=True)
    return saida.getvalue()


def _campo(semente: int, serie: str = "", transparente: bool = False) -> Image.Image:
    """Colunas de código caindo na cor da série, com a cabeça acesa.

    Densidade e tamanho do glifo variam um pouco com a semente do
    episódio: mesmo tema, nunca o mesmo frame dois dias seguidos.
    Com `transparente`, só os glifos — pra chuva cair sobre o filme.
    """
    cores = tema(serie)
    rnd = random.Random(semente)
    altura = ALTURA * 3
    if transparente:
        imagem = Image.new("RGBA", (LARGURA, altura), (0, 0, 0, 0))
    else:
        imagem = Image.new("RGB", (LARGURA, altura), cores["tela"])
    desenho = ImageDraw.Draw(imagem)
    tamanho_glifo = 18 + semente % 5
    passo_y = tamanho_glifo + 2
    fonte = fontes._fonte("DejaVuSans-Bold.ttf", tamanho_glifo)
    aceso = _rgba(cores["clara"])[:3]
    medio = _rgba(cores["chuva"])[:3]
    fundo = _rgba(cores["fundo"])[:3]
    passo_x = max(16, cores["passo"] + (semente % 3 - 1) * 2)
    for x in range(4, LARGURA, passo_x):
        y = rnd.randint(-altura // 2, 0)
        while y < altura:
            tamanho = rnd.randint(8, 26)
            for i in range(tamanho):
                queda = i / tamanho
                if queda < 0.12:
                    cor = aceso
                else:
                    cor = tuple(int(medio[c] * (1 - queda) + fundo[c] * queda) for c in range(3))
                alfa = 215 if queda < 0.12 else 150
                desenho.text((x, y + i * passo_y), rnd.choice(GRAFOS), font=fonte,
                             fill=(*cor, alfa) if transparente else cor)
            y += tamanho * passo_y + rnd.randint(50, 220)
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


def _marca(serie: str, titulo: str = "", semente: int = 0, tamanho: float = 0.92) -> Image.Image:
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
    largura_rosto = int(L * tamanho)
    k = largura_rosto / 512
    ox = (L - largura_rosto) // 2
    oy = int(A * 0.40) - int(256 * k)

    def pt(x: float, y: float) -> tuple[float, float]:
        return (ox + x * k, oy + y * k)

    # Cruzeiro do Sul miúdo, dourado, acima dos olhos (referência FEB);
    # a posição anda um pouco por episódio, sem sair do lugar dele
    desvio_x = ((semente % 7) - 3) * 6
    desvio_y = (((semente // 7) % 5) - 2) * 5
    for cx, cy, r in ((256, 96, 6), (256, 140, 6), (226, 120, 5), (286, 120, 5), (270, 128, 4)):
        cx, cy = cx + desvio_x, cy + desvio_y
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
    # maquinas/comercial não vivem no series.py do motor: sem isto a capa
    # delas saía com o nome da Questão, que é o fallback de series.dados
    topo = {"maquinas": "A VOZ DAS MÁQUINAS", "comercial": "INTERVALO COMERCIAL"}.get(
        (serie or "").strip().lower(),
        ficha.get("kicker") or ficha.get("nome") or "PRACINHA",
    ).upper()
    fonte_topo = fontes._fonte_do_titulo(desenho, topo, int(L * 0.8), 30 * escala)
    largura = desenho.textlength(topo, font=fonte_topo)
    acento = _rgba(tema(serie)["acento"])[:3]
    nome_cor = tuple(int(235 * 0.72 + acento[c] * 0.28) for c in range(3))
    desenho.text(((L - largura) / 2, int(A * 0.055)), topo, font=fonte_topo,
                 fill=(*nome_cor, 235))
    # risquinho na cor da série sob o nome, assinatura dela
    meio = L // 2
    desenho.line([(meio - 34 * escala, int(A * 0.055) + 46 * escala),
                  (meio + 34 * escala, int(A * 0.055) + 46 * escala)],
                 fill=(*acento, 255), width=3 * escala)
    assinatura = "P R A C I N H A"
    fonte_base = fontes._fonte("DejaVuSans-Bold.ttf", 17 * escala)
    largura = desenho.textlength(assinatura, font=fonte_base)
    desenho.text(((L - largura) / 2, int(A * 0.90)), assinatura, font=fonte_base,
                 fill=(180, 255, 215, 200))

    camada = camada.resize((LARGURA, ALTURA), Image.LANCZOS)
    brilho = camada.filter(ImageFilter.GaussianBlur(16))
    return Image.alpha_composite(brilho, camada)


def quadro(serie: str, semente: int = 0, titulo: str = "", fundo: Image.Image | None = None) -> bytes:
    """A capa parada: chuva na cor da série + personagem oficial.

    Com `fundo` (um quadro do próprio episódio), o filme aparece
    escurecido atrás e o personagem entra menor: cada capa nasce do
    material daquele vídeo, não de uma tela igual pra todo mundo.
    """
    if fundo is not None:
        arte = fundo.convert("RGB")
        escala = max(LARGURA / arte.width, ALTURA / arte.height)
        arte = arte.resize((int(arte.width * escala) + 1, int(arte.height * escala) + 1), Image.LANCZOS)
        x = (arte.width - LARGURA) // 2
        y = (arte.height - ALTURA) // 2
        arte = arte.crop((x, y, x + LARGURA, y + ALTURA))
        arte = Image.blend(arte, Image.new("RGB", arte.size, tema(serie)["tela"]), 0.55)
        campo = _campo(semente % 9973, serie, transparente=True)
        topo = (semente * 137) % (campo.height - ALTURA)
        arte = Image.alpha_composite(
            arte.convert("RGBA"), campo.crop((0, topo, LARGURA, topo + ALTURA))
        )
        arte = Image.alpha_composite(
            arte, _marca(serie, titulo, semente=semente, tamanho=0.66)
        ).convert("RGB")
    else:
        campo = _campo(semente % 9973, serie)
        topo = (semente * 137) % (campo.height - ALTURA)
        arte = campo.crop((0, topo, LARGURA, topo + ALTURA)).convert("RGBA")
        arte = Image.alpha_composite(arte, _marca(serie, titulo, semente=semente)).convert("RGB")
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


def gerar(
    serie: str, pasta: Path | None = None, semente: int = 0, titulo: str = "",
    fundo: Path | None = None,
) -> Path:
    """Grava a capa animada na cor da série: a chuva cai, o Pracinha fica.

    Com `fundo` (quadro do próprio episódio), o filme abre escurecido
    atrás, a chuva da série cai por cima e o personagem entra menor —
    primeiro quadro já é daquele vídeo, não uma tela igual pra todos.
    """
    pasta = pasta or Path(tempfile.gettempdir()) / "vinhetas"
    pasta.mkdir(parents=True, exist_ok=True)
    marca = semente % 97
    tem_fundo = fundo is not None and Path(fundo).exists()
    selo = hashlib.md5(Path(fundo).read_bytes()).hexdigest()[:8] if tem_fundo else "semfundo"
    destino = pasta / f"{serie}-{marca}-{abs(hash(titulo)) % 97}-{selo}.mp4"
    if destino.exists():
        return destino

    cartao = pasta / f"{serie}-{marca}-campo-{selo}.png"
    cartao.write_bytes(_png(_campo(semente % 9973, serie, transparente=tem_fundo)))
    marca_png = pasta / f"{serie}-{marca}-marca-{selo}.png"
    marca_png.write_bytes(_png(_marca(
        serie, titulo, semente=semente, tamanho=0.66 if tem_fundo else 0.92
    )))
    if tem_fundo:
        # filme escurecido andando devagar + chuva da série + personagem
        filtro = (
            f"[0:v]scale=864:1536:force_original_aspect_ratio=increase,crop=864:1536,"
            f"crop={LARGURA}:{ALTURA}:'(in_w-{LARGURA})*t/{DURACAO:.2f}':'(in_h-{ALTURA})/2',"
            f"fps={FPS},eq=brightness=-0.16:saturation=0.8[v0];"
            f"[1:v]crop={LARGURA}:{ALTURA}:0:'(in_h-{ALTURA})*(1-t/{DURACAO:.2f})',fps={FPS}[v1];"
            f"[v0][v1]overlay=0:0[v2];"
            f"[v2][2:v]overlay=0:0,fade=t=in:st=0:d=0.35,"
            f"fade=t=out:st={DURACAO - 0.5:.2f}:d=0.5,format=yuv420p[v]"
        )
        entradas = ["-loop", "1", "-i", str(fundo), "-loop", "1", "-i", str(cartao),
                    "-loop", "1", "-i", str(marca_png)]
    else:
        # o código cai, a tela pisca e o robô fica: a capa ganha vida
        filtro = (
            f"[0:v]crop={LARGURA}:{ALTURA}:0:'(in_h-{ALTURA})*(1-t/{DURACAO:.2f})',fps={FPS},"
            f"eq=brightness='-0.05*sin(2*PI*t*3)':saturation=1.15[v0];"
            f"[v0][1:v]overlay=0:0,fade=t=in:st=0:d=0.35,"
            f"fade=t=out:st={DURACAO - 0.5:.2f}:d=0.5,format=yuv420p[v]"
        )
        entradas = ["-loop", "1", "-i", str(cartao), "-loop", "1", "-i", str(marca_png)]
    _rodar(
        [
            *entradas, "-t", f"{DURACAO}",
            "-filter_complex", filtro, "-map", "[v]",
            "-c:v", "libx264", "-preset", "faster", "-crf", "20", str(destino),
        ]
    )
    return destino


def _quadro_do_video(conteudo: Path, pasta: Path) -> Path | None:
    """Um quadro do próprio episódio pra abrir atrás da vinheta.

    Pega perto dos 2,5s (já passou o cartão de abertura, é filme);
    vídeo curto ou ilegível devolve None e a capa cai no tema puro.
    """
    destino = pasta / f"fundo-{hashlib.md5(str(conteudo).encode()).hexdigest()[:8]}.png"
    for instante in ("2.5", "1.0", "0.2"):
        resultado = subprocess.run(
            [_ffmpeg(), "-y", "-ss", instante, "-i", str(conteudo),
             "-frames:v", "1", str(destino)],
            capture_output=True, text=True, timeout=60,
        )
        if resultado.returncode == 0 and destino.exists() and destino.stat().st_size > 0:
            return destino
    return None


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
        pasta = Path(tempfile.gettempdir()) / "vinhetas"
        pasta.mkdir(parents=True, exist_ok=True)
        fundo = _quadro_do_video(conteudo, pasta)
        vinheta = gerar(serie, pasta=pasta, semente=semente, titulo=titulo, fundo=fundo)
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
