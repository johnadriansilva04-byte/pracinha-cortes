"""A Questão do Dia: pega a notícia, formula a pergunta e desenha o card."""

import asyncio
import concurrent.futures
import io
import json
import os
import random
import re
import time
import uuid
import xml.etree.ElementTree as ET
from datetime import timedelta
from pathlib import Path

import httpx

import fundo
from PIL import Image, ImageDraw, ImageFont

import arco
import brain
import voz
import capa
import cinema
import desafios
import orientacoes
import pesquisador
import cortes
import nuvem
import inspecao
import maquinas
import posts
import rodizio
import series
import temporada

FONTES = (
    ("G1 Tecnologia", "https://g1.globo.com/rss/g1/tecnologia/"),
    ("Olhar Digital", "https://olhardigital.com.br/feed/"),
    ("Canaltech", "https://canaltech.com.br/rss/"),
    ("Folha Tec", "https://feeds.folha.uol.com.br/tec/rss091.xml"),
)
# A série é só de tecnologia e segurança: a manchete precisa tocar num destes assuntos.
TEMAS = (
    "golpe", "fraude", "hacker", "invas", "vazament", "senha", "seguranc", "segurança",
    "ciber", "ransomware", "phishing", "malware", "vírus", "virus", "dados", "privacidade",
    "inteligência artificial", "inteligencia artificial", " ia ", "deepfake", "algoritmo",
    "vigilância", "vigilancia", "lgpd", "aplicativo", "app ", "celular", "internet",
    "rede social", "tecnologia", "digital", "banco", "pix", "golpista", "clonagem",
    "autentica", "cripto", "satélite", "satelite", "chip", "5g", "software", "atualiza",
)
UA = {"User-Agent": "Mozilla/5.0 (compatible; PracinhaBot/1.0)"}
FONTES_DIR = Path(__file__).with_name("assets") / "fontes"
COFRE, OBJETO = "docs", "questoes.json"
KICKER = series.SERIES["questao"]["kicker"]
# Cada post sai com um visual diferente: o feed não pode parecer cópia do anterior.
ESTILOS = ("psico", "escuro", "psico-faixa", "papel", "carimbo")
RODAPE = "Pracinha"
LARGURA = ALTURA = 1080

def _chave() -> tuple[str, str]:
    url = (os.environ.get("SUPABASE_URL") or "").strip().rstrip("/")
    chave = (os.environ.get("SUPABASE_KEY") or "").strip()
    return url, chave


def _noticias() -> list[dict]:
    """Lê os feeds e devolve manchetes com link e resumo."""
    itens = []
    for fonte, endereco in FONTES:
        try:
            resposta = httpx.get(endereco, timeout=20, follow_redirects=True, headers=UA)
            if resposta.status_code != 200:
                continue
            raiz = ET.fromstring(resposta.content)
        except Exception:
            continue
        for item in raiz.iter("item"):
            titulo = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            resumo = re.sub(r"<[^>]+>", " ", item.findtext("description") or "").strip()
            assunto = f"{titulo} {resumo}".lower()
            if titulo and link and any(tema in assunto for tema in TEMAS):
                itens.append({"fonte": fonte, "titulo": titulo, "link": link, "resumo": resumo[:400]})
    random.shuffle(itens)
    return itens


def _memoria() -> dict:
    url, chave = _chave()
    if not (url and chave):
        return {}
    try:
        resposta = httpx.get(
            f"{url}/storage/v1/object/{COFRE}/{OBJETO}",
            headers={"apikey": chave, "Authorization": f"Bearer {chave}"},
            # o Storage serve cópia velha do CDN; o parâmetro novo fura esse cache
            params={"t": uuid.uuid4().hex},
            timeout=15,
        )
        if resposta.status_code == 200:
            dados = resposta.json()
            return dados if isinstance(dados, dict) else {}
    except Exception:
        pass
    return {}


def _guardar_memoria(dados: dict) -> None:
    url, chave = _chave()
    if not (url and chave):
        return
    try:
        httpx.post(
            f"{url}/storage/v1/object/{COFRE}/{OBJETO}",
            headers={
                "apikey": chave,
                "Authorization": f"Bearer {chave}",
                "Content-Type": "application/json",
                "x-upsert": "true",
            },
            content=json.dumps(dados).encode(),
            timeout=15,
        )
    except Exception:
        pass


def _ja_usou(link: str) -> bool:
    return link in (_memoria().get("links") or [])


def _marcar_usado(link: str) -> None:
    dados = _memoria()
    links = [l for l in (dados.get("links") or []) if l != link]
    links.append(link)
    dados["links"] = links[-300:]
    _guardar_memoria(dados)


# Rumor de produto que ainda não existe. "Vazamento de dados" é notícia e fica.
RUMORES = (
    "rumor",
    "pode ser lançado",
    "pode chegar ao mercado",
    "suposto lançamento",
    "suposta novidade",
    "especula",
    "pode se separar",
    "pode deixar de",
    "previsão de",
    "prevê que",
)


def _e_rumor(noticia: dict) -> bool:
    """Notícia de produto que ainda não existe não vira episódio: o acervo é a fonte."""
    texto = re.sub(r"\s+", " ", f"{noticia.get('titulo') or ''} {noticia.get('resumo') or ''}").lower()
    return any(palavra in texto for palavra in RUMORES)


def _escolher_noticia() -> dict | None:
    for noticia in _noticias():
        if _ja_usou(noticia["link"]) or _e_rumor(noticia):
            continue
        return noticia
    return None


def _limpar(texto: str) -> str:
    return re.sub(r"\s+", " ", (texto or "")).strip().strip('"')


def _ler_json(bruto: str) -> dict:
    try:
        return json.loads(bruto[bruto.index("{") : bruto.rindex("}") + 1])
    except Exception:
        return {}


_FUTURO = re.compile(r"\b(vai|vão|vamos|será|serão|daqui|futuro|futura|próxim[oa]s?|adiante|um dia|202[6-9]|20[3-9]\d)\b", re.I)


def _olha_pra_frente(pergunta: str) -> bool:
    """A pergunta da casa é sempre sobre o que vem: se ficou no passado, volta para o modelo."""
    return bool(_FUTURO.search(pergunta or ""))


async def _material(tema: str) -> str:
    """O que o pesquisador achou sobre o tema; se falhar, o post sai sem ele."""
    import asyncio

    try:
        return await asyncio.to_thread(pesquisador.contexto, tema)
    except Exception as exc:
        print(f"[pesquisador] sem material: {exc}", flush=True)
        return ""


_ESPERA_ATE = 0.0


def em_espera() -> bool:
    """O provedor bateu no limite: não adianta insistir a cada tique."""
    return time.time() < _ESPERA_ATE


def _limite(exc: Exception) -> bool:
    texto = f"{type(exc).__name__} {exc}".lower()
    return "429" in texto or "ratelimit" in texto or "rate limit" in texto


_ATE_RESERVA = 0.0


async def _chamar(modelo, nome: str, conversa: list[dict]) -> dict:
    resposta = await modelo.chat.completions.create(
        model=nome, temperature=0.7, max_tokens=1100, messages=conversa
    )
    return _ler_json(resposta.choices[0].message.content or "")


async def _pedir(modelo, nome: str, conversa: list[dict]) -> dict:
    global _ESPERA_ATE, _ATE_RESERVA

    outro = brain.reserva()
    if outro and time.time() < _ATE_RESERVA:
        return await _chamar(outro[0], outro[1], conversa)

    espera = 15
    for tentativa in range(3):
        try:
            return await _chamar(modelo, nome, conversa)
        except Exception as exc:
            if not _limite(exc):
                raise
            if tentativa == 2:
                if outro:
                    print("[roteiro] cota estourada: entro com a conta de reserva", flush=True)
                    _ATE_RESERVA = time.time() + 600
                    return await _chamar(outro[0], outro[1], conversa)
                _ESPERA_ATE = time.time() + 600
                raise RuntimeError(
                    "cota do modelo estourada (429): volto em dez minutos"
                ) from exc
            print(f"[roteiro] limite do modelo: espero {espera}s e tento de novo", flush=True)
            await asyncio.sleep(espera)
            espera *= 2
    raise RuntimeError("o modelo não devolveu pergunta")


def _corrigir(conversa: list[dict], dados: dict, recado: str) -> list[dict]:
    """Devolve o que o modelo disse e cobra o conserto, sem perder o pedido original."""
    return [
        conversa[0],
        conversa[1],
        {"role": "assistant", "content": json.dumps(dados, ensure_ascii=False)},
        {"role": "user", "content": recado},
    ]


async def _revisar(modelo, nome: str, conversa: list[dict], dados: dict) -> dict:
    """Segunda passada: o editor cobra gancho, tese, virada e fecho antes de publicar."""
    if os.environ.get("ROTEIRO_REVISAO", "1") != "1":
        return dados
    recado = (
        "Você é o editor de mesa. Leia o roteiro abaixo e devolva o JSON inteiro melhorado, "
        "com as mesmas chaves e os mesmos fatos: gancho nos primeiros três segundos, uma tese "
        "clara, uma virada e fecho com pergunta olhando para a frente. Corte o que não trabalha. "
        "Não invente número, data ou nome.\n\n" + json.dumps(dados, ensure_ascii=False)
    )
    try:
        revisado = await _pedir(modelo, nome, _corrigir(conversa, dados, recado))
    except Exception as exc:
        print(f"[roteiro] revisão não saiu: {exc}", flush=True)
        return dados
    if not revisado.get("pergunta") or not (revisado.get("legenda") or revisado.get("historia")):
        return dados
    return revisado


async def _formular(noticia: dict, serie: str = "questao", hora: str = "") -> dict:
    cliente = brain._client()
    if cliente is None:
        raise RuntimeError("sem modelo configurado (CF_API_TOKEN ou MODEL_API_KEY)")
    modelo, nome = cliente
    # a manchete vem de fora: entra como dado, com invisíveis fora e tamanho limitado
    fonte_limpa = inspecao.analisar(noticia["titulo"])["texto"][:300]
    resumo_limpo = inspecao.analisar(noticia["resumo"])["texto"][:400]
    pedido = (
        f"Fonte: {noticia['fonte']}\n"
        f"Manchete: {fonte_limpa}\n"
        f"Resumo: {resumo_limpo}"
    )
    material = await _material(noticia["titulo"])
    recado = orientacoes.ultima(serie)
    if material:
        pedido = f"{pedido}\n\n{material}"
    if recado:
        pedido = f"{pedido}\n\nORIENTAÇÃO DO DONO PARA ESTA SÉRIE: {recado}"
    fio = arco.contexto(hora, serie)
    if fio:
        pedido = f"{pedido}\n\n{fio}"
    if serie == "maquinas":
        lembranca = maquinas.contexto()
        if lembranca:
            pedido = f"{pedido}\n\n{lembranca}"
    conversa = [
        {"role": "system", "content": series.dados(serie)["instrucao"] + "\n\n" + voz.VOZ},
        {"role": "user", "content": pedido},
    ]
    dados: dict = {}
    for _ in range(2):
        dados = await _pedir(modelo, nome, conversa)
        pergunta = _limpar(dados.get("pergunta", ""))
        if pergunta and _olha_pra_frente(pergunta):
            break
        conversa = _corrigir(conversa, dados, (
            "Essa pergunta ficou no passado. Reescreva só a pergunta olhando para a frente: "
            "o que vai acontecer, o que a pessoa acha que vem por aí. Devolva o JSON inteiro."
        ))
    historia = _historia(dados.get("historia"))
    if not historia:
        dados = await _pedir(modelo, nome, _corrigir(conversa, dados, (
            "Faltou a história. Devolva o JSON inteiro com \"historia\": cinco frases emendadas "
            "(o caso, o documento, a virada, o desfecho, a lição), cada uma com fato concreto."
        )))
        historia = _historia(dados.get("historia"))
    if historia and not _tem_lastro(historia):
        dados = await _pedir(modelo, nome, _corrigir(conversa, dados, (
            "A história não tem um único número, data ou nome. Conte o caso com o fato concreto: "
            "quantos, quando, onde, quem assinou. Devolva o JSON inteiro."
        )))
        historia = _historia(dados.get("historia")) or historia
    if serie == "maquinas":
        dados = await _revisar(modelo, nome, conversa, dados)
        historia = _historia(dados.get("historia")) or historia
    pergunta = _limpar(dados.get("pergunta", ""))
    if not pergunta:
        # o modelo às vezes devolve prosa ou JSON cortado: cobra uma vez, só o JSON
        dados = await _pedir(modelo, nome, _corrigir(conversa, dados, (
            "Devolva SÓ o JSON, sem texto em volta, com as chaves \"pergunta\", \"legenda\", "
            "\"historia\" (lista de cinco frases) e \"dica\". A pergunta olha para a frente."
        )))
        pergunta = _limpar(dados.get("pergunta", ""))
    legenda = (dados.get("legenda") or "").strip()
    if not pergunta:
        raise RuntimeError("o modelo não devolveu pergunta")
    return {
        "pergunta": pergunta,
        "legenda": legenda,
        "fato": _limpar(dados.get("fato", "")),
        "dica": _limpar(dados.get("dica", "")),
        "historia": historia,
    }


MODAIS = re.compile(r"\b(pode|podem|poderia|poderiam|talvez|prevê|previsão)\b", re.IGNORECASE)


def _tem_lastro(historia: list[str]) -> bool:
    """Caso de verdade traz número, data ou nome, e não é previsão disfarçada."""
    if not historia:
        return False
    if sum(1 for frase in historia if MODAIS.search(frase)) >= 2:
        return False
    return any(re.search(r"\d", frase) for frase in historia)


def _historia(bruto) -> list[str]:
    """Cinco frases com causa, prova e consequência: é o que a narração precisa."""
    if isinstance(bruto, str):
        partes = re.split(r"(?<=[.!?])\s+", bruto)
    elif isinstance(bruto, (list, tuple)):
        partes = [str(p) for p in bruto]
    else:
        return []
    limpas = [_limpar(p) for p in partes]
    return [p for p in limpas if len(p) > 20][:5]


def _fonte(nome: str, tamanho: int) -> ImageFont.FreeTypeFont:
    caminho = FONTES_DIR / nome
    if not caminho.exists():
        # A fonte de emergência do Pillow não tem acento: melhor cair no DejaVuSans.
        caminho = FONTES_DIR / "DejaVuSans.ttf"
    if caminho.exists():
        return ImageFont.truetype(str(caminho), tamanho)
    return ImageFont.load_default(size=tamanho)


def _quebrar(texto: str, fonte, largura: int, desenho: ImageDraw.ImageDraw) -> list[str]:
    linhas, atual = [], ""
    for palavra in texto.split():
        teste = f"{atual} {palavra}".strip()
        if desenho.textlength(teste, font=fonte) <= largura or not atual:
            atual = teste
        else:
            linhas.append(atual)
            atual = palavra
    if atual:
        linhas.append(atual)
    return linhas


def _edicao(serie: str = "questao") -> int:
    """Quantas edições daquela série já saíram."""
    return len([p for p in posts.publicados() if (p.get("serie") or "questao") == serie]) + 1


def _estilo_do_dia(serie: str = "questao") -> int:
    """Séries diferentes no mesmo dia não podem sair com a mesma arte."""
    volta = series.ORDEM.index(serie) if serie in series.ORDEM else 0
    return (len(posts.publicados()) + volta) % len(ESTILOS)


def _cabecalho(kicker: str, edicao: int) -> str:
    """Todo card da série cita o episódio: é a regra da casa."""
    return f"{kicker.upper()} · EPISÓDIO {edicao}"


def _card(
    pergunta: str,
    kicker: str = KICKER,
    estilo: int = 0,
    edicao: int | None = None,
    rodape: str = RODAPE,
    serie: str = "",
    tema: str = "",
) -> bytes:
    titulo = _cabecalho(kicker, _edicao() if edicao is None else edicao)
    arte = capa.fazer(
        pergunta,
        serie=serie,
        tema=tema,
        kicker=titulo,
        rodape=rodape,
        largura=LARGURA,
        altura=ALTURA,
        semente=estilo,
    )
    if arte:
        return arte
    nome = ESTILOS[estilo % len(ESTILOS)]
    if nome == "papel":
        return _card_papel(pergunta, titulo, rodape)
    if nome == "carimbo":
        return _card_carimbo(pergunta, titulo, rodape)
    if nome == "faixa":
        return _card_faixa(pergunta, titulo, rodape)
    if nome == "psico":
        return _card_psico(pergunta, titulo, estilo, rodape)
    if nome == "psico-faixa":
        return _card_psico_faixa(pergunta, titulo, estilo, rodape)
    return _card_escuro(pergunta, titulo, rodape)


def _fonte_do_titulo(desenho, texto: str, largura: int, tamanho: int = 32):
    """Encolhe o cabeçalho até caber na largura útil."""
    while tamanho > 18:
        fonte = _fonte("DejaVuSans-Bold.ttf", tamanho)
        if desenho.textlength(texto, font=fonte) <= largura:
            return fonte
        tamanho -= 2
    return _fonte("DejaVuSans-Bold.ttf", 18)


def _texto_central(desenho, pergunta, fonte_nome, tamanho, cor, margem, topo, base, limite=7):
    """Escreve a pergunta quebrada em linhas, centralizada na vertical."""
    util = LARGURA - 2 * margem
    while tamanho > 40:
        fonte = _fonte(fonte_nome, tamanho)
        linhas = _quebrar(pergunta, fonte, util, desenho)
        if len(linhas) <= limite:
            break
        tamanho -= 4
    altura_linha = int(tamanho * 1.22)
    y = topo + max(0, (base - topo - altura_linha * len(linhas)) // 2)
    for linha in linhas:
        desenho.text((margem, y), linha, font=fonte, fill=cor)
        y += altura_linha


def _png(imagem) -> bytes:
    saida = io.BytesIO()
    imagem.save(saida, format="PNG", optimize=True)
    return saida.getvalue()


def _card_psico(pergunta: str, kicker: str, semente: int, rodape: str = RODAPE) -> bytes:
    imagem = fundo.psicodelico(LARGURA, ALTURA, semente * 37 + 11, veu=0.58)
    desenho = ImageDraw.Draw(imagem)
    desenho.rectangle([26, 26, LARGURA - 26, ALTURA - 26], outline="#f4f7f5", width=3)
    desenho.text((84, 92), kicker, font=_fonte_do_titulo(desenho, kicker, LARGURA - 168), fill="#b6ffd2")
    _texto_central(desenho, pergunta, "DejaVuSans-Bold.ttf", 92, "#ffffff", 84, 200, ALTURA - 220)
    desenho.text((84, ALTURA - 116), rodape, font=_fonte("DejaVuSans.ttf", 26), fill="#eaf3ec")
    return _png(imagem)


def _card_psico_faixa(pergunta: str, kicker: str, semente: int, rodape: str = RODAPE) -> bytes:
    metade = int(ALTURA * 0.40)
    arte = fundo.psicodelico(LARGURA, metade, semente * 53 + 5, veu=0.25)
    imagem = Image.new("RGB", (LARGURA, ALTURA), "#0b0f0c")
    imagem.paste(arte, (0, 0))
    desenho = ImageDraw.Draw(imagem)
    desenho.text((70, metade // 2 - 24), kicker, font=_fonte_do_titulo(desenho, kicker, LARGURA - 140, 38), fill="#ffffff")
    _texto_central(desenho, pergunta, "DejaVuSans-Bold.ttf", 92, "#f4f7f5", 84, metade + 60, ALTURA - 200)
    desenho.text((84, ALTURA - 110), rodape, font=_fonte("DejaVuSans.ttf", 26), fill="#8a9a90")
    return _png(imagem)


def _card_escuro(pergunta: str, kicker: str, rodape: str = RODAPE) -> bytes:
    imagem = Image.new("RGB", (LARGURA, ALTURA), "#0b0f0c")
    desenho = ImageDraw.Draw(imagem)
    desenho.rectangle([28, 28, LARGURA - 28, ALTURA - 28], outline="#1f7a44", width=3)
    desenho.text((84, 96), kicker, font=_fonte_do_titulo(desenho, kicker, LARGURA - 168, 32), fill="#3ddc84")
    _texto_central(desenho, pergunta, "DejaVuSans-Bold.ttf", 92, "#f4f7f5", 84, 200, ALTURA - 220)
    desenho.text((84, ALTURA - 120), rodape, font=_fonte("DejaVuSans.ttf", 28), fill="#8a9a90")
    return _png(imagem)


def _card_papel(pergunta: str, kicker: str, rodape: str = RODAPE) -> bytes:
    imagem = Image.new("RGB", (LARGURA, ALTURA), "#f5f1e6")
    desenho = ImageDraw.Draw(imagem)
    desenho.rectangle([0, 0, LARGURA, 34], fill="#1f7a44")
    desenho.text((84, 110), kicker, font=_fonte_do_titulo(desenho, kicker, LARGURA - 168, 32), fill="#1f7a44")
    desenho.line([84, 175, LARGURA - 84, 175], fill="#c9c2ac", width=3)
    _texto_central(desenho, pergunta, "DejaVuSerif-Bold.ttf", 96, "#14140f", 84, 240, ALTURA - 220)
    desenho.text((84, ALTURA - 120), rodape, font=_fonte("DejaVuSans.ttf", 26), fill="#6b6455")
    return _png(imagem)


def _card_carimbo(pergunta: str, kicker: str, rodape: str = RODAPE) -> bytes:
    imagem = Image.new("RGB", (LARGURA, ALTURA), "#101a24")
    desenho = ImageDraw.Draw(imagem)
    desenho.rectangle([36, 36, LARGURA - 36, ALTURA - 36], outline="#f2c14e", width=6)
    desenho.rectangle([56, 56, LARGURA - 56, ALTURA - 56], outline="#f2c14e", width=2)
    desenho.text((92, 110), kicker, font=_fonte_do_titulo(desenho, kicker, LARGURA - 184, 34), fill="#f2c14e")
    _texto_central(desenho, pergunta, "DejaVuSerif-Bold.ttf", 88, "#f7f3e8", 92, 220, ALTURA - 240)
    desenho.text((92, ALTURA - 130), rodape, font=_fonte("DejaVuSans.ttf", 24), fill="#8fa3b5")
    return _png(imagem)


def _card_faixa(pergunta: str, kicker: str, rodape: str = RODAPE) -> bytes:
    metade = int(ALTURA * 0.38)
    imagem = Image.new("RGB", (LARGURA, ALTURA), "#0b0f0c")
    desenho = ImageDraw.Draw(imagem)
    desenho.rectangle([0, 0, LARGURA, metade], fill="#1f7a44")
    desenho.text((84, metade // 2 - 30), kicker, font=_fonte_do_titulo(desenho, kicker, LARGURA - 168, 50), fill="#f4f7f5")
    _texto_central(desenho, pergunta, "DejaVuSans-Bold.ttf", 92, "#f4f7f5", 84, metade + 60, ALTURA - 200)
    desenho.text((84, ALTURA - 110), rodape, font=_fonte("DejaVuSans.ttf", 26), fill="#8a9a90")
    return _png(imagem)


def _midia_da_fila() -> set[str]:
    """Nomes de arquivo que a fila ainda vai publicar e que a limpeza não pode apagar."""
    try:
        import posts

        nomes = set()
        for item in posts.fila():
            endereco = (item.get("imagem") or "").split("?")[0].rstrip("/")
            if endereco:
                nomes.add(endereco.rsplit("/", 1)[-1])
        return nomes
    except Exception:
        return set()


def _subir(png: bytes, extensao: str = "png", tipo: str = "image/png") -> str:
    url, chave = _chave()
    if not (url and chave):
        raise RuntimeError("Supabase não configurado")
    nuvem.abrir_espaco(len(png) / (1024 * 1024), protegidos=_midia_da_fila())
    # dois uploads no mesmo segundo se sobrescreviam e um post ficava sem mídia
    nome = f"questao-{int(time.time())}-{uuid.uuid4().hex[:8]}.{extensao}"
    cabecalhos = {"apikey": chave, "Authorization": f"Bearer {chave}", "Content-Type": tipo}
    subida = httpx.post(
        f"{url}/storage/v1/object/posts/{nome}", headers={**cabecalhos, "x-upsert": "true"}, content=png, timeout=60
    )
    if subida.status_code >= 300:
        raise RuntimeError(f"upload falhou {subida.status_code}: {subida.text[:150]}")
    return f"{url}/storage/v1/object/public/posts/{nome}"


def _montar_e_subir(texto: dict, serie: str, estilo: int, edicao: int, final: bool) -> str:
    import tempfile

    import video

    with tempfile.TemporaryDirectory() as pasta:
        destino = Path(pasta) / "reel.mp4"
        video.montar(
            texto,
            destino,
            voz=True,
            estilo=estilo,
            edicao=edicao,
            kicker=series.dados(serie)["kicker"] if serie else KICKER,
            bordao=series.bordao(serie) if serie else RODAPE,
            vinheta_serie=serie,
            final=final,
        )
        return _subir(destino.read_bytes(), "mp4", "video/mp4")


def montar_aqui(texto: dict, serie: str = "", estilo: int = 0, edicao: int = 1, final: bool = False) -> str:
    """O reel: com motor configurado, quem monta é o motor — aqui não roda ffmpeg.

    `video.montar` chama `asyncio.run` por dentro, então nunca pode rodar na
    linha do laço: num pedido assíncrono a montagem vai para uma linha própria.
    """
    if _tem_motor():
        return _reel_do_motor(texto, serie, estilo, edicao, final)
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return _montar_e_subir(texto, serie, estilo, edicao, final)
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as linha:
        return linha.submit(_montar_e_subir, texto, serie, estilo, edicao, final).result()


_UM_POR_VEZ = asyncio.Lock()
# O motor é uma instância só: dois trabalhos pesados ao mesmo tempo derrubam ele
MOTOR = asyncio.Lock()

# O que a forja está fazendo agora: o painel lê isto para dizer onde travou.
ESTADO: dict = {"etapa": "parada", "serie": "", "desde": 0.0, "erro": ""}


async def gerar(com_video: bool = False, serie: str = "questao", hora: str = "") -> dict:
    """Monta um card da série sem agendar: devolve imagem (ou vídeo), pergunta e legenda.

    Um episódio por vez: dois ffmpeg ao mesmo tempo estouram a memória da instância.
    """
    ESTADO.update(etapa="esperando a vez", serie=serie, desde=time.time(), erro="")
    async with _UM_POR_VEZ:
        ESTADO.update(etapa="roteiro", desde=time.time())
        try:
            pronto = await _gerar(com_video=com_video, serie=serie, hora=hora)
        except Exception as exc:
            ESTADO.update(etapa="erro", erro=f"{type(exc).__name__}: {exc}")
            raise
        ESTADO.update(etapa="pronto", desde=time.time())
        return pronto


async def _gerar(com_video: bool = False, serie: str = "questao", hora: str = "") -> dict:
    noticia = _escolher_noticia()
    if noticia is None:
        raise RuntimeError("nenhuma notícia nova nos feeds")
    texto = await _formular(noticia, serie, hora)
    estilo = _estilo_do_dia(serie)
    edicao = _edicao(serie)
    kicker = series.dados(serie)["kicker"]
    url = ""
    if com_video:
        ESTADO["etapa"] = "video"
        try:
            url = await _video_no_motor(texto, estilo, edicao, kicker, series.bordao(serie), serie)
        except Exception as exc:
            print(f"[video] o motor não gravou o reel: {exc}", flush=True)
    if not url and _tem_motor():
        # com motor configurado, renderizar aqui estoura os 512 MB e mata o bot:
        # a vaga fica para a próxima volta, que é barata
        raise RuntimeError("o motor não entregou o reel agora; tento na próxima volta")
    if not url:
        # card é proibido: o reel é montado aqui mesmo, com o mesmo texto
        try:
            url = await _video(texto, estilo, edicao, kicker, series.bordao(serie), serie)
        except Exception as exc:
            raise RuntimeError(f"nem o motor nem o vídeo daqui entregaram: {exc}") from exc
    _marcar_usado(noticia["link"])
    if serie == "maquinas":
        try:
            maquinas.anotar(
                time.strftime("%Y-%m-%d"),
                series.episodio_do_dia(serie),
                noticia["titulo"],
                noticia["link"],
                noticia["fonte"],
                texto.get("dica") or texto.get("fato") or texto["pergunta"],
                texto["pergunta"],
            )
        except Exception as exc:
            print(f"[maquinas] memória não gravou: {exc}", flush=True)
    legenda = texto["legenda"] or texto["pergunta"]
    cta = series.dados(serie)["cta"]
    if cta and cta not in legenda:
        legenda = f"{legenda.rstrip()}\n\n{cta}"
    return {
        "imagem": url,
        "pergunta": texto["pergunta"],
        "legenda": legenda,
        "fonte": noticia["fonte"],
        "link": noticia["link"],
        "serie": serie,
    }


def _video_so_no_worker() -> bool:
    """O Render pequeno não aguenta renderizar: quem monta vídeo é o serviço de cortes."""
    return (os.environ.get("VIDEO_NO_APP") or "").strip() == "1"


async def _com_trilha(url: str) -> str:
    """Reel do motor volta sem música: a trilha entra aqui, com a curva da casa."""
    if _tem_motor():
        # o motor já devolve o reel com a trilha; aqui não se mexe em vídeo
        return url
    import asyncio
    import tempfile
    from pathlib import Path

    import httpx
    import musica
    import vinheta

    with tempfile.TemporaryDirectory() as pasta:
        bruto = Path(pasta) / "reel.mp4"
        async with httpx.AsyncClient(timeout=300) as http:
            resposta = await http.get(url)
        if resposta.status_code >= 300 or not resposta.content:
            return url
        bruto.write_bytes(resposta.content)
        final = Path(pasta) / "reel-musica.mp4"
        try:
            feito = await asyncio.to_thread(
                musica.trilha, bruto, final, abertura=vinheta.DURACAO
            )
        except Exception as exc:
            print(f"[video] trilha não entrou: {exc}", flush=True)
            return url
        if not feito:
            return url
        return _subir(final.read_bytes(), "mp4", "video/mp4")


async def _video_no_motor(
    texto: dict,
    estilo: int = 0,
    edicao: int = 1,
    kicker: str = KICKER,
    bordao: str = "",
    serie: str = "",
    final: bool = False,
    piloto: bool = False,
) -> str:
    """Quem grava é o serviço de cortes; aqui só se pede e se recebe o endereço."""
    import httpx

    if not (os.environ.get("CORTES_URL") or "").strip():
        raise RuntimeError("sem CORTES_URL: o bot não monta vídeo")

    endereco = (os.environ.get("CORTES_URL") or "").strip().rstrip("/")
    chave = (os.environ.get("CORTES_CHAVE") or os.environ.get("PAINEL_SENHA") or "").strip()
    if not (endereco and chave):
        raise RuntimeError("sem CORTES_URL/CORTES_CHAVE")
    pedido = {
        "chave": chave,
        "texto": texto,
        "estilo": estilo,
        "edicao": edicao,
        "kicker": kicker,
        "bordao": bordao,
        "serie": serie,
        "final": final,
        "piloto": piloto,
    }
    erro = ""
    video_pronto = ""
    async with MOTOR:
        async with httpx.AsyncClient(timeout=600) as http:
            for endereco in _motores():
                try:
                    resposta = await http.post(f"{endereco}/reel", json=pedido)
                except Exception as exc:
                    erro = f"{endereco}: {exc}"
                    continue
                if resposta.status_code >= 300:
                    erro = f"{endereco}: {resposta.status_code} {resposta.text[:80]}"
                    continue
                dados = resposta.json()
                if dados.get("ok") and dados.get("video"):
                    video_pronto = dados["video"]
                    break
                erro = dados.get("erro") or "motor não devolveu vídeo"
    if not video_pronto:
        raise RuntimeError(f"motor não entregou o reel ({erro})")
    return await _com_trilha(video_pronto)


MOTOR_PADRAO = "https://pracinha-cortes.onrender.com"


def _tem_motor() -> bool:
    """Com chave ou endereço de motor, quem grava é o motor: o bot não tem memória para isso."""
    return bool((os.environ.get("CORTES_URL") or "").strip() or (os.environ.get("CORTES_CHAVE") or "").strip())


def _motores() -> list[str]:
    """O endereço configurado e, atrás dele, o motor do Render.

    O motor do Modal já saiu do ar sem avisar ("workspace is disabled") e o bot ficou
    pedindo reel a um endereço morto; a segunda opção mantém a fila andando.
    """
    vistos: set[str] = set()
    saida: list[str] = []
    for endereco in ((os.environ.get("CORTES_URL") or "").strip().rstrip("/"), MOTOR_PADRAO):
        if endereco and endereco not in vistos:
            vistos.add(endereco)
            saida.append(endereco)
    return saida


def _reel_do_motor(texto: dict, serie: str, estilo: int, edicao: int, final: bool) -> str:
    """Pedido síncrono ao motor: o bot só espera o endereço, não grava nada."""
    import httpx

    endereco = (os.environ.get("CORTES_URL") or "").strip().rstrip("/")
    chave = (os.environ.get("CORTES_CHAVE") or os.environ.get("PAINEL_SENHA") or "").strip()
    if not (endereco and chave):
        raise RuntimeError("sem CORTES_URL/CORTES_CHAVE")
    pedido = {
        "chave": chave,
        "texto": texto,
        "estilo": estilo,
        "edicao": edicao,
        "kicker": (series.dados(serie) or {}).get("kicker") or KICKER if serie else KICKER,
        "bordao": series.bordao(serie) if serie else "",
        "serie": serie,
        "final": final,
    }
    erro = ""
    for endereco in _motores():
        try:
            resposta = httpx.post(f"{endereco}/reel", json=pedido, timeout=900)
        except Exception as exc:
            erro = f"{endereco}: {exc}"
            continue
        if resposta.status_code >= 300:
            erro = f"{endereco}: {resposta.status_code} {resposta.text[:80]}"
            continue
        dados = resposta.json()
        if dados.get("ok") and dados.get("video"):
            return dados["video"]
        erro = dados.get("erro") or "motor não devolveu vídeo"
    raise RuntimeError(f"motor não entregou o reel ({erro})")


async def _replica_no_motor(dados: dict, estilo: int) -> str:
    """A réplica é gravada no motor, com o mesmo desenho de cena do episódio."""
    import httpx

    endereco = (os.environ.get("CORTES_URL") or "").strip().rstrip("/")
    chave = (os.environ.get("CORTES_CHAVE") or os.environ.get("PAINEL_SENHA") or "").strip()
    if not (endereco and chave):
        raise RuntimeError("sem CORTES_URL/CORTES_CHAVE")
    pedido = {"chave": chave, "replica": True, "dados": dados, "estilo": estilo, "serie": "replica"}
    erro = ""
    async with MOTOR:
        async with httpx.AsyncClient(timeout=900) as http:
            for endereco in _motores():
                try:
                    resposta = await http.post(f"{endereco}/reel", json=pedido)
                except Exception as exc:
                    erro = f"{endereco}: {exc}"
                    continue
                if resposta.status_code >= 300:
                    erro = f"{endereco}: {resposta.status_code} {resposta.text[:80]}"
                    continue
                corpo = resposta.json()
                if corpo.get("ok") and corpo.get("video"):
                    return corpo["video"]
                erro = corpo.get("erro") or "motor não devolveu vídeo"
    raise RuntimeError(f"motor não entregou a réplica ({erro})")


async def _video(
    texto: dict,
    estilo: int = 0,
    edicao: int = 1,
    kicker: str = KICKER,
    bordao: str = "",
    serie: str = "",
    final: bool = False,
) -> str:
    import asyncio
    import tempfile
    from pathlib import Path

    import video

    import musica
    import vinheta

    with tempfile.TemporaryDirectory() as pasta:
        arquivo = Path(pasta) / "reel.mp4"
        await asyncio.to_thread(
            video.montar, texto, arquivo, True, estilo, edicao, kicker, bordao, serie, final
        )
        final = Path(pasta) / "reel-musica.mp4"
        try:
            feito = await asyncio.to_thread(
                musica.trilha, arquivo, final, abertura=vinheta.DURACAO
            )
        except Exception as exc:
            print(f"[video] trilha não entrou: {exc}", flush=True)
            feito = None
        pronto = final if feito else arquivo
        return _subir(pronto.read_bytes(), "mp4", "video/mp4")


async def _video_piloto(serie: str, estilo: int = 0) -> str:
    import asyncio
    import tempfile
    from pathlib import Path

    import video

    if (os.environ.get("CORTES_URL") or "").strip():
        kicker = (series.dados(serie) or {}).get("kicker") or KICKER
        return await _video_no_motor({}, estilo, 1, kicker, "", serie, piloto=True)

    with tempfile.TemporaryDirectory() as pasta:
        arquivo = Path(pasta) / "piloto.mp4"
        await asyncio.to_thread(video.montar_piloto, serie, arquivo, True, estilo)
        return _subir(arquivo.read_bytes(), "mp4", "video/mp4")


INSTRUCAO_REPLICA = """Você grava a Réplica do Pracinha: o episódio em que ele responde a quem o
contestou nos comentários.

Recebe o comentário de uma pessoa (com o nome dela) e o material pesquisado. Devolve SOMENTE
um JSON, sem comentário:
{"salve": "...", "pergunta": "...", "fato": "...", "fonte": "...", "convite": "...", "legenda": "..."}

salve: abertura de uma linha chamando a pessoa pelo nome, sem ironia. Ex.: "Salve, João, você
me chamou de mentiroso no episódio de ontem."
pergunta: a crítica da pessoa repetida com honestidade, do jeito que ela escreveu, em uma linha.
fato: o que o documento mostra, em duas linhas curtas, com número e data quando existirem.
fonte: o nome do documento, do arquivo ou do órgão, em uma linha. Nunca invente fonte.
convite: uma linha chamando a pessoa a trazer a fonte dela. Ex.: "Se eu errei, comenta o link:
eu leio e respondo no próximo."
legenda: de 3 a 4 linhas curtas, citando a pessoa pelo nome com @, dizendo o que foi respondido
e chamando quem tiver fonte contrária para os comentários.

Se o material pesquisado contradizer a tese do Pracinha, diga isso na cara e reconheça no fato.
Nunca ataque a pessoa. Nunca invente número, data ou fonte."""


async def _formular_replica(desafio: dict, material: str = "") -> dict:
    cliente = brain._client()
    if cliente is None:
        raise RuntimeError("sem modelo configurado para a réplica")
    modelo, nome = cliente
    pedido = (
        f"Comentário de @{desafio.get('autor')}: {desafio.get('texto')}\n"
        f"Série citada: {desafio.get('serie') or 'não informada'}"
    )
    if material:
        pedido = f"{pedido}\n\n{material}"
    resposta = await modelo.chat.completions.create(
        model=nome,
        temperature=0.6,
        max_tokens=700,
        messages=[
            {"role": "system", "content": INSTRUCAO_REPLICA},
            {"role": "user", "content": pedido},
        ],
    )
    bruto = resposta.choices[0].message.content or ""
    try:
        dados = json.loads(bruto[bruto.index("{") : bruto.rindex("}") + 1])
    except Exception:
        raise RuntimeError("a réplica veio fora do formato")
    if not dados.get("salve"):
        dados["salve"] = f"Salve, {desafio.get('autor')}, você me contestou."
    return dados


async def do_replica(quando: str | None = None) -> dict | None:
    """Pega o desafio mais antigo da fila e grava o episódio de resposta."""
    import asyncio
    import tempfile
    from pathlib import Path

    import video

    desafio = desafios.proximo()
    if desafio is None:
        return None
    material = await _material(desafio["texto"][:120])
    dados = await _formular_replica(desafio, material)
    estilo = len(posts.publicados()) % len(ESTILOS)
    if (os.environ.get("CORTES_URL") or "").strip():
        url = await _replica_no_motor(dados, estilo)
    else:
        with tempfile.TemporaryDirectory() as pasta:
            arquivo = Path(pasta) / "replica.mp4"
            await asyncio.to_thread(video.montar_replica, dados, arquivo, True, estilo, 1)
            url = _subir(arquivo.read_bytes(), "mp4", "video/mp4")
    legenda = dados.get("legenda") or "\n".join(
        [f"@{desafio['autor']} me contestou.", dados.get("pergunta") or "", series.dados("replica")["cta"]]
    )
    post = posts.agendar(url, legenda, quando=quando or posts.proximo_horario_livre(), serie="replica")
    desafios.marcar_usado(desafio["id"], url)
    return {"post": post, "imagem": url, "desafio": desafio, "dados": dados}


async def do_piloto(serie: str, quando: str | None = None, hora: str | None = None) -> dict | None:
    """Primeiro post da temporada: explica a série antes da história começar."""
    slot = hora or series.dados(serie)["horario"]
    alvo = quando or quando_da_serie(serie, hora=slot)
    if alvo is None:
        return None
    piloto = series.piloto(serie)
    legenda = "\n".join([piloto["titulo"], "", *piloto["linhas"], "", series.dados(serie)["cta"]])
    url = ""
    if series.dados(serie)["video"]:
        try:
            url = await _video_no_motor({}, serie=serie, piloto=True, estilo=len(posts.publicados()) % len(ESTILOS))
        except Exception as exc:
            print(f"[video] o motor não gravou o piloto: {exc}", flush=True)
    if not url:
        png = _card(
            piloto["titulo"],
            kicker=series.dados(serie)["kicker"],
            estilo=len(posts.publicados()) % len(ESTILOS),
            edicao=0,
            rodape=series.bordao(serie),
            serie=serie,
            tema=piloto["titulo"],
        )
        url = _subir(png)
    item = posts.agendar(url, legenda, alvo, serie=serie)
    _anotar_dia(slot, str(alvo)[:10], serie)
    return {"serie": serie, "imagem": url, "legenda": legenda, "post": item}


def quando_da_serie(serie: str = "questao", dias: int = 0, hora: str | None = None) -> str | None:
    """Horário do slot; atrasou muito, cai para o dia seguinte."""
    hora = hora or series.dados(serie)["horario"]
    try:
        h, m = (int(p) for p in hora.split(":"))
    except (ValueError, TypeError):
        # série sem vaga fixa (a votação ainda não deu horário): entra no próximo livre
        return posts.proximo_horario_livre(serie=serie)
    agora = posts._agora()
    ocupados = posts._ocupados()
    for passo in range(dias, dias + 8):
        alvo = (agora + timedelta(days=passo)).replace(hour=h, minute=m, second=0, microsecond=0)
        if alvo <= agora:
            if agora - alvo <= timedelta(minutes=30):
                return agora.isoformat(timespec="seconds")
            continue
        iso = alvo.isoformat(timespec="seconds")
        if iso not in ocupados:
            return iso
    return None


async def gerar_e_agendar(
    quando: str | None = None, com_video: bool | None = None, serie: str = "questao", hora: str | None = None
) -> dict:
    if com_video is None:
        com_video = series.dados(serie)["video"]
    slot = hora or series.dados(serie)["horario"]
    alvo = quando or quando_da_serie(serie, hora=slot)
    pronto = await gerar(com_video=com_video, serie=serie, hora=slot)
    item = posts.agendar(pronto["imagem"], pronto["legenda"], alvo, serie=serie)
    dados = _memoria()
    dados[f"ultimo_dia:{serie}:{slot}"] = str(alvo or posts._agora())[:10]
    _guardar_memoria(dados)
    return {**pronto, "post": item}


async def do_dia(
    quando: str | None = None, com_video: bool | None = None, serie: str = "questao", hora: str | None = None
) -> dict | None:
    """Um episódio por slot, por dia: se o slot de hoje já saiu, não repete."""
    hoje = posts._agora().date().isoformat()
    slot = hora or series.dados(serie)["horario"]
    # temporada é de dez episódios: sem total definido, o décimo fecha a conta
    # (a Voz das Máquinas é eterna e não fecha temporada)
    eterna = bool(series.dados(serie).get("eterna"))
    if not eterna and not temporada.total(serie) and temporada.proximo_episodio(serie) > series.EPISODIOS:
        temporada.definir_total(serie, series.EPISODIOS)
    if not eterna and temporada.acabou(serie):
        # o horário não fica vazio nem muda de dono: a mesma série abre
        # temporada nova, com tema novo, começando pelo piloto
        nova = rodizio.assumir(serie)
        return await do_piloto(nova, quando=quando, hora=slot) if nova else None
    if serie in cinema.OBJETOS:
        return await do_dia_cinema(serie, quando, hora=slot)
    alvo = quando or quando_da_serie(serie, hora=slot)
    # a marca é o dia de publicação, não o dia em que a esteira rodou: senão o
    # episódio de hoje bloqueia o de amanhã e o estoque nunca enche
    if _memoria().get(f"ultimo_dia:{serie}:{slot}") == (str(alvo)[:10] if alvo else hoje):
        return None
    if temporada.guardados(serie):
        # temporada planejada: o dia continua a história do episódio anterior
        return (await gerar_temporada(serie, 1, com_video=com_video, hora=slot, quando=alvo))[0]
    return await gerar_e_agendar(alvo, com_video=com_video, serie=serie, hora=slot)


async def _pedir_corte(pedido: dict) -> None:
    """Chama o serviço de corte, que vive em outro Render e tem memória para renderizar."""
    chave = (os.environ.get("CORTES_CHAVE") or os.environ.get("PAINEL_SENHA") or "").strip()
    if not chave:
        return
    # o corte do filme leva minutos (frio o motor leva mais): 10 s só dava timeout
    for endereco in _motores():
        try:
            async with httpx.AsyncClient(timeout=900) as http:
                resposta = await http.post(f"{endereco}/cortar", json={"id": pedido["id"], "chave": chave})
            if resposta.status_code < 300:
                return
            print(f"[cinema] {endereco} não cortou: {resposta.status_code}", flush=True)
        except Exception as exc:
            print(f"[cinema] {endereco} não respondeu: {exc}", flush=True)


def trocar_cards_por_cortes() -> dict | None:
    """Vídeo pronto entra no lugar do card do mesmo episódio, antes de publicar.

    O card garante o horário; quando o motor termina, o vídeo assume o lugar dele.
    Devolve o primeiro post trocado, para o dia já sair com o vídeo.
    """
    primeiro = None
    for corte in cortes.prontos():
        serie = str(corte.get("serie") or "")
        rotulo = str(corte.get("rotulo") or "").strip()
        episodio = int(corte.get("episodio") or 0)
        if not serie or not (rotulo or episodio):
            continue
        for item in posts.listar():
            if item.get("serie") != serie or item.get("status") != "fila":
                continue
            legenda = str(item.get("legenda") or "")
            if not ((rotulo and rotulo in legenda) or (episodio and f"Episódio {episodio}" in legenda)):
                continue
            posts._atualizar(item["id"], imagem=corte["imagem"], legenda=corte["legenda"], tentativas=0, erro="")
            cortes.marcar_publicado(corte["id"])
            if episodio:
                cinema.marcar_episodio(episodio, serie)
            if primeiro is None:
                primeiro = {
                    "pergunta": rotulo,
                    "imagem": corte["imagem"],
                    "serie": serie,
                    "post": posts.por_id(item["id"]),
                }
            break
    return primeiro


async def do_dia_cinema(serie: str = "cinema", quando: str | None = None, hora: str | None = None) -> dict | None:
    """Sai o próximo episódio da temporada de arquivo, na ordem (Cinema de Arquivo ou Brasil)."""
    slot = hora or series.dados(serie)["horario"]
    hoje = posts._agora().date().isoformat()
    alvo = quando or quando_da_serie(serie, hora=slot)
    if alvo is None:
        return None

    trocado = trocar_cards_por_cortes()
    if trocado:
        return trocado

    if _memoria().get(f"ultimo_dia:{serie}:{slot}") == alvo[:10]:
        return None
    if any(item.get("serie") == serie and (item.get("quando") or "")[:10] == alvo[:10] for item in posts.listar()):
        return None

    passo = cinema.proximo_episodio(serie)
    if passo is None:
        return None
    filme, episodio = passo["filme"], passo["episodio"]

    for velho in cortes.prontos(serie):
        if int(velho.get("episodio") or 0) and int(velho["episodio"]) < episodio:
            cortes.descartar(velho["id"], "episódio já foi ao ar")

    pronto = next(
        (c for c in cortes.prontos(serie) if int(c.get("episodio") or 0) in {0, episodio}), None
    )
    if pronto:
        item = posts.agendar(pronto["imagem"], pronto["legenda"], alvo, serie=serie)
        cortes.marcar_publicado(pronto["id"])
        cinema.marcar_episodio(episodio, serie)
        _anotar_dia(slot, alvo[:10], serie)
        return {"pergunta": pronto.get("rotulo", ""), "imagem": pronto["imagem"], "serie": serie, "post": item}

    pedido = cortes.enfileirar(f"{serie}:{filme['id']}", serie, 45, filme["titulo"], episodio=episodio)
    # o corte segue no motor enquanto o episódio é gravado: não segura a fila
    asyncio.create_task(_pedir_corte(pedido))
    pergunta = cinema.pergunta(filme)
    dossie = cinema.dossie(filme, serie)
    legenda = cinema.legenda(
        filme, episodio, series.dados(serie)["cta"], cinema.fio(serie, episodio), series.pedido_de_voto(episodio)
    )
    # enquanto o motor corta o filme, o reel sai daqui: nada de card no feed
    url = await _video(
        {
            "pergunta": pergunta,
            "fato": next((f.get("fato") for f in (dossie.get("fatos") or []) if f.get("fato")), ""),
            "dica": dossie.get("tese") or "",
            "legenda": legenda,
        },
        _estilo_do_dia(serie),
        episodio,
        series.dados(serie)["kicker"],
        series.bordao(serie),
        serie,
    )
    item = posts.agendar(url, legenda, alvo, serie=serie)
    cinema.marcar_episodio(episodio, serie)
    _anotar_dia(slot, alvo[:10], serie)
    return {"pergunta": pergunta, "imagem": item["imagem"], "serie": serie, "post": item, "corte": pedido["id"]}


def _fim_de_temporada(serie: str, episodio: int) -> bool:
    """Último episódio numerado da temporada: o fecho vira convite para aprender a fazer a sua."""
    if serie in cinema.OBJETOS:
        return episodio >= len(cinema.FILMES)
    limite = temporada.total(serie)
    return bool(limite) and episodio >= limite


def _anotar_dia(slot: str, dia: str, serie: str = "cinema") -> None:
    dados = _memoria()
    dados[f"ultimo_dia:{serie}:{slot}"] = dia
    _guardar_memoria(dados)


def _legenda_do_episodio(ep: dict, serie: str) -> str:
    linhas = [ep.get("gancho"), ep.get("pergunta"), " ".join(p for p in (ep.get("fato"), ep.get("dica")) if p)]
    corpo = "\n".join(linha for linha in linhas if linha)
    final = _fim_de_temporada(serie, int(ep.get("ep") or 1))
    cta = "\n".join(
        parte
        for parte in (series.dados(serie)["cta"], series.pedido_de_voto(int(ep.get("ep") or 1), final))
        if parte
    )
    return f"{corpo}\n\n{cta}" if cta else corpo


async def gerar_temporada(
    serie: str = "questao",
    quantos: int = 5,
    com_video: bool | None = None,
    hora: str | None = None,
    quando: str | None = None,
) -> list[dict]:
    slot = hora or series.dados(serie)["horario"]
    """Monta a temporada e deixa um episódio por dia na fila, na ordem da história."""
    if com_video is None:
        com_video = series.dados(serie)["video"]
    kicker = series.dados(serie)["kicker"]
    episodios = temporada.guardados(serie)
    if len(episodios) < quantos:
        episodios += await temporada.planejar(serie, quantos - len(episodios))
    feitos: list[dict] = []
    for indice, ep in enumerate(episodios[:quantos]):
        texto = {
            "pergunta": ep["pergunta"],
            "legenda": _legenda_do_episodio(ep, serie),
            "fato": ep["fato"],
            "dica": ep["dica"],
        }
        estilo = (len(posts.publicados()) + indice) % len(ESTILOS)
        if com_video:
            url = await _video(
                texto, estilo, ep["ep"], kicker, series.bordao(serie), serie, _fim_de_temporada(serie, int(ep["ep"]))
            )
        else:
            png = _card(
                ep["pergunta"],
                kicker=kicker,
                estilo=estilo,
                edicao=ep["ep"],
                rodape=series.bordao(serie),
                serie=serie,
            )
            url = _subir(png)
        alvo = quando if indice == 0 and quando else quando_da_serie(serie, indice, hora=slot)
        item = posts.agendar(url, texto["legenda"], alvo, serie=serie)
        temporada.contar_episodio(serie, ep["ep"])
        feitos.append({**texto, "imagem": url, "serie": serie, "ep": ep["ep"], "post": item})
    temporada.guardar_resto(serie, episodios[quantos:])
    temporada.lembrar(serie, feitos)
    dados = _memoria()
    ultimo = feitos[-1]["post"].get("quando") if feitos else ""
    dados[f"ultimo_dia:{serie}:{slot}"] = str(ultimo or posts._agora())[:10]
    _guardar_memoria(dados)
    return feitos
