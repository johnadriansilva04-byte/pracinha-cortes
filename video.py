"""Reels de 35-50 segundos: gancho primeiro, filme em movimento, voz do Pracinha."""

import asyncio
import io
import os
import re
import subprocess
import time
import tempfile
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFilter

import fontes
import series
import voz_local

LARGURA, ALTURA = 720, 1280
FPS = 30
VOZ = "pt-BR-AntonioNeural"
MINIMO = 35.0
CENA_MINIMA = 2.0
CTA = "Comente a frase da série"
# Stream do edge-tts que engasga segurava a trava de render para sempre:
# o conserto anterior pôs teto só em narracao.falar_sincrono, não aqui.
TETO_VOZ_SEG = 120.0
# Orçamento de coleta do episódio inteiro: cena lenta não soma com a
# próxima até estourar a espera do bot. Cada cena recebe a fatia que
# sobra dividida pelas cenas que faltam; estourado, reaproveita o bruto
# anterior ou cartão e o episódio nasce mesmo assim.
ORCAMENTO_COLETA_SEG = 480.0
TETO_CENA_SEG = 150.0


def _ffmpeg() -> str:
    return imageio_ffmpeg.get_ffmpeg_exe()


def _rodar(argumentos: list[str], teto: float = 300) -> str:
    try:
        resultado = subprocess.run(
            [_ffmpeg(), "-y", *argumentos], capture_output=True, text=True, timeout=teto
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("ffmpeg demorou demais e foi interrompido") from exc
    if resultado.returncode != 0:
        raise RuntimeError(f"ffmpeg falhou: {resultado.stderr[-400:]}")
    return resultado.stderr


def _duracao(caminho: Path) -> float:
    try:
        saida = subprocess.run(
            [_ffmpeg(), "-i", str(caminho)], capture_output=True, text=True, timeout=30
        ).stderr
    except Exception:
        return 0.0
    achado = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", saida)
    if not achado:
        return 0.0
    hora, minuto, segundo = achado.groups()
    return int(hora) * 3600 + int(minuto) * 60 + float(segundo)


PALETAS = (
    {"fundo": "#0b0f0c", "kicker": "#3ddc84", "texto": "#f4f7f5"},
    {"fundo": "#f5f1e6", "kicker": "#1f7a44", "texto": "#14140f"},
    {"fundo": "#101418", "kicker": "#b6ffd2", "texto": "#ffffff"},
)


def _texto_com_sombra(desenho, xy, texto, fonte, fill, claro: bool = False) -> None:
    """Texto solto sobre o filme: contorno e sombra pra ler, nunca caixa atrás."""
    contorno = (255, 255, 255, 210) if claro else (0, 0, 0, 215)
    x, y = xy
    desenho.text((x + 2, y + 2), texto, font=fonte, fill=(0, 0, 0, 160),
                 stroke_width=2, stroke_fill=(0, 0, 0, 160))
    desenho.text((x, y), texto, font=fonte, fill=fill,
                 stroke_width=2, stroke_fill=contorno)


def _cena(kicker: str, texto: str, estilo: int = 0, semente: int = 0, veu: bool = False) -> bytes:
    """A cena sem caixa: filme/foto na tela inteira, texto solto por cima.

    Ordem do dono: nada de caixa preta, moldura, barrinha ou assinatura.
    Só o nome da série pequenininho em cima e a legenda pequenininha
    embaixo, na área segura, com contorno/sombra pra ler sobre o filme.
    Com `veu`, sai transparente para ir por cima do filme; sem filme,
    fundo neutro escuro, nunca arte colorida gerada.
    """
    cor = PALETAS[estilo % len(PALETAS)]
    if veu:
        imagem = Image.new("RGBA", (LARGURA, ALTURA), (0, 0, 0, 0))
        cor = {"fundo": None, "kicker": "#b6ffd2", "texto": "#ffffff"}
    else:
        imagem = Image.new("RGB", (LARGURA, ALTURA), cor.get("fundo") or "#0b0f0c").convert("RGBA")
    desenho = ImageDraw.Draw(imagem)
    claro = not veu and cor["texto"] == "#14140f"

    util = LARGURA - 96
    tamanho = 27
    while tamanho > 20:
        fonte = fontes._fonte("DejaVuSans-Bold.ttf", tamanho)
        linhas = fontes._quebrar(texto, fonte, util, desenho)
        if len(linhas) <= 4:
            break
        tamanho -= 2
    altura_linha = int(tamanho * 1.32)
    y = ALTURA - 150 - altura_linha * len(linhas)
    for linha in linhas:
        largura = desenho.textlength(linha, font=fonte)
        _texto_com_sombra(desenho, ((LARGURA - largura) / 2, y), linha, fonte,
                          cor["texto"], claro)
        y += altura_linha

    fonte_kicker = fontes._fonte_do_titulo(desenho, kicker.upper(), LARGURA - 220, 21)
    largura_kicker = desenho.textlength(kicker.upper(), font=fonte_kicker)
    _texto_com_sombra(desenho, ((LARGURA - largura_kicker) / 2, 96),
                      kicker.upper(), fonte_kicker, cor["kicker"], claro)

    saida = io.BytesIO()
    imagem.convert("RGBA").save(saida, format="PNG", optimize=True)
    return saida.getvalue()


def montar_replica(dados: dict, destino: Path, voz: bool = True, estilo: int = 0, edicao: int = 1) -> Path:
    """Réplica: salve pelo nome, a crítica repetida, o documento e a fonte."""
    # gancho primeiro: a pergunta abre, o salve vem depois dela
    cenas = [
        (series.dados("replica")["kicker"], dados.get("pergunta") or ""),
        ("O salve", dados.get("salve") or ""),
        ("O documento", dados.get("fato") or ""),
        ("A fonte", dados.get("fonte") or ""),
        ("Sua vez", dados.get("convite") or ""),
    ]
    return _gravar_cenas(cenas, destino, voz, estilo, series.bordao("replica"), "replica")


def _param_edge(valor, padrao, sufixo):
    """edge-tts exige %+%$ / %+Hz$; ambiente fora do
    formato derrubava a voz reserva (25/12/2026). Normaliza ou
    cai pro padrão."""
    import re
    v = str(valor or "").strip()
    if re.fullmatch(r"[+-]\d+" + sufixo, v):
        return v
    m = re.fullmatch(r"([+-]?\d+)(?:\.0+)?" + sufixo + r"?", v)
    if m:
        return f"{int(m.group(1)):+d}{sufixo}"
    return padrao


async def _voz(texto: str, destino: Path) -> bool:
    try:
        import edge_tts

        # a mesma voz da narração audiovisual: é o mesmo Pracinha nos dois motores
        # teto duro: voz travada pula pra voz local, nunca segura o motor
        await asyncio.wait_for(
            edge_tts.Communicate(
                texto,
                VOZ,
                rate=_param_edge(os.environ.get("VOZ_RATE"), "+8%", "%"),
                pitch=_param_edge(os.environ.get("VOZ_PITCH"), "-4Hz", "Hz"),
            ).save(str(destino)),
            timeout=TETO_VOZ_SEG,
        )
        if destino.exists() and destino.stat().st_size > 1000:
            return True
        print("[video] edge devolveu arquivo vazio: tentando voz local (piper)", flush=True)
    except Exception as exc:
        print(f"[video] edge não saiu (teto {TETO_VOZ_SEG:.0f}s): {exc}; tentando voz local (piper)", flush=True)
    # rede falhou ou estourou o teto: piper na própria máquina, teto próprio
    return await asyncio.to_thread(voz_local.falar, texto, destino)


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
    """A frase mais forte do roteiro, nos 2 primeiros segundos.

    Sem saudação nem nome da série antes: entre gancho, pergunta, fato e
    a primeira frase da história, ganha a que tem número, pergunta ou
    exclamação — e é curta o bastante pra caber no dedo no scroll.
    """
    historia = [f for f in (pronto.get("historia") or []) if f]
    candidatos = [pronto.get("gancho"), pronto.get("pergunta"),
                  pronto.get("fato"), historia[0] if historia else ""]
    melhor, nota_melhor = "", -1
    for candidato in candidatos:
        frase = " ".join(str(candidato or "").split())
        for marca in ("?", ".", "!"):
            if marca in frase:
                frase = frase.split(marca)[0] + marca
                break
        frase = _curto(frase, 80)
        if not frase or frase.lower().startswith(
                ("aqui é o pracinha", "bom dia", "boa tarde", "boa noite", "salve")):
            continue
        nota = (3 if any(c.isdigit() for c in frase) else 0)
        nota += 2 if frase.endswith("?") else 1 if frase.endswith("!") else 0
        nota += 1 if len(frase.split()) <= 14 else 0
        if nota > nota_melhor:
            melhor, nota_melhor = frase, nota
    return melhor



def _sem_cenas_repetidas(cenas: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Nenhuma frase falada duas vezes: pergunta que vira fato e dica repetia no áudio.

    O gancho é um recorte da frase inteira: a chave normalizada dele é
    prefixo da chave da cena que repete o mesmo trecho — sem a checagem
    de prefixo as duas passavam e a entrada era falada duas vezes.
    """
    vistas: set[str] = set()
    longas: list[str] = []
    unicas = []
    for rotulo, texto in cenas:
        frases = []
        for frase in re.split(r"(?<=[.!?])\s+", (texto or "").strip()):
            chave = re.sub(r"\W+", "", frase.lower())
            if not chave or chave in vistas:
                continue
            if any(
                len(v) >= 20 and (chave.startswith(v) or (len(chave) >= 20 and v.startswith(chave)))
                for v in longas
            ):
                continue
            vistas.add(chave)
            longas.append(chave)
            frases.append(frase)
        if frases:
            unicas.append((rotulo, " ".join(frases)))
    return unicas


def roteiro(
    pronto: dict,
    edicao: int = 1,
    kicker: str = "A questão do dia",
    bordao: str = "",
    final: bool = False,
    serie: str = "",
) -> list[tuple[str, str]]:
    pergunta = pronto.get("pergunta") or ""
    fato = pronto.get("fato") or ""
    dica = pronto.get("dica") or ""
    historia = [f for f in (pronto.get("historia") or []) if f]
    # primeiro quadro: filme em movimento e o gancho falado. Saudação e
    # nome da série não atrasam a frase forte; a série vai escrita em cima.
    cenas = [(kicker, _gancho(pronto))]
    if historia:
        # a história é o vídeo: começo, prova, virada, desfecho e lição, nesta ordem
        rotulos = ("O caso", "O documento", "A virada", "O desfecho", "A lição")
        cenas += [(rotulo, _curto(frase, 200)) for rotulo, frase in zip(rotulos, historia)]
        # vídeo maior (35-50s): fato e dica entram como cena própria;
        # o dedupe tira o que a história já disse
        cenas += [("O fato", _curto(fato)), ("Na prática", _curto(dica))]
    else:
        cenas += [
            (f"{kicker} · episódio {edicao}", _curto(pergunta, 160)),
            ("O caso", _curto(fato or pergunta, 160)),
            ("O documento", _curto(pronto.get("fonte") or pronto.get("documento") or fato, 160)),
            ("O que muda pra você", _curto(dica or pergunta, 160)),
            ("Na prática", _curto(dica, 160)),
        ]
    # fecho do episódio, sem frase pronta: bordão + pergunta específica
    # do roteiro + um CTA só (a palavra da série). Nada de "sim ou não"
    # repetido em toda série, nem segundo pedido de voto empilhado.
    if final:
        cenas += [("Fim da temporada", series.PEDIDO_FINAL)]
    else:
        cta = ""
        if serie in series.SERIES:
            cta = series.dados(serie).get("cta") or ""
        fecho = " ".join(p for p in (bordao, pergunta, cta) if p)
        cenas += [("Sua vez", _curto(fecho, 220))]
    return cenas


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
    serie: str = "",
    final: bool = False,
    capa: Path | None = None,
) -> Path:
    cenas = roteiro(pronto, edicao, kicker, bordao, final, serie)
    return _gravar_cenas(cenas, destino, voz, estilo, bordao, serie, capa=capa)


def montar_piloto(serie: str, destino: Path, voz: bool = True, estilo: int = 0) -> Path:
    """Episódio piloto: apresenta a série antes de começar a história."""
    piloto = series.piloto(serie)
    cenas = [(series.dados(serie)["kicker"], f"Série nova: {piloto['titulo']}.")] + [
        (series.dados(serie)["kicker"], linha) for linha in piloto["linhas"]
    ]
    return _gravar_cenas(cenas, destino, voz, estilo, series.bordao(serie), serie)


def _foto_da_serie(serie: str, semente: int) -> str:
    """Foto do banco da própria série: cada série tem o seu acervo."""
    if not serie:
        return ""
    try:
        import random

        import fotos

        itens = fotos.por_serie(serie)
        if not itens:
            return ""
        return random.Random(semente).choice(itens).get("link") or ""
    except Exception:
        return ""


def _clipe_da_foto(pasta: Path, indice: int, duracao: float, link: str,
                   teto: float = 90.0) -> Path | None:
    import httpx

    comeco = time.monotonic()
    try:
        resposta = httpx.get(link, timeout=max(3.0, min(25.0, teto)),
                             follow_redirects=True)
    except Exception:
        return None
    dados = resposta.content
    # página de erro salva como .jpg derrubava o ffmpeg por minutos
    tipo = (resposta.headers.get("content-type") or "").split(";")[0].strip().lower()
    if (resposta.status_code != 200 or not dados or len(dados) < 8_000 or len(dados) > 60_000_000
            or (tipo and not tipo.startswith("image/"))
            or not (dados[:3] == b"\xff\xd8\xff" or dados[:8] == b"\x89PNG\r\n\x1a\n")):
        return None
    foto = pasta / f"foto{indice}.jpg"
    foto.write_bytes(dados)
    saida = pasta / f"fotoclip{indice}.mp4"
    quadros = max(2, int(duracao * FPS))
    try:
        _rodar(
            [
                "-loop", "1", "-i", str(foto), "-t", f"{duracao:.2f}",
                "-vf", (
                    f"scale={LARGURA}:{ALTURA}:force_original_aspect_ratio=increase,"
                    f"crop={LARGURA}:{ALTURA},"
                    f"zoompan=z='min(zoom+0.0006,1.09)':d={quadros}:s={LARGURA}x{ALTURA}:fps={FPS},"
                    "format=yuv420p"
                ),
                "-c:v", "libx264", "-preset", "faster", "-crf", "20",
                "-threads", "1", str(saida),
            ],
            teto=max(5.0, teto - (time.monotonic() - comeco)),
        )
    except Exception:
        return None
    return saida if saida.exists() else None


def _clipe_do_autor(pasta: Path, indice: int, duracao: float, serie: str,
                    teto: float = 120.0) -> Path | None:
    """O vídeo que o dono subiu para a série entra antes de qualquer filme de arquivo."""
    if not serie:
        return None
    try:
        import random

        import fotos

        itens = fotos.por_serie(serie, "video")
        if not itens:
            return None
        link = random.Random(indice + len(itens)).choice(itens).get("link") or ""
    except Exception:
        return None
    if not link:
        return None
    import httpx

    comeco = time.monotonic()
    try:
        resposta = httpx.get(link, timeout=max(3.0, min(60.0, teto)),
                             follow_redirects=True)
    except Exception:
        return None
    dados = resposta.content
    # HTML de erro não é vídeo: sem a checagem o ffmpeg moía a cena inteira
    if (resposta.status_code != 200 or len(dados) < 20_000
            or b"<html" in dados[:2_000].lower() or b"<!doctype" in dados[:2_000].lower()):
        return None
    bruto = pasta / f"autor{indice}.mp4"
    bruto.write_bytes(dados)
    saida = pasta / f"autorclip{indice}.mp4"
    try:
        _rodar(
            [
                "-i", str(bruto), "-t", f"{duracao:.2f}",
                "-vf", (
                    f"scale={LARGURA}:{ALTURA}:force_original_aspect_ratio=increase,"
                    f"crop={LARGURA}:{ALTURA},fps={FPS},format=yuv420p"
                ),
                "-an", "-c:v", "libx264", "-preset", "faster", "-crf", "20",
                "-threads", "1", str(saida),
            ],
            teto=max(5.0, teto - (time.monotonic() - comeco)),
        )
    except Exception:
        return None
    return saida if saida.exists() else None


def _bruto(
    pasta: Path, indice: int, duracao: float, semente: int, serie: str = "",
    tema_texto: str = "", usados: set[str] | None = None,
    teto_seg: float = TETO_CENA_SEG,
) -> Path | None:
    """Pedaço curto de filme real, em 9:16, para a narração correr por cima.

    Não precisa da imagem inteira: cinco a dez segundos já dão movimento e cara de
    documento. O ffmpeg busca só o trecho, sem baixar o filme. Autor, foto
    e coleta dividem o mesmo teto da cena: o que um gastou, o próximo não
    ganha de novo.
    """
    if teto_seg <= 5:
        return None
    comeco = time.monotonic()

    def _restante() -> float:
        return teto_seg - (time.monotonic() - comeco)

    autor = _clipe_do_autor(pasta, indice, duracao, serie, teto=_restante())
    if autor is not None:
        return autor

    foto = _foto_da_serie(serie, semente) if _restante() > 5 else ""
    if foto:
        clipe = _clipe_da_foto(pasta, indice, duracao, foto, teto=_restante())
        if clipe is not None:
            return clipe

    import coleta

    return coleta.trecho_de_fundo(
        pasta, indice, duracao, semente, serie, tema_texto=tema_texto,
        usados=usados, teto_seg=_restante(),
    )


def _gravar_cenas(
    cenas: list[tuple[str, str]],
    destino: Path,
    voz: bool,
    estilo: int,
    bordao: str,
    serie: str,
    capa: Path | None = None,
) -> Path:
    # dedupe aqui: frase nenhuma falada duas vezes
    cenas = _sem_cenas_repetidas(cenas)
    # O container tem memória limitada (3g no compose): sem folga o processo é morto no meio da gravação.
    if _memoria_livre_mb() < 320:
        raise RuntimeError("memória curta para gravar o reel agora")
    falas = " ".join(texto for _, texto in cenas)

    with tempfile.TemporaryDirectory() as pasta:
        pasta = Path(pasta)
        audio = pasta / "voz.mp3"
        tem_audio = asyncio.run(_voz(falas, audio)) if voz else False
        if voz and not tem_audio:
            # mudo não entra como ok: sem voz de nenhuma fonte o episódio
            # é reprovado alto, nunca entregue em silêncio
            raise RuntimeError(
                "voz pedida e nenhuma fonte saiu (edge e piper falharam): "
                "episódio mudo reprovado"
            )

        total = _duracao(audio) + 0.4 if tem_audio else 0.0
        # Alvo 35-50s vem de roteiro com mais cena, não de voz arrastada:
        # só estica um tiquinho (até 8%) quem já chegou perto do piso.
        # Fala bem mais curta fica curta — fim mudo e voz lenta são piores.
        if tem_audio and MINIMO * 0.92 <= total < MINIMO:
            fator = max(0.92, (total - 0.4) / (MINIMO - 0.4))
            lenta = pasta / "voz-lenta.mp3"
            _rodar(["-i", str(audio), "-filter:a", f"atempo={fator:.3f}",
                    "-c:a", "libmp3lame", "-q:a", "2", str(lenta)])
            audio = lenta
            total = _duracao(audio) + 0.4
        if not tem_audio and total < MINIMO:
            total = MINIMO
        pesos = [max(len(texto), 20) for _, texto in cenas]
        soma = sum(pesos)
        duracoes = [max(CENA_MINIMA, total * peso / soma) for peso in pesos]
        # a soma das cenas é o total, nunca mais: cena mínima estourando o total
        # empurrava imagem muda para depois do fim da voz
        escala = total / sum(duracoes)
        duracoes = [d * escala for d in duracoes]

        pedacos = []
        usados: set[str] = set()
        ultimo_bruto: Path | None = None
        fim_coleta = time.monotonic() + ORCAMENTO_COLETA_SEG
        for indice, ((kicker, texto), duracao) in enumerate(zip(cenas, duracoes), start=1):
            # fatia justa do orçamento: cena que estourou não rouba das
            # seguintes, e cena rápida devolve tempo para as próximas
            faltam = len(cenas) - indice + 1
            teto_cena = min(TETO_CENA_SEG,
                            max(0.0, (fim_coleta - time.monotonic()) / faltam))
            pedaco = pasta / f"cena{indice}.mp4"
            # toda cena, a primeira inclusive, abre em filme/foto em
            # movimento que casa com o tema da cena: nenhum cartão nem
            # capa colorida na frente, nenhum filme aleatório
            try:
                bruto = _bruto(
                    pasta, indice, duracao, int(time.time()) + indice * 7919, serie,
                    tema_texto=f"{kicker} {texto}", usados=usados,
                    teto_seg=teto_cena,
                )
            except Exception as exc:
                # fundo quebrado não mata o episódio: log alto e cartão no lugar
                print(f"[video] cena {indice}: coleta do fundo falhou ({exc}); cartão zoompan no lugar", flush=True)
                bruto = None
            if bruto is None and ultimo_bruto is not None:
                # sem material novo: reaproveita o temático anterior em
                # outro trecho, nunca cartão sólido ocupando a cena
                bruto = pasta / f"bruto{indice}.mp4"
                try:
                    _rodar([
                        "-ss", f"{indice * 2.0:.1f}", "-i", str(ultimo_bruto),
                        "-t", f"{duracao:.2f}", "-vf",
                        f"scale={LARGURA}:{ALTURA}:force_original_aspect_ratio=increase,"
                        f"crop={LARGURA}:{ALTURA},fps={FPS},format=yuv420p",
                        "-an", "-c:v", "libx264", "-preset", "faster", "-crf", "20",
                        "-threads", "1", str(bruto),
                    ])
                except Exception as exc:
                    print(f"[video] cena {indice}: reaproveitar fundo falhou ({exc}); cartão zoompan no lugar", flush=True)
                    bruto = None
            if bruto is not None:
                ultimo_bruto = bruto
            gravou = False
            if bruto is not None:
                camada = pasta / f"cena{indice}.png"
                camada.write_bytes(
                    _cena(kicker, texto, estilo + indice, estilo * 13 + indice, veu=True)
                )
                try:
                    _rodar(
                        [
                            "-i", str(bruto), "-i", str(camada),
                            "-filter_complex", "[0:v][1:v]overlay=0:0,format=yuv420p",
                            "-t", f"{duracao:.2f}", "-c:v", "libx264", "-preset", "ultrafast",
                            "-crf", "20", "-threads", "1", str(pedaco),
                        ]
                    )
                    gravou = True
                except Exception as exc:
                    # fundo sem stream de vídeo/overlay quebrado: log alto,
                    # cartão zoompan no lugar e o episódio segue
                    print(f"[video] cena {indice}: fundo/overlay falhou ({exc}); cartão zoompan no lugar, episódio segue", flush=True)
            if not gravou:
                imagem = pasta / f"cena{indice}.png"
                imagem.write_bytes(_cena(kicker, texto, estilo + indice, estilo * 13 + indice))
                quadros = int(duracao * FPS)
                _rodar(
                    [
                        "-loop", "1", "-i", str(imagem), "-t", f"{duracao:.2f}",
                        "-vf", f"zoompan=z='min(zoom+0.0005,1.07)':d={quadros}:s={LARGURA}x{ALTURA}:fps={FPS},format=yuv420p",
                        "-c:v", "libx264", "-preset", "faster", "-crf", "20",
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
                    "-filter_complex", "[1:a]loudnorm=I=-14:TP=-1:LRA=11,aresample=44100,apad[a]",
                    "-map", "0:v", "-map", "[a]",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(destino),
                ]
            )
        else:
            _rodar(["-i", str(mudo), "-c", "copy", "-movflags", "+faststart", str(destino)])
    # sem capa colorida e sem arte sobreposta na abertura: o primeiro
    # quadro é o filme/foto do episódio, com o gancho falado por cima.
    # A capa do post é foto da caixa ou quadro bom, fora do corpo.
    return destino
