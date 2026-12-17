"""Narração por cima: entende o que o vídeo mostra, escreve a fala e abaixa o som original.

O filme de arquivo é mudo, então a narração é a história. Quando o vídeo tem fala,
a voz original fica baixa e entra a narração nova por cima.
"""

import os
import asyncio
import re
import subprocess
import tempfile
from pathlib import Path

import imageio_ffmpeg

import cinema

VOZ_PADRAO = "pt-BR-AntonioNeural"
# locutor veterano: passo firme, voz grave e sem pressa; o agudo saía de menino
VOZ_RITMO = os.environ.get("VOZ_RATE") or "+12%"
VOZ_TOM = os.environ.get("VOZ_PITCH") or "-8Hz"
VOLUME_ORIGINAL = 0.22


def _ffmpeg() -> str:
    return imageio_ffmpeg.get_ffmpeg_exe()


def _rodar(argumentos: list[str]) -> None:
    resultado = subprocess.run([_ffmpeg(), "-y", *argumentos], capture_output=True, text=True)
    if resultado.returncode != 0:
        raise RuntimeError(resultado.stderr[-400:] or "ffmpeg falhou")


def _sem_repeticao(texto: str) -> str:
    """O mesmo trecho dito duas vezes na abertura era o defeito mais ouvido."""
    vistas: set[str] = set()
    unicas: list[str] = []
    for frase in re.split(r"(?<=[.!?])\s+", texto):
        chave = re.sub(r"\W+", "", frase.lower())
        if chave and chave in vistas:
            continue
        vistas.add(chave)
        unicas.append(frase)
    return " ".join(unicas)


# o que a fala não pode dizer: era isso que enchia o vídeo de "arquivo", "acervo"
# e "domínio público" sem contar história nenhuma
PROIBIDAS = ("domínio público", "dominio publico", "acervo", "arquivo público", "arquivo publico", "inteligência artificial", "ia generativa")


def _limpar(texto: str) -> str:
    """Tira rótulo e numeração: o modelo vazava o pedido para dentro da fala."""
    texto = re.sub(
        r"(?im)^\s*(?:cena|abertura|introdução|desenvolvimento|conclusão|narração|roteiro|fecho)"
        r"\s*\d*\s*[:\-–]\s*",
        "",
        texto,
    )
    texto = re.sub(r"(?m)^\s*(?:\d+[\.\)]|[-•*])\s+", "", texto)
    return " ".join(texto.split()).strip().strip('"')


def _historia(filme: dict, segundos: int, fio: str, fecho: str) -> str:
    """Pede a história ao modelo: cena, o que aparece na tela e o que fica."""
    import asyncio

    import brain

    montado = brain._client()
    if not montado:
        return ""
    cliente, modelo = montado
    palavras = max(40, int(segundos * 2.4))
    pedido = (
        "Você narra o Cinema de Arquivo do Pracinha, que apresenta a pesquisa do Dr. John A. "
        "sobre exclusão civil e eugenia burocrática no Brasil.\n"
        f"Filme: {filme['titulo']} ({filme['ano']}). Pista do acervo: {filme.get('gancho', '')}\n"
        f"Fato do acervo: {filme.get('fato', '')}\n"
        f"Fio da temporada: {fio}\n"
        f"Fecho pedido: {fecho}\n"
        f"Escreva a narração falada, {palavras} palavras no máximo, em português do Brasil.\n"
        "Regras: comece por uma CENA concreta do que a imagem mostra; conte o que acontece "
        "na tela em ordem; ligue a cena ao tema da pesquisa com um exemplo do presente; "
        "termine com uma pergunta curta ou uma lição. Frases curtas, tom de conversa.\n"
        "A pesquisa do Dr. John A. entra só quando a cena abre uma ponte de verdade com ela — "
        "quem fica de fora, quem decide quem entra, o que o país ensinava e o que calava. "
        "Sem ponte, não cite a pesquisa: uma narração só sobre o filme é melhor do que uma "
        "citação fora de lugar. Nunca emende o nome dele no fim por emendar.\n"
        "Escreva um parágrafo único e corrido: nada de títulos, rótulos, numeração, "
        "marcadores ou listas. Nunca escreva as palavras cena, abertura, introdução, "
        "desenvolvimento ou conclusão.\n"
        "Não escreva 'domínio público', 'acervo', 'arquivo', 'inteligência artificial' nem "
        "fale de si mesmo. Não invente número, data, lei ou nome que não esteja acima. "
        "Devolva só a narração, sem título e sem marcação."
    )
    try:
        resposta = asyncio.run(
            cliente.chat.completions.create(
                model=modelo,
                messages=[{"role": "user", "content": pedido}],
                temperature=0.8,
            )
        )
        texto = _limpar(resposta.choices[0].message.content or "")
    except Exception as exc:
        print(f"[narracao] o modelo não escreveu a história: {exc}", flush=True)
        return ""
    baixo = texto.lower()
    if len(texto) < 80 or any(palavra in baixo for palavra in PROIBIDAS):
        return ""
    if re.search(r"\b(cena|abertura|introdução|desenvolvimento|conclusão)\b", baixo):
        return ""
    return texto


def _de_reserva(filme: dict, segundos: int, fio: str, fecho: str) -> str:
    """Sem modelo: o fio, o fato e a dica, sem a etiqueta do acervo."""
    partes = [fio, filme.get("gancho", ""), f"{filme['titulo']}, de {filme['ano']}.",
              filme.get("fato", ""), filme.get("dica", ""), fecho or cinema.fecho("cinema")]
    texto = " ".join(parte for parte in partes if parte)
    limite = int(segundos * 14)
    return texto if len(texto) <= limite else texto[: limite - 1].rsplit(" ", 1)[0] + "."


def _quebrar(texto: str, limite: int = 30) -> list[str]:
    """Duas linhas no máximo por legenda: o olho lê no meio do vídeo."""
    palavras = texto.split()
    linhas, atual = [], ""
    for palavra in palavras:
        if len(atual) + len(palavra) + 1 <= limite:
            atual = f"{atual} {palavra}".strip()
        else:
            linhas.append(atual)
            atual = palavra
    if atual:
        linhas.append(atual)
    return linhas


def _karaoke(frase: str, fatia: float) -> str:
    """A palavra acende na hora em que é falada: legenda com efeito, não letreiro."""
    linhas = _quebrar(frase)
    total = sum(len(p) + 1 for p in frase.split()) or 1
    centesimos = max(1, int(round(fatia * 100)))
    partes, gastos, na_primeira = [], 0, True
    palavras = frase.split()
    for indice, palavra in enumerate(palavras):
        if indice == len(palavras) - 1:
            passo = max(1, centesimos - gastos)
        else:
            passo = max(1, int(round(centesimos * (len(palavra) + 1) / total)))
        gastos += passo
        partes.append(f"{{\\k{passo}}}{palavra}")
        if na_primeira and indice < len(palavras) - 1 and len(" ".join(palavras[: indice + 1])) >= len(linhas[0]):
            partes.append("\\N")
            na_primeira = False
    return " ".join(partes)


def _marca(segundos: float) -> str:
    horas = int(segundos // 3600)
    minutos = int((segundos % 3600) // 60)
    resto = segundos % 60
    return f"{horas}:{minutos:02d}:{resto:05.2f}"


def legendas(texto: str, duracao_voz: float) -> str:
    """ASS pronto para queimar: frases curtas, tempo proporcional ao tamanho."""
    # no máximo duas linhas por legenda: três linhas cobrem o vídeo e poluem
    frases = []
    for frase in (f.strip() for f in re.split(r"(?<=[.!?])\s+", texto)):
        if not frase:
            continue
        linhas = _quebrar(frase)
        for inicio in range(0, len(linhas), 2):
            frases.append(" ".join(linhas[inicio:inicio + 2]))
    if not frases or duracao_voz <= 0:
        return ""
    total = sum(len(f) for f in frases)
    linhas = [
        "[Script Info]",
        "ScriptType: v4.00+",
        "PlayResX: 720",
        "PlayResY: 1280",
        "WrapStyle: 2",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, "
        "Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
        "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        "Style: Pracinha,DejaVu Sans,36,&H00FFFFFF,&H00707070,&H00101010,&H80000000,-1,0,0,0,100,100,0,0,"
        "1,2,1,2,40,40,170,1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    relogio = 0.0
    for frase in frases:
        fatia = duracao_voz * len(frase) / total
        linhas.append(
            f"Dialogue: 0,{_marca(relogio)},{_marca(relogio + fatia)},Pracinha,,0,0,0,,"
            + _karaoke(frase, fatia)
        )
        relogio += fatia
    return "\n".join(linhas) + "\n"


def queimar_legendas(video: Path, texto: str, destino: Path) -> Path:
    """Grava a legenda no próprio quadro: vale onde o app silencia o vídeo."""
    if (os.environ.get("LEGENDAS_NO_VIDEO") or "1").strip() == "0":
        return video
    arquivo = destino.with_suffix(".ass")
    ass = legendas(texto, duracao(video))
    if not ass:
        return video
    arquivo.write_text(ass, encoding="utf-8")
    _rodar(
        [
            "-i", str(video), "-vf", f"ass={arquivo}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
            "-c:a", "copy", str(destino),
        ]
    )
    return destino


def roteiro(filme: dict, segundos: int = 45, fio: str = "", fecho: str = "") -> str:
    """Fala do corte: uma história com cena, o que está na tela e o que fica."""
    texto = _sem_repeticao(_historia(filme, segundos, fio, fecho) or _de_reserva(filme, segundos, fio, fecho))
    limite = int(segundos * 14)
    return texto if len(texto) <= limite else texto[: limite - 1].rsplit(" ", 1)[0] + "."


def _blocos(texto: str, limite: int = 140) -> list[str]:
    """Junta as frases em blocos: entre um bloco e outro a fala respira."""
    blocos, atual = [], ""
    for frase in (f.strip() for f in re.split(r"(?<=[.!?])\s+", texto)):
        if not frase:
            continue
        if len(atual) + len(frase) + 1 <= limite:
            atual = f"{atual} {frase}".strip()
        else:
            if atual:
                blocos.append(atual)
            atual = frase
    if atual:
        blocos.append(atual)
    return blocos or [texto]


async def _falar_blocos(blocos: list[str], pasta: Path) -> list[Path]:
    import edge_tts

    pedacos = []
    for indice, bloco in enumerate(blocos):
        alvo = pasta / f"bloco-{indice}.mp3"
        await edge_tts.Communicate(bloco, VOZ_PADRAO, rate=VOZ_RITMO, pitch=VOZ_TOM).save(str(alvo))
        if alvo.exists() and alvo.stat().st_size > 500:
            pedacos.append(alvo)
    return pedacos


def _emendar(pedacos: list[Path], destino: Path, pausa: float = 0.45) -> bool:
    """Concatena os blocos com um silêncio curto: é a pausa que faltava na fala."""
    if not pedacos:
        return False
    if len(pedacos) == 1:
        destino.write_bytes(pedacos[0].read_bytes())
        return True
    pasta = pedacos[0].parent
    silencio = pasta / "pausa.mp3"
    _rodar(["-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", f"{pausa}", str(silencio)])
    lista = pasta / "lista.txt"
    linhas = []
    for indice, pedaco in enumerate(pedacos):
        linhas.append(f"file '{pedaco}'")
        if indice < len(pedacos) - 1:
            linhas.append(f"file '{silencio}'")
    lista.write_text("\n".join(linhas) + "\n")
    _rodar(["-f", "concat", "-safe", "0", "-i", str(lista), "-c:a", "libmp3lame", "-q:a", "4", str(destino)])
    return destino.exists() and destino.stat().st_size > 1000


async def falar(texto: str, destino: Path) -> bool:
    try:
        with tempfile.TemporaryDirectory() as pasta:
            pedacos = await _falar_blocos(_blocos(texto), Path(pasta))
            return _emendar(pedacos, destino)
    except Exception as exc:
        print(f"[narracao] voz não saiu: {exc}", flush=True)
        return False


def falar_sincrono(texto: str, destino: Path) -> bool:
    """O edge_tts é assíncrono; quem monta vídeo trabalha em série e em outra thread."""
    import concurrent.futures

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return bool(pool.submit(asyncio.run, falar(texto, destino)).result())


def duracao(arquivo: Path) -> float:
    """Segundos do arquivo, lidos do próprio ffmpeg."""
    saida = subprocess.run([_ffmpeg(), "-i", str(arquivo)], capture_output=True, text=True)
    achado = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", saida.stderr)
    if not achado:
        return 0.0
    return int(achado.group(1)) * 3600 + int(achado.group(2)) * 60 + float(achado.group(3))


def tem_som(arquivo: Path) -> bool:
    resultado = subprocess.run([_ffmpeg(), "-i", str(arquivo)], capture_output=True, text=True)
    return "Audio:" in resultado.stderr


def misturar(video: Path, voz: Path, destino: Path) -> Path:
    """Voz no lugar do som do vídeo: duas falas no mesmo canal viram ruído.

    Se a fala passar da imagem, o último quadro se estica — cortar o fim comeria
    justamente o fecho, que é onde está a palavra da série.
    """
    d_video, d_voz = duracao(video), duracao(voz)
    # fala curta: estica até 0,75 e, se ainda faltar, o vídeo acaba junto com ela.
    # O fim mudo era o defeito mais reclamado: a voz morria e a imagem continuava.
    if d_voz and d_video and d_voz < d_video - 0.6:
        alvo = max(0.92, d_voz / d_video)
        esticada = destino.with_name(destino.stem + "-lenta.mp3")
        _rodar(["-i", str(voz), "-filter:a", f"atempo={alvo:.3f}", "-c:a", "libmp3lame", "-q:a", "4", str(esticada)])
        voz, d_voz = esticada, duracao(esticada)
    if d_voz and d_video and d_voz < d_video - 0.6:
        curto = destino.with_name(destino.stem + "-curto.mp4")
        _rodar(
            [
                "-i", str(video), "-t", f"{d_voz + 0.3:.2f}",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p", "-an",
                str(curto),
            ]
        )
        video, d_video = curto, duracao(curto)
    sobra = d_voz - d_video
    if sobra > 0.1:
        _rodar(
            [
                "-i", str(video), "-i", str(voz),
                "-filter_complex",
                f"[0:v]tpad=stop_mode=clone:stop_duration={sobra + 0.3:.2f},setsar=1[v];"
                f"[1:a]loudnorm=I=-16:TP=-1.5:LRA=11,apad[a]",
                "-map", "[v]", "-map", "[a]",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "128k", "-shortest", str(destino),
            ]
        )
        return destino
    # silêncio até o fim para o áudio não morrer antes da imagem
    _rodar(
        [
            "-i", str(video), "-i", str(voz),
            "-filter_complex", "[1:a]loudnorm=I=-16:TP=-1.5:LRA=11,apad[voz]",
            "-map", "0:v", "-map", "[voz]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-shortest", str(destino),
        ]
    )
    return destino


def narrar(
    filme: dict, corte: Path, destino: Path | None = None, segundos: int = 45, fio: str = "", fecho: str = ""
) -> Path:
    """Corta, fala e entrega o vídeo com a narração do Pracinha por cima."""
    destino = destino or corte.with_name(corte.stem + "-narrado.mp4")
    with tempfile.TemporaryDirectory() as pasta:
        voz = Path(pasta) / "voz.mp3"
        texto = roteiro(filme, segundos, fio, fecho)
        if not asyncio.run(falar(texto, voz)):
            return corte
        # fala curta deixa o fim mudo: pede mais uma vez, agora sabendo quanto faltou
        falado = duracao(voz)
        if falado and falado < segundos * 0.85:
            alvo = int(min(segundos * 1.5, segundos * segundos / max(falado, 1.0)))
            maior = roteiro(filme, alvo, fio, fecho)
            outra = Path(pasta) / "voz-longa.mp3"
            if maior != texto and asyncio.run(falar(maior, outra)) and duracao(outra) > falado:
                voz, texto = outra, maior
        misturado = misturar(corte, voz, destino)
        final = queimar_legendas(misturado, texto, destino.with_name(destino.stem + "-legenda.mp4"))
        return final if final != misturado else misturado


def transcrever(video: Path) -> str:
    """Entende a fala do vídeo original, quando a máquina tem Whisper instalado."""
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        return ""
    modelo = WhisperModel("small", device="cpu", compute_type="int8")
    trechos, _ = modelo.transcribe(str(video), language="pt", vad_filter=True)
    return " ".join(t.text.strip() for t in trechos).strip()


def da_filme(filme_id: str) -> dict | None:
    return next((f for f in cinema.FILMES if f["id"] == filme_id), None)
