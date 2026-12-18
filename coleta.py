"""Motor de coleta: baixa o material que já existe e corta. Só isso.

Filme, vídeo de fora, foto ou trecho de arquivo entram aqui e saem como
corte bruto em 9:16. Este motor não narra, não legenda, não põe vinheta
nem trilha: quem edita é o `editor`, e só depois que o corte bruto existe
e confere (arquivo no disco, duração maior que zero).
"""

import random
import shutil
import subprocess
from pathlib import Path

import baixar
import cinema

LARGURA, ALTURA = 720, 1280


def _rodar(comando: list[str]) -> None:
    try:
        resultado = subprocess.run(comando, capture_output=True, text=True, timeout=600)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("ffmpeg demorou demais e foi interrompido") from exc
    if resultado.returncode != 0:
        raise RuntimeError(resultado.stderr[-400:] or "ffmpeg falhou")


def duracao(arquivo: Path) -> float:
    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        try:
            resultado = subprocess.run(
                [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(arquivo)],
                capture_output=True,
                text=True,
                timeout=60,
            )
            return float(resultado.stdout.strip())
        except (ValueError, subprocess.TimeoutExpired):
            pass
    return 0.0


def conferir(bruto: Path) -> Path:
    """O OK da coleta: sem arquivo válido, o editor nem começa."""
    if not bruto.exists() or bruto.stat().st_size == 0:
        raise RuntimeError("a coleta não entregou corte bruto")
    return bruto


def cortar_em_vertical(
    origem: Path | str,
    destino: Path,
    segundos: float = 45,
    inicio: float | None = None,
    com_som: bool = True,
) -> Path:
    """Tira um pedaço do material existente e entrega em 9:16, sem editar."""
    if inicio is None:
        total = duracao(origem) if isinstance(origem, Path) else 0.0
        if total < segundos + 5:
            raise RuntimeError("material curto demais para cortar")
        inicio = max(5.0, total * 0.35)
    filtro = (
        f"scale={LARGURA}:{ALTURA}:force_original_aspect_ratio=increase,"
        f"crop={LARGURA}:{ALTURA},fps=30,format=yuv420p"
    )
    _rodar(
        [
            "ffmpeg", "-y", "-ss", f"{inicio:.1f}", "-i", str(origem), "-t", str(segundos),
            "-vf", filtro, "-c:v", "libx264", "-preset", "veryfast", "-crf", "26",
            * (["-c:a", "aac", "-b:a", "96k"] if com_som else ["-an"]),
            "-movflags", "+faststart", str(destino),
        ]
    )
    return conferir(destino)


def corte_do_filme(filme: dict, pasta: Path, segundos: int) -> Path:
    """Baixa (ou busca o trecho) e corta: entrega o bruto para o editor."""
    url_filme, total = cinema.dados_do_arquivo(filme)
    inicio = max(5.0, total * 0.35) if total > segundos + 5 else None
    try:
        return cortar_em_vertical(url_filme, pasta / "corte.mp4", segundos, inicio)
    except RuntimeError:
        origem = pasta / "filme.mp4"
        cinema.baixar(filme, origem)
        return cortar_em_vertical(origem, pasta / "corte.mp4", segundos)


def fonte_de_url(url: str, pasta: Path) -> Path:
    """Baixa o vídeo de fora e confere se ele serve para cortar."""
    fonte = baixar.de_url(url, pasta / "fonte.mp4")
    if duracao(fonte) < 20:
        raise RuntimeError("vídeo curto demais para cortar")
    return fonte


def trecho_de_fundo(pasta: Path, indice: int, segundos: float, semente: int, serie: str = "") -> Path | None:
    """Trecho curto de filme real do catálogo, para o editor pôr texto por cima."""
    try:
        catalogo = cinema.filmes(serie or "cinema") or list(cinema.FILMES)
    except Exception:
        catalogo = list(cinema.FILMES)
    if not catalogo:
        return None
    sorte = random.Random(semente)
    ordem = list(range(len(catalogo)))
    sorte.shuffle(ordem)
    for posicao in ordem[:4]:
        filme = catalogo[posicao]
        try:
            endereco, total = cinema.dados_do_arquivo(filme)
        except Exception as exc:
            print(f"[coleta] sem filme para o fundo ({filme.get('id')}): {exc}", flush=True)
            continue
        if not total or total < segundos + 10:
            continue
        inicio = sorte.uniform(5.0, max(6.0, total - segundos - 5.0))
        saida = pasta / f"bruto{indice}.mp4"
        try:
            cortar_em_vertical(endereco, saida, segundos, inicio, com_som=False)
        except Exception as exc:
            print(f"[coleta] trecho de filme falhou ({filme.get('id')}): {exc}", flush=True)
            continue
        return saida
    # catálogo não rendeu: material livre de fora (Commons/NASA), sem repetir filme
    try:
        import material_livre
        for item in material_livre.buscar(serie or "brasil")[:4]:
            if item["fonte"] != "Wikimedia Commons":
                continue
            saida = pasta / f"bruto{indice}.mp4"
            try:
                cortar_em_vertical(item["url"], saida, segundos, 2.0, com_som=False)
                return saida
            except Exception as exc:
                print(f"[coleta] material livre falhou: {exc}", flush=True)
    except Exception as exc:
        print(f"[coleta] material livre indisponível: {exc}", flush=True)
    return None


# --- fotos de capa: primeiro a caixa do dono, depois a dos baixados ---

def _fotos_registradas() -> list[dict]:
    import posts

    return posts._ler_de("fotos.json", Path("fotos.json"))


def _caixa_da_foto(item: dict) -> str:
    if item.get("caixa"):
        return str(item["caixa"])
    arquivo = str(item.get("arquivo") or "")
    return "caixa-dos-baixados" if arquivo.startswith("caixa-dos-baixados/") else "caixa-do-dono"


def foto_da_caixa(serie: str, pasta: Path) -> Path | None:
    """Foto de capa que já existe: a do dono manda, a baixada é reserva."""
    import posts

    candidatas = [
        item
        for item in _fotos_registradas()
        if str(item.get("serie") or "") == serie and (item.get("tipo") or "foto") == "foto"
        # arte gerada antiga não volta como capa: só foto que já existe
        and not any(marca in str(item.get("origem") or "").lower()
                    for marca in ("vinheta", "arte-gerada", "capa-gerada", "gerada"))
    ]
    candidatas.sort(key=lambda i: 0 if _caixa_da_foto(i) == "caixa-do-dono" else 1)
    for item in candidatas:
        dados = posts.baixar_bytes(str(item.get("arquivo") or ""))
        if dados:
            destino = pasta / "capa.jpg"
            destino.write_bytes(dados)
            return destino
    return None


def _nota_do_quadro(caminho: Path) -> float:
    """Parte boa do vídeo: clara sem estourar, com contraste e detalhe.

    Quadro preto, branco, borrado ou de cartão de título perde feio aqui.
    """
    from PIL import Image, ImageFilter, ImageStat

    try:
        imagem = Image.open(caminho).convert("RGB")
    except Exception:
        return -1.0
    cinza = imagem.convert("L")
    brilho, contraste = ImageStat.Stat(cinza).mean[0], ImageStat.Stat(cinza).stddev[0]
    if brilho < 25 or brilho > 235:
        return -1.0
    bordas = cinza.filter(ImageFilter.FIND_EDGES)
    detalhe = ImageStat.Stat(bordas).mean[0]
    cor = sum(ImageStat.Stat(imagem).stddev) / 3
    luz_ideal = 1 - abs(brilho - 128) / 128
    return contraste * 1.5 + detalhe * 4 + cor + luz_ideal * 30


def extrair_foto_boa(video: Path, pasta: Path, serie: str = "") -> Path | None:
    """Sem foto na caixa: tira a capa de uma parte boa do próprio vídeo."""
    total = duracao(video)
    if total < 3:
        return None
    candidatos = []
    for fracao in (0.15, 0.3, 0.45, 0.6, 0.75, 0.9):
        quadro = pasta / f"quadro-{int(fracao * 100)}.jpg"
        try:
            _rodar(
                [
                    "ffmpeg", "-y", "-ss", f"{total * fracao:.2f}", "-i", str(video),
                    "-frames:v", "1", "-vf",
                    f"scale={LARGURA}:{ALTURA}:force_original_aspect_ratio=increase,crop={LARGURA}:{ALTURA}",
                    "-q:v", "3", str(quadro),
                ]
            )
        except RuntimeError:
            continue
        if quadro.exists() and quadro.stat().st_size:
            candidatos.append((_nota_do_quadro(quadro), quadro))
    if not candidatos:
        return None
    nota, melhor = max(candidatos, key=lambda par: par[0])
    if nota < 0:
        return None
    capa = pasta / "capa.jpg"
    melhor.replace(capa)
    _guardar_foto_baixada(capa, serie)
    return capa


def _guardar_foto_baixada(capa: Path, serie: str) -> None:
    """A foto tirada do vídeo entra na caixa dos baixados, para a próxima vez."""
    if not serie:
        return
    import uuid

    import posts

    objeto = f"caixa-dos-baixados/{serie}/fotos/{uuid.uuid4().hex[:10]}.jpg"
    if not posts.subir_bytes(objeto, capa.read_bytes(), "image/jpeg"):
        return
    itens = _fotos_registradas()
    itens.append(
        {"arquivo": objeto, "serie": serie, "tipo": "foto", "caixa": "caixa-dos-baixados", "origem": "quadro-do-video"}
    )
    posts._gravar_em("fotos.json", Path("fotos.json"), itens)


def capa_para(serie: str, pasta: Path, video: Path | None = None) -> Path | None:
    """A capa é foto que já existe; sem foto, sai de uma parte boa do vídeo.

    Nunca arte colorida gerada: ou foto da caixa, ou quadro bom.
    """
    return foto_da_caixa(serie, pasta) or (
        extrair_foto_boa(video, pasta, serie) if video is not None else None
    )


def cortar_blocos(bruto: Path, pasta: Path, cortes: int = 10, segundos: float = 30) -> list[Path]:
    """Coleta do vídeo do dono: só corta em blocos, sem editar nada."""
    total = duracao(bruto)
    quantos = max(1, min(cortes, int(total // segundos) or 1))
    pasta.mkdir(parents=True, exist_ok=True)
    saida = []
    for indice in range(quantos):
        alvo = pasta / f"{indice + 1:02d}.mp4"
        _rodar(["-ss", f"{indice * segundos:.2f}", "-i", str(bruto), "-t", f"{segundos:.2f}",
                "-c", "copy", "-avoid_negative_ts", "make_zero", str(alvo)])
        if alvo.exists() and alvo.stat().st_size:
            saida.append(conferir(alvo))
    return saida
