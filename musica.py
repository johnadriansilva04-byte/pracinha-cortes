"""Música clássica de domínio público para as peças do canal.

Só entra gravação cuja licença permite uso comercial: composição em domínio
público não basta se a gravação for nova. Cada faixa carrega a licença e a fonte,
e a lista de uso nasce só com CC0/domínio público.
"""

import json
import subprocess
from datetime import datetime
from pathlib import Path

import httpx
import imageio_ffmpeg

PASTA = Path("musicas")
ARQUIVO = "musicas.json"
LICENCAS_LIVRES = ("dominio_publico", "cc0", "public_domain", "pdm")

CATALOGO = (
    {
        "titulo": "Claro de Lua",
        "autor": "Claude Debussy",
        "obra": "Suite bergamasque, L. 75",
        "licenca": "dominio_publico",
        "fonte": "Musopen",
        "url": "https://musopen.org/music/1235-clair-de-lune/",
        "uso": "abertura de série e peça de memória",
    },
    {
        "titulo": "Gymnopédie nº 1",
        "autor": "Erik Satie",
        "obra": "Trois Gymnopédies",
        "licenca": "dominio_publico",
        "fonte": "Musopen",
        "url": "https://musopen.org/music/1292-3-gymnopedies/",
        "uso": "intervalo comercial, fundo de leitura de documento",
    },
    {
        "titulo": "Prelúdio em Dó maior, BWV 846",
        "autor": "Johann Sebastian Bach",
        "obra": "O Cravo Bem Temperado, livro I",
        "licenca": "dominio_publico",
        "fonte": "Musopen",
        "url": "https://musopen.org/music/1204-the-well-tempered-clavier-book-1/",
        "uso": "abertura do dia e assinatura do canal",
    },
    {
        "titulo": "Noturno em Mi bemol maior, op. 9 nº 2",
        "autor": "Frédéric Chopin",
        "obra": "Três noturnos, op. 9",
        "licenca": "dominio_publico",
        "fonte": "Musopen",
        "url": "https://musopen.org/music/1076-nocturnes-op-9/",
        "uso": "fecho de episódio e pedido de informação",
    },
    {
        "titulo": "Adágio para cordas",
        "autor": "Samuel Barber",
        "obra": "Adagio for Strings, op. 11",
        "licenca": "protegida",
        "fonte": "—",
        "url": "",
        "uso": "não usar: obra ainda protegida, fica na lista só como aviso",
    },
)


def _carregar() -> list[dict]:
    try:
        with open(ARQUIVO, encoding="utf-8") as arquivo:
            dados = json.load(arquivo)
            if isinstance(dados, list) and dados:
                return dados
    except Exception:
        pass
    return [dict(item) for item in CATALOGO]


def listar(somente_livres: bool = True) -> list[dict]:
    itens = _carregar()
    if somente_livres:
        itens = [i for i in itens if (i.get("licenca") or "").lower() in LICENCAS_LIVRES]
    return itens


def pode_usar(faixa: dict) -> bool:
    return (faixa.get("licenca") or "").lower() in LICENCAS_LIVRES


def escolher(indice: int = 0) -> dict | None:
    itens = listar()
    return itens[indice % len(itens)] if itens else None


def faixa_do_slot(hora: str = "") -> dict | None:
    """A faixa do intervalo: roda em ordem, mudando a cada dia."""
    itens = listar()
    if not itens:
        return None
    dia = datetime.now().timetuple().tm_yday
    return itens[(dia + len(hora)) % len(itens)]


def _ffmpeg() -> str:
    return imageio_ffmpeg.get_ffmpeg_exe()


def _duracao(arquivo: Path) -> float:
    import re

    try:
        saida = subprocess.run([_ffmpeg(), "-i", str(arquivo)], capture_output=True, text=True, timeout=30)
    except Exception:
        return 0.0
    achado = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", saida.stderr)
    if not achado:
        return 0.0
    return int(achado.group(1)) * 3600 + int(achado.group(2)) * 60 + float(achado.group(3))


def _slug(texto: str) -> str:
    limpo = "".join(c if c.isalnum() else "-" for c in texto.lower())
    return "-".join(parte for parte in limpo.split("-") if parte)


def arquivo_local(faixa: dict | None) -> Path | None:
    """O arquivo baixado, se já estiver na pasta de músicas."""
    if not faixa:
        return None
    alvo = PASTA / (faixa.get("arquivo") or f"{_slug(faixa['titulo'])}.mp3")
    return alvo if alvo.exists() else None


def baixar(faixa: dict, destino: Path | None = None) -> Path | None:
    """Baixa quando a fonte entrega link direto e a licença permite."""
    if not faixa or not pode_usar(faixa) or not faixa.get("url", "").endswith((".mp3", ".ogg", ".flac")):
        return None
    destino = destino or PASTA / f"{_slug(faixa['titulo'])}.mp3"
    destino.parent.mkdir(parents=True, exist_ok=True)
    try:
        with httpx.stream("GET", faixa["url"], timeout=120, follow_redirects=True) as resposta:
            if resposta.status_code >= 300:
                return None
            with open(destino, "wb") as arquivo:
                for pedaco in resposta.iter_bytes():
                    arquivo.write(pedaco)
    except Exception:
        return None
    return destino


USO = Path("musicas-uso.json")


def _proxima_faixa() -> dict | None:
    """Rodízio: cada peça pega a faixa seguinte, para a abertura nunca repetir."""
    itens = [i for i in listar() if arquivo_local(i)]
    if not itens:
        return None
    try:
        ultimo = int(json.loads(USO.read_text(encoding="utf-8")).get("ultimo", -1))
    except Exception:
        ultimo = -1
    escolhida = itens[(ultimo + 1) % len(itens)]
    try:
        USO.write_text(json.dumps({"ultimo": (ultimo + 1) % len(itens)}), encoding="utf-8")
    except OSError:
        pass
    return escolhida


CONSULTA = (
    'collection:78rpm AND (subject:"Brazil" OR subject:"samba" OR subject:"choro" '
    'OR subject:"modinha" OR subject:"baiao") AND date:[1900-01-01 TO 1928-12-31]'
)


def repor(quantidade: int = 3) -> int:
    """Baixa faixas novas para a abertura nunca repetir: o acervo cresce sozinho."""
    import random

    conhecidos = {i.get("fonte", "") for i in _carregar()}
    try:
        busca = httpx.get(
            "https://archive.org/advancedsearch.php",
            params={"q": CONSULTA, "fl[]": ["identifier", "title", "date"],
                    "rows": 40, "output": "json"},
            timeout=15,
        ).json()
    except Exception as exc:
        print(f"[musica] busca no archive falhou: {exc}", flush=True)
        return 0
    candidatos = [d for d in busca.get("response", {}).get("docs", [])
                  if f"Internet Archive · {d['identifier']}" not in conhecidos]
    random.shuffle(candidatos)
    novos = 0
    itens = _carregar()
    for doc in candidatos:
        if novos >= quantidade:
            break
        try:
            meta = httpx.get(f"https://archive.org/metadata/{doc['identifier']}", timeout=15).json()
        except Exception as exc:
            print(f"[musica] metadata {doc.get('identifier')} falhou, próximo: {exc}", flush=True)
            continue
        licenca = ((meta.get("metadata") or {}).get("licenseurl") or "")
        if "publicdomain" not in licenca:
            continue  # só entra gravação liberada para uso comercial
        audios = [f for f in meta.get("files", []) if f.get("name", "").endswith(".mp3")]
        if not audios:
            continue
        arquivo = audios[0]["name"]
        titulo = " ".join(str(meta["metadata"].get("title") or doc["identifier"]).split())[:60]
        faixa = {
            "titulo": titulo,
            "autor": "gravação brasileira de 78 rpm",
            "obra": str(meta["metadata"].get("date") or doc.get("date") or "")[:4],
            "licenca": "dominio_publico",
            "fonte": f"Internet Archive · {doc['identifier']}",
            "url": f"https://archive.org/download/{doc['identifier']}/{arquivo}",
            "uso": "abertura e fecho das peças, baixa por baixo da fala",
            "arquivo": f"{_slug(titulo)}.mp3",
        }
        destino = baixar(faixa)
        if not destino:
            continue
        itens.append(faixa)
        novos += 1
    if novos:
        try:
            Path(ARQUIVO).write_text(json.dumps(itens, ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError:
            pass
        print(f"[musica] {novos} faixa(s) nova(s) no acervo", flush=True)
    return novos


# alvo de loudness do padrão: -14 LUFS, pico verdadeiro em -1 dB
ALVO_LUFS = -14
ALVO_TP = -1


def _tem_audio(video: Path) -> bool:
    """O vídeo tem stream de áudio? Sem isso [0:a] não existe e o ffmpeg morre."""
    try:
        resultado = subprocess.run(
            [_ffmpeg(), "-i", str(video)], capture_output=True, text=True, timeout=30
        )
    except Exception as exc:
        print(f"[musica] não deu pra sondar o áudio de {video}: {exc}", flush=True)
        return False
    return "Audio:" in resultado.stderr


def _mixagem_final(com_voz: bool = True) -> str:
    """Voz em primeiro plano: a cama abaixa sozinha quando a fala entra (ducking)
    e o conjunto fecha no alvo de loudness, sem clipping.

    Sem stream de áudio no vídeo não há voz pra ducking: a cama entra
    sozinha como trilha, no mesmo alvo de loudness."""
    if not com_voz:
        return f"[bed]loudnorm=I={ALVO_LUFS}:TP={ALVO_TP}:LRA=11,aresample=44100[a]"
    return (
        "[0:a]asplit=2[voz][sc];"
        "[bed][sc]sidechaincompress=threshold=0.05:ratio=3:attack=20:release=300[duck];"
        f"[voz][duck]amix=inputs=2:duration=first:normalize=0,"
        f"loudnorm=I={ALVO_LUFS}:TP={ALVO_TP}:LRA=11,aresample=44100[a]"
    )


def _cama_sintetica(video: Path, destino: Path, total: float) -> Path | None:
    """Sem faixa no acervo, cama gerada na hora: vídeo nunca sai com silêncio morto.

    Era o defeito ouvido: abertura muda, pausas mudas entre frases e fim
    mudo, porque a trilha dependia de faixa baixada e simplesmente não entrava.
    Acorde audível de verdade: perceptível nas pausas e sob a voz sem competir, ducking leve por cima.
    """
    com_voz = _tem_audio(video)
    if not com_voz:
        print("[musica] vídeo sem stream de áudio: cama entra sozinha como trilha", flush=True)
    filtro = (
        "[1:a][2:a][3:a]amix=inputs=3:normalize=0,volume=0.22,lowpass=f=1200,"
        "tremolo=f=0.2:d=0.4,afade=t=in:st=0:d=0.5,"
        f"afade=t=out:st={max(0.0, total - 1.2):.2f}:d=1.2[bed];" + _mixagem_final(com_voz)
    )
    try:
        subprocess.run(
            [_ffmpeg(), "-y", "-i", str(video),
             "-f", "lavfi", "-i", "sine=frequency=110:sample_rate=44100",
             "-f", "lavfi", "-i", "sine=frequency=164.81:sample_rate=44100",
             "-f", "lavfi", "-i", "sine=frequency=220:sample_rate=44100",
             "-filter_complex", filtro, "-map", "0:v", "-map", "[a]",
             "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", str(destino)],
            capture_output=True, text=True, check=True, timeout=180,
        )
    except Exception as exc:
        print(f"[musica] cama de reserva não entrou: {exc}", flush=True)
        return None
    return destino


def trilha(
    video: Path,
    destino: Path,
    abertura: float,
    fecho: float = 3.0,
    alto: float = 0.32,
    baixo: float = 0.12,
    fala: float = 0.0,
) -> Path | None:
    """Música de fundo: entra forte na abertura, abaixa sob a fala e volta no fim.

    `fala` é quanto tempo de voz existe no vídeo; sem fala, a música só embala a
    abertura e o fecho, e o miolo fica no volume de conversa. Sem faixa
    disponível entra a cama sintética: silêncio morto não é opção.
    """
    total_video = _duracao(video)
    if total_video <= 1:
        return None
    if not _tem_audio(video):
        # sem [0:a] a mixagem com faixa morre no ffmpeg: cama sozinha é a trilha
        print("[musica] vídeo sem stream de áudio: cama entra sozinha como trilha", flush=True)
        return _cama_sintetica(video, destino, total_video)
    total = len(listar())
    if total < 40 and (total < 12 or total % 5 == 0):
        try:  # acervo cresce sozinho: cada cinco peças, entra faixa nova
            import threading

            threading.Thread(target=repor, args=(2 if total < 12 else 1,), daemon=True).start()
        except Exception:
            pass
    faixa = _proxima_faixa()
    arquivo = (arquivo_local(faixa) or baixar(faixa)) if faixa else None
    if not arquivo:
        return _cama_sintetica(video, destino, total_video)
    total = total_video
    trecho = min(total + 1.0, _duracao(arquivo) - 0.5)
    if trecho <= abertura:
        return _cama_sintetica(video, destino, total_video)
    # cada peça começa num ponto diferente da mesma faixa: a abertura nunca é igual
    inicio = (int(datetime.now().timestamp() * 7) % max(1, int(_duracao(arquivo) - trecho)))
    fim_alto = max(abertura + 1.0, total - fecho)
    curva = (
        f"if(lt(t,{abertura}),{alto},"
        f"if(lt(t,{abertura + 0.6}),{alto}-({alto}-{baixo})*(t-{abertura})/0.6,"
        f"if(lt(t,{fim_alto - 0.8}),{baixo},"
        f"if(lt(t,{fim_alto}),{baixo}+({alto}-{baixo})*(t-({fim_alto - 0.8}))/0.8,{alto}))))"
    )
    filtro = (
        f"[1:a]atrim=start={inicio}:duration={trecho:.2f},asetpts=N/SR/TB,"
        "highpass=f=80,lowpass=f=6000,"  # tira ronco e chiado da gravação antiga
        f"volume=3dB,"
        f"volume='{curva}':eval=frame,"
        f"afade=t=in:st=0:d=0.5,afade=t=out:st={max(0.0, total - 1.2):.2f}:d=1.2[bed];"
        + _mixagem_final()
    )
    try:
        subprocess.run(
            [_ffmpeg(), "-y", "-i", str(video), "-i", str(arquivo),
             "-filter_complex", filtro, "-map", "0:v", "-map", "[a]",
             "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", str(destino)],
            capture_output=True, text=True, check=True, timeout=180,
        )
    except Exception as exc:
        print(f"[musica] trilha não entrou: {exc}", flush=True)
        return _cama_sintetica(video, destino, total_video)
    return destino

def contexto() -> str:
    itens = listar()
    if not itens:
        return ""
    linhas = [f"- {i['titulo']} ({i['autor']}) · {i['uso']}" for i in itens]
    return (
        "MÚSICA CLÁSSICA DE USO LIVRE (domínio público; cite a faixa, nunca invente "
        "título nem autor):\n" + "\n".join(linhas)
    )
