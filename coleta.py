"""Motor de coleta: baixa o material que já existe e corta. Só isso.

Filme, vídeo de fora, foto ou trecho de arquivo entram aqui e saem como
corte bruto em 9:16. Este motor não narra, não legenda, não põe vinheta
nem trilha: quem edita é o `editor`, e só depois que o corte bruto existe
e confere (arquivo no disco, duração maior que zero).
"""

import os
import random
import shutil
import subprocess
import time
from pathlib import Path

import baixar
import cinema

LARGURA, ALTURA = 720, 1280
# Candidato remoto (archive/Wikimedia) não pode segurar a cena: antes cada
# tentativa tinha 600s e uma cena somava 4 temáticos + 3 fotos + 4 catálogo,
# estourando os 30 min que o bot espera com a trava de render presa.
TETO_CANDIDATO_SEG = 75.0
# Catálogo INCE (archive.org) entrega: teto menor deixa tentar mais de um
# filme dentro do orçamento da cena em vez de um candidato comer tudo.
TETO_CANDIDATO_CATALOGO_SEG = 45.0
TETO_CENA_SEG = 150.0


def _rodar(comando: list[str], teto: float = 600) -> None:
    try:
        resultado = subprocess.run(comando, capture_output=True, text=True, timeout=teto)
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
                timeout=15,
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
    teto: float = 600,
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
    # fonte remota que para de responder morre em 15s de silêncio de rede,
    # sem esperar o teto inteiro do processo
    rede = ["-rw_timeout", "15000000"] if str(origem).startswith("http") else []
    _rodar(
        [
            "ffmpeg", "-y", *rede, "-ss", f"{inicio:.1f}", "-i", str(origem), "-t", str(segundos),
            "-vf", filtro, "-c:v", "libx264", "-preset", "veryfast", "-crf", "26",
            * (["-c:a", "aac", "-b:a", "96k"] if com_som else ["-an"]),
            "-movflags", "+faststart", str(destino),
        ],
        teto=teto,
    )
    return conferir(destino)


def corte_do_filme(filme: dict, pasta: Path, segundos: int) -> Path:
    """Baixa (ou busca o trecho) e corta: entrega o bruto para o editor."""
    url_filme, total = cinema.dados_do_arquivo(filme)
    inicio = max(5.0, total * 0.35) if total > segundos + 5 else None
    try:
        return cortar_em_vertical(url_filme, pasta / "corte.mp4", segundos, inicio, teto=120)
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


# memória de material já usado: episódio seguido não repete o mesmo filme.
# Na pasta de dados (volume /data): antes era caminho relativo ao diretório
# de trabalho, então rebuild apagava e teste escrevia no repositório.
DADOS = Path(os.environ.get("DATA_DIR") or Path(__file__).resolve().parent)
USADOS = DADOS / "filmes-usados.json"
BANIDOS = DADOS / "material-banido.json"
_USADOS: set[str] = set()
_CACHE_BUSCA: dict[str, list[dict]] = {}


def _usados_persistidos() -> set[str]:
    try:
        import posts

        itens = posts._ler_de("filmes-usados.json", USADOS)
        return {str(i.get("id")) for i in itens if i.get("id")}
    except Exception:
        return set()


def _banidos() -> set[str]:
    """Material banido pelo dono (reset 2026-12-19): já gasto não baixa
    nem reusa de novo, catálogo INCE incluso. Lista permanente no cofre,
    separada de filmes-usados (que gira e esquece)."""
    try:
        import posts

        dados = posts._ler_de("material-banido.json", BANIDOS)
        if isinstance(dados, dict):
            return {str(i) for i in dados.get("ids") or []}
        return {str(i.get("id")) for i in dados if isinstance(i, dict) and i.get("id")}
    except Exception:
        return set()


def _registrar_usado(chave: str) -> None:
    if not chave:
        return
    _USADOS.add(chave)
    try:
        import posts

        itens = posts._ler_de("filmes-usados.json", USADOS)
        itens = [i for i in itens if str(i.get("id")) != chave][-59:]
        itens.append({"id": chave})
        posts._gravar_em("filmes-usados.json", USADOS, itens)
    except Exception:
        pass


def _buscar_tematico(termo: str) -> list[dict]:
    if termo in _CACHE_BUSCA:
        return _CACHE_BUSCA[termo]
    import material_livre

    # fallback rápido: archive rendeu, não espera o Commons (e vice-versa);
    # somar as duas esperas travava a cena quando uma fonte pendurava
    achados: list[dict] = []
    for fonte in (material_livre.buscar_archive, material_livre.buscar_commons):
        try:
            achados = fonte(termo)
        except Exception as exc:
            print(f"[coleta] busca temática falhou ({fonte.__name__} {termo}): {exc}", flush=True)
            continue
        if achados:
            break
    # só sucesso não-vazio entra no cache: falha/vazio guardados envenenavam
    # o processo inteiro — a fonte voltava e a cena seguia sem material
    # até o motor reiniciar.
    if achados:
        _CACHE_BUSCA[termo] = achados
    return achados


def foto_em_movimento(url: str, pasta: Path, indice: int, segundos: float,
                      teto: float = 90.0) -> Path | None:
    """Foto temática com zoom lento: movimento de verdade, nunca cartão sólido."""
    import httpx

    comeco = time.monotonic()
    try:
        resposta = httpx.get(
            url, timeout=max(3.0, min(20.0, teto)), follow_redirects=True,
            headers={"User-Agent": "Pracinha/1.0 (https://pracinha.online; pesquisa independente)"},
        )
    except Exception:
        return None
    dados = resposta.content
    # página de erro (HTML do Wikimedia, 401 do archive) salva como .jpg
    # derrubava o ffmpeg por 10 min: só entra imagem de verdade
    if resposta.status_code != 200 or not dados:
        return None
    tipo = (resposta.headers.get("content-type") or "").split(";")[0].strip().lower()
    if tipo and not tipo.startswith("image/"):
        return None
    if not (8_000 <= len(dados) <= 60_000_000):
        return None
    if not (dados[:3] == b"\xff\xd8\xff" or dados[:8] == b"\x89PNG\r\n\x1a\n"):
        return None
    foto = pasta / f"foto-tema{indice}.jpg"
    foto.write_bytes(dados)
    saida = pasta / f"bruto{indice}.mp4"
    quadros = max(2, int(segundos * 30))
    try:
        _rodar([
            "ffmpeg", "-y", "-loop", "1", "-i", str(foto), "-t", f"{segundos:.2f}",
            "-vf", (
                f"scale={LARGURA}:{ALTURA}:force_original_aspect_ratio=increase,"
                f"crop={LARGURA}:{ALTURA},"
                f"zoompan=z='min(zoom+0.0008,1.12)':d={quadros}:s={LARGURA}x{ALTURA}:fps=30,"
                "format=yuv420p"
            ),
            "-an", "-c:v", "libx264", "-preset", "faster", "-crf", "20",
            "-threads", "1", str(saida),
        ], teto=max(5.0, teto - (time.monotonic() - comeco)))
    except Exception as exc:
        print(f"[coleta] foto temática falhou: {exc}", flush=True)
        return None
    return saida if saida.exists() and saida.stat().st_size else None


def _cortar_candidato(item: dict, pasta: Path, indice: int, segundos: float, sorte,
                      teto: float = TETO_CANDIDATO_SEG) -> Path | None:
    saida = pasta / f"bruto{indice}.mp4"
    comeco = time.monotonic()
    try:
        if item.get("fonte") == "archive.org" or item.get("id"):
            # metadado conta no teto do candidato: antes eram até 30s de
            # rede fora da conta, somados ao ffmpeg de cada tentativa
            endereco, total = cinema.dados_do_arquivo(
                item, timeout=max(3.0, min(15.0, teto * 0.3)))
            if not total or total < segundos + 10:
                return None
            restante = teto - (time.monotonic() - comeco)
            if restante <= 5:
                return None
            inicio = sorte.uniform(5.0, max(6.0, total - segundos - 5.0))
            return cortar_em_vertical(endereco, saida, segundos, inicio,
                                      com_som=False, teto=restante)
        return cortar_em_vertical(item["url"], saida, segundos, 2.0, com_som=False, teto=teto)
    except Exception as exc:
        print(f"[coleta] trecho temático falhou ({item.get('titulo')}): {exc}", flush=True)
        return None


def trecho_de_fundo(
    pasta: Path,
    indice: int,
    segundos: float,
    semente: int,
    serie: str = "",
    tema_texto: str = "",
    usados: set[str] | None = None,
    teto_seg: float = TETO_CENA_SEG,
) -> Path | None:
    """Trecho de filme que CASA com o tema do episódio, para texto por cima.

    Ordem: catálogo curado primeiro para cinema/brasil (ele é o tema da
    série, os 5 filmes elegíveis, não só os de nota > 0) -> material
    temático de fora (archive.org/Commons pelo assunto do roteiro,
    pontuado por título/descrição) -> foto temática em movimento ->
    catálogo de novo como último recurso, com reuso permitido: usado
    persistido não queima o catálogo, porque movimento repetido ainda
    ganha de cartão sólido e de fila vazia.

    Orçamento: a fase externa não pode comer a cena inteira — uma fatia
    fica reservada para o catálogo INCE, que entrega. Estourado o teto,
    devolve None e a cena reaproveita o bruto anterior (ou cartão): o
    episódio nasce mesmo com fonte lenta.
    """
    import tema

    if teto_seg <= 5:
        print(f"[coleta] cena {indice}: orçamento do episódio estourado, "
              "sem coleta nova", flush=True)
        return None
    sorte = random.Random(semente)
    banidos = _banidos()
    ja_usados = set(usados or set()) | _USADOS | _usados_persistidos() | banidos
    fim = time.monotonic() + teto_seg
    # reserva do catálogo: fonte externa lenta não soma tentativa sobre
    # tentativa até não sobrar tempo para o INCE, que é quem entrega
    reserva = min(60.0, teto_seg * 0.4)
    fim_externo = fim - reserva
    tentados_catalogo: set[str] = set()

    def _tentar(item: dict, limite: float,
                teto_candidato: float = TETO_CANDIDATO_SEG) -> Path | None:
        restante = limite - time.monotonic()
        if restante <= 5:
            return None
        return _cortar_candidato(item, pasta, indice, segundos, sorte,
                                 teto=min(teto_candidato, restante))

    def _catalogo() -> list[dict]:
        try:
            return cinema.filmes(serie or "cinema") or list(cinema.FILMES)
        except Exception:
            return list(cinema.FILMES)

    def _ordem_catalogo(catalogo: list[dict]) -> list[dict]:
        """Todos os filmes elegíveis: casa+não usado, resto não usado,
        depois reuso (casa primeiro). Banido pelo dono sai de vez:
        nem reuso, nem catálogo INCE ressuscita material gasto."""
        catalogo = [f for f in catalogo if str(f.get("id")) not in banidos]
        casando = tema.escolher(catalogo, serie, tema_texto, set())
        ids_casando = {str(f.get("id")) for f in casando}
        resto = [f for f in catalogo if str(f.get("id")) not in ids_casando]
        sorte.shuffle(resto)
        ordem = (
            [f for f in casando if str(f.get("id")) not in ja_usados]
            + [f for f in resto if str(f.get("id")) not in ja_usados]
            + [f for f in casando if str(f.get("id")) in ja_usados]
            + [f for f in resto if str(f.get("id")) in ja_usados]
        )
        vistos: set[str] = set()
        saida = []
        for filme in ordem:
            chave = str(filme.get("id"))
            if chave not in vistos:
                vistos.add(chave)
                saida.append(filme)
        return saida

    def _tentar_catalogo(catalogo: list[dict]) -> Path | None:
        for filme in _ordem_catalogo(catalogo):
            chave = str(filme.get("id") or "")
            if chave in tentados_catalogo:
                continue
            tentados_catalogo.add(chave)
            saida = _tentar(filme, fim, TETO_CANDIDATO_CATALOGO_SEG)
            if saida is not None:
                _registrar_usado(chave)
                if usados is not None:
                    usados.add(chave)
                print(f"[coleta] fundo do catálogo: {filme.get('titulo')}", flush=True)
                return saida
            if fim - time.monotonic() <= 5:
                break
        return None

    catalogo: list[dict] = []
    # cinema/brasil contam a história daqueles filmes: o catálogo curado
    # é o próprio tema e vem antes de qualquer fonte aberta — busca livre
    # para "Brasil" trazia conselho municipal americano e programa japonês.
    # Incondicional: os 5 entram na ordem, nota 0 e já usado inclusive.
    if serie in ("cinema", "brasil"):
        catalogo = _catalogo()
        saida = _tentar_catalogo(catalogo)
        if saida is not None:
            return saida

    # 1) filme/vídeo temático das fontes livres, pelo assunto do roteiro,
    # sem passar do fim da fase externa (a reserva é do catálogo)
    candidatos: list[dict] = []
    for termo in tema.termos_de_busca(serie, tema_texto)[:3]:
        if fim_externo - time.monotonic() <= 5:
            break
        candidatos.extend(_buscar_tematico(termo))
    for item in tema.escolher(candidatos, serie, tema_texto, ja_usados)[:3]:
        saida = _tentar(item, fim_externo)
        if saida is not None:
            chave = str(item.get("id") or item.get("url") or "")
            _registrar_usado(chave)
            if usados is not None:
                usados.add(chave)
            print(f"[coleta] fundo temático: {item.get('titulo')} ({item.get('fonte')})", flush=True)
            return saida

    # 2) foto temática em movimento, antes de qualquer filme aleatório,
    # também dentro da fase externa
    try:
        import material_livre

        fotos: list[dict] = []
        for termo in tema.termos_de_busca(serie, tema_texto)[:2]:
            if fim_externo - time.monotonic() <= 5:
                break
            fotos.extend(material_livre.buscar_fotos(termo))
        for item in tema.escolher(fotos, serie, tema_texto, ja_usados)[:2]:
            restante = fim_externo - time.monotonic()
            if restante <= 5:
                break
            saida = foto_em_movimento(item["url"], pasta, indice, segundos,
                                      teto=min(60.0, restante))
            if saida is not None:
                _registrar_usado(str(item.get("url") or ""))
                print(f"[coleta] foto temática: {item.get('titulo')}", flush=True)
                return saida
    except Exception as exc:
        print(f"[coleta] foto temática indisponível: {exc}", flush=True)

    # 3) catálogo INCE com a reserva guardada, reuso permitido: é o que
    # faz o episódio nascer quando a fonte de fora está lenta/fora
    if not catalogo:
        catalogo = _catalogo()
    return _tentar_catalogo(catalogo)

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
                ],
                teto=45,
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
        _rodar(["ffmpeg", "-y", "-ss", f"{indice * segundos:.2f}", "-i", str(bruto), "-t", f"{segundos:.2f}",
                "-c", "copy", "-avoid_negative_ts", "make_zero", str(alvo)], teto=180)
        if alvo.exists() and alvo.stat().st_size:
            saida.append(conferir(alvo))
    return saida
