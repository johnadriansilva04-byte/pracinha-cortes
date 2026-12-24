"""Um lugar só para baixar e para o disco não encher.

O motor baixa filme, imagem e música de fora e nada apagava nada: com o
tempo o disco do free tier (200 GB) enche e todo render passa a falhar
com erro de ffmpeg que não diz nada de útil.

Duas pragas resolvidas aqui:

1. **arquivo truncado** — o download morria no meio, sobrava o arquivo
   pela metade e o `if destino.exists()` pulava a próxima tentativa,
   deixando o vídeo quebrado para sempre. Agora escreve em `.part` e só
   vira arquivo de verdade quando termina.
2. **download sem teto** — um link de 4 GB enchia o disco numa tacada.
   Agora tem teto por arquivo e orçamento por pasta, que apaga o mais
   antigo antes de gravar o novo.
"""
import os
import urllib.request
from pathlib import Path

TETO_MB = int(os.environ.get("DISCO_TETO_MB") or 600)
CACHE_GB = int(os.environ.get("DISCO_CACHE_GB") or 40)
BLOCO = 1 << 20


def baixar(url: str, destino, teto=None, cabecalhos=None, timeout=120,
           cache=False) -> Path:
    """Baixa para `destino` sem deixar lixo se a rede cair no meio."""
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    if cache:
        podar(destino.parent, CACHE_GB * 1024**3)
    limite = int(teto or TETO_MB * 1024**2)
    parcial = destino.with_name(destino.name + ".part")
    baixado = 0
    try:
        pedido = urllib.request.Request(url, headers=cabecalhos or {})
        with urllib.request.urlopen(pedido, timeout=timeout) as resposta, \
                parcial.open("wb") as arquivo:
            while True:
                bloco = resposta.read(BLOCO)
                if not bloco:
                    break
                baixado += len(bloco)
                if baixado > limite:
                    raise RuntimeError(
                        f"download passa de {limite // 1024**2} MB")
                arquivo.write(bloco)
        if not baixado:
            raise RuntimeError("download veio vazio")
        os.replace(parcial, destino)
    except BaseException:
        parcial.unlink(missing_ok=True)
        raise
    return destino


def podar(pasta, teto_bytes: int) -> int:
    """Apaga os mais antigos até a pasta caber no teto. Devolve quantos saíram."""
    pasta = Path(pasta)
    if not pasta.is_dir():
        return 0
    arquivos = []
    total = 0
    for arquivo in pasta.rglob("*"):
        if arquivo.is_file() and not arquivo.name.endswith(".part"):
            tamanho = arquivo.stat().st_size
            arquivos.append((arquivo.stat().st_mtime, tamanho, arquivo))
            total += tamanho
    arquivos.sort()
    saiu = 0
    for _, tamanho, arquivo in arquivos:
        if total <= teto_bytes:
            break
        try:
            arquivo.unlink()
        except OSError:
            continue
        total -= tamanho
        saiu += 1
    return saiu
