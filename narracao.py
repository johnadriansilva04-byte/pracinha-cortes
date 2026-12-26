"""Narração por cima: entende o que o vídeo mostra, escreve a fala e abaixa o som original.

O filme de arquivo é mudo, então a narração é a história. Quando o vídeo tem fala,
a voz original fica baixa e entra a narração nova por cima.
"""

import json
import os
import re
import asyncio
import re
import subprocess
import tempfile
from pathlib import Path

import imageio_ffmpeg

import cinema
import voz_kokoro
import voz_local

# Voz padrao desde 21/12/2026 (escolha do dono, voz E): Kokoro pm_santa
# local, sem pitch forcado. Edge/Piper sao so reserva, tambem limpos:
# nada de pitch nem acelerar pra caber.
VOZ_PADRAO = "pt-BR-AntonioNeural"
def _param_edge(valor, padrao, sufixo):
    """edge-tts exige %+%$ (rate) e %+Hz$ (pitch).
    Valor do ambiente fora do formato (ex.: "1.06", "6", espaço)
    derrubava a voz reserva com ValueError (longo, 25/12/2026):
    normaliza número puro e cai pro padrão se não der."""
    v = str(valor or "").strip()
    if re.fullmatch(r"[+-]\d+" + sufixo, v):
        return v
    m = re.fullmatch(r"([+-]?\d+)(?:\.0+)?" + sufixo + r"?", v)
    if m:
        n = int(m.group(1))
        return f"{n:+d}{sufixo}"
    return padrao


VOZ_RITMO = _param_edge(os.environ.get("VOZ_RATE"), "+0%", "%")
VOZ_TOM = _param_edge(os.environ.get("VOZ_PITCH"), "+0Hz", "Hz")
VOLUME_ORIGINAL = 0.22


def _ffmpeg() -> str:
    return imageio_ffmpeg.get_ffmpeg_exe()


def _rodar(argumentos: list[str]) -> None:
    try:
        resultado = subprocess.run(
            [_ffmpeg(), "-y", *argumentos], capture_output=True, text=True, timeout=300
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("ffmpeg demorou demais e foi interrompido") from exc
    if resultado.returncode != 0:
        raise RuntimeError(resultado.stderr[-400:] or "ffmpeg falhou")


def _sem_repeticao(texto: str) -> str:
    """O mesmo trecho dito duas vezes na abertura era o defeito mais ouvido."""
    vistas: set[str] = set()
    unicas: list[str] = []
    cta_visto = False
    for frase in re.split(r"(?<=[.!?])\s+", texto):
        chave = re.sub(r"\W+", "", frase.lower())
        # CTA em redações diferentes ("método"/"resto no direct") é o mesmo pedido
        eh_cta = "comenta a palavra" in frase.lower()
        if chave and (chave in vistas or (eh_cta and cta_visto)):
            continue
        vistas.add(chave)
        cta_visto = cta_visto or eh_cta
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

    import modelo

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

    async def _tentar() -> str:
        ultimo: Exception | None = None
        for cliente, nome_modelo in modelo._todos():
            try:
                resposta = await cliente.chat.completions.create(
                    model=nome_modelo,
                    messages=[{"role": "user", "content": pedido}],
                    temperature=0.8,
                )
                texto = _limpar(resposta.choices[0].message.content or "")
                if texto:
                    return texto
            except Exception as exc:
                ultimo = exc
                print(f"[narracao] provedor falhou ({nome_modelo}): {exc}", flush=True)
            finally:
                await cliente.close()
        if ultimo:
            print(f"[narracao] o modelo não escreveu a história: {ultimo}", flush=True)
        return ""

    texto = asyncio.run(_tentar())
    if not texto:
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


def _cabecalho_ass() -> list[str]:
    return [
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
        "Style: Pracinha,DejaVu Sans,27,&H00FFFFFF,&H00707070,&H00101010,&H80000000,-1,0,0,0,100,100,0,0,"
        "1,2,1,2,48,48,120,1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]


def _legendas_das_marcas(marcas: list[dict], atraso: float = 0.0) -> str:
    """ASS com o tempo real de cada palavra: a legenda acende junto com a voz."""
    palavras = [
        {**m, "palavra": (m.get("palavra") or "").strip()}
        for m in marcas
        if (m.get("palavra") or "").strip()
    ]
    if not palavras:
        return ""

    blocos: list[list[dict]] = []
    atual: list[dict] = []
    for indice, marca in enumerate(palavras):
        anterior = atual[-1] if atual else None
        pausa = anterior is not None and float(marca["inicio"]) - float(anterior["fim"]) > 0.40
        fecha_frase = anterior is not None and (anterior["palavra"][-1:] in ".!?")
        comprido = anterior is not None and len(" ".join(m["palavra"] for m in atual) + " " + marca["palavra"]) > 60
        if atual and (pausa or fecha_frase or comprido):
            blocos.append(atual)
            atual = []
        atual.append(marca)
    if atual:
        blocos.append(atual)
    _sem_orfas(blocos)

    linhas = _cabecalho_ass()
    for posicao, bloco in enumerate(blocos):
        inicio = max(0.0, float(bloco[0]["inicio"]) + atraso)
        falado = float(bloco[-1]["fim"]) + atraso
        proximo = (
            float(blocos[posicao + 1][0]["inicio"]) + atraso if posicao + 1 < len(blocos) else falado + 0.6
        )
        fim = max(inicio + 0.3, min(falado + 0.45, proximo - 0.04))

        partes, na_primeira = [], True
        quebra = _ponto_de_quebra(bloco)
        for indice, marca in enumerate(bloco):
            comeco = float(marca["inicio"]) + atraso
            termino = float(bloco[indice + 1]["inicio"]) + atraso if indice + 1 < len(bloco) else fim
            passo = max(1, int(round((termino - comeco) * 100)))
            partes.append(f"{{\\k{passo}}}{marca['palavra']}")
            if na_primeira and indice + 1 == quebra and len(bloco) > 3:
                partes.append("\\N")
                na_primeira = False
        linhas.append(f"Dialogue: 0,{_marca(inicio)},{_marca(fim)},Pracinha,,0,0,0,," + " ".join(partes))
    return "\n".join(linhas) + "\n"


def _sem_orfas(blocos: list[list[dict]]) -> None:
    """Bloco de uma ou duas palavras pisca sozinho na tela: puxa palavra do anterior.

    Só dentro da mesma frase: atravessar o ponto trocaria a página de uma fala
    que já terminou.
    """
    for indice in range(len(blocos) - 1):
        anterior, seguinte = blocos[indice], blocos[indice + 1]
        if anterior[-1]["palavra"][-1:] in ".!?":
            continue
        while len(seguinte) < 3 and len(anterior) > 4:
            seguinte.insert(0, anterior.pop())


def _ponto_de_quebra(bloco: list[dict]) -> int:
    """Onde virar a linha: o espaço mais perto da metade do texto, sem cortar palavra."""
    alvo = len(" ".join(m["palavra"] for m in bloco)) / 2
    corrido, melhor, distancia = 0, len(bloco) // 2, 1e9
    for indice, marca in enumerate(bloco[:-1], start=1):
        corrido += len(marca["palavra"]) + 1
        if abs(corrido - alvo) < distancia:
            melhor, distancia = indice, abs(corrido - alvo)
    return max(1, melhor)


def legendas(texto: str, duracao_voz: float, marcas: list[dict] | None = None, atraso: float = 0.0) -> str:
    """ASS pronto para queimar. Com marcas da voz, usa o tempo real de cada palavra."""
    if marcas:
        pronto = _legendas_das_marcas(marcas, atraso)
        if pronto:
            return pronto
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
    linhas = _cabecalho_ass()
    relogio = 0.0
    for frase in frases:
        fatia = duracao_voz * len(frase) / total
        linhas.append(
            f"Dialogue: 0,{_marca(relogio)},{_marca(relogio + fatia)},Pracinha,,0,0,0,,"
            + _karaoke(frase, fatia)
        )
        relogio += fatia
    return "\n".join(linhas) + "\n"


def queimar_legendas(
    video: Path, texto: str, destino: Path, marcas: list[dict] | None = None, atraso: float = 0.0
) -> Path:
    """Grava a legenda no próprio quadro: vale onde o app silencia o vídeo."""
    if (os.environ.get("LEGENDAS_NO_VIDEO") or "1").strip() == "0":
        return video
    arquivo = destino.with_suffix(".ass")
    ass = legendas(texto, duracao(video), marcas=marcas, atraso=atraso)
    if not ass:
        return video
    arquivo.write_text(ass, encoding="utf-8")
    # o ffmpeg do servidor pode não ter fonte instalada: as DejaVu do repositório
    # entram pelo fontsdir e a legenda sai igual à do teste
    fontes = Path(__file__).with_name("assets") / "fontes"
    filtro = f"ass={arquivo}" + (f":fontsdir={fontes}" if fontes.is_dir() else "")
    _rodar(
        [
            "-i", str(video), "-vf", filtro,
            "-c:v", "libx264", "-preset", "faster", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "copy", str(destino),
        ]
    )
    return destino


def roteiro(
    filme: dict, segundos: int = 45, fio: str = "", fecho: str = "", dossie: dict | None = None
) -> str:
    """Fala do corte: com dossiê, o roteirista escreve; sem, a história do acervo."""
    if dossie:
        import roteirista

        pronto = roteirista.escrever(
            dossie, serie=str(dossie.get("serie") or (filme or {}).get("serie") or ""), segundos=segundos
        )
        if pronto.get("fala"):
            if not pronto.get("pronto"):
                print(
                    f"[narracao] roteiro sem os mínimos ({'; '.join(pronto.get('problemas') or [])}): "
                    "o vídeo sairia pela metade",
                    flush=True,
                )
            return _sem_repeticao(pronto["fala"])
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
    """Sintetiza bloco por bloco guardando a marca de cada palavra.

    A legenda precisa do instante em que a palavra é falada, não de uma conta de
    três por quatro: sem isso o texto acende antes ou depois da voz.
    """
    import edge_tts

    pedacos = []
    for indice, bloco in enumerate(blocos):
        alvo = pasta / f"bloco-{indice}.mp3"
        marcas: list[dict] = []
        comunicacao = edge_tts.Communicate(
            bloco, VOZ_PADRAO, rate=VOZ_RITMO, pitch=VOZ_TOM, boundary="WordBoundary"
        )
        with open(alvo, "wb") as saida:
            async for pedaco in comunicacao.stream():
                if pedaco.get("type") == "audio":
                    saida.write(pedaco["data"])
                elif pedaco.get("type") == "WordBoundary":
                    marcas.append(
                        {
                            "palavra": pedaco.get("text") or "",
                            "inicio": pedaco.get("offset", 0) / 10_000_000,
                            "fim": (pedaco.get("offset", 0) + pedaco.get("duration", 0)) / 10_000_000,
                        }
                    )
        if alvo.exists() and alvo.stat().st_size > 500:
            alvo.with_suffix(".marcas.json").write_text(json.dumps(marcas, ensure_ascii=False), encoding="utf-8")
            pedacos.append(alvo)
    return pedacos


def _emendar(pedacos: list[Path], destino: Path, pausa: float = 0.15) -> bool:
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


def _gravar_marcas(pedacos: list[Path], destino: Path, pausa: float = 0.15) -> list[dict]:
    """Marca de cada palavra no tempo do mp3 final: soma a duração dos blocos e as pausas."""
    marcas: list[dict] = []
    relogio = 0.0
    for indice, pedaco in enumerate(pedacos):
        lado = pedaco.with_suffix(".marcas.json")
        if lado.exists():
            try:
                for marca in json.loads(lado.read_text(encoding="utf-8")):
                    marcas.append(
                        {
                            "palavra": marca.get("palavra") or "",
                            "inicio": relogio + float(marca.get("inicio") or 0),
                            "fim": relogio + float(marca.get("fim") or 0),
                        }
                    )
            except (json.JSONDecodeError, OSError, TypeError):
                pass
        relogio += duracao(pedaco) + (pausa if indice < len(pedacos) - 1 else 0)
    if marcas:
        destino.with_suffix(".marcas.json").write_text(json.dumps(marcas, ensure_ascii=False), encoding="utf-8")
    return marcas


def ler_marcas(voz: Path) -> list[dict]:
    lado = voz.with_suffix(".marcas.json")
    if not lado.exists():
        return []
    try:
        return list(json.loads(lado.read_text(encoding="utf-8")))
    except (json.JSONDecodeError, OSError):
        return []


# Teto da voz: hang do edge-tts vira falha rápida (corte sem narração ou
# reel mudo), nunca trava eterna segurando a trava de render.
TETO_VOZ_SEG = 120.0


async def falar(texto: str, destino: Path) -> bool:
    # Padrao: Kokoro pm_santa na propria maquina (sem rede, sem pitch).
    saiu = await asyncio.to_thread(voz_kokoro.falar, texto, destino)
    if saiu:
        destino.with_suffix(".marcas.json").unlink(missing_ok=True)
        return True
    print("[narracao] kokoro nao saiu: tentando reserva edge", flush=True)
    try:
        with tempfile.TemporaryDirectory() as pasta:
            # teto no edge também aqui: estourou, pula pra voz local
            pedacos = await asyncio.wait_for(
                _falar_blocos(_blocos(texto), Path(pasta)), timeout=TETO_VOZ_SEG
            )
            if _emendar(pedacos, destino):
                _gravar_marcas(pedacos, destino)
                return True
            print("[narracao] edge devolveu vazio: tentando reserva piper", flush=True)
    except Exception as exc:
        print(f"[narracao] edge não saiu (teto {TETO_VOZ_SEG:.0f}s): {exc}; tentando reserva piper", flush=True)
    # rede falhou ou estourou o teto: piper na própria máquina, teto próprio.
    # Sem marcas de palavra: a legenda cai na distribuição pela duração.
    saiu = await asyncio.to_thread(voz_local.falar, texto, destino)
    if saiu:
        destino.with_suffix(".marcas.json").unlink(missing_ok=True)
    return saiu


def falar_sincrono(texto: str, destino: Path) -> bool:
    """O edge_tts é assíncrono; quem monta vídeo trabalha em série e em outra thread.

    Sem teto, um stream do edge-tts que engasga segurava a trava de render
    para sempre e o motor ficava morto até alguém reiniciar na mão.
    """
    import concurrent.futures

    # teto total incluindo o piper: edge tem TETO_VOZ_SEG, a voz local tem
    # o teto dela — o total é a soma, senão o reserva nascia morto pelo relógio
    teto_total = TETO_VOZ_SEG + (voz_local.teto() if voz_local.disponivel() else 0.0)

    async def _com_teto() -> bool:
        return await asyncio.wait_for(falar(texto, destino), timeout=teto_total)

    pool = concurrent.futures.ThreadPoolExecutor(max_workers=1)
    try:
        return bool(pool.submit(asyncio.run, _com_teto()).result(timeout=teto_total + 30))
    except Exception as exc:
        print(f"[narracao] falar_sincrono estourou o teto total de {teto_total:.0f}s: {exc}", flush=True)
        return False
    finally:
        pool.shutdown(wait=False, cancel_futures=True)


def duracao(arquivo: Path) -> float:
    """Segundos do arquivo, lidos do próprio ffmpeg."""
    try:
        saida = subprocess.run([_ffmpeg(), "-i", str(arquivo)], capture_output=True, text=True, timeout=30)
    except Exception:
        return 0.0
    achado = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", saida.stderr)
    if not achado:
        return 0.0
    return int(achado.group(1)) * 3600 + int(achado.group(2)) * 60 + float(achado.group(3))


def tem_som(arquivo: Path) -> bool:
    try:
        resultado = subprocess.run([_ffmpeg(), "-i", str(arquivo)], capture_output=True, text=True, timeout=30)
    except Exception:
        return False
    return "Audio:" in resultado.stderr


def misturar(video: Path, voz: Path, destino: Path) -> Path:
    """Voz no lugar do som do vídeo: duas falas no mesmo canal viram ruído.

    Se a fala passar da imagem, o último quadro se estica — cortar o fim comeria
    justamente o fecho, que é onde está a palavra da série.
    """
    d_video, d_voz = duracao(video), duracao(voz)
    # Fala curta não é esticada: atempo abaixo de 1 arrastava a voz (0,95
    # do modelo virava 0,87) e o dono ouviu como gente falando devagar.
    # Quem se ajusta é a imagem, que acaba junto com a fala.
    if d_voz and d_video and d_voz < d_video - 0.6:
        curto = destino.with_name(destino.stem + "-curto.mp4")
        _rodar(
            [
                "-i", str(video), "-t", f"{d_voz + 0.3:.2f}",
                "-c:v", "libx264", "-preset", "faster", "-crf", "20", "-pix_fmt", "yuv420p", "-an",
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
                f"[1:a]loudnorm=I=-14:TP=-1:LRA=11,aresample=44100,apad[a]",
                "-map", "[v]", "-map", "[a]",
                "-c:v", "libx264", "-preset", "faster", "-crf", "20", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k", "-shortest", str(destino),
            ]
        )
        return destino
    # silêncio até o fim para o áudio não morrer antes da imagem
    _rodar(
        [
            "-i", str(video), "-i", str(voz),
            "-filter_complex", "[1:a]loudnorm=I=-14:TP=-1:LRA=11,aresample=44100,apad[voz]",
            "-map", "0:v", "-map", "[voz]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", str(destino),
        ]
    )
    return destino


def narrar(
    filme: dict,
    corte: Path,
    destino: Path | None = None,
    segundos: int = 45,
    fio: str = "",
    fecho: str = "",
    dossie: dict | None = None,
) -> Path:
    """Corta, fala e entrega o vídeo com a narração do Pracinha por cima."""
    destino = destino or corte.with_name(corte.stem + "-narrado.mp4")
    with tempfile.TemporaryDirectory() as pasta:
        voz = Path(pasta) / "voz.mp3"
        texto = roteiro(filme, segundos, fio, fecho, dossie=dossie)
        # falar_sincrono tem teto; asyncio.run(falar(...)) aqui segurava a
        # trava de render para sempre se o stream do edge-tts engasgasse
        if not falar_sincrono(texto, voz):
            return corte
        # fala curta deixa o fim mudo: pede mais uma vez, agora sabendo quanto faltou
        falado = duracao(voz)
        if falado and falado < segundos * 0.85:
            alvo = int(min(segundos * 1.5, segundos * segundos / max(falado, 1.0)))
            maior = roteiro(filme, alvo, fio, fecho, dossie=dossie)
            outra = Path(pasta) / "voz-longa.mp3"
            if maior != texto and falar_sincrono(maior, outra) and duracao(outra) > falado:
                voz, texto = outra, maior
        misturado = misturar(corte, voz, destino)
        final = queimar_legendas(
            misturado, texto, destino.with_name(destino.stem + "-legenda.mp4"), marcas=ler_marcas(voz)
        )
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
