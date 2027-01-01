"""Audiovisual: corta e junta, narra, legenda, música, capa, conferência.

Pauta única do dono (01/01/2027): vinheta "ESTAMOS NO MESMO MUNDO?"
antes de todo episódio, subtítulo do tema escrito E narrado na
mesma voz do corpo, transição suave, brasão Pracinha no canto o
vídeo inteiro e vinheta alterada de volta no fecho. Corpo com filme
do tema, abertura "Você sabe o que aconteceu?", fecho em variação,
retorno à pergunta e CTA seguir/comentar MUNDO. Kids fora.
"""
import base64
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from . import disco

from . import clipes, erros, fala, fontes, melhores, sfx

# Acervo de trilha: som gravado até 1926 é domínio público nos Estados
# Unidos (Music Modernization Act), então o Great 78 Project do archive.org
# serve para uso comercial. São ~29 mil gravações e o catálogo é baixado
# sozinho; o CATALOGO aqui embaixo é só a reserva para quando a rede cai.
CATALOGO = (
    {"titulo": "Banda do Batalhão Naval — Capitão Caçula (1918)",
     "licenca": "dominio_publico",
     "url": "https://archive.org/download/sem-titulo_202208/sem-t%C3%ADtulo.mp3"},
    {"titulo": "Ernesto Nazareth — Bregeiro (1914)",
     "licenca": "dominio_publico",
     "url": "https://archive.org/download/ErnestoNazareth-Bregeiro/"
            "Ernesto_Nazareth-Bregeiro-Victor_17607-June_15_1914.mp3"},
    {"titulo": "Zezé (polca, 1910)",
     "licenca": "dominio_publico",
     "url": "https://archive.org/download/PolcaZeze/JooAntnioRomo-Zezpolca.mp3"},
    {"titulo": "Saudades de Moacyr (1912)",
     "licenca": "dominio_publico",
     "url": "https://archive.org/download/saudades-moacyr/saudades-moacyr.mp3"},
    {"titulo": "Estás Melhor? — Banda da Casa Edison (1908)",
     "licenca": "dominio_publico",
     "url": "https://archive.org/download/estasmelhor1908/estas-melhor.mp3"},
    {"titulo": "Iracema (1912)",
     "licenca": "dominio_publico",
     "url": "https://archive.org/download/iracema_20220515/iracema.mp3"},
    {"titulo": "Canção da Cavalaria — Banda do Corpo de Bombeiros (1918)",
     "licenca": "dominio_publico",
     "url": "https://archive.org/download/cancaocavalaria/FILE0001.mp3"},
    {"titulo": "Daynéa (1912)",
     "licenca": "dominio_publico",
     "url": "https://archive.org/download/loc-jukebox-8551-dayn-a/"
            "jukebox-8551_dayn-a.mp3"},
)
MUSICA = CATALOGO[0]        # compatibilidade: quem importava a faixa única
MUSICAS = list(CATALOGO)

USO = "musicas-uso.json"            # últimas tocadas: o sorteio não repete
CATALOGO_ARQUIVO = "musicas-catalogo.json"
URLS_ARQUIVO = "musicas-urls.json"  # id do archive.org -> mp3 (não reconsulta)
CATALOGO_MAX = 5000
CATALOGO_DIAS = 7
MEMORIA = 200
BUSCA = "https://archive.org/advancedsearch.php"
META = "https://archive.org/metadata/"
BAIXAR = "https://archive.org/download/"
CONSULTA = ("collection:(georgeblood) "
            "AND date:[1900-01-01 TO 1926-12-31]")
FALA = ("spoken", "speech", "comedy", "sermon", "lecture", "poetry reading")

GANCHO_S = 2.0        # abertura com cor viva, SEM zoom: o zoom
# cortava as bordas e o dono reprovou (27/12). Enquadramento
# inteiro sempre: clipes.filtro_enquadrar.
SALTO_CTA = 0.8       # +5dB na trilha nos últimos 3s (fecho do CTA)


def _pasta_dados() -> Path:
    bruto = (os.environ.get("DATA_DIR") or "").strip()
    pasta = (Path(bruto) if bruto
             else Path(__file__).resolve().parent.parent / "dados")
    try:
        pasta.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    return pasta


def _ler_json(arquivo: Path, padrao):
    try:
        return json.loads(arquivo.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return padrao


def _gravar_json(arquivo: Path, dados) -> None:
    try:
        arquivo.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def _get_json(url: str, teto: int = 60):
    req = urllib.request.Request(url, headers={"User-Agent": "PracinhaNovo/1.0"})
    with urllib.request.urlopen(req, timeout=teto) as r:
        return json.loads(r.read().decode("utf-8"))


def _pasta_musicas() -> list:
    """Faixas do dono: MUSICAS_PASTA ou <dados>/musicas. Milhares cabem aqui."""
    bruto = (os.environ.get("MUSICAS_PASTA") or "").strip()
    alvo = Path(bruto) if bruto else _pasta_dados() / "musicas"
    try:
        return [{"titulo": p.stem, "url": str(p), "licenca": "do_dono",
                 "fonte": "pasta"}
                for p in sorted(alvo.glob("*.mp3")) if p.is_file()]
    except OSError:
        return []


def _extras() -> list:
    """Faixas avulsas do dono: MUSICAS_EXTRA (JSON) e musicas.json nos dados."""
    origens = []
    bruto = (os.environ.get("MUSICAS_EXTRA") or "").strip()
    if bruto:
        try:
            origens.append(json.loads(bruto))
        except ValueError:
            pass
    dados = _ler_json(_pasta_dados() / "musicas.json", None)
    if dados is not None:
        origens.append(dados)
    itens = []
    for origem in origens:
        if isinstance(origem, dict):
            origem = [origem]
        for item in origem if isinstance(origem, list) else []:
            if isinstance(item, dict) and str(item.get("url") or "").strip():
                itens.append(item)
    return itens


def _acervo() -> list:
    """O que toca sem rede: reserva embutida, faixas avulsas e a pasta."""
    vistos, itens = set(), []
    for item in list(CATALOGO) + _extras() + _pasta_musicas():
        url = str(item.get("url") or "").strip()
        if not url or url in vistos:
            continue
        vistos.add(url)
        itens.append(dict(item, url=url))
    return itens


def _buscar_catalogo() -> list:
    if os.environ.get("BUSCA_DESLIGADA"):
        return []
    itens, pagina = [], 1
    while len(itens) < CATALOGO_MAX:
        params = [("q", CONSULTA), ("fl[]", "identifier"), ("fl[]", "title"),
                  ("fl[]", "date"), ("fl[]", "subject"), ("rows", "1000"),
                  ("page", str(pagina)), ("output", "json")]
        dados = _get_json(f"{BUSCA}?{urllib.parse.urlencode(params)}")
        docs = ((dados or {}).get("response") or {}).get("docs") or []
        if not docs:
            break
        for doc in docs:
            ident = str(doc.get("identifier") or "")
            assunto = " ".join(str(s) for s in (doc.get("subject") or []))
            if not ident or any(p in assunto.lower() for p in FALA):
                continue
            itens.append({"id": ident,
                          "titulo": str(doc.get("title") or ident),
                          "ano": str(doc.get("date") or "")[:4]})
        pagina += 1
    return itens[:CATALOGO_MAX]


def _catalogo(renovar: bool = False) -> list:
    """Identificadores do Great 78 Project, guardados por uma semana."""
    arquivo = _pasta_dados() / CATALOGO_ARQUIVO
    guardado = _ler_json(arquivo, {}) or {}
    itens = guardado.get("itens") or []
    idade = time.time() - float(guardado.get("baixado_em") or 0)
    if itens and not renovar and idade < CATALOGO_DIAS * 86400:
        return itens
    try:
        novos = _buscar_catalogo()
    except Exception as exc:
        print(f"[midia] catálogo do archive.org fora: {exc}", flush=True)
        return itens
    if novos:
        _gravar_json(arquivo, {"baixado_em": time.time(), "itens": novos})
        return novos
    return itens


def _viva(url: str) -> bool:
    try:
        req = urllib.request.Request(url, method="HEAD",
                                     headers={"User-Agent": "PracinhaNovo/1.0"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return (r.status == 200
                    and "audio" in str(r.headers.get("Content-Type") or "")
                    and int(r.headers.get("Content-Length") or 0) > 300_000)
    except Exception:
        return False


def _resolver(item: dict) -> dict | None:
    """Item do archive.org vira URL de mp3; a resposta fica em cache."""
    if str(item.get("url") or "").startswith(("http", "/")):
        return item
    ident = str(item.get("id") or "")
    if not ident:
        return None
    urls = _ler_json(_pasta_dados() / URLS_ARQUIVO, {}) or {}
    url = str(urls.get(ident) or "")
    if not url:
        try:
            meta = _get_json(f"{META}{ident}")
        except Exception:
            return None
        for arquivo in meta.get("files") or []:
            nome = str(arquivo.get("name") or "")
            if nome.lower().endswith(".mp3") and int(arquivo.get("size") or 0) > 300_000:
                url = f"{BAIXAR}{ident}/{urllib.parse.quote(nome)}"
                break
        if not url:
            return None
        urls[ident] = url
        _gravar_json(_pasta_dados() / URLS_ARQUIVO, urls)
    if not _viva(url):
        return None
    return {"titulo": item.get("titulo") or ident, "url": url,
            "licenca": "dominio_publico", "fonte": f"archive.org/{ident}"}


def _ultimas() -> list:
    dados = _ler_json(_pasta_dados() / USO, {}) or {}
    ultimas = dados.get("ultimas") if isinstance(dados, dict) else None
    return [str(u) for u in ultimas] if isinstance(ultimas, list) else []


def _registrar_uso(trilha) -> None:
    """Guarda a faixa que tocou, para o sorteio não repetir."""
    url = (trilha.get("url") if isinstance(trilha, dict)
           else str(trilha or "")).strip()
    if not url:
        return
    ultimas = [url] + [u for u in _ultimas() if u != url]
    _gravar_json(_pasta_dados() / USO, {"ultimas": ultimas[:MEMORIA]})


def _sorteio(ultimas: set) -> dict | None:
    """Sorteia entre as milhares do catálogo; a pasta do dono vem primeiro."""
    for origem in (_pasta_musicas(), _catalogo()):
        livres = [i for i in origem
                  if str(i.get("url") or i.get("id")) not in ultimas]
        if livres:
            return random.choice(livres)
    locais = [f for f in _acervo() if f["url"] not in ultimas]
    return random.choice(locais or _acervo() or [MUSICA])


def _trilha(serie: str = "") -> dict:
    """Trilha do vídeo: mapa por série manda; sem mapa, sorteio sem repetir.

    O acervo tem milhares de gravações do archive.org (som gravado até
    1926 é domínio público) e o sorteio evita as MEMORIA últimas: vídeo
    seguido nunca sai com a mesma música. Sem rede, vale a reserva.
    """
    bruto = (os.environ.get("MUSICAS_SERIE") or "").strip()
    if bruto:
        try:
            mapa = json.loads(bruto)
        except ValueError:
            mapa = {}
        item = mapa.get(serie or "") if isinstance(mapa, dict) else None
        if isinstance(item, dict) and item.get("url"):
            return item
    ultimas = set(_ultimas())
    for _ in range(4):
        candidato = _sorteio(ultimas)
        if not candidato:
            break
        chave = str(candidato.get("url") or candidato.get("id") or "")
        faixa = _resolver(candidato)
        if faixa and faixa["url"] not in ultimas:
            return faixa
        ultimas.add(chave)
    return _resolver(MUSICA) or MUSICA


def rodar(cmd, teto, etapa):
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=teto)
    if r.returncode != 0:
        raise RuntimeError(f"{etapa}: {r.stderr.strip()[-400:]}")
    return r


def duracao(arquivo):
    r = rodar(["ffprobe", "-v", "error", "-show_entries", "format=duration",
               "-of", "csv=p=0", str(arquivo)], 60, "ffprobe")
    return float(r.stdout.strip())


def aprovar_roteiro(roteiro):
    if not isinstance(roteiro, dict) or not str(roteiro.get("roteiro") or "").strip():
        raise erros.PedidoInvalido(
            "ROTEIRO_VAZIO", "roteiro vazio: falta o texto falado",
            campo="roteiro", acao="mande o texto falado em roteiro.roteiro")
    texto = " ".join(str(roteiro["roteiro"]).split())
    texto = aplicar_fecho(texto, roteiro.get("tema") or texto)
    palavras = len(texto.split())
    problemas = []
    if not 85 <= palavras <= 150:
        problemas.append(f"{palavras} palavras fora de 85-150")
    if texto.lower().count("comenta a palavra") != 1:
        problemas.append("CTA nao e unico")
    if not texto.startswith("Você sabe o que aconteceu?"):
        problemas.append("abertura fora da pauta: falta 'Você sabe o que aconteceu?'")
    if "Estamos no mesmo mundo?" not in texto:
        problemas.append("falta retorno 'Estamos no mesmo mundo?'")
    if "Segue aqui e comenta a palavra MUNDO" not in texto:
        problemas.append("CTA fora da pauta: seguir + comentar MUNDO")
    if "sim ou não" in texto.lower():
        problemas.append("frase pronta proibida")
    if "?" not in texto:
        problemas.append("sem pergunta especifica")
    falado = fala.normalizar(texto, cta=roteiro.get("cta") or "")
    problemas += fala.problemas(falado)
    if problemas:
        raise erros.PedidoInvalido(
            "ROTEIRO_INVALIDO",
            "roteiro reprovado: " + "; ".join(problemas),
            campo="roteiro",
            acao=("85-150 palavras, abertura 'Você sabe o que "
                  "aconteceu?', retorno 'Estamos no mesmo mundo?' e "
                  "CTA seguir/comentar MUNDO"),
            detalhes=problemas)
    return {**roteiro, "roteiro": texto, "palavras": palavras,
            "texto_falado": falado, "fecho_mesmo_mundo": fecho_de(texto),
            "aprovado": True}


def selecionar(filme, segundos=44, roteiro=None, teto=300):
    """Só escolhe as janelas do filme; não renderiza o corte inteiro.

    O caminho do Muse corta cada janela em clipe curto; renderizar o
    corte de 44s antes seria trabalho jogado fora.
    """
    if not filme.get("aprovado"):
        raise RuntimeError("selecionar: filme nao aprovado")
    selecao = melhores.selecionar(
        filme["arquivo"], filme["duracao_s"], segundos,
        roteiro=roteiro, teto=teto)
    return {
        "trechos": selecao["trechos"],
        "janelas_aprovadas": selecao["janelas_aprovadas"],
        "aprovado": True,
    }


def cortar(filme, destino: Path, segundos=52, teto=300, roteiro=None,
           audio_original=False):
    """Melhores partes do filme, cena a cena, em 9:16.

    Nada de inicio fixo: melhores.selecionar mede movimento, nitidez,
    contraste e rosto/acao, reprova solido/cartao/creditos e casa cada
    cena do roteiro com o trecho. Sem trecho bom, erro alto aqui -
    filme fora do tema nao chega na fila.
    """
    if not filme.get("aprovado"):
        raise RuntimeError("corte: filme nao aprovado")
    selecao = melhores.selecionar(
        filme["arquivo"], filme["duracao_s"], segundos,
        roteiro=roteiro, teto=teto)
    entradas, filtros = [], []
    for i, trecho in enumerate(selecao["trechos"]):
        entradas += ["-ss", str(trecho["inicio_s"]), "-t",
                     str(trecho["duracao_s"]), "-i", filme["arquivo"]]
        filtros.append(
            f"[{i}:v]fps=30,eq=brightness=0.10:contrast=1.08[cin{i}];"
            + clipes.filtro_enquadrar(f"cin{i}", f"v{i}",
                                      prefixo=f"c{i}"))
        if audio_original:
            # Horário Kids: o desenho já vem com fala; o corte leva
            # o áudio original junto, sem narração por cima.
            filtros.append(f"[{i}:a]aresample=48000[a{i}]")
    n = len(selecao["trechos"])
    if audio_original:
        filtros.append("".join(f"[v{i}][a{i}]" for i in range(n))
                       + f"concat=n={n}:v=1:a=1[vout][aout]")
        saida_audio = ["-map", "[aout]", "-c:a", "aac", "-b:a", "160k"]
    else:
        filtros.append("".join(f"[v{i}]" for i in range(n))
                       + f"concat=n={n}:v=1:a=0[vout]")
        saida_audio = ["-an"]
    rodar(["ffmpeg", "-y", "-v", "error"] + entradas +
          ["-filter_complex", ";".join(filtros), "-map", "[vout]"]
          + saida_audio +
          ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
           "-threads", "2", str(destino)], teto, "corte")
    # Movimento provado no corte final: sem congelamento >=2s.
    r = subprocess.run(
        ["ffmpeg", "-i", str(destino), "-vf", "freezedetect=n=-50dB:d=2",
         "-f", "null", "-"], capture_output=True, text=True, timeout=180)
    paradas = r.stderr.count("freeze_start")
    if paradas:
        raise RuntimeError(f"corte reprovado: {paradas} congelamento(s)")
    return {"arquivo": str(destino), "duracao_s": duracao(destino),
            "trechos": selecao["trechos"],
            "janelas_aprovadas": selecao["janelas_aprovadas"],
            "congelamentos": 0, "aprovado": True}


def _python_piper():
    candidatos = [sys.executable,
                  str(Path.home() / "workspace/projects/.venv-pracinha/bin/python")]
    for py in candidatos:
        r = subprocess.run([py, "-c", "import piper"], capture_output=True, timeout=60)
        if r.returncode == 0:
            return py
    raise RuntimeError("voz: piper nao encontrado")


# Janela de duração do reel: voz e montagem leem daqui. Em 24/12 a voz
# passou a aceitar 30-46s e a montagem ficou presa em 35-50s — voz de
# 32s era aprovada e morria no montar com "fora de 35-50s".
CORPO_MIN_S, CORPO_MAX_S = 30.0, 46.0
VINHETA_S = 4.467
TRANSICAO_S = 0.45          # xfade/acrossfade corpo->fecho
# Dono 01/01/2027: vinheta roda INTEIRA (som e imagem), só no fim
# segura o último quadro um tempinho pro subtítulo ser falado, e a
# conversão pro vídeo é rápida mas suave (0,70s, sem corte seco).
TRANSICAO_VINHETA_S = 0.70
SUBTITULO_SEGURA_S = 2.6    # último quadro da vinheta + título falado
VINHETA_FECHO_S = 2.2       # vinheta alterada que volta no fim
SUBTITULO_INICIO_S = VINHETA_S  # depois da vinheta inteira, nunca por cima
BRASAO_LADO, BRASAO_MARGEM = 112, 18
_IDENTIDADE_S = (VINHETA_S + SUBTITULO_SEGURA_S + VINHETA_FECHO_S
                 - 2 * TRANSICAO_VINHETA_S - TRANSICAO_S)
DUR_MIN_S = CORPO_MIN_S + _IDENTIDADE_S
DUR_MAX_S = CORPO_MAX_S + _IDENTIDADE_S
VINHETAS = ("vinheta-a.mp4", "vinheta-b.mp4")

# Fecho em variação (dono 01/01/2027): a mesma pergunta volta de
# jeitos diferentes, sempre antes do retorno + CTA único MUNDO.
# Espelho em pracinha/novo/mundo.py — mudou aqui, muda lá.
FECHOS_MESMO_MUNDO = (
    "E sabe o que é mais bizarro de tudo isso? Foi uma inteligência "
    "artificial que produziu esse vídeo totalmente sozinha. Imagine.",
    "Se até eu, o Pracinha, vejo isso, por que vocês não veem?",
    "Isso não era pra você ver. Mas você viu. E agora?",
    "Mesmo planeta, mundos diferentes. Isso aconteceu de verdade.",
)


def fecho_para(semente=""):
    indice = hashlib.sha256(str(semente or "mundo").encode()).digest()[0]
    return FECHOS_MESMO_MUNDO[indice % len(FECHOS_MESMO_MUNDO)]


def fecho_de(texto):
    for fecho in FECHOS_MESMO_MUNDO:
        if fecho in str(texto or ""):
            return fecho
    return ""


def aplicar_fecho(texto, semente=""):
    """Idempotente: tira fecho/retorno/CTA velhos e fecha no padrão.

    Ordem do fecho: variação -> "Estamos no mesmo mundo?" -> seguir
    + comentar MUNDO. Um CTA só, sempre a mesma palavra.
    """
    texto = " ".join(str(texto or "").split()).strip()
    texto = re.sub(r"\s*(?:Segue aqui e\s+)?[Cc]omenta\b.*$", "",
                   texto).strip()
    texto = re.sub(r"\s*Estamos no mesmo mundo\?\s*$", "", texto,
                   flags=re.IGNORECASE).strip()
    for fecho in FECHOS_MESMO_MUNDO:
        texto = texto.replace(fecho, "").strip()
    texto = " ".join(texto.split())
    if texto and texto[-1] not in ".?!":
        texto += "."
    fecho = fecho_para(semente or texto)
    return (f"{texto} {fecho} Estamos no mesmo mundo? Segue aqui e "
            "comenta a palavra MUNDO que eu te mando o resto no "
            "direct.").strip()


def _subtitulo_vinheta(tema=""):
    """Tema curto da vinheta, cortado em palavra inteira.

    Título é "Epstein e Trump", nunca "versus" (dono 01/01/2027):
    roteiro que vier com versus/vs sai com "e" no escrito e no falado.
    """
    texto = re.sub(r"\s+", " ", str(tema or "")).strip(" .")
    texto = re.sub(r"\b(?:versus|vs\.?)\b", "e", texto,
                   flags=re.IGNORECASE)
    if len(texto) > 42:
        texto = texto[:42].rsplit(" ", 1)[0].strip(" ,;:-")
    return texto or "Pracinha"


def _asset_mundo(nome):
    """Asset de identidade: .b64 no repo, decodificado pro cache."""
    pasta = Path(__file__).resolve().parent.parent / "assets" / "mundo"
    arquivo = pasta / nome
    if arquivo.exists():
        return arquivo
    codificado = pasta / (nome + ".b64")
    if not codificado.exists():
        raise RuntimeError(f"identidade mesmo mundo ausente: {codificado}")
    cache = _pasta_dados() / "mundo-vinhetas"
    cache.mkdir(parents=True, exist_ok=True)
    destino = cache / nome
    dados = base64.b64decode(codificado.read_bytes())
    if not destino.exists() or destino.stat().st_size != len(dados):
        temporario = cache / (nome + ".tmp")
        temporario.write_bytes(dados)
        temporario.replace(destino)
    return destino


def brasao_para():
    """Brasão Pracinha (cobra fumando FEB), sempre o mesmo arquivo."""
    return _asset_mundo("brasao-pracinha.png")


def _variacao_vinheta(semente):
    """Variacao deterministica por episodio: cor da vinheta de
    abertura e volume do whoosh de entrada mudam a cada chave —
    mesmo episodio repete a mesma cara (pedido do dono 01/01/2027)."""
    h = hashlib.sha256(str(semente or "mundo").encode()).digest()
    rng = random.Random(int.from_bytes(h[:8], "big"))
    return {
        "eq": (f"eq=brightness={rng.uniform(-0.04, 0.04):+.3f}"
               f":contrast={rng.uniform(0.94, 1.10):.3f}"
               f":saturation={rng.uniform(0.88, 1.18):.3f}"
               f":gamma={rng.uniform(0.94, 1.06):.3f}"),
        "hue": f"hue=h={rng.uniform(-8, 8):+.1f}",
        "cor": (f"colorbalance=rs={rng.uniform(-0.05, 0.05):+.3f}"
                f":gs={rng.uniform(-0.04, 0.04):+.3f}"
                f":bs={rng.uniform(-0.05, 0.05):+.3f}"),
        "whoosh": round(rng.uniform(0.22, 0.45), 2),
    }


def vinheta_para(semente=""):
    """Uma das vinhetas do dono, rodízio determinístico sobre todas
    as bases: assets do repo + mp4s da pasta montada VINHETAS_DIR
    (o dono joga vinheta nova na pasta sem rebuild)."""
    bases = [_asset_mundo(n) for n in VINHETAS]
    extra = Path(os.environ.get("VINHETAS_DIR") or "/vinhetas")
    if extra.is_dir():
        bases += sorted(extra.glob("*.mp4"))
    h = hashlib.sha256(str(semente or "mundo").encode()).digest()
    return bases[h[0] % len(bases)]



# Título do subtítulo tem dois climas (dono 01/01/2027): notícia
# ruim entra com sangue escorrendo do título; notícia boa, azul
# claro brilhando. Quem escreve o roteiro pode mandar clima=
# "ruim"/"boa"; sem isso, o motor lê o tema/contexto.
_CLIMA_RUIM = ("epstein", "crime", "morte", "morreu", "assassin",
               "guerra", "ataque", "bombardeio", "tragédia", "tragedia",
               "desastre", "abuso", "violência", "violencia", "preso",
               "prisão", "prisao", "condenad", "escândalo", "escandalo",
               "corrup", "fraude", "roubo", "sequestro", "invasão",
               "invasao", "genocídio", "genocidio", "sangue", "luto",
               "desaparec", "vítima", "vitima", "terror")
_CLIMA_BOM = ("conquista", "vitória", "vitoria", "descoberta",
              "invenção", "invencao", "cura", "salvou", "herói",
              "heroi", "heroína", "heroina", "prêmio", "premio",
              "recorde", "esperança", "esperanca", "liberdade",
              "paz", "milagre", "genial", "primeira", "primeiro")


def clima_titulo(texto="", clima="", contexto=""):
    """'ruim' (sangue) ou 'boa' (azul claro) pro título da vinheta."""
    pedido = str(clima or "").strip().lower()
    if pedido in ("ruim", "má", "ma", "negativa", "sangue", "vermelho"):
        return "ruim"
    if pedido in ("boa", "bom", "positiva", "azul", "azul-claro"):
        return "boa"
    lido = f"{texto} {contexto}".lower()
    if any(p in lido for p in _CLIMA_RUIM):
        return "ruim"
    return "boa"


def _titulo_png(texto, clima, destino: Path, largura, altura):
    """Título transparente: sangue escorrendo (ruim) ou azul claro.

    PNG por cima do último quadro da vinheta; o sangue são filetes
    e gotas descendo das letras, o azul é brilho suave atrás.
    """
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    img = Image.new("RGBA", (largura, altura), (0, 0, 0, 0))
    desenho = ImageDraw.Draw(img)
    fonte_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    tamanho = 58 if largura >= altura else 64
    while tamanho > 28:
        fonte = ImageFont.truetype(fonte_path, tamanho)
        caixa = desenho.textbbox((0, 0), texto, font=fonte, stroke_width=3)
        if caixa[2] - caixa[0] <= largura - 64:
            break
        tamanho -= 4
    caixa = desenho.textbbox((0, 0), texto, font=fonte, stroke_width=3)
    tw, th = caixa[2] - caixa[0], caixa[3] - caixa[1]
    x = (largura - tw) // 2 - caixa[0]
    y = int(altura * 0.72) - caixa[1]
    if clima == "boa":
        brilho = Image.new("RGBA", (largura, altura), (0, 0, 0, 0))
        bd = ImageDraw.Draw(brilho)
        bd.text((x, y), texto, font=fonte, fill=(110, 200, 255, 255),
                stroke_width=10, stroke_fill=(80, 180, 255, 180))
        img.alpha_composite(brilho.filter(ImageFilter.GaussianBlur(14)))
        desenho = ImageDraw.Draw(img)
        desenho.text((x, y), texto, font=fonte, fill=(190, 230, 255, 255),
                     stroke_width=3, stroke_fill=(10, 60, 110, 255))
    else:
        desenho.text((x, y), texto, font=fonte, fill=(205, 18, 24, 255),
                     stroke_width=3, stroke_fill=(45, 0, 0, 255))
        # Sangue escorrendo: filetes determinísticos descendo da
        # base das letras, com gota na ponta.
        base = y + caixa[1] + th
        semente = hashlib.sha256(texto.encode()).digest()
        for i in range(14):
            fx = x + caixa[0] + int(tw * (i + 0.5) / 14)
            comp = 26 + semente[i % len(semente)] % 74
            larg = 3 + semente[(i + 7) % len(semente)] % 4
            desenho.line([(fx, base - 6), (fx, base + comp)],
                         fill=(175, 8, 16, 235), width=larg)
            r = larg + 2
            desenho.ellipse([fx - r, base + comp - r, fx + r,
                             base + comp + r], fill=(190, 10, 18, 240))
    img.save(destino)
    return destino


def _ass_subtitulo(texto, destino: Path, largura, altura):
    tamanho = 44 if len(texto) <= 24 else 36 if len(texto) <= 34 else 30
    if largura >= altura:
        tamanho = int(tamanho * 0.8)
    limpo = texto.replace("{", "(").replace("}", ")").replace("\n", " ")
    margem_v = int(altura * 0.15)
    destino.write_text("\n".join([
        "[Script Info]", "ScriptType: v4.00+",
        f"PlayResX: {largura}", f"PlayResY: {altura}",
        "ScaledBorderAndShadow: yes", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, "
        "OutlineColour, BackColour, Bold, BorderStyle, Outline, "
        "Shadow, Alignment, MarginL, MarginR, MarginV",
        f"Style: Subtitulo,DejaVu Sans,{tamanho},&H00FFFFFF,"
        f"&H00101010,&H73000000,1,3,3,1,2,28,28,{margem_v}",
        "", "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, "
        "MarginV, Effect, Text",
        f"Dialogue: 0,{_tempo(SUBTITULO_INICIO_S)},"
        f"{_tempo(VINHETA_S)},Subtitulo,,0,0,0,,{limpo}",
    ]), encoding="utf-8")
    return destino


def prepend_vinheta(origem, destino: Path, pasta: Path, teto=300,
                    semente="", largura=720, altura=1280,
                    subtitulo="", modelo=None, clima="",
                    contexto=""):
    """Identidade Mesmo Mundo inteira num passe só.

    Vinheta do dono INTEIRA na frente (som e imagem intactos, nada
    falado por cima); no fim dela segura o último quadro
    SUBTITULO_SEGURA_S com o título do tema (sangue escorrendo se
    notícia ruim, azul claro se boa) NARRADO só ele, na mesma voz
    do corpo; conversão rápida e suave (xfade+acrossfade
    TRANSICAO_VINHETA_S, sem corte seco) pro episódio; brasão
    Pracinha carimbado no canto inferior direito o vídeo inteiro;
    no fim a vinheta volta alterada (cor/contraste + fade) como
    assinatura do fecho. Sem subtítulo/modelo, narra o tema com a
    voz de reserva — nunca sai sem a fala do subtítulo.
    """
    origem = Path(origem); destino = Path(destino)
    vinheta = vinheta_para(semente or origem.parent.name)
    brasao = brasao_para()
    texto_sub = _subtitulo_vinheta(subtitulo)
    clima_sub = clima_titulo(texto_sub, clima, contexto)
    titulo_png = _titulo_png(texto_sub, clima_sub,
                             pasta / "titulo-vinheta.png",
                             largura, altura)
    ass = _ass_subtitulo(texto_sub, pasta / "subtitulo-vinheta.ass",
                         largura, altura)
    voz_sub = pasta / "voz-subtitulo.wav"
    narrar_subtitulo(texto_sub, voz_sub, modelo, teto=teto)
    corpo_s = duracao(origem)
    vinheta_s = duracao(vinheta)
    temporario = pasta / f".com-vinheta-{destino.name}"
    var = _variacao_vinheta(f"{semente or origem.parent.name}:{vinheta.name}")
    # Whoosh de entrada: WAV mono com o ataque do efeito; o adelay
    # poe o pico no meio da transicao vinheta->filme.
    whoosh_wav = pasta / f".whoosh-{destino.name}.wav"
    sfx.faixa([{"tipo": "whoosh",
                "em": sfx.ATAQUE["whoosh"] + 0.15,
                "ganho": var["whoosh"]}], 0.9, whoosh_wav)
    # Pico do whoosh no meio do xfade vinheta->segura (~3,76s de audio).
    atraso_ms = max(0, int((vinheta_s - TRANSICAO_VINHETA_S / 2
                            - sfx.ATAQUE["whoosh"] - 0.15) * 1000))
    lado = max(64, int(min(largura, altura) * BRASAO_LADO / 720))
    margem = max(10, int(min(largura, altura) * BRASAO_MARGEM / 720))
    if largura >= altura:
        base_vinheta = (
            "[0:v]fps=30,split=2[vinbg][vinfg];"
            f"[vinbg]scale={largura}:{altura}:"
            "force_original_aspect_ratio=increase,"
            f"crop={largura}:{altura},gblur=sigma=24,"
            "eq=brightness=-0.08[vinb];"
            f"[vinfg]scale=-2:{altura}[vinf];"
            "[vinb][vinf]overlay=(W-w)/2:0,setsar=1,"
            + var["eq"] + "," + var["hue"] + "," + var["cor"]
            + ",format=yuv420p")
    else:
        base_vinheta = (
            f"[0:v]fps=30,scale={largura}:{altura}:"
            "force_original_aspect_ratio=increase,"
            f"crop={largura}:{altura},setsar=1,{var['eq']},"
            f"{var['hue']},{var['cor']},format=yuv420p")
    # Linha do tempo: vinheta inteira -> segura título -> corpo ->
    # fecho. Cada junção perde TRANSICAO_VINHETA_S no xfade.
    offset1 = max(0.1, vinheta_s - TRANSICAO_VINHETA_S)
    inicio_corpo = offset1 + SUBTITULO_SEGURA_S - TRANSICAO_VINHETA_S
    offset2 = inicio_corpo + corpo_s - TRANSICAO_S
    filtro = (
        base_vinheta + "[v0];"
        # Segura: último quadro da vinheta escurecido + título.
        f"[0:v]trim=start={max(vinheta_s - 0.1, 0):.3f},"
        "setpts=PTS-STARTPTS,fps=30,"
        f"scale={largura}:{altura}:force_original_aspect_ratio=increase,"
        f"crop={largura}:{altura},eq=brightness=-0.22:saturation=0.8,"
        f"tpad=stop_mode=clone:stop_duration={SUBTITULO_SEGURA_S},"
        f"trim=0:{SUBTITULO_SEGURA_S},setsar=1,format=yuv420p[vseg0];"
        f"[4:v]scale={largura}:{altura},format=rgba[titulo];"
        "[vseg0][titulo]overlay=0:0,format=yuv420p[vseg];"
        f"[1:v]fps=30,scale={largura}:{altura}:"
        "force_original_aspect_ratio=decrease,"
        f"pad={largura}:{altura}:(ow-iw)/2:(oh-ih)/2,setsar=1,"
        "format=yuv420p[v1];"
        # Fecho: mesma vinheta, alterada — volta como assinatura.
        f"[0:v]trim=0:{VINHETA_FECHO_S},setpts=PTS-STARTPTS,fps=30,"
        f"scale={largura}:{altura}:force_original_aspect_ratio=increase,"
        f"crop={largura}:{altura},eq=saturation=1.35:contrast=1.12:"
        "brightness=-0.04,hue=h=18,setsar=1,format=yuv420p,"
        f"fade=t=out:st={VINHETA_FECHO_S - 0.5:.2f}:d=0.5[v2];"
        f"[v0][vseg]xfade=transition=fade:"
        f"duration={TRANSICAO_VINHETA_S}:offset={offset1:.3f}[vx0];"
        f"[vx0][v1]xfade=transition=fade:"
        f"duration={TRANSICAO_VINHETA_S}:offset={inicio_corpo:.3f}[vx];"
        f"[vx][v2]xfade=transition=fade:duration={TRANSICAO_S}:"
        f"offset={offset2:.3f}[vbase];"
        f"[3:v]scale={lado}:{lado},format=rgba,"
        "colorchannelmixer=aa=0.94[brasao];"
        f"[vbase][brasao]overlay=W-w-{margem}:H-h-{margem}:format=auto,"
        "format=yuv420p[vout];"
        # Vinheta com o som dela inteiro; na segura, só o subtítulo
        # falado (mesma voz), sem falar a vinheta. Whoosh de entrada
        # mixado na cama da vinheta, pico no xfade.
        "[0:a]aresample=48000,aformat=channel_layouts=stereo[avin0];"
        f"[6:a]aresample=48000,aformat=channel_layouts=stereo,"
        f"adelay={atraso_ms}|{atraso_ms},volume={var['whoosh']}[aw];"
        "[avin0][aw]amix=inputs=2:duration=first:normalize=0[avin];"
        "[2:a]aresample=48000,aformat=channel_layouts=stereo,"
        "adelay=250|250,"
        f"apad=whole_dur={SUBTITULO_SEGURA_S},"
        f"atrim=0:{SUBTITULO_SEGURA_S}[asub];"
        "[1:a]aresample=48000,aformat=channel_layouts=stereo[a1];"
        # a2 vem de input proprio (5): reusar [0:a] aqui colapsava o
        # acrossfade final (~0.4s de audio num video de 13s — bug do
        # ffmpeg com o mesmo stream alimentando dois ramos).
        f"[5:a]atrim=0:{VINHETA_FECHO_S},asetpts=PTS-STARTPTS,"
        "aresample=48000,aformat=channel_layouts=stereo,volume=0.7,"
        f"afade=t=out:st={VINHETA_FECHO_S - 0.5:.2f}:d=0.5[a2];"
        f"[avin][asub]acrossfade=d={TRANSICAO_VINHETA_S}[ax0];"
        f"[ax0][a1]acrossfade=d={TRANSICAO_VINHETA_S}[ax];"
        f"[ax][a2]acrossfade=d={TRANSICAO_S}[aout]")
    rodar(["ffmpeg", "-y", "-v", "error", "-i", str(vinheta),
           "-i", str(origem), "-i", str(voz_sub), "-i", str(brasao),
           "-loop", "1", "-i", str(titulo_png),
           "-i", str(vinheta), "-i", str(whoosh_wav),
           "-filter_complex", filtro,
           "-map", "[vout]", "-map", "[aout]",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
           "-threads", "2", "-pix_fmt", "yuv420p", "-profile:v", "high",
           "-movflags", "+faststart", "-c:a", "aac", "-b:a", "160k",
           "-ar", "48000", "-ac", "2", str(temporario)],
          teto, "vinheta-mundo")
    whoosh_wav.unlink(missing_ok=True)
    temporario.replace(destino)
    return {"vinheta_mundo": True, "vinheta": vinheta.name,
            "vinheta_s": round(inicio_corpo, 3),
            "vinheta_inteira_s": round(vinheta_s, 3),
            "subtitulo_vinheta": texto_sub,
            "subtitulo_clima": clima_sub,
            "subtitulo_inicio_s": round(vinheta_s, 3),
            "subtitulo_segura_s": SUBTITULO_SEGURA_S,
            "subtitulo_narrado": True,
            "transicao_suave": True,
            "transicao_s": TRANSICAO_VINHETA_S,
            "brasao_pracinha": True,
            "brasao_caixa": [round((largura - lado - margem) / largura, 4),
                             round((altura - lado - margem) / altura, 4)],
            "vinheta_fecho": True, "vinheta_fecho_s": VINHETA_FECHO_S,
            "duracao_s": duracao(destino)}


# Voz do veterano: viva, grave, sem soar robô (medido em 2026-12-19
# contra a base Piper pura: F0 mediano 175->~165 Hz, presença 2-5 kHz
# 2,1%->3,0% da energia, maior pausa 0,88s->pausa exata por pontuação).
VOZ = {
    # Piper: noise acima do padrão (0.5) dá variação de entonação;
    # noise_w acima de 0.333 quebra o ritmo metronômico dos fonemas.
    "noise_scale": 0.62,
    "noise_w_scale": 0.55,
    # Começa sem pressa e nunca acelera abaixo de 0.85 (não atropela).
    # Escala inicial estimada pelas palavras (~3,6 palavras/s a escala
    # 1, ~15% mais vivo que os 3,14 de antes — pedido do dono 24/12:
    # a voz saía arrastada,forçando lentidão).
    "palavras_por_s": 3.6,
    "escala_min": 0.85,
    "escala_max": 1.30,
    "alvo_s": 35.0,
    # Pausa exata depois de cada frase, conforme a pontuação final.
    "pausas_s": {".": 0.32, "?": 0.42, "!": 0.38},
    # Ritmo por tipo de frase: gancho entra direto, pergunta respira,
    # CTA final fecha com peso. Multiplica a escala global.
    "ritmo_primeira": 0.98,
    "ritmo_pergunta": 1.04,
    "ritmo_exclamacao": 0.98,
    "ritmo_cta": 1.05,
    # Pós leve: -1 semitom com formante preservado (grave sem virar
    # monstro), peito em 110 Hz, presença em 3,2 kHz, de-esser,
    # compressão suave e teto de pico. Loudnorm da voz em -16 LUFS;
    # a mixagem final segue mirando -14.
    "pos": ("rubberband=pitch=0.94:formant=preserved,"
            "highpass=f=65,bass=g=3:f=110:w=0.6,"
            "equalizer=f=3200:t=o:w=1.2:g=2,deesser=i=0.3,"
            "acompressor=threshold=0.125:ratio=3:attack=8:release=140:makeup=1.5,"
            "loudnorm=I=-16:TP=-1.5:LRA=7,alimiter=limit=0.89"),
    "maior_pausa_max_s": 0.95,
}


def _frases(texto):
    """Frases com a pontuação final; travessão vira respiro de vírgula."""
    texto = re.sub(r"\s+", " ", texto.replace("—", ", ").replace("...", ".")).strip()
    frases = [f.strip() for f in re.findall(r"[^.!?]+[.!?]+|[^.!?]+$", texto)]
    return [f for f in frases if f]


# Longo dramático (ordem do dono 28/12/2026, depois do AGI): frase
# corrida cansa e chiado baixinho aparece na pausa. No longo a voz
# respira na pontuação de verdade — vírgula curta, ponto maior — e
# cada respiro vira marca pra efeito baixo e pretear de tela no corte
# (novo/longo.py lê frases_tempo). Curto não muda: lá o ritmo é outro.
PAUSAS_LONGO_S = {",": 0.30, ";": 0.42, ":": 0.42,
                  ".": 0.68, "?": 0.80, "!": 0.70}


def _trechos(texto):
    """Trechos falados cortados na pontuação, com a pontuação no fim.

    Vírgula/ponto-e-vírgula/dois-pontos também cortam: é ali que o
    dono quer a pausa e a gracinha. Trecho miúdo (<3 palavras) cola
    no vizinho pra voz não picotar ("e então, ele saiu." é um fôlego).
    """
    texto = re.sub(r"\s+", " ",
                   str(texto).replace("—", ", ").replace("...", ".")).strip()
    brutos = [t.strip() for t in
              re.findall(r"[^.!?,;:]+[.!?,;:]+|[^.!?,;:]+$", texto)
              if t.strip()]
    trechos = []
    for trecho in brutos:
        if trechos and len(trecho.split()) < 3:
            trechos[-1] = trechos[-1].rstrip(",;:") + " " + trecho
        elif trechos and len(trechos[-1].split()) < 3 and \
                trechos[-1][-1:] in ",;:":
            trechos[-1] = trechos[-1].rstrip(",;:") + " " + trecho
        else:
            trechos.append(trecho)
    return trechos


def _texto_falado(roteiro):
    """Fala corrida, sem soletração: sigla por extenso, número em
    palavra, estrangeira traduzida, caixa alta como palavra comum.
    A legenda guarda o roteiro original; só a voz recebe isto."""
    return fala.normalizar(roteiro["roteiro"], cta=roteiro.get("cta") or "")


def _maior_pausa(arquivo, inicio=0.0):
    entrada = (["-ss", f"{inicio:.3f}"] if inicio else []) + ["-i", str(arquivo)]
    r = subprocess.run(
        ["ffmpeg"] + entrada + ["-af", "silencedetect=noise=-45dB:d=0.3",
         "-f", "null", "-"], capture_output=True, text=True, timeout=120)
    pausas = [float(v) for v in re.findall(r"silence_duration:\s*([\d.]+)", r.stderr)]
    return max(pausas, default=0.0)


def _aparar():
    """Tira o silêncio das bordas de cada frase, sem cortar o ataque."""
    return ("silenceremove=start_periods=1:start_silence=0.03:"
            "start_threshold=-45dB,areverse,"
            "silenceremove=start_periods=1:start_silence=0.03:"
            "start_threshold=-45dB,areverse")


def _duracao_filtrada(arquivo, filtro, teto=90):
    """Duração real de um wav depois do filtro, sem gravar arquivo."""
    r = subprocess.run(
        ["ffmpeg", "-v", "info", "-i", str(arquivo), "-af", filtro,
         "-f", "null", "-"],
        capture_output=True, text=True, timeout=teto)
    marcas = re.findall(r"time=(\d+):(\d+):([\d.]+)", r.stderr or "")
    if not marcas:
        raise RuntimeError("voz: nao consegui medir a frase")
    h, m, s = marcas[-1]
    return int(h) * 3600 + int(m) * 60 + float(s)


def _montar_voz(partes, frases, destino: Path, teto=180, pausas=None):
    """Cola as frases aparadas com a pausa da pontuação.

    Devolve a linha do tempo de cada frase, reescalada para a duração
    final da voz: é isso que permite a legenda acompanhar o áudio em vez
    de adivinhar pelo número de palavras.
    """
    aparo = _aparar()
    entradas, filtros, tempos, t = [], [], [], 0.0
    for i, (parte, frase) in enumerate(zip(partes, frases)):
        dur = _duracao_filtrada(parte, aparo, teto)
        tabela = pausas or VOZ["pausas_s"]
        pausa = (0.0 if i == len(frases) - 1
                 else tabela.get(frase[-1], 0.32))
        tempos.append({"inicio": t, "fim": t + dur})
        t += dur + pausa
        entradas += ["-i", str(parte)]
        filtros.append(f"[{i}:a]{aparo},apad=pad_dur={pausa}[f{i}]")
    coladas = "".join(f"[f{i}]" for i in range(len(frases)))
    filtros.append(f"{coladas}concat=n={len(frases)}:v=0:a=1,{VOZ['pos']}[voz]")
    rodar(["ffmpeg", "-y", "-v", "error"] + entradas +
          ["-filter_complex", ";".join(filtros), "-map", "[voz]",
           "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", str(destino)],
          teto, "voz-pos")
    final = duracao(destino)
    fator = final / t if t > 0 else 1.0
    for janela in tempos:
        janela["inicio"] = round(janela["inicio"] * fator, 3)
        janela["fim"] = round(janela["fim"] * fator, 3)
    return tempos


def _narrar_uma_vez(py, modelo, frases, destino, escala, teto,
                    pausas=None):
    pasta = destino.parent
    partes = []
    try:
        for i, frase in enumerate(frases):
            parte = pasta / f".{destino.stem}-frase{i}.wav"
            partes.append(parte)
            ritmo = 1.0
            if i == 0:
                ritmo = VOZ["ritmo_primeira"]
            if frase.endswith("?"):
                ritmo *= VOZ["ritmo_pergunta"]
            elif frase.endswith("!"):
                ritmo *= VOZ["ritmo_exclamacao"]
            elif pausas and frase.endswith((".", "?", "!")):
                # Longo dramático: frase que fecha entra um tico mais
                # devagar, pra pausa depois dela ter peso.
                ritmo *= 1.03
            if i == len(frases) - 1 and len(frases) > 1:
                ritmo *= VOZ["ritmo_cta"]
            r = subprocess.run(
                [py, "-m", "piper", "-m", str(modelo), "-f", str(parte),
                 "--length-scale", f"{escala * ritmo:.3f}",
                 "--noise-scale", str(VOZ["noise_scale"]),
                 "--noise-w-scale", str(VOZ["noise_w_scale"]),
                 "--sentence-silence", "0"],
                input=frase, capture_output=True, text=True, timeout=teto)
            if r.returncode != 0:
                raise RuntimeError(f"voz: {r.stderr.strip()[-300:]}")
        return _montar_voz(partes, frases, destino, teto, pausas=pausas)
    finally:
        for parte in partes:
            parte.unlink(missing_ok=True)


def _edge_frase(frase, mp3: Path, teto, extras=()):
    """Uma frase no edge-tts, com nova tentativa em queda de conexão.

    27/12: o longo Henrietta morreu com "close code 1006" — o
    websocket do edge caiu no meio e uma frase derrubou a cena
    inteira. Queda transitória se resolve repetindo a frase, não
    o episódio: até 3 tentativas com respiro, arquivo parcial fora.
    """
    ultimo = ""
    for tentativa in range(3):
        mp3.unlink(missing_ok=True)
        r = subprocess.run(
            [sys.executable, "-m", "edge_tts", "--voice",
             "pt-BR-AntonioNeural", "--pitch=-6Hz", *extras,
             "--text", frase, "--write-media", str(mp3)],
            capture_output=True, text=True, timeout=teto)
        if r.returncode == 0 and mp3.exists() and mp3.stat().st_size:
            return
        ultimo = (r.stderr or "").strip()[-300:]
        if tentativa < 2:
            time.sleep(2 * (tentativa + 1))
    raise RuntimeError(f"voz edge: {ultimo}")


def _narrar_edge(roteiro, destino: Path, teto=180):
    """Voz de reserva pelo edge-tts, frase por frase.

    Sem PIPER_MODEL na máquina, é este o caminho: nada pro dono
    configurar. AntonioNeural um pouco mais grave (-6Hz) e sem pressa
    (começa a -4%), ajustando a velocidade rumo a ~40s, igual ao Piper.
    Sintetiza uma frase por vez para saber onde cada uma começa e
    termina — é o que ancora a legenda no áudio.
    """
    frases = _frases(_texto_falado(roteiro))
    if not frases:
        raise RuntimeError("voz: roteiro sem frases")
    pasta = destino.parent
    taxa = 0
    d = 0.0
    for _ in range(3):
        sinal = f"+{taxa}%" if taxa >= 0 else f"{taxa}%"
        partes = []
        try:
            for i, frase in enumerate(frases):
                mp3 = pasta / f".{destino.stem}-edge{i}.mp3"
                wav = pasta / f".{destino.stem}-edge{i}.wav"
                partes.append((mp3, wav))
                # CLI do edge come o "+" inicial; negativo passa,
                # positivo vai como --rate=+N% so se taxa != 0 e
                # mesmo assim validado no destino.
                extras = [f"--rate={sinal}"] if taxa else []
                _edge_frase(frase, mp3, teto, extras)
                rodar(["ffmpeg", "-y", "-v", "error", "-i", str(mp3),
                       "-ar", "22050", "-ac", "1", str(wav)], 120, "voz-wav")
            tempos = _montar_voz([wav for _, wav in partes], frases, destino, teto)
        finally:
            for mp3, wav in partes:
                mp3.unlink(missing_ok=True)
                wav.unlink(missing_ok=True)
        d = duracao(destino)
        if CORPO_MIN_S <= d + 0.8 <= CORPO_MAX_S:
            pausa = _maior_pausa(destino)
            if pausa > VOZ["maior_pausa_max_s"]:
                raise RuntimeError(
                    f"voz reprovada: pausa de {pausa:.2f}s (silencio morto)")
            return {"arquivo": str(destino), "duracao_s": d, "escala": taxa,
                    "maior_pausa_s": round(pausa, 2), "frases_tempo": tempos,
                    "aprovado": True, "fonte": "edge-tts"}
        taxa = int(min(max(taxa + (d - VOZ["alvo_s"]) / max(d, 1) * 100,
                           -25), 40))
    raise RuntimeError(
        f"voz reprovada: {d:.1f}s fora da faixa do corpo {CORPO_MIN_S:.0f}-{CORPO_MAX_S:.0f}s")


def narrar(roteiro, destino: Path, modelo, teto=180):
    if not roteiro.get("aprovado"):
        raise RuntimeError("voz: roteiro nao aprovado")
    if not modelo or not Path(modelo).exists():
        return _narrar_edge(roteiro, destino, teto)
    py = _python_piper()
    frases = _frases(_texto_falado(roteiro))
    if not frases:
        raise RuntimeError("voz: roteiro sem frases")
    palavras = len(roteiro["roteiro"].split())
    escala = min(max(VOZ["alvo_s"] * VOZ["palavras_por_s"] / max(palavras, 1),
                     VOZ["escala_min"]), VOZ["escala_max"])
    d = 0.0
    tempos = []
    for tentativa in range(3):
        tempos = _narrar_uma_vez(py, modelo, frases, destino, escala, teto)
        d = duracao(destino)
        total = d + 0.8
        # Aceita de primeira na faixa confortável; na última tentativa,
        # qualquer total dentro do padrão 30-46s.
        if (CORPO_MIN_S + 3) <= total <= (CORPO_MAX_S - 4) or (
                tentativa == 2 and CORPO_MIN_S <= total <= CORPO_MAX_S):
            pausa = _maior_pausa(destino)
            if pausa > VOZ["maior_pausa_max_s"]:
                raise RuntimeError(
                    f"voz reprovada: pausa de {pausa:.2f}s (silencio morto)")
            return {"arquivo": str(destino), "duracao_s": d, "escala": escala,
                    "frases": len(frases), "maior_pausa_s": round(pausa, 2),
                    "frases_tempo": tempos,
                    "receita": {k: VOZ[k] for k in
                                ("noise_scale", "noise_w_scale", "pausas_s")},
                    "aprovado": True}
        # Ajusta rumo ao alvo sem atropelar nem arrastar.
        escala = min(max(escala * VOZ["alvo_s"] / max(d, 1),
                         VOZ["escala_min"]), VOZ["escala_max"])
    raise RuntimeError(
        f"voz reprovada: {d:.1f}s fora da faixa do corpo {CORPO_MIN_S:.0f}-{CORPO_MAX_S:.0f}s")


def _narrar_edge_livre(texto, destino: Path, teto=900):
    """Voz de reserva para cena longa: uma passada, sem ajustar duração.

    O edge-tts do reel itera até cair em 35-50s; aqui o tamanho é o
    que o texto manda (cenas de história não têm meta fixa).
    """
    frases = _trechos(fala.normalizar(str(texto)))
    if not frases:
        raise RuntimeError("voz: texto sem frases")
    pasta = destino.parent
    partes = []
    try:
        for i, frase in enumerate(frases):
            mp3 = pasta / f".{destino.stem}-longo{i}.mp3"
            wav = pasta / f".{destino.stem}-longo{i}.wav"
            partes.append((mp3, wav))
            # -8%: longo dramático não corre (dono 28/12, AGI corrido).
            _edge_frase(frase, mp3, teto, extras=("--rate=-8%",))
            rodar(["ffmpeg", "-y", "-v", "error", "-i", str(mp3),
                   "-ar", "22050", "-ac", "1", str(wav)], 120, "voz-wav")
        tempos = _montar_voz([wav for _, wav in partes], frases,
                             destino, teto, pausas=PAUSAS_LONGO_S)
    finally:
        for mp3, wav in partes:
            mp3.unlink(missing_ok=True)
            wav.unlink(missing_ok=True)
    d = duracao(destino)
    pausa = _maior_pausa(destino)
    return {"arquivo": str(destino), "duracao_s": d, "escala": -8,
            "frases": len(frases), "maior_pausa_s": round(pausa, 2),
            "frases_tempo": tempos, "trechos_texto": frases,
            "aprovado": True, "fonte": "edge-tts"}


def narrar_longo(texto, destino: Path, modelo, teto=900):
    """Narração de cena do formato longo (histórias de 3-5 min).

    Mesma voz do reel, sem a trava de 35-50s: o alvo é o tamanho
    natural do texto (~3,1 palavras/s). Duas ou três tentativas de
    escala bastam; fora disso entrega o que saiu — cena não é reel.
    """
    if not str(texto or "").strip():
        raise RuntimeError("voz: cena sem texto")
    if not modelo or not Path(modelo).exists():
        return _narrar_edge_livre(texto, destino, teto)
    py = _python_piper()
    falado = fala.normalizar(str(texto))
    frases = _trechos(falado)
    if not frases:
        raise RuntimeError("voz: texto sem frases")
    palavras = len(falado.split())
    # Alvo dramático: ~3,0 palavras/s + pausas na pontuação, em vez
    # das 3,6 corridas do curto (dono 28/12: AGI falando correndo).
    alvo = max(10.0, palavras / 3.0)
    escala = min(max(alvo * VOZ["palavras_por_s"] / max(palavras, 1),
                     0.90), 1.45)
    tempos = []
    for tentativa in range(3):
        tempos = _narrar_uma_vez(py, modelo, frases, destino, escala,
                                 teto, pausas=PAUSAS_LONGO_S)
        d = duracao(destino)
        if alvo * 0.75 <= d <= alvo * 1.35 or tentativa == 2:
            pausa = _maior_pausa(destino)
            return {"arquivo": str(destino), "duracao_s": d,
                    "escala": escala, "frases": len(frases),
                    "alvo_s": round(alvo, 1),
                    "maior_pausa_s": round(pausa, 2),
                    "frases_tempo": tempos, "trechos_texto": frases,
                    "aprovado": True}
        escala = min(max(escala * alvo / max(d, 1), 0.80), 1.45)
    raise RuntimeError("voz: não consegui narrar a cena")


def narrar_subtitulo(texto, destino: Path, modelo, teto=180):
    """Só o subtítulo da vinheta, na MESMA voz do corpo.

    Mesmo modelo Piper e mesmo pós (VOZ) de narrar/narrar_longo;
    sem modelo na máquina, mesmo edge-tts de reserva. Nada de voz
    diferente anunciando o tema (dono 01/01/2027).
    """
    falado = fala.normalizar(str(texto or "").strip())
    if not falado:
        raise RuntimeError("subtitulo da vinheta vazio")
    if not falado.endswith((".", "?", "!")):
        falado += "."
    if modelo and Path(modelo).exists():
        py = _python_piper()
        _narrar_uma_vez(py, modelo, [falado], destino, 1.0, teto)
    else:
        mp3 = destino.with_suffix(".subtitulo.mp3")
        wav = destino.with_suffix(".subtitulo.wav")
        try:
            _edge_frase(falado, mp3, teto)
            rodar(["ffmpeg", "-y", "-v", "error", "-i", str(mp3),
                   "-ar", "22050", "-ac", "1", str(wav)], 120,
                  "voz-subtitulo")
            _montar_voz([wav], [falado], destino, teto)
        finally:
            mp3.unlink(missing_ok=True)
            wav.unlink(missing_ok=True)
    return {"arquivo": str(destino), "duracao_s": duracao(destino),
            "texto": texto, "aprovado": True}


def _blocos_ancorados(frases, tempos):
    """Blocos de 5 palavras dentro da janela real de cada frase no áudio.

    A legenda antiga distribuía o texto pelo total de palavras e ia
    atrasando ao longo do vídeo. Ancorar na frase zera a deriva: cada
    bloco nasce e morre dentro do trecho em que a frase é falada.
    """
    blocos = []
    for frase, janela in zip(frases, tempos):
        palavras = frase.split()
        n = len(palavras)
        if not n:
            continue
        inicio = float(janela.get("inicio") or 0.0)
        fim = max(float(janela.get("fim") or inicio), inicio + 0.01)
        dur = fim - inicio
        for i in range(0, n, 5):
            t0 = inicio + dur * (i / n)
            t1 = inicio + dur * (min(i + 5, n) / n)
            blocos.append((t0, t1, " ".join(palavras[i:i + 5])))
    return blocos


def _blocos_proporcionais(palavras, total):
    """Reserva: distribui pelo número de palavras quando não há tempo."""
    blocos = []
    feita = 0.0
    for i in range(0, len(palavras), 5):
        bloco = " ".join(palavras[i:i + 5])
        fim = feita + total * len(bloco.split()) / max(len(palavras), 1)
        blocos.append((feita, fim, bloco))
        feita = fim
    return blocos


def legenda(roteiro, voz, nome_serie, destino: Path):
    if not voz.get("aprovado"):
        raise RuntimeError("legenda: voz nao aprovada")
    total = voz["duracao_s"]
    original = str(roteiro["roteiro"])
    frases = _frases(original)
    tempos = voz.get("frases_tempo") or []
    # A voz normaliza números e siglas (mais palavras faladas que escritas),
    # então a âncora é a frase, que é 1:1 entre legenda e áudio.
    ancorada = bool(tempos) and len(tempos) == len(frases)
    if ancorada:
        blocos = _blocos_ancorados(frases, tempos)
    else:
        blocos = _blocos_proporcionais(original.split(), total)
    linhas = [
        "[Script Info]", "ScriptType: v4.00+", "PlayResX: 720", "PlayResY: 1280",
        "ScaledBorderAndShadow: yes", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV",
        # Sombra (BackColour 60% preto) e contorno garantem leitura sobre céu
        # claro; MarginV 190 tira a legenda de baixo da barra do Reels.
        "Style: Legenda,DejaVu Sans,46,&H00FFFFFF,&H00101010,&H96000000,1,1,2,1,2,28,28,190",
        "Style: Serie,DejaVu Sans,24,&H00FFFFFF,&H00101010,&H96000000,1,1,2,1,8,28,28,40",
        "", "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        f"Dialogue: 0,0:00:00.00,{_tempo(total + 0.8)},Serie,,0,0,0,,{nome_serie}",
    ]
    for t0, t1, texto in blocos:
        linhas.append(
            f"Dialogue: 0,{_tempo(t0 + 0.05)},{_tempo(max(t1, t0 + 0.2) + 0.05)}"
            f",Legenda,,0,0,0,,{{\\fad(90,60)}}{texto}")
    destino.write_text("\n".join(linhas), encoding="utf-8")
    return {"arquivo": str(destino), "trechos": len(blocos),
            "ancorada": ancorada, "aprovado": True}


def _tempo(s):
    m, seg = divmod(s, 60)
    return f"0:{int(m):02d}:{seg:05.2f}"


def _musica(pasta: Path, trilha: dict, teto=120):
    origem = str(trilha.get("url") or "")
    marca = hashlib.sha256(origem.encode()).hexdigest()[:8]
    destino = pasta / f"musica-{marca}.mp3"
    if destino.exists() and destino.stat().st_size > 100_000:
        return destino
    local = Path(origem)
    if local.is_file():
        shutil.copyfile(local, destino)
        return destino
    disco.baixar(origem, destino, timeout=teto, teto=32 * 1024**2,
                 cabecalhos={"User-Agent": "PracinhaNovo/1.0"}, cache=True)
    return destino


def _eventos_reel(voz, gancho: float, total: float) -> list:
    """Onde entra cada efeito: abertura, corte do gancho, frase nova, CTA."""
    eventos = [{"tipo": "hit", "em": 0.05}]
    if gancho > 0.5:
        eventos.append({"tipo": "whoosh", "em": gancho})
    for tempo in (voz.get("frases_tempo") or [])[1:5]:
        inicio = float(tempo.get("inicio") or 0)
        if inicio > gancho + 0.4:
            eventos.append({"tipo": "pop", "em": inicio})
    cta = max(total - 3.0, 0)
    if cta > gancho + 0.5:
        eventos.append({"tipo": "whoosh", "em": cta})
    return eventos


# --- imagem do motor acoplada na palavra (ordem do dono 26/12/2026) ---
# O roteiro já trazia `cenas` com a descrição de cada imagem, mas a
# produção do curto nunca chamava o motor de imagem: era só filme
# cortado, e quando a fala dizia "copo de cabeça pra baixo" não entrava
# imagem nenhuma ilustrando. Agora cada cena casa com a frase que fala
# daquele assunto e a imagem entra na janela daquela frase, intercalada
# com o filme atual em movimento (abertura e fecho seguem filme).
_GENERICAS = {
    "imagem", "grande", "pessoa", "frente", "corpo", "inteiro", "inteira",
    "visivel", "maos", "mao", "cortada", "cortado", "rosto", "olhando",
    "segurando", "sem", "com", "para", "pelo", "pela", "sobre", "dentro",
    "cena", "quadro", "foto", "video", "mostrando", "aparece",
}


def _palavras_chave(texto):
    import unicodedata
    limpo = unicodedata.normalize("NFKD", str(texto or "").lower())
    limpo = "".join(c for c in limpo if not unicodedata.combining(c))
    return {p[:6] for p in re.findall(r"[a-z]{3,}", limpo)
            if p not in _GENERICAS}


def trechos_imagem(roteiro, voz):
    """Casa cada cena do roteiro com a frase que fala daquele assunto.

    Devolve [{inicio, fim, descricao, frase, pontos}] ordenado no
    tempo: a imagem entra quando a palavra é falada, não em sorteio.
    Abertura (2,2s) e fecho do CTA ficam filme em movimento, e imagem
    nunca passa de 45% do episódio (só-foto não passa na conferência).
    """
    cenas = [c for c in (roteiro.get("cenas") or [])
             if isinstance(c, dict) and str(c.get("descricao") or "").strip()]
    if not cenas:
        return []
    frases = _frases(str(roteiro.get("roteiro") or ""))
    tempos = voz.get("frases_tempo") or []
    total = float(voz.get("duracao_s") or 0) + 0.8
    if not frases or total <= 0:
        return []
    if len(tempos) != len(frases):
        # Sem âncora 1:1, janela proporcional ao tamanho da frase.
        pesos = [max(len(f.split()), 1) for f in frases]
        soma = sum(pesos)
        tempos, t = [], 0.0
        for peso in pesos:
            tempos.append({"inicio": t, "fim": t + total * peso / soma})
            t += total * peso / soma
    chaves_frase = [_palavras_chave(f) for f in frases]
    pares = []
    for ci, cena in enumerate(cenas):
        chaves = _palavras_chave(cena["descricao"])
        for fi in range(len(frases)):
            pares.append((len(chaves & chaves_frase[fi]), ci, fi))
    pares.sort(key=lambda p: (-p[0], p[1], p[2]))
    cena_usada, frase_usada, escolhidos = set(), set(), []
    for pontos, ci, fi in pares:
        if ci in cena_usada or fi in frase_usada:
            continue
        cena_usada.add(ci)
        frase_usada.add(fi)
        inicio = max(float(tempos[fi]["inicio"]) + 0.1, 2.2)
        fim = min(float(tempos[fi]["fim"]), inicio + 4.0, total - 2.0)
        if fim - inicio < 1.8:
            continue
        escolhidos.append({
            "inicio": round(inicio, 2), "fim": round(fim, 2),
            "descricao": str(cenas[ci]["descricao"]).strip(),
            "prompt": str(cenas[ci].get("prompt") or "").strip(),
            "frase": frases[fi], "pontos": pontos})
    escolhidos.sort(key=lambda e: e["inicio"])
    # Sem sobreposição e teto de 45%: cai a de menor casamento.
    limpos, ultimo_fim = [], 0.0
    for e in escolhidos:
        if e["inicio"] >= ultimo_fim:
            limpos.append(e)
            ultimo_fim = e["fim"]
    while limpos and sum(e["fim"] - e["inicio"] for e in limpos) > total * 0.45:
        limpos.remove(min(limpos, key=lambda e: e["pontos"]))
    return limpos


_MARCA_PRACINHA = (Path(__file__).resolve().parent.parent
                   / "marca" / "pracinha.svg")


def _prompt_cena(trecho):
    """Prompt da imagem da cena.

    Cena do Pracinha NÃO pede personagem ao gerador: ele inventa
    bonequinha fora da marca (conferência 27/12). Pede só o cenário
    vazio; o personagem oficial entra composto por cima depois.
    """
    prompt = str(trecho.get("prompt") or trecho["descricao"]).strip()
    baixo = prompt.lower()
    if "pracinha" not in baixo and "pracinha" not in trecho["descricao"].lower():
        return prompt, False
    acao = prompt.rsplit("no other character,", 1)[-1].strip()
    if acao == prompt:
        acao = "working at glowing screens"
    return (f"empty futuristic control room, {acao}, green falling "
            "code rain, no character, no person, no girl, no text, "
            "no letters, no words"), True


def _compor_personagem_oficial(arquivo, pasta: Path, indice: int):
    """Personagem oficial (marca/pracinha.svg) grande sobre a cena.

    Colorkey: o fundo preto do vetor some na cena e ficam os
    olhos lâmina azuis, o sorriso crescente e a chuva de código —
    o mesmo personagem da capa/avatar, nunca desenho inventado.
    """
    destino = pasta / f"cena-pracinha-{indice}.jpg"
    rodar(["ffmpeg", "-y", "-v", "error", "-i", str(arquivo),
           "-i", str(_MARCA_PRACINHA), "-filter_complex",
           clipes.filtro_enquadrar("0:v", "bg", prefixo="pc") + ";"
           "[1:v]scale=700:700,colorkey=0x000000:0.18:0.08[fg];"
           "[bg][fg]overlay=10:250[out]",
           "-map", "[out]", "-frames:v", "1", str(destino)],
          120, "personagem-oficial")
    return str(destino)


def acoplar_imagens(corte, roteiro, voz, pasta: Path, cfg=None,
                    gerar=None, teto=600):
    """Intercala imagem gerada por trecho com o filme, na palavra.

    Imagem que falha não derruba o episódio nem vira foto inventada:
    aquele trecho segue filme e o motivo fica registrado no retorno.
    """
    trechos = trechos_imagem(roteiro, voz)
    if not trechos:
        return {**corte, "imagens": [], "imagens_falhas": []}
    if gerar is None:
        from . import imagens as imagens_mod
        gerar = lambda trecho: imagens_mod.gerar(  # noqa: E731
            _prompt_cena(trecho)[0], cfg,
            assunto="" if trecho.get("prompt") else str(roteiro.get("tema") or ""),
            subir=False,
            seed=int(hashlib.sha256(
                _prompt_cena(trecho)[0].encode()
            ).hexdigest()[:8], 16))
    total = float(voz["duracao_s"]) + 0.8
    prontos, falhas = [], []
    for i, trecho in enumerate(trechos):
        try:
            img = gerar(trecho)
            arquivo = img["arquivo"]
            if _prompt_cena(trecho)[1]:
                arquivo = _compor_personagem_oficial(arquivo, pasta, i)
            prontos.append({**trecho, "arquivo": arquivo,
                            "sem_marca_fonte": bool(
                                img.get("sem_marca_fonte"))})
        except Exception as exc:
            falhas.append(f"{trecho['descricao'][:60]}: {exc}")
    if not prontos:
        return {**corte, "imagens": [], "imagens_falhas": falhas}
    # Linha do tempo: filme fora das janelas, imagem inteira com
    # deslize suave (nunca parada, nunca cortada) na janela da frase.
    segmentos, cursor = [], 0.0
    for trecho in prontos:
        if trecho["inicio"] > cursor:
            segmentos.append(("filme", cursor, trecho["inicio"], None))
        segmentos.append(("imagem", trecho["inicio"], trecho["fim"],
                          trecho["arquivo"]))
        cursor = trecho["fim"]
    if cursor < total:
        segmentos.append(("filme", cursor, total, None))
    entradas, filtros = ["-i", corte["arquivo"]], []
    for trecho in prontos:
        entradas += ["-loop", "1", "-i", trecho["arquivo"]]
    indice_imagem = {id(t): i + 1 for i, t in enumerate(prontos)}
    for i, (tipo, inicio, fim, arquivo) in enumerate(segmentos):
        dur = fim - inicio
        if tipo == "filme":
            filtros.append(
                f"[0:v]trim={inicio:.2f}:{fim:.2f},setpts=PTS-STARTPTS,"
                f"scale=720:1280,fps=30,setsar=1[s{i}]")
        else:
            entrada = indice_imagem[id(next(
                t for t in prontos if t["arquivo"] == arquivo
                and abs(t["inicio"] - inicio) < 0.01))]
            # Imagem INTEIRA centrada, deslize suave sem zoom: o zoom
            # de 10% sobre crop cortava a foto (reclamação 27/12).
            filtros.append(
                f"[{entrada}:v]trim=0:{dur:.2f},setpts=PTS-STARTPTS,"
                f"fps=30[sin{i}];"
                + clipes.filtro_enquadrar(f"sin{i}", f"s{i}",
                                          prefixo=f"s{i}",
                                          movimento=True))
    filtros.append("".join(f"[s{i}]" for i in range(len(segmentos)))
                   + f"concat=n={len(segmentos)}:v=1:a=0[vout]")
    destino = pasta / "corte-com-imagens.mp4"
    rodar(["ffmpeg", "-y", "-v", "error"] + entradas +
          ["-filter_complex", ";".join(filtros), "-map", "[vout]",
           "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
           "-pix_fmt", "yuv420p", "-threads", "2", str(destino)],
          teto, "imagens-acopladas")
    return {**corte, "arquivo": str(destino),
            "duracao_s": duracao(destino),
            "imagens": [{k: t.get(k) for k in
                         ("inicio", "fim", "descricao", "frase", "pontos",
                          "sem_marca_fonte")}
                        for t in prontos],
            "imagens_falhas": falhas}


def montar(corte, voz, leg, destino: Path, pasta: Path, teto=300, serie="",
           roteiro=None, modelo=None):
    for nome, parte in (("corte", corte), ("voz", voz), ("legenda", leg)):
        if not parte.get("aprovado"):
            raise RuntimeError(f"montagem: {nome} nao aprovado")
    total = voz["duracao_s"] + 0.8
    if not CORPO_MIN_S <= total <= CORPO_MAX_S:
        raise RuntimeError(
            f"montagem: corpo {total:.1f}s fora de "
            f"{CORPO_MIN_S:.0f}-{CORPO_MAX_S:.0f}s (vinheta entra depois)")
    trilha = _trilha(serie)
    musica = _musica(pasta, trilha)
    ganho_musica = _gain_musica(musica) * 1.5
    stem = pasta / "musica-stem.wav"
    gancho = min(GANCHO_S, total / 3)
    efeitos = sfx.faixa(_eventos_reel(voz, gancho, total), total,
                        pasta / "efeitos.wav")
    # Gancho: os 2 primeiros segundos com cor mais viva, SEM zoom —
    # o push-in cortava as bordas e o dono reprovou (27/12).
    filtro = (
        f"[0:v]trim=0:{total:.3f},split=2[g][c];"
        f"[g]trim=0:{gancho:.3f},setpts=PTS-STARTPTS,setsar=1,"
        f"eq=saturation=1.12:contrast=1.05[gv];"
        f"[c]trim={gancho:.3f},setpts=PTS-STARTPTS[cv];"
        f"[gv][cv]concat=n=2:v=1:a=0,subtitles={leg['arquivo']}[vout];"
        # Voz: afftdn de segurança caso a fala venha de outro motor, e gate
        # fechando o piso entre frases — era o chiado ouvido atrás da voz.
        "[1:a]silenceremove=start_periods=1:start_threshold=-45dB,afftdn=nr=10:nf=-38,agate=threshold=0.006:ratio=2:range=0.04,"
        "adelay=50|50,apad=whole_dur={t},asplit=2[voz][vozsc];"
        # Cama: o acervo é gravação de 78 rpm (domínio público), com chiado
        # entre 2 e 8 kHz. Afftdn e o lowpass tiram o chiado e deixam a
        # faixa só como cama, sem competir com a voz.
        "[2:a]aloop=loop=-1:size=2e9,atrim=0:{t},volume={musica_gain:.3f},"
        "afftdn=nr=20:nf=-45,highpass=f=70,lowpass=f=1000,lowpass=f=1000,afade=t=in:d=0.8[mus];"
        # Ducking suave (ratio 3): ratio 5 com threshold baixo enterrava a
        # música a -40dB e reprovava a conferência.
        "[mus][vozsc]sidechaincompress=threshold=0.06:ratio=3:attack=15:release=350[musd];"
        # A subida do CTA vem DEPOIS do compressor: subir o volume antes
        # dele não muda nada, o compressor come a diferença.
        "[musd]volume='1+{salto}*min(max((t-{cta})/0.6\\,0)\\,1)':eval=frame,"
        "afade=t=out:st={fade}:d=1,asplit=2[stem][musmix];"
        "[3:a]aformat=sample_rates=48000:channel_layouts=stereo[fx];"
        "[voz][musmix][fx]amix=inputs=3:duration=first:normalize=0,"
        "loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000,aformat=channel_layouts=stereo[aout]"
    ).format(t=total, salto=SALTO_CTA, cta=max(total - 3.0, 0),
             fade=max(total - 1.0, 0), musica_gain=ganho_musica)
    rodar(["ffmpeg", "-y", "-v", "error",
           "-i", corte["arquivo"], "-i", voz["arquivo"], "-i", str(musica),
           "-i", efeitos["arquivo"],
           "-filter_complex", filtro,
           # Stem da música é saída separada: sem o -map depois do destino,
           # ele vazava como 2ª faixa de áudio dentro do mp4.
           "-map", "[vout]", "-map", "[aout]",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-threads", "2",
           # yuv420p e faststart são o que o Instagram espera: sem o
           # perfil 4:2:0 ele reencoda (perde qualidade) e sem o moov
           # na frente o upload demora a começar a tocar.
           "-pix_fmt", "yuv420p", "-profile:v", "high",
           "-movflags", "+faststart",
           "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2", "-shortest", str(destino),
           "-map", "[stem]", "-c:a", "pcm_s16le", str(stem)], teto, "montagem")
    _registrar_uso(trilha)
    tema = ""
    if isinstance(roteiro, dict):
        tema = (roteiro.get("subtitulo_vinheta") or roteiro.get("tema")
                or roteiro.get("titulo") or "")
    clima = contexto = ""
    if isinstance(roteiro, dict):
        clima = str(roteiro.get("clima") or roteiro.get("tom") or "")
        contexto = str(roteiro.get("roteiro")
                       or roteiro.get("narracao") or "")
    vinheta = prepend_vinheta(destino, destino, pasta, teto=teto,
                              semente=f"{serie}:{pasta.name}",
                              subtitulo=tema or serie, modelo=modelo,
                              clima=clima, contexto=contexto)
    return {"arquivo": str(destino), "duracao_s": duracao(destino),
            **vinheta,
            "musica": trilha, "stem": str(stem),
            "efeitos": efeitos["eventos"],
            "trechos_aprovados": bool(corte.get("trechos")),
            "aprovado": True}


def falas_kids(roteiro):
    """Trinca falada do Horário Kids (dono 28/12/2026): narração
    INTERCALADA, nunca o vídeo inteiro. Gancho pro adulto, desenho
    solo com som original, pergunta do filho no meio, desenho solo,
    fecho CTA pro aplicativo. Roteiro pode trazer kids_gancho/
    kids_meio/kids_fecho; sem isso, deriva do texto do roteiro."""
    palavra = str(roteiro.get("cta") or "KIDS").strip().upper()
    frases = [f.strip() for f in re.findall(r"[^.!?]+[.!?]",
              str(roteiro.get("roteiro") or "")) if f.strip()]
    def curta(t, teto=22):
        w = str(t or "").split()
        return " ".join(w[:teto]).strip()
    gancho = curta(roteiro.get("kids_gancho") or next(
        (f for f in frases if "?" in f), frases[0] if frases else
        "Você lembra como era bom esses desenhos?"))
    meio = curta(roteiro.get("kids_meio") or next(
        (f for f in frases if "filho" in f.lower()),
        "Já imaginou teu filho consumindo esse tipo de conteúdo "
        "agora no século vinte e um?"))
    fecho = curta(roteiro.get("kids_fecho") or next(
        (f for f in frases if "comenta a palavra" in f.lower()), ""),
        teto=26)
    if "comenta a palavra" not in fecho.lower():
        fecho = (fecho + " " if fecho else "") + (
            f"Comenta a palavra {palavra} que eu te mando o "
            "aplicativo no direct.")
    return [gancho, meio, fecho]


def linha_tempo_kids(duracoes, total):
    """Onde cada fala entra: gancho no começo, meio no miolo, fecho
    fechando. Entre falas, desenho solo com som original por pelo
    menos 3,5s — fala demais ou gap curto reprova alto."""
    if len(duracoes) != 3:
        raise RuntimeError("kids: trinca de falas incompleta")
    if sum(duracoes) > 0.6 * total:
        raise RuntimeError(
            f"kids: narração {sum(duracoes):.1f}s passa de 60% de "
            f"{total:.1f}s — desenho tem que respirar solo")
    inicios = [0.3, max(total * 0.45, 0.3 + duracoes[0] + 3.5),
               total - 0.3 - duracoes[2]]
    for i in range(2):
        gap = inicios[i + 1] - (inicios[i] + duracoes[i])
        if gap < 3.5:
            raise RuntimeError(
                f"kids: desenho solo de {gap:.1f}s entre falas, "
                "mínimo 3,5s")
    # duracao_s faz parte do contrato: montar_kids monta as janelas
    # de corte do audio original com ela. Sem o campo, todo Kids
    # com trinca falada morria em KeyError 'duracao_s' (01/01/2027)
    # e nenhum teste executava montar_kids com voz pra pegar.
    return [{"inicio": round(i, 3), "fim": round(i + d, 3),
             "duracao_s": round(d, 3)}
            for i, d in zip(inicios, duracoes)]


def narrar_kids(roteiro, pasta: Path, modelo):
    """Grava a trinca falada, uma fala por arquivo, voz limpa do
    motor (Kokoro Santa/edge). Quem posiciona e abaixa o desenho
    embaixo da fala é montar_kids (ducking)."""
    falas = []
    for i, texto in enumerate(falas_kids(roteiro)):
        voz = narrar_longo(texto, pasta / f"voz-kids-{i}.wav", modelo)
        falas.append({"texto": texto, "arquivo": voz["arquivo"],
                      "duracao_s": voz["duracao_s"]})
    return {"falas": falas, "aprovado": True}



def legenda_kids(roteiro, duracao_s, nome_serie, destino: Path, falas=None):
    """Legenda queimada do Horário Kids: selo da série e, com a
    trinca falada, cada fala grande na tela na sua janela. Sem
    falas, tema no começo e CTA no fim (legado)."""
    tema = str(roteiro.get("tema") or "").strip()
    palavra = str(roteiro.get("cta") or "KIDS").strip().upper()
    linhas = [
        "[Script Info]", "ScriptType: v4.00+", "PlayResX: 720",
        "PlayResY: 1280", "ScaledBorderAndShadow: yes", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV",
        "Style: Legenda,DejaVu Sans,46,&H00FFFFFF,&H00101010,&H96000000,1,1,2,1,2,28,28,190",
        "Style: Serie,DejaVu Sans,24,&H00FFFFFF,&H00101010,&H96000000,1,1,2,1,8,28,28,40",
        "", "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        f"Dialogue: 0,0:00:00.00,{_tempo(duracao_s)},Serie,,0,0,0,,{nome_serie}",
    ]
    if falas:
        for f in falas:
            texto = str(f["texto"]).replace("{", "(").replace("}", ")")
            linhas.append(
                f"Dialogue: 0,{_tempo(f['inicio'])},{_tempo(f['fim'])},"
                f"Legenda,,0,0,0,,{{\\fad(90,60)}}{texto}")
        destino.write_text("\n".join(linhas), encoding="utf-8")
        return {"arquivo": str(destino), "trechos": len(falas),
                "ancorada": True, "aprovado": True}
    if tema:
        linhas.append(
            f"Dialogue: 0,0:00:00.30,{_tempo(min(6.0, duracao_s))},"
            f"Legenda,,0,0,0,,{{\\fad(90,60)}}{tema}")
    perguntas = re.findall(r"[^.!?]*\?", str(roteiro.get("roteiro") or ""))
    pergunta = perguntas[-1].strip() if perguntas else ""
    fecho = (f"{pergunta}\\N" if pergunta else "") + \
        f"Comenta a palavra {palavra}"
    linhas.append(
        f"Dialogue: 0,{_tempo(max(duracao_s - 5.0, 0))},"
        f"{_tempo(duracao_s)},Legenda,,0,0,0,,"
        f"{{\\fad(90,60)}}{fecho}")
    destino.write_text("\n".join(linhas), encoding="utf-8")
    return {"arquivo": str(destino), "trechos": 2,
            "ancorada": False, "aprovado": True}


def montar_kids(corte, leg, destino: Path, pasta: Path, teto=300, voz=None):
    """Montagem do Horário Kids: corte 9:16 com som original do
    desenho e narração INTERCALADA do Pracinha (gancho/meio/fecho,
    dono 28/12/2026). Na fala o áudio do desenho é cortado
    (-34 dB por janela) e volta inteiro nos trechos solo. Sem
    música por cima. -14 LUFS, estéreo 48 kHz, voz limpa sem
    chiado (afftdn+gate, mesma cadeia dos curtos)."""
    for nome, parte in (("corte", corte), ("legenda", leg)):
        if not parte.get("aprovado"):
            raise RuntimeError(f"montagem kids: {nome} nao aprovado")
    total = corte["duracao_s"]
    if not 30 <= total <= 46:
        raise RuntimeError(f"montagem kids: total {total:.1f}s fora de 30-46s")
    stem = pasta / "audio-original-stem.wav"
    # Desenho antigo vem quieto com pico alto: loudnorm de passada
    # única (dinâmico) não chega em -14 e a conferência reprova
    # audio_lufs_-14_aprox (Betty Boop 28/12). Comprime de leve,
    # mede e normaliza com os valores medidos (linear).
    # Desenho de 1928 vem com chiado de filme velho: mesma limpeza
    # dos outros caminhos (afftdn + highpass + lowpass). O Kids era
    # o único sem, e o loudnorm levantava o chiado junto com a fala.
    # Lowpass em 6,5 kHz: corta o chiado sem abafar a fala original.
    base = ("aresample=48000,aformat=channel_layouts=stereo,"
            "afftdn=nr=10:nf=-38,highpass=f=70,lowpass=f=6500,"
            "acompressor=threshold=-18dB:ratio=4:attack=5:release=200")
    medido = ""
    try:
        r = subprocess.run(
            ["ffmpeg", "-v", "info", "-t", f"{total:.3f}",
             "-i", corte["arquivo"], "-vn", "-af",
             base + ",loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json",
             "-f", "null", "-"], capture_output=True, text=True,
            timeout=180)
        m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr, re.S)
        if m:
            d = json.loads(m.group(0))
            medido = (f":measured_I={d['input_i']}"
                      f":measured_TP={d['input_tp']}"
                      f":measured_LRA={d['input_lra']}"
                      f":measured_thresh={d['input_thresh']}"
                      f":offset={d['target_offset']}:linear=true")
    except Exception:
        medido = ""
    entradas = ["-i", corte["arquivo"]]
    linha = []
    if voz and voz.get("falas"):
        linha = linha_tempo_kids(
            [f["duracao_s"] for f in voz["falas"]], total)
        partes = []
        for i, (f, t) in enumerate(zip(voz["falas"], linha), start=1):
            entradas += ["-i", f["arquivo"]]
            ms = int(t["inicio"] * 1000)
            # Voz Kokoro nasce ~-23 LUFS: sem normalizar, o loudnorm
            # final levanta tudo junto e a narracao some debaixo do
            # desenho (dono nao ouviu fala nenhuma, 28/12). Normaliza
            # cada fala pra -14 LUFS ANTES de posicionar.
            partes.append(
                f"[{i}:a]afftdn=nr=10:nf=-38,"
                "agate=threshold=0.006:ratio=2:range=0.04,"
                "loudnorm=I=-14:TP=-1.5:LRA=7,"
                f"aresample=48000,aformat=channel_layouts=stereo,"
                f"adelay={ms}|{ms},apad=whole_dur={total:.3f}[v{i}]")
        mix = "".join(f"[v{i}]" for i in range(1, len(linha) + 1))
        # Ordem do dono 28/12: na fala CORTA o audio do desenho,
        # narra, depois o original volta. Corte deterministico por
        # janela (volume 0.02 = -34dB), nao sidechain que depende
        # do nivel da voz e deixava o desenho por cima.
        janelas = "+".join(
            f"between(t,{max(0.0, t['inicio'] - 0.1):.3f},"
            f"{t['inicio'] + t['duracao_s'] + 0.1:.3f})" for t in linha)
        filtro = (
            f"[0:v]trim=0:{total:.3f},setsar=1,subtitles={leg['arquivo']}[vout];"
            + ";".join(partes) + ";"
            f"{mix}amix=inputs={len(linha)}:duration=first:normalize=0[voz];"
            f"[0:a]{base},"
            f"volume=0.02:enable='{janelas}',"
            f"apad=whole_dur={total:.3f}[origd];"
            "[origd]asplit=2[stem][origmix];"
            "[voz][origmix]amix=inputs=2:duration=first:normalize=0,"
            "loudnorm=I=-14:TP=-1.5:LRA=11,"
            "aresample=48000,aformat=channel_layouts=stereo[aout]")
    else:
        filtro = (
            f"[0:v]trim=0:{total:.3f},setsar=1,subtitles={leg['arquivo']}[vout];"
            f"[0:a]{base},"
            f"loudnorm=I=-14:TP=-1.5:LRA=11{medido},"
            "aresample=48000,aformat=channel_layouts=stereo,"
            "asplit=2[aout][stem]")
    rodar(["ffmpeg", "-y", "-v", "error"] + entradas + [
           "-filter_complex", filtro,
           "-map", "[vout]", "-map", "[aout]",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
           "-threads", "2", "-pix_fmt", "yuv420p", "-profile:v", "high",
           "-movflags", "+faststart",
           "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2", "-shortest", str(destino),
           "-map", "[stem]", "-c:a", "pcm_s16le", str(stem)],
          teto, "montagem kids")
    # Segunda passada de LUFS sem engolir exceção: antes o `except:
    # pass` escondia a correção que não rodou (e a que rodava saía
    # sem -ar/-ac, podendo voltar mono/fora de 48 kHz). Fora da
    # faixa depois de corrigir = erro alto, episódio não nasce torto.
    loud = _loudness(destino)
    if not -16.5 <= loud["lufs"] <= -11.5:
        ganho = max(-12.0, min(12.0, -14.0 - loud["lufs"]))
        corrigido = pasta / "video-lufs.mp4"
        rodar(["ffmpeg", "-y", "-v", "error", "-i", str(destino),
               "-c:v", "copy", "-af",
               f"volume={ganho:.2f}dB,alimiter=limit=0.84,"
               "aresample=48000,aformat=channel_layouts=stereo",
               "-c:a", "aac", "-b:a", "160k",
               "-ar", "48000", "-ac", "2", str(corrigido)],
              teto, "montagem kids lufs")
        corrigido.replace(destino)
        # Stem acompanha o arquivo corrigido (medição honesta).
        rodar(["ffmpeg", "-y", "-v", "error", "-i", str(destino),
               "-vn", "-c:a", "pcm_s16le",
               "-ar", "48000", "-ac", "2", str(stem)],
              teto, "montagem kids stem")
        loud = _loudness(destino)
        if not -16.5 <= loud["lufs"] <= -11.5:
            raise RuntimeError(
                f"montagem kids: LUFS {loud['lufs']:.1f} fora de "
                "-16.5..-11.5 depois da segunda passada")
    return {"arquivo": str(destino), "duracao_s": duracao(destino),
            "musica": None, "stem": str(stem), "efeitos": [],
            "trechos_aprovados": bool(corte.get("trechos")),
            "narracao_intercalada": bool(linha),
            "falas_kids": linha,
            "sem_narracao": not linha, "aprovado": True}


def capa(corte, montagem, destino: Path, teto=120):
    """Quadro mais nítido do próprio vídeo, sem arte/texto.

    Antes era um segundo fixo (duração/3), que pegava olho fechado e
    motion blur. Agora amostra o miolo do vídeo e escolhe o quadro com
    mais nitidez e contraste, descartando cartão e quadro sólido.
    """
    dur = float(montagem["duracao_s"])
    inicio, fim = dur * 0.15, dur * 0.75
    melhor, nota = inicio, -1.0
    try:
        for segundo, quadro in melhores._quadros(corte["arquivo"], inicio, fim):
            m = melhores.medir(quadro)
            if m["cartao"] or m["solido"]:
                continue
            nota_quadro = m["nitidez"] + min(m["desvio"], 55) * 0.15
            if nota_quadro > nota:
                melhor, nota = segundo, nota_quadro
    except Exception as exc:
        print(f"[capa] medida falhou, usando o miolo: {exc}", flush=True)
    rodar(["ffmpeg", "-y", "-v", "error", "-ss", str(melhor),
           "-i", corte["arquivo"], "-frames:v", "1", "-q:v", "2", str(destino)],
          teto, "capa")
    # Capa parada/sólida não publica: sem quadro bom medido, a capa
    # nasce marcada e a conferência reprova (capa_do_video).
    return {"arquivo": str(destino), "segundo": melhor,
            "nitidez": round(nota, 2) if nota >= 0 else None,
            "solida": nota < 0, "aprovado": nota >= 0}


def _silencio_inicial(arquivo):
    """Segundos de silencio antes do primeiro som (gancho atrasado)."""
    r = subprocess.run(
        ["ffmpeg", "-i", str(arquivo), "-af",
         "silencedetect=noise=-45dB:d=0.05", "-f", "null", "-"],
        capture_output=True, text=True, timeout=120)
    m = re.search(r"silence_start:\s*0(?:\.0+)?\b.*?silence_end:\s*([\d.]+)",
                  r.stderr, re.S)
    return float(m.group(1)) if m else 0.0


def _loudness(arquivo):
    """LUFS integrado e pico verdadeiro, medidos (loudnorm print)."""
    r = subprocess.run(["ffmpeg", "-i", str(arquivo), "-vn", "-af",
                        "loudnorm=print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True, timeout=180)
    m = re.search(r'"input_i"\s*:\s*"(-?[\d.]+)".*?"input_tp"\s*:\s*"(-?[\d.]+)"',
                  r.stderr, re.S)
    if not m:
        raise RuntimeError("conferencia: loudness nao medido")
    return {"lufs": float(m.group(1)), "pico_tp": float(m.group(2))}


def _gain_musica(arquivo, alvo_db=-23.0, teto=3.5) -> float:
    """Ganho por faixa: o acervo varia muito de volume e o volume fixo
    reprovava a conferencia nas faixas quietas (musica_audivel_stem).
    Normaliza a media pra ~-23dB antes do ducking (lowpass 1800 tirou energia da cama; stem caia pra -41dB e reprovava audivel/chiado nas pausas, 28/12); sem medicao, 0.55.

    -26dB com teto 4.0 levantava o chiado das gravações antigas junto com
    a música: a faixa quieta ganhava 4x e o chiado vinha no mesmo ganho."""
    try:
        media = _media_db(arquivo)
    except Exception:
        return 0.55
    if media <= -60:
        return 0.55
    ganho = 10 ** ((alvo_db - media) / 20.0)
    # Teto 4.0 e não 1.0: o caso que reprovava era justamente a faixa
    # QUIETA, que precisa de ganho acima de 1. Travar em 1 deixava a
    # música enterrada e o stem abaixo de -40 dB de novo.
    return min(max(ganho, 0.12), teto)


def _media_db(arquivo):
    r = subprocess.run(["ffmpeg", "-i", str(arquivo), "-af", "volumedetect",
                        "-f", "null", "-"], capture_output=True, text=True, timeout=120)
    m = re.search(r"mean_volume:\s*(-?[\d.]+) dB", r.stderr)
    return float(m.group(1)) if m else -99.0


# Chiado (28/12): a conferência aprovava episódio com chiado de 78 rpm
# audível atrás da voz porque nenhum item media a faixa do chiado.
# Medidos na mão: tortos com 36-53% da energia das pausas entre 2-8 kHz,
# Kids limpo com 7,4% (remedido aqui: 9,0%; fila torta 15h/18h de
# 28/12: 17-23% nas pausas). Limiar entre limpo e torto: pausa
# acima de 14% reprova; stem de música acima de 25% reprova
# (música limpa tem harmônico legítimo em 2-5 kHz, torto passa de 36%).
CHIADO_LIMIAR_PAUSAS = 0.14
CHIADO_LIMIAR_STEM = 0.25
# Teto do stem de música: audível é >-40 dB, mas stem alto demais é a
# cama crua/ganho estourado que traz o chiado junto. Alvo do ganho é
# -30 dB antes do ducking; stem final acima de -24 dB reprova.
STEM_MUSICA_TETO_DB = -24.0
CONFERENCIA_VERSAO = 5   # 5 = vinheta inteira+titulo sangue/azul+segura


def _rms_janelas(arquivo, banda=False, inicio=0.0):
    """RMS (dBFS) por janela de 0,2s, mono 48 kHz. `banda` filtra
    2-8 kHz (a faixa do chiado) antes de medir.

    Sem downsample antes do filtro: áudio torto em 96 kHz tem
    ultrassom que aliasa pra dentro da banda ao cair pra 16 kHz e
    a fração estourava pra 100% (medido 28/12, fila 15h/18h)."""
    filtro = "pan=mono|c0=c0"
    if banda:
        filtro += ",highpass=f=2000,lowpass=f=8000"
    filtro += (",aresample=48000,asetnsamples=n=9600,"
               "astats=metadata=1:reset=1,"
               "ametadata=print:key=lavfi.astats.Overall.RMS_level")
    entrada = (["-ss", f"{inicio:.3f}"] if inicio else []) + ["-i", str(arquivo)]
    r = subprocess.run(["ffmpeg", "-v", "info"] + entrada +
                        ["-vn", "-af", filtro, "-f", "null", "-"],
                       capture_output=True, text=True, timeout=300)
    valores = []
    for bruto in re.findall(r"RMS_level=(-?[\d.]+|-inf)", r.stderr):
        valores.append(-99.0 if bruto == "-inf" else float(bruto))
    return valores


def _fracao_banda(arquivo):
    """Energia 2-8 kHz / energia total do arquivo inteiro (stem)."""
    total = _media_db(arquivo)
    if total <= -60:
        return 0.0
    r = subprocess.run(
        ["ffmpeg", "-i", str(arquivo), "-af",
         "highpass=f=2000,lowpass=f=8000,volumedetect",
         "-f", "null", "-"], capture_output=True, text=True, timeout=180)
    m = re.search(r"mean_volume:\s*(-?[\d.]+) dB", r.stderr)
    if not m:
        raise RuntimeError("conferencia: banda do chiado nao medida")
    return min(1.0, 10 ** ((float(m.group(1)) - total) / 10.0))


def _medir_chiado(arquivo, stem=None, stem_musica=True, inicio=0.0):
    """Chiado remedido no vídeo FINAL: energia 2-8 kHz nas pausas
    (janelas quietas, onde só sobra cama/chiado) e no stem de música.

    Voz/fala tem energia legítima em 2-8 kHz, por isso a medida do
    arquivo final é só nas pausas: janela pelo menos 8 dB abaixo da
    mediana e acima do silêncio digital. Sem pausa mensurável, vale
    o quartil mais quieto. Pausa em silêncio de verdade = limpo."""
    cheio = _rms_janelas(arquivo, inicio=inicio)
    banda = _rms_janelas(arquivo, banda=True, inicio=inicio)
    n = min(len(cheio), len(banda))
    if n < 10:
        raise RuntimeError("conferencia: chiado nao medido (audio curto)")
    cheio, banda = cheio[:n], banda[:n]
    ordenado = sorted(cheio)
    mediana = ordenado[n // 2]
    pausas = [i for i, v in enumerate(cheio)
              if v <= mediana - 8.0 and v > -65.0]
    if len(pausas) < 5:
        quietas = sorted(range(n), key=lambda i: cheio[i])
        pausas = [i for i in quietas[:max(5, n // 4)] if cheio[i] > -65.0]
    if pausas:
        energia = sum(10 ** (cheio[i] / 10.0) for i in pausas)
        energia_banda = sum(10 ** (banda[i] / 10.0) for i in pausas)
        fracao_pausas = min(1.0, energia_banda / energia) if energia else 0.0
    else:
        fracao_pausas = 0.0
    fracao_stem = None
    stem_db = None
    if stem and stem_musica:
        stem_db = _media_db(stem)
        fracao_stem = _fracao_banda(stem)
    aprovado = (fracao_pausas <= CHIADO_LIMIAR_PAUSAS
                and (fracao_stem is None
                     or fracao_stem <= CHIADO_LIMIAR_STEM)
                and (stem_db is None or stem_db <= STEM_MUSICA_TETO_DB))
    return {"fracao_pausas": round(fracao_pausas, 4),
            "fracao_stem": (round(fracao_stem, 4)
                            if fracao_stem is not None else None),
            "stem_db": stem_db,
            "pausas_s": round(len(pausas) * 0.2, 1),
            "limiar_pausas": CHIADO_LIMIAR_PAUSAS,
            "limiar_stem": CHIADO_LIMIAR_STEM,
            "stem_teto_db": STEM_MUSICA_TETO_DB,
            "aprovado": aprovado}


def _congelamento(arquivo, inicio=0.0):
    """Foto/capa parada no vídeo FINAL: freeze >=2s reprova.

    O corte já barrava congelamento, mas comercial (foto deslizando
    ou tpad clonando o último quadro) e longo (sobra congelada no
    fim) nunca eram remedidos depois da montagem."""
    entrada = (["-ss", f"{inicio:.3f}"] if inicio else []) + ["-i", str(arquivo)]
    r = subprocess.run(
        ["ffmpeg"] + entrada + ["-vf",
         "freezedetect=n=-55dB:d=1.5", "-f", "null", "-"],
        capture_output=True, text=True, timeout=300)
    duracoes = [float(v) for v in
                re.findall(r"freeze_duration:\s*([\d.]+)", r.stderr)]
    # Freeze até o fim do arquivo não emite freeze_duration (só
    # freeze_start): é justamente a sobra congelada no fim. Fecha
    # a conta com a duração total.
    inicios = [float(v) for v in
               re.findall(r"freeze_start:\s*([\d.]+)", r.stderr)]
    fins = [float(v) for v in
            re.findall(r"freeze_end:\s*([\d.]+)", r.stderr)]
    if len(inicios) > len(fins):
        try:
            duracoes.append(max(0.0, duracao(arquivo) - inicios[-1]))
        except Exception:
            duracoes.append(2.0)
    maior = max(duracoes, default=0.0)
    return {"congelamentos": len(duracoes), "maior_s": round(maior, 2),
            "aprovado": maior < 2.0}


def _sem_marca_fonte(arquivo, imagens=None, inicio=0.0,
                     brasao_caixa=None):
    """Marca da fonte (Pollinations) no canto inferior do FINAL.

    Duas provas: (1) toda imagem gerada que entrou declara o corte
    da faixa da marca confirmado na fonte — imagem sem essa prova
    reprova; (2) o canto inferior direito do vídeo pronto é
    remedido QUADRO A QUADRO: carimbo é letra de alto contraste no
    canto (aresta do canto bem acima da do quadro inteiro). A
    mediana de ~8 quadros diluía a cena gerada curta (~5s de 40s)
    e aprovou marca visível (29/12); agora 2+ quadros com carimbo
    reprovam, deslizando junto com a cena ou parados. Legenda fica
    acima (MarginV 190) e fora do canto extremo."""
    for imagem in imagens or []:
        if isinstance(imagem, dict) and not imagem.get("sem_marca_fonte"):
            return {"aprovado": False, "motivo": "imagem gerada sem "
                    "corte da faixa da marca confirmado",
                    "canto": None}
    # Quadro a cada ~2s (teto 60): cena gerada de 5s aparece em
    # 2-3 quadros, nao some na mediana do episodio inteiro.
    try:
        passo = min(2.0, max(0.5, duracao(arquivo) / 60.0))
    except Exception:
        passo = 2.0
    entrada = (["-ss", f"{inicio:.3f}"] if inicio else []) + ["-i", str(arquivo)]
    cmd = ["ffmpeg", "-v", "error"] + entrada + [
           "-vf", f"fps=1/{passo:g},scale=180:320", "-f", "rawvideo",
           "-pix_fmt", "gray", "-"]
    r = subprocess.run(cmd, capture_output=True, timeout=300)
    larg, alt = 180, 320
    tamanho = larg * alt
    quadros = [r.stdout[i * tamanho:(i + 1) * tamanho]
               for i in range(len(r.stdout) // tamanho)]
    if len(quadros) < 3:
        return {"aprovado": False, "motivo": "sem quadro pra medir "
                "o canto inferior", "canto": None}
    # Canto inferior direito: x 76-100%, y 91-100% (abaixo da legenda;
    # x maior dilui a letra do carimbo na cena, medido no sintetico).
    x0, y0 = int(larg * 0.76), int(alt * 0.91)

    def aresta(q, xa, ya):
        soma, conta = 0, 0
        for y in range(ya, alt):
            linha = q[y * larg + xa:(y + 1) * larg]
            pares = list(zip(linha, linha[1:]))
            if brasao_caixa and xa:
                # Mascara só a caixa exata do brasão próprio; o resto
                # do canto segue medido (carimbo da fonte reprova).
                bx = int(brasao_caixa[0] * larg) - xa
                by = int(brasao_caixa[1] * alt)
                if y >= by:
                    pares = [(a, b) for i, (a, b) in enumerate(pares)
                             if i < bx - 1]
            soma += sum(abs(a - b) for a, b in pares)
            conta += max(len(pares), 1)
        return soma / conta

    # Calibrado no sintetico de test_chiado_capa_marca: carimbo
    # aresta_canto 6,6-8,6 e 1,65-2,2x a do quadro; limpo <=6,2
    # isolado e <=1,6x. Quadro com carimbo: aresta alta E bem
    # acima do quadro inteiro (letra pequena, nao cena detalhada).
    com_carimbo = 0
    pior = 0.0
    for q in quadros:
        canto = aresta(q, x0, y0)
        inteiro = aresta(q, 0, 0)
        pior = max(pior, canto)
        if canto > 5.5 and canto > 1.5 * inteiro:
            com_carimbo += 1
    carimbo = com_carimbo >= 2
    return {"aprovado": not carimbo,
            "motivo": "carimbo no canto inferior em "
                      f"{com_carimbo} quadros" if carimbo else "",
            "canto": {"quadros": len(quadros),
                      "quadros_com_carimbo": com_carimbo,
                      "pior_aresta_canto": round(pior, 2)}}


def _fracao_cartao(arquivo, duracao_s, inicio=0.0):
    """Fração de quadros cartão/créditos no vídeo FINAL, remedida.

    A conferência confiava no carimbo trechos_aprovados e deixou
    passar comercial inteiro em tela de texto em inglês (20/12).
    Aqui o arquivo pronto é medido de novo, quadro a quadro.
    """
    quadros = melhores._quadros(arquivo, inicio, duracao_s)
    if not quadros:
        return 1.0
    cartoes = sum(1 for _, q in quadros if melhores.medir(q)["cartao"])
    return cartoes / len(quadros)


def _abertura(arquivo, inicio=0.0):
    """Primeiros 2s remedidos no video FINAL: filme em movimento,
    nunca tela solida/cartao de abertura (Cinema 19/12 abriu bege)."""
    entrada = (["-ss", f"{inicio:.3f}"] if inicio else []) + ["-i", str(arquivo)]
    cmd = ["ffmpeg", "-v", "error"] + entrada + ["-t", "2",
           "-vf", f"fps=2,scale={melhores.LARG}:{melhores.ALT}",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    r = subprocess.run(cmd, capture_output=True, timeout=60)
    tamanho = melhores.LARG * melhores.ALT * 3
    quadros = [r.stdout[i * tamanho:(i + 1) * tamanho]
               for i in range(len(r.stdout) // tamanho)]
    if not quadros:
        return {"aprovada": False, "motivo": "sem quadro de abertura"}
    medidas = [melhores.medir(q) for q in quadros]
    ruins = sum(1 for m in medidas if m["solido"] or m["cartao"])
    return {"aprovada": ruins == 0, "quadros": len(quadros),
            "solidos_ou_cartao": ruins,
            "desvio_medio": round(
                sum(m["desvio"] for m in medidas) / len(medidas), 1)}


def _movimento(arquivo, inicio=0.0):
    """Movimento real do video FINAL: diferenca entre quadros.

    Ordem do dono em 25/12/2026: episodio so-foto nao passa. O
    Comercial daquele dia era ilustracao parada em loop (mediana de
    diferenca 1,5) e a conferencia aprovou porque so olhava a
    abertura. Filme de verdade mexe o quadro inteiro."""
    entrada = (["-ss", f"{inicio:.3f}"] if inicio else []) + ["-i", str(arquivo)]
    cmd = ["ffmpeg", "-v", "error"] + entrada + [
           "-vf", "fps=2,scale=90:160",
           "-f", "rawvideo", "-pix_fmt", "gray", "-"]
    r = subprocess.run(cmd, capture_output=True, timeout=120)
    tamanho = 90 * 160
    quadros = [r.stdout[i * tamanho:(i + 1) * tamanho]
               for i in range(len(r.stdout) // tamanho)]
    if len(quadros) < 4:
        return {"mediana": 0.0, "fracao_movendo": 0.0, "aprovado": False}
    diffs = []
    for a, b in zip(quadros, quadros[1:]):
        amostra_a, amostra_b = a[::37], b[::37]
        diffs.append(sum(abs(x - y) for x, y in
                         zip(amostra_a, amostra_b)) / len(amostra_a))
    ordenadas = sorted(diffs)
    mediana = ordenadas[len(ordenadas) // 2]
    fracao = sum(1 for d in diffs if d > 3) / len(diffs)
    return {"mediana": round(mediana, 2),
            "fracao_movendo": round(fracao, 2),
            "aprovado": mediana >= 2.5 and fracao >= 0.5}


def conferir(roteiro, filme, montagem, cap, destino_quadros: Path):
    """Conferência item a item; reprova alto se qualquer item falhar."""
    arquivo = montagem["arquivo"]
    r = rodar(["ffprobe", "-v", "error", "-show_entries",
               "stream=codec_type,width,height,sample_rate,channels", "-show_entries", "format=duration",
               "-of", "json", arquivo], 60, "conferencia")
    dados = json.loads(r.stdout)
    video = next((s for s in dados["streams"] if s["codec_type"] == "video"), {})
    trilhas_audio = sum(1 for s in dados["streams"]
                        if s["codec_type"] == "audio")
    tem_audio = trilhas_audio >= 1
    audio = next((s for s in dados["streams"] if s["codec_type"] == "audio"), {})
    d = float(dados["format"]["duration"])
    stem_db = _media_db(montagem["stem"])
    loud = _loudness(arquivo)
    vinheta_s = float(montagem.get("vinheta_s") or 0.0)
    maior_pausa = _maior_pausa(arquivo, inicio=vinheta_s)
    silencio_inicial = _silencio_inicial(arquivo)
    fracao_cartao = _fracao_cartao(arquivo, d, inicio=vinheta_s)
    movimento = _movimento(arquivo, inicio=vinheta_s)
    abertura = _abertura(arquivo, inicio=vinheta_s)
    # Chiado/marca/freeze remedidos no FINAL (28/12): nenhum item
    # media chiado, carimbo da fonte ou foto parada depois da
    # montagem — episódio torto aprovava e ia pra fila.
    kids = False  # Kids cancelado: nenhum caminho sem narração ativo
    chiado = _medir_chiado(arquivo, montagem.get("stem"),
                           stem_musica=True, inicio=vinheta_s)
    marca = _sem_marca_fonte(arquivo, montagem.get("imagens"),
                             inicio=vinheta_s,
                             brasao_caixa=montagem.get("brasao_caixa"))
    congelamento = _congelamento(arquivo, inicio=vinheta_s)
    tema_filme = fontes.avaliar_tema(
        roteiro,
        " ".join(str(filme.get(k) or "") for k in
                 ("texto_tema", "titulo", "title", "descricao")),
        serie=str(roteiro.get("serie") or ""))
    capa_existe = Path(cap["arquivo"]).exists()
    itens = {
        "duracao_ok": DUR_MIN_S <= d <= DUR_MAX_S,
        "resolucao_720x1280": (video.get("width"), video.get("height")) == (720, 1280),
        "audio_presente": tem_audio,
        "uma_trilha_audio_mixada": trilhas_audio == 1,
        "audio_estereo_48k": (str(audio.get("sample_rate")) == "48000"
                              and int(audio.get("channels") or 0) == 2),
        "sem_silencio_inicial": silencio_inicial < 0.25,
        "trechos_melhores_aprovados": bool(
            montagem.get("trechos_aprovados")),
        # Reavaliado aqui no titulo/descricao do filme: carimbo
        # tema_aprovado fixo aprovou golfinho/cafe/entrevista
        # fora do tema (29/12). Sem texto de prova, reprova.
        "filme_do_tema": tema_filme[0],
        # Zero quadro cartao/creditos amostrado: o teto antigo de
        # 20% deixava ~8s de creditos num curto de 44s aprovar
        # (01/01/2027). Falso positivo nao mata a vaga: quem
        # reprova aqui faz o produzir pular pro proximo candidato.
        "sem_cartao_texto": fracao_cartao == 0.0,
        "abertura_filme_movimento": abertura["aprovada"],
        "filme_movimento_real": movimento["aprovado"],
        # Kids: stem é o áudio original do desenho, não cama de
        # música — audível/teto de stem não se aplicam a ele.
        "musica_audivel_stem": kids or stem_db > -40,
        "musica_stem_teto": kids or stem_db <= STEM_MUSICA_TETO_DB,
        "sem_chiado": chiado["aprovado"],
        "sem_marca_fonte": marca["aprovado"],
        "sem_congelamento": congelamento["aprovado"],
        # Kids sem narração: quem fala é o desenho; pausa de cena
        # de até 2,5s é do filme, não silêncio morto de montagem.

        "audio_lufs_-14_aprox": -16.5 <= loud["lufs"] <= -11.5,
        "pico_sem_clipping": loud["pico_tp"] <= -0.3,
        "sem_silencio_morto": maior_pausa < 1.0,
        "roteiro_aprovado": bool(roteiro.get("aprovado")),
        "filme_com_licenca": bool(filme.get("licenca")),
        "capa_do_video": capa_existe and not cap.get("solida"),
        "vinheta_mundo": bool(montagem.get("vinheta_mundo"))
        and 5.2 <= vinheta_s <= 6.2,
        "subtitulo_vinheta_narrado": bool(
            montagem.get("subtitulo_narrado")
            and montagem.get("subtitulo_vinheta")),
        "brasao_pracinha": bool(montagem.get("brasao_pracinha")),
        "transicao_suave": bool(montagem.get("transicao_suave")),
        "vinheta_fecho": bool(montagem.get("vinheta_fecho")),
        "fecho_mesmo_mundo": bool(
            fecho_de(str(roteiro.get("roteiro") or ""))),
        "pauta_mesmo_mundo": (
            str(roteiro.get("roteiro") or "").startswith(
                "Você sabe o que aconteceu?")
            and "Estamos no mesmo mundo?" in str(roteiro.get("roteiro") or "")
            and "Segue aqui e comenta a palavra MUNDO"
            in str(roteiro.get("roteiro") or "")),
    }
    rodar(["ffmpeg", "-y", "-v", "error", "-i", arquivo,
           "-vf", "fps=1/8,scale=180:320,tile=5x1", "-frames:v", "1",
           str(destino_quadros)], 120, "quadros")
    aprovado = all(itens.values())
    resultado = {"versao": CONFERENCIA_VERSAO,
                 "itens": itens, "duracao_s": d, "stem_musica_db": stem_db,
                 "chiado": chiado, "marca_fonte": marca,
                 "congelamento": congelamento,
                 "lufs": loud["lufs"], "pico_tp": loud["pico_tp"],
                 "maior_pausa_s": round(maior_pausa, 2),
                 "silencio_inicial_s": round(silencio_inicial, 2),
                 "trilhas_audio": trilhas_audio,
                 "fracao_cartao": round(fracao_cartao, 2),
                 "abertura": abertura, "movimento": movimento,
                 "tema_filme": {"casados": tema_filme[2],
                                "motivo": tema_filme[3]},
                 "filme": filme.get("identificador") or "",
                 "quadros": str(destino_quadros), "aprovado": aprovado}
    if not aprovado:
        detalhe = ""
        if not itens.get("sem_chiado"):
            detalhe = f" (chiado_pausas={chiado['fracao_pausas']}, chiado_stem={chiado['fracao_stem']}, stem_db={chiado['stem_db']})"
        raise RuntimeError("conferencia reprovou: " +
                           ", ".join(k for k, v in itens.items() if not v)
                           + detalhe)
    return resultado
