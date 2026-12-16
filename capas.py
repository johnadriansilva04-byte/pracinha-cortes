"""Capa fixa por série: sem ela o Instagram pega o primeiro quadro do vídeo, que sai preto.

Cada série tem uma cor e quatro desenhos. O post escolhe um pelo próprio id,
então a capa se repete de vez em quando mas nunca sai preta.
"""

import hashlib
import io
import os

from PIL import Image, ImageDraw

import fundo
import questao
import series

LARGURA, ALTURA = 1080, 1920
VARIANTES = 4

CORES = {
    "cinema": ("#f2b544", "#1b1206"),
    "brasil": ("#4fd1a5", "#04211a"),
    "guerra": ("#e0563f", "#1d0a06"),
    "questao": ("#5aa9ff", "#061423"),
    "reversa": ("#c084fc", "#160b23"),
    "social": ("#ff8fab", "#240a12"),
    "comercial": ("#ffd166", "#231a05"),
    "replica": ("#8fd3ff", "#06131c"),
    "eugenia": ("#d7b45a", "#141005"),
    "ausencia": ("#9aa5b1", "#101418"),
}
PADRAO = ("#f4f7f5", "#101418")


def _cores(serie: str) -> tuple[str, str]:
    return CORES.get((serie or "").strip(), PADRAO)


def _kicker(serie: str) -> str:
    try:
        return series.dados(serie)["kicker"]
    except Exception:
        return (serie or "PRACINHA").upper()


def _bordao(serie: str) -> str:
    try:
        return series.bordao(serie)
    except Exception:
        return ""


def _central(desenho, texto: str, tamanho: int, cor: str, topo: int, base: int, limite: int = 4) -> None:
    margem = 92
    util = LARGURA - 2 * margem
    while tamanho > 44:
        fonte = questao._fonte("DejaVuSans-Bold.ttf", tamanho)
        linhas = questao._quebrar(texto, fonte, util, desenho)
        if len(linhas) <= limite:
            break
        tamanho -= 6
    altura_linha = int(tamanho * 1.2)
    y = topo + max(0, (base - topo - altura_linha * len(linhas)) // 2)
    for linha in linhas:
        largura = desenho.textlength(linha, font=fonte)
        desenho.text(((LARGURA - largura) / 2, y), linha, font=fonte, fill=cor)
        y += altura_linha


def _desenhar(serie: str, variante: int) -> Image.Image:
    acento, escuro = _cores(serie)
    kicker = _kicker(serie)
    bordao = _bordao(serie)
    semente = (abs(hash(serie)) + variante * 17) % 10_000

    if variante % 2 == 0:
        imagem = fundo.psicodelico(LARGURA, ALTURA, semente, veu=0.62)
        desenho = ImageDraw.Draw(imagem)
    else:
        imagem = Image.new("RGB", (LARGURA, ALTURA), escuro)
        desenho = ImageDraw.Draw(imagem)

    if variante in (0, 2):
        desenho.rectangle([40, 40, LARGURA - 40, ALTURA - 40], outline=acento, width=5)
    elif variante == 1:
        desenho.rectangle([0, 0, LARGURA, 260], fill=acento)
        desenho.rectangle([0, ALTURA - 260, LARGURA, ALTURA], fill=acento)
    else:
        desenho.polygon(
            [(0, 0), (LARGURA, 0), (LARGURA, 420), (0, 620)], fill=acento
        )

    faixa = Image.new("RGBA", (LARGURA, ALTURA), (0, 0, 0, 0))
    ImageDraw.Draw(faixa).rectangle([0, 640, LARGURA, 1360], fill=(0, 0, 0, 150))
    imagem = Image.alpha_composite(imagem.convert("RGBA"), faixa).convert("RGB")
    desenho = ImageDraw.Draw(imagem)

    cor_do_kicker = escuro if variante == 1 else acento
    fonte_kicker = questao._fonte_do_titulo(desenho, kicker, LARGURA - 200, 46)
    largura_kicker = desenho.textlength(kicker, font=fonte_kicker)
    desenho.text(((LARGURA - largura_kicker) / 2, 120 if variante != 1 else 100), kicker, font=fonte_kicker, fill=cor_do_kicker)

    _central(desenho, bordao or kicker, 96, "#ffffff", 700, 1300, limite=4)

    marca = questao._fonte("DejaVuSans-Bold.ttf", 38)
    rodape = "Pracinha"
    largura_marca = desenho.textlength(rodape, font=marca)
    desenho.rectangle([(LARGURA - largura_marca) / 2 - 28, ALTURA - 172, (LARGURA + largura_marca) / 2 + 28, ALTURA - 104], fill=escuro)
    desenho.text(((LARGURA - largura_marca) / 2, ALTURA - 164), rodape, font=marca, fill=acento)
    return imagem


def gerar(serie: str, variante: int = 0) -> bytes:
    """JPEG: a capa tem ruído de plasma e em PNG passa de 800 KB."""
    saida = io.BytesIO()
    _desenhar(serie, variante % VARIANTES).save(saida, format="JPEG", quality=88, optimize=True)
    return saida.getvalue()


def variante_do_post(item: dict) -> int:
    """Estável por post: o mesmo post sempre pega a mesma capa."""
    semente = str(item.get("id") or item.get("imagem") or item.get("serie") or "")
    return int(hashlib.md5(semente.encode("utf-8")).hexdigest(), 16) % VARIANTES


def url(serie: str, variante: int = 0) -> str:
    """Sobe a capa uma vez e reaproveita: capa fixa, sem gastar espaço a cada post."""
    chave = f"{(serie or 'pracinha').strip()}:{variante % VARIANTES}"
    guardadas = _ler()
    if guardadas.get(chave):
        return guardadas[chave]
    endereco = questao._subir(gerar(serie, variante), "jpg", "image/jpeg")
    guardadas[chave] = endereco
    _gravar(guardadas)
    return endereco


def _chave_nuvem() -> tuple[str, str]:
    url = (os.environ.get("SUPABASE_URL") or "").strip().rstrip("/")
    chave = (os.environ.get("SUPABASE_KEY") or "").strip()
    return url, chave


def _ler() -> dict:
    import json
    import urllib.request

    url, chave = _chave_nuvem()
    if not (url and chave):
        return {}
    pedido = urllib.request.Request(
        f"{url}/storage/v1/object/docs/capas.json",
        headers={"apikey": chave, "Authorization": f"Bearer {chave}"},
    )
    try:
        with urllib.request.urlopen(pedido, timeout=15) as resposta:
            return json.load(resposta) or {}
    except Exception:
        return {}


def _gravar(dados: dict) -> None:
    import json
    import urllib.request

    url, chave = _chave_nuvem()
    if not (url and chave):
        return
    corpo = json.dumps(dados).encode("utf-8")
    pedido = urllib.request.Request(
        f"{url}/storage/v1/object/docs/capas.json",
        data=corpo,
        method="POST",
        headers={
            "apikey": chave,
            "Authorization": f"Bearer {chave}",
            "Content-Type": "application/json",
            "x-upsert": "true",
        },
    )
    try:
        urllib.request.urlopen(pedido, timeout=20).close()
    except Exception as exc:
        print(f"[capas] não guardei a lista: {exc}", flush=True)
