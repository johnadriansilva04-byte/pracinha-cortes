"""Gerador de imagem: prompt -> arquivo, sem chave e sem gastar cota.

Pollinations.ai é a fonte: API pública de geração (FLUX por trás),
não pede token e não mexe na conta Cloudflare do dono — por isso a
imagem não compete com os neurônios do LLM que atende o direct.
Decisão do dono 20/12/2026: nada de Workers AI para imagem, a cota
é do atendimento.

Lei 1: teto de tempo em tudo — imagem que não sai em 180s reprova
alto; o Muse retenta com outro prompt em vez de esperar muda.
"""
import hashlib
import json
import random
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path

from . import disco

URL_BASE = "https://image.pollinations.ai/prompt/"
TETO_SEG = 180
MIN_BYTES = 10_000

# O modelo desenha letra, fórmula e gráfico quando o pedido é vago —
# o dono viu tabela de números onde devia ter mata desmatada. O estilo
# vai em TODO pedido e o assunto vem antes de qualquer enfeite.
ESTILO = ("fotografia documental realista, luz natural, assunto único e "
          "nítido no quadro, sem texto, sem letras, sem números, sem "
          "fórmula, sem equação, sem gráfico, sem tabela, sem diagrama, "
          "pessoa vestida com roupa comum, sem nudez, "
          "sem tela de computador, sem marca d'água, sem moldura")


def montar_prompt(prompt: str, assunto: str = "", cena: str = "") -> str:
    """O assunto do vídeo manda no quadro; o resto é estilo e proibição."""
    partes = []
    for parte in (assunto, cena, prompt):
        texto = " ".join(str(parte or "").split())
        if texto and texto not in partes:
            partes.append(texto)
    corpo = " ".join(partes)[:600]
    if not corpo:
        return ""
    # Comercial do Pracinha: a cena é sala de controle vazia (o
    # personagem oficial entra composto por cima, nunca desenhado pelo
    # gerador — ele inventava bonequinha). Estilo documental com
    # "sem tela de computador" brigava com a cena e saía gente.
    if "control room" in corpo.lower():
        return (f"{corpo}. empty futuristic control room, glowing "
                "screens, green falling code rain, no character, "
                "no person, no girl, no human, no text, no letters, "
                "no words, no signage, no watermark, cinematic light")
    return f"{corpo}. {ESTILO}"


def _parece_imagem(dados: bytes) -> bool:
    """Confere os magic bytes: erro da API vem JSON/texto, não imagem."""
    if len(dados) < MIN_BYTES:
        return False
    return (dados[:3] == b"\xff\xd8\xff"          # jpeg
            or dados[:8] == b"\x89PNG\r\n\x1a\n"  # png
            or dados[:4] == b"RIFF" and dados[8:12] == b"WEBP")


def _tipo(dados: bytes) -> str:
    """Content-Type certo pro Supabase: a API pode devolver png/webp."""
    if dados[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if dados[:4] == b"RIFF" and dados[8:12] == b"WEBP":
        return "image/webp"
    return "image/jpeg"


def _subir(cfg, arquivo: Path, nome: str, tipo: str) -> str:
    """Sobe pro bucket público: o Muse recebe URL, não caminho de máquina.

    Mesmo padrão do _subir do Motor (vídeo/capa): duas tentativas,
    falha alta — imagem sem URL não serve pro fluxo do Muse.
    """
    if not cfg.cofre_ligado:
        raise RuntimeError("Supabase não configurado no motor "
                           "(SUPABASE_URL/SUPABASE_KEY)")
    dados = arquivo.read_bytes()
    url = (f"{cfg.supabase_url}/storage/v1/object/"
           f"{cfg.posts_bucket_publico}/{nome}")
    ultimo = None
    for tentativa in (1, 2):
        req = urllib.request.Request(
            url, data=dados, method="POST",
            headers={"apikey": cfg.supabase_key,
                     "Authorization": f"Bearer {cfg.supabase_key}",
                     "Content-Type": tipo, "x-upsert": "true"})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                if r.status < 300:
                    return (f"{cfg.supabase_url}/storage/v1/object/public/"
                            f"{cfg.posts_bucket_publico}/{nome}")
                ultimo = f"HTTP {r.status}"
        except Exception as exc:
            ultimo = str(exc)
        time.sleep(2)
    raise RuntimeError(f"upload da imagem falhou {nome}: {ultimo}")


def _altura(arquivo: Path) -> int:
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=height", "-of", "csv=p=0",
         str(arquivo)], capture_output=True, text=True, timeout=60)
    try:
        return int(r.stdout.strip())
    except ValueError:
        return 0


def _aresta_canto(arquivo: Path) -> tuple[float, float]:
    """Aresta (letra de alto contraste) do canto inferior direito
    da imagem e do quadro inteiro, na mesma escala da conferencia
    do video final (180px de largura)."""
    r = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(arquivo),
         "-vf", "scale=180:-2", "-frames:v", "1",
         "-f", "rawvideo", "-pix_fmt", "gray", "-"],
        capture_output=True, timeout=120)
    larg = 180
    alt = len(r.stdout) // larg
    if alt < 40:
        raise RuntimeError("imagem: sem quadro pra medir o canto")
    q = r.stdout[:larg * alt]

    def aresta(xa, ya):
        soma, conta = 0, 0
        for y in range(ya, alt):
            linha = q[y * larg + xa:(y + 1) * larg]
            soma += sum(abs(a - b) for a, b in zip(linha, linha[1:]))
            conta += max(len(linha) - 1, 1)
        return soma / conta

    return aresta(int(larg * 0.76), int(alt * 0.91)), aresta(0, 0)


def _cortar_faixa_da_marca(arquivo: Path, altura_pedida: int = 0) -> None:
    """Pollinations carimba a marca no canto inferior mesmo com
    nologo=true (conferencia 28/12, Personagens). Corta a faixa de
    baixo (10%) da imagem gerada antes de qualquer uso e REMEDE o
    canto: carimbo residual corta mais 8%; persistindo, reprova.

    Prova de corte e arquivo-marcador ao lado da imagem, nao
    heuristica de altura: imagem de cache gerada menor que o
    pedido era dada como ja cortada e o carimbo entrava com
    sem_marca_fonte=True (29/12). Falha do corte REPROVA alto."""
    marcador = arquivo.with_name(arquivo.name + ".sem-marca")
    if marcador.exists():
        return
    for fracao in (0.90, 0.82):
        antes = _altura(arquivo)
        tmp = arquivo.with_suffix(".limpa.jpg")
        r = subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(arquivo),
             "-vf", f"crop=iw:ih*{fracao}:0:0", "-frames:v", "1",
             str(tmp)],
            capture_output=True, text=True, timeout=120)
        depois = _altura(tmp) if tmp.exists() else 0
        if (r.returncode != 0 or not tmp.exists()
                or tmp.stat().st_size == 0
                or (antes and not depois <= antes * (fracao + 0.02))):
            tmp.unlink(missing_ok=True)
            raise RuntimeError(
                "imagem: corte da faixa da marca (Pollinations) falhou; "
                f"imagem com carimbo nao entra ({r.stderr.strip()[-200:]})")
        tmp.replace(arquivo)
        canto, inteiro = _aresta_canto(arquivo)
        if not (canto > 5.5 and canto > 1.5 * inteiro):
            marcador.write_text("corte da faixa confirmado\n",
                                encoding="utf-8")
            return
    raise RuntimeError(
        "imagem: carimbo da fonte persiste no canto inferior apos "
        "dois cortes; imagem nao entra")


def gerar(prompt: str, cfg, largura: int = 1080, altura: int = 1920,
          seed: int | None = None, modelo: str = "flux",
          assunto: str = "", cena: str = "", subir: bool = True) -> dict:
    """Gera uma imagem única e devolve o caminho do arquivo.

    seed aleatória por padrão: duas chamadas com o mesmo prompt
    nunca devolvem a mesma imagem — é o "sempre novo, zerado" que
    o dono pediu para capa e miolo de cada série.
    """
    prompt = montar_prompt(prompt, assunto, cena)
    if not prompt:
        raise RuntimeError("imagem: prompt vazio")
    if seed is None:
        seed = random.randint(1, 2_000_000_000)
    q = urllib.parse.urlencode({
        "width": int(largura), "height": int(altura),
        "seed": int(seed), "nologo": "true", "model": modelo,
    })
    url = f"{URL_BASE}{urllib.parse.quote(prompt)}?{q}"
    inicio = time.time()
    pasta = Path(cfg.data_dir) / "imagens"
    pasta.mkdir(parents=True, exist_ok=True)
    marca = hashlib.sha256(f"{prompt}:{seed}".encode()).hexdigest()[:16]
    destino = pasta / f"{marca}.jpg"
    if not destino.exists():
        # Limite gratuito: 1 imagem a cada 45s por rede (402/429).
        # Episódio pede 3-4 imagens seguidas: esperar e retentar é o
        # desenho, desistir deixava o vídeo só com filme (26/12/2026).
        for tentativa in range(6):
            try:
                disco.baixar(url, destino, timeout=TETO_SEG,
                             teto=8 * 1024**2,
                             cabecalhos={"User-Agent": "PracinhaNovo/1.0",
                                         "Accept": "image/*"}, cache=True)
                break
            except Exception as exc:
                if tentativa == 5 or not any(
                        s in str(exc) for s in ("402", "429", "503")):
                    raise
                time.sleep(50)
    _cortar_faixa_da_marca(destino, altura_pedida=int(altura))
    dados = destino.read_bytes()
    if not _parece_imagem(dados):
        destino.unlink(missing_ok=True)
        raise RuntimeError(
            f"imagem: resposta não é imagem ({len(dados)} bytes) — "
            "a API pode ter recusado o prompt ou estar fora")
    tipo = _tipo(dados)
    nome = f"imagem-{marca}.{tipo.rsplit('/', 1)[-1]}"
    url = _subir(cfg, destino, nome, tipo) if subir else ""  # uso interno nao precisa de URL/cofre
    return {
        "arquivo": str(destino),
        "url": url,
        "prompt": prompt,
        "seed": seed,
        "bytes": len(dados),
        "segundos": round(time.time() - inicio, 1),
        "licenca": "imagem gerada (pollinations.ai, uso livre)",
        # Prova pra conferência do vídeo final (sem_marca_fonte):
        # só chega aqui quem passou pelo corte da faixa confirmado.
        "sem_marca_fonte": True,
    }
