"""Vídeo de memória: uma foto, poucas linhas e o áudio que o autor escolheu.

Serve para o caso do pai do autor — casa sem identidade, sem o que comer, e um
homem que vive sem documento civil. O texto sai do que está registrado; o resto
é silêncio, não invenção.
"""

import io
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

import audios
import musica
import questao
import video

LARGURA, ALTURA = video.LARGURA, video.ALTURA
FPS = video.FPS
MINIMO = 20.0

ROTEIRO_PADRAO = (
    ("Memória", "Dia 16. No dia 14 de maio eu saí por aí."),
    ("O que eu vi", "Casa sem identidade. Sem o que comer."),
    ("Meu pai", "Um homem que vive há quase trinta anos sem documento civil."),
    ("O que fica", "Não é história antiga: é o Brasil que ainda não conta todo mundo."),
)


def _foto_deitada(foto: Path) -> Image.Image:
    """Encaixa a foto no quadro vertical sem esticar o rosto."""
    original = Image.open(foto).convert("RGB")
    escala = max(LARGURA / original.width, ALTURA / original.height)
    largura, altura = int(original.width * escala), int(original.height * escala)
    redimensionada = original.resize((largura, altura), Image.LANCZOS)
    esquerda = (largura - LARGURA) // 2
    topo = (altura - ALTURA) // 2
    return redimensionada.crop([esquerda, topo, esquerda + LARGURA, topo + ALTURA])


def cena_com_foto(foto: Path, kicker: str, texto: str, rodape: str = "") -> bytes:
    imagem = _foto_deitada(foto)
    veu = Image.new("L", (LARGURA, ALTURA), 0)
    desenho_veu = ImageDraw.Draw(veu)
    desenho_veu.rectangle([0, int(ALTURA * 0.42), LARGURA, ALTURA], fill=210)
    desenho_veu.rectangle([0, 0, LARGURA, 210], fill=140)
    escuro = Image.new("RGB", (LARGURA, ALTURA), (6, 9, 11))
    imagem = Image.composite(escuro, imagem, veu.filter(ImageFilter.GaussianBlur(24)))
    desenho = ImageDraw.Draw(imagem)

    margem, util = 64, LARGURA - 128
    fonte_kicker = questao._fonte_do_titulo(desenho, kicker.upper(), util, 34)
    desenho.text((margem, 120), kicker.upper(), font=fonte_kicker, fill="#3ddc84")

    tamanho = 66
    while tamanho > 40:
        fonte = questao._fonte("DejaVuSans-Bold.ttf", tamanho)
        linhas = questao._quebrar(texto, fonte, util, desenho)
        if len(linhas) <= 5:
            break
        tamanho -= 4
    altura_linha = int(tamanho * 1.26)
    y = ALTURA - 240 - altura_linha * len(linhas)
    for linha in linhas:
        desenho.text((margem, y), linha, font=fonte, fill="#f6f8f6")
        y += altura_linha

    if rodape:
        fonte_rodape = questao._fonte("DejaVuSans.ttf", 24)
        desenho.text((margem, ALTURA - 150), rodape, font=fonte_rodape, fill="#9fb0a8")

    desenho.rectangle([24, 24, LARGURA - 24, ALTURA - 24], outline="#1f7a44", width=3)
    saida = io.BytesIO()
    imagem.save(saida, format="PNG", optimize=True)
    return saida.getvalue()


def montar_memoria(foto: Path, destino: Path, cenas=ROTEIRO_PADRAO, audio: Path | None = None,
                   rodape: str = "", segundos: float = 6.0, fundo: Path | None = None) -> Path:
    """Uma foto que respira, quatro falas e o áudio do autor por cima."""
    if not Path(foto).exists():
        raise FileNotFoundError(f"não achei a foto: {foto}")
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    if video._memoria_livre_mb() < 180:
        raise RuntimeError("memória curta para gravar o vídeo agora")

    with tempfile.TemporaryDirectory() as pasta:
        pasta = Path(pasta)
        pedacos = []
        for indice, (kicker, texto) in enumerate(cenas, start=1):
            quadro = pasta / f"cena{indice}.png"
            quadro.write_bytes(cena_com_foto(Path(foto), kicker, texto, rodape))
            pedaco = pasta / f"cena{indice}.mp4"
            quadros = int(segundos * FPS)
            zoom = 1.0 + 0.05 * (indice % 3)
            video._rodar([
                "-loop", "1", "-i", str(quadro), "-t", f"{segundos:.2f}",
                "-vf", (f"zoompan=z='min(zoom+0.0004,{zoom:.2f})':d={quadros}:"
                        f"s={LARGURA}x{ALTURA}:fps={FPS},format=yuv420p"),
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28", "-threads", "1", str(pedaco),
            ])
            pedacos.append(pedaco)

        lista = pasta / "lista.txt"
        lista.write_text("".join(f"file '{p}'\n" for p in pedacos), encoding="utf-8")
        mudo = pasta / "mudo.mp4"
        video._rodar(["-f", "concat", "-safe", "0", "-i", str(lista), "-c", "copy", str(mudo)])

        trilha = Path(fundo) if fundo and Path(fundo).exists() else None
        if audio and Path(audio).exists() and trilha:
            video._rodar([
                "-i", str(mudo), "-i", str(audio), "-i", str(trilha),
                "-filter_complex", "[2:a]volume=0.22,afade=t=in:st=0:d=2[b];"
                                   "[1:a][b]amix=inputs=2:duration=first:dropout_transition=3[a]",
                "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
                "-shortest", str(destino),
            ])
        elif audio and Path(audio).exists():
            video._rodar([
                "-i", str(mudo), "-i", str(audio),
                "-filter_complex", "[1:a]afade=t=out:st=18:d=4[a]",
                "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
                "-shortest", str(destino),
            ])
        elif trilha:
            video._rodar([
                "-i", str(mudo), "-i", str(trilha),
                "-filter_complex", "[1:a]volume=0.45,afade=t=in:st=0:d=2,afade=t=out:st=16:d=6[a]",
                "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
                "-shortest", str(destino),
            ])
        else:
            video._rodar(["-i", str(mudo), "-c", "copy", str(destino)])
    return destino


def salvar_referencia_do_audio(link: str = "", nome: str = "Lazzo Matumbi · áudio do Instagram") -> dict:
    """Guarda o áudio escolhido como referência; o Instagram não entrega o arquivo."""
    return audios.salvar(
        nome,
        link=link,
        tags="memoria, pai, documentario",
        nota="escolhido para o vídeo da foto do pai (14 de maio / dia 16)",
        usar_em="memoria",
    )


def duracao(caminho: Path) -> float:
    saida = subprocess.run([video._ffmpeg(), "-i", str(caminho)], capture_output=True, text=True).stderr
    return video._duracao(caminho) if saida else 0.0


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("uso: python3 -m memoria foto.jpg [audio.mp3] [saida.mp4]")
        raise SystemExit(1)
    foto = Path(sys.argv[1])
    som = Path(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2] else None
    destino = Path(sys.argv[3]) if len(sys.argv) > 3 else Path("videos_saida") / f"{foto.stem}-memoria.mp4"
    faixa = musica.faixa_do_slot()
    fundo = musica.arquivo_local(faixa)
    if fundo:
        print(f"trilha: {faixa['titulo']} ({faixa['autor']})")
    pronto = montar_memoria(foto, destino, audio=som, rodape="Pracinha · memória", fundo=fundo)
    print(f"{pronto} · {duracao(pronto):.1f}s")
