"""Fila do dono: o vídeo que ele manda fura a fila e vira corte da série.

Ordem de saída: o que ele mandou como "agora" sai primeiro, depois os vídeos
dele por ordem de chegada, depois o resto. O bruto é apagado depois do corte
para o cofre não encher.
"""

import os
import re
import subprocess
from datetime import datetime, timedelta
import tempfile
import uuid
from pathlib import Path

import musica
import narracao
import posts
import vinheta
import vitrine
import video

OBJETO = "entradas.json"
ARQUIVO = Path("entradas.json")
PASTA = "cortes"
PASTA_FOTOS = "fotos"
BANCO = "fotos.json"
FOTOS = int(os.environ.get("ENTRADA_FOTOS", "6"))
CORTES = int(os.environ.get("ENTRADA_CORTES", "10"))
EPISODIOS = int(os.environ.get("SERIE_EPISODIOS", "10"))
DURACAO = float(os.environ.get("ENTRADA_DURACAO", "30"))
COFRE = os.environ.get("POSTS_BUCKET", "docs")


def todas() -> list[dict]:
    return posts._ler_de(OBJETO, ARQUIVO)


def _gravar(itens: list[dict]) -> None:
    posts._gravar_em(OBJETO, ARQUIVO, itens)


def _peso(item: dict) -> tuple:
    agora = 0 if item.get("quando") == "agora" else 1
    dono = 0 if item.get("numero") else 1
    return (agora, dono, str(item.get("criado_em") or ""))


def na_fila() -> list[dict]:
    return sorted([i for i in todas() if i.get("situacao") == "na fila"], key=_peso)


def proxima() -> dict | None:
    fila = na_fila()
    return fila[0] if fila else None


def _publico(objeto: str) -> str:
    url = (os.environ.get("SUPABASE_URL") or "").strip().rstrip("/")
    return f"{url}/storage/v1/object/public/{COFRE}/{objeto}" if url else objeto


def _baixar_bruto(item: dict, destino: Path) -> Path:
    link = str(item.get("link") or "")
    if link:
        import baixar

        return baixar.de_url(link, destino)
    dados = posts.baixar_bytes(str(item.get("arquivo") or ""))
    if not dados:
        raise RuntimeError("não consegui trazer o bruto do cofre")
    destino.write_bytes(dados)
    return destino


def _duracao(caminho: Path) -> float:
    return video._duracao(caminho)


def cortar_arquivo(bruto: Path, pasta: Path, cortes: int, duracao: float) -> list[Path]:
    """Corta sem recodificar: rápido e sem perder qualidade."""
    total = _duracao(bruto)
    quantos = max(1, min(cortes, int(total // duracao) or 1))
    pasta.mkdir(parents=True, exist_ok=True)
    saida = []
    for indice in range(quantos):
        inicio = indice * duracao
        alvo = pasta / f"{indice + 1:02d}.mp4"
        video._rodar(
            [
                "-ss",
                f"{inicio:.2f}",
                "-i",
                str(bruto),
                "-t",
                f"{duracao:.2f}",
                "-c",
                "copy",
                "-avoid_negative_ts",
                "make_zero",
                str(alvo),
            ]
        )
        if alvo.exists() and alvo.stat().st_size:
            saida.append(alvo)
    return saida


def _narrar_bloco(bloco: Path, texto: str, serie: str) -> Path:
    """Bloco enviado pelo doutor não vai cru: entra a voz do Pracinha e a vinheta."""
    if texto == "audio":
        # o doutor pediu o som do próprio vídeo: nada de voz por cima
        texto = ""
    elif serie == "comercial" and texto in ("", "pronto"):
        segundos = int(narracao.duracao(bloco) or 30)
        texto = vitrine.roteiro(segundos, 0, "", "", venda=True)
    falou = 0.0
    if texto:
        voz = bloco.with_name(bloco.stem + "-voz.mp3")
        if narracao.falar_sincrono(texto, voz):
            falado = bloco.with_name(bloco.stem + "-falado.mp4")
            bloco = narracao.misturar(bloco, voz, falado)
            falou = narracao.duracao(voz)
    try:
        final = bloco.with_name(bloco.stem + "-vinheta.mp4")
        final = vinheta.aplicar(bloco, serie, final)
    except Exception as exc:
        print(f"[entrada] vinheta não entrou: {exc}", flush=True)
        final = bloco
    if falou:
        # música só quando o Pracinha fala: com o som do vídeo do doutor, ela brigaria
        com_musica = final.with_name(final.stem + "-musica.mp4")
        trilha = musica.trilha(final, com_musica, abertura=vinheta.DURACAO, fala=falou)
        if trilha:
            return trilha
    return final


def cortar(item_id: str) -> dict:
    """Pega o bruto, corta em blocos e guarda cada bloco no cofre."""
    itens = todas()
    item = next((i for i in itens if i.get("id") == item_id), None)
    if not item:
        raise RuntimeError("entrada não encontrada")
    with tempfile.TemporaryDirectory() as pasta:
        raiz = Path(pasta)
        bruto = _baixar_bruto(item, raiz / "bruto.mp4")
        blocos = cortar_arquivo(bruto, raiz / "cortes", CORTES, DURACAO)
        fala = str(item.get("roteiro") or "").strip()
        blocos = [_narrar_bloco(b, fala, str(item.get("serie") or "")) for b in blocos]
        if not blocos:
            raise RuntimeError("o corte não produziu nenhum bloco")
        try:
            extrair_fotos(bruto, str(item.get("serie") or ""), item_id)
        except Exception as exc:
            print(f"[entrada] banco de fotos falhou: {exc}", flush=True)
        cortes = []
        for bloco in blocos:
            objeto = f"{PASTA}/{item_id}_{bloco.stem}_{uuid.uuid4().hex[:6]}.mp4"
            if not posts.subir_bytes(objeto, bloco.read_bytes(), "video/mp4"):
                continue
            cortes.append({"arquivo": objeto, "link": _publico(objeto)})
    item = {**item, "situacao": "cortado", "cortes": cortes, "cortado_em": posts._agora().isoformat(timespec="seconds")}
    _gravar([item if i.get("id") == item_id else i for i in itens])
    return item


def limpar(item_id: str) -> bool:
    """Apaga o bruto do cofre: o corte já está guardado."""
    itens = todas()
    item = next((i for i in itens if i.get("id") == item_id), None)
    if not item or not item.get("arquivo"):
        return False
    try:
        import nuvem

        nuvem.apagar([Path(str(item["arquivo"])).name], cofre=COFRE)
    except Exception as exc:
        print(f"[entrada] não consegui apagar o bruto: {exc}", flush=True)
        return False
    item = {**item, "arquivo": "", "situacao": item.get("situacao") or "cortado"}
    _gravar([item if i.get("id") == item_id else i for i in itens])
    return True


def _legenda(serie: str, episodio: int, roteiro: str) -> str:
    """A legenda do corte: série, número e convite, sem promessa."""
    if serie == "comercial":
        # peça da loja fala da loja; falar de investigação em vídeo de vitrine
        # era legenda de outra peça colada no vídeo do doutor
        ideia = "" if roteiro in ("", "pronto", "audio") else roteiro
        return vitrine.legenda("", ideia, episodio - 1, venda=True)
    if roteiro == "audio":
        return (
            f"Episódio {episodio} da série {serie}.\n"
            "Som do próprio vídeo, sem narração por cima.\n"
            "A história está na pesquisa, o arquivo é público."
        )
    return (
        f"Episódio {episodio} da série {serie}.\n"
        "A história está na pesquisa, o arquivo é público.\n"
        "Comenta a palavra da série que eu te mando o material."
    )


def _ultimo_episodio(serie: str) -> int:
    """Maior episódio já visto na legenda, inclusive os arquivados.

    O número não pode sair de `fila()`: post arquivado some da fila e continua
    bloqueando a mesma legenda por 24 h.
    """
    if not serie:
        return 0
    padrao = re.compile(rf"Episódio (\d+) da série {re.escape(serie)}\b")
    maior = 0
    for item in posts._ler() + posts._ler_publicados():
        achado = padrao.search(str(item.get("legenda") or ""))
        if achado:
            maior = max(maior, int(achado.group(1)))
    return maior


def _midia_do_corte(corte: dict) -> str:
    """O Instagram não busca link assinado: o corte vai para o balde público."""
    arquivo = str(corte.get("arquivo") or "")
    if arquivo:
        publico = posts.url_publica(arquivo)
        if publico:
            return publico
    return str(corte.get("link") or "")


def publicar(item_id: str) -> dict:
    """Transforma cada bloco cortado num post da grade, no horário prometido."""
    itens = todas()
    item = next((i for i in itens if i.get("id") == item_id), None)
    if not item:
        raise RuntimeError("entrada não encontrada")
    cortes = item.get("cortes") or []
    if not cortes:
        raise RuntimeError("nada cortado ainda")
    serie = str(item.get("serie") or "")
    quando = item.get("publica_em") or posts.proximo_horario_livre()
    # o episódio segue a série, não o lote: "Episódio 1" repetido fazia o segundo
    # bloco ser recusado como legenda repetida e o vídeo sumia sem aviso
    episodio_base = _ultimo_episodio(serie)
    agendados = []
    for indice, corte in enumerate(cortes, start=1):
        try:
            post = posts.agendar(
                _midia_do_corte(corte),
                _legenda(serie, episodio_base + indice, str(item.get("roteiro") or "")),
                quando=quando,
                serie=serie,
            )
        except ValueError as exc:
            print(f"[entrada] bloco {indice} recusado: {exc}", flush=True)
            continue
        agendados.append(post.get("id"))
        quando = posts.proximo_horario_livre()
        if quando is None:
            break
    item = {
        **item,
        "posts": agendados,
        "situacao": "publicado" if agendados else str(item.get("situacao") or "cortado"),
    }
    _gravar([item if i.get("id") == item_id else i for i in itens])
    return item


def usar_na_vaga(serie: str, quando: str) -> dict | None:
    """A caixa do dono tem prioridade: o bloco dele ocupa a vaga do horário.

    Devolve o post agendado, ou None se a pasta da série está vazia. Vídeo
    ainda bruto levanta erro de propósito: a vaga fica esperando o corte do
    dono em vez de a produção sair baixando outro material por cima.
    """
    import caixas

    pronto = caixas.bloco_pronto(serie)
    if pronto is None:
        bruto = caixas.aguardando_corte(serie)
        if bruto is not None:
            raise RuntimeError(
                f"caixa do dono tem vídeo de {serie} aguardando corte: não baixo outro"
            )
        return None
    item, corte = pronto
    episodio = _ultimo_episodio(serie) + 1
    post = posts.agendar(
        _midia_do_corte(corte),
        _legenda(serie, episodio, str(item.get("roteiro") or "")),
        quando=quando,
        serie=serie,
    )
    itens = todas()
    for outro in itens:
        if outro.get("id") != item.get("id"):
            continue
        for bloco in outro.get("cortes") or []:
            if bloco is corte or bloco.get("arquivo") == corte.get("arquivo"):
                bloco["usado"] = True
                bloco["quando"] = quando
        outro["posts"] = [*(outro.get("posts") or []), post.get("id")]
        if all(b.get("usado") for b in outro.get("cortes") or []):
            outro["situacao"] = "publicado"
    _gravar(itens)
    return {"pergunta": item.get("nome") or serie, "imagem": post.get("imagem"), "serie": serie, "post": post}


def extrair_fotos(bruto: Path, serie: str, item_id: str, quantas: int = 0) -> list[dict]:
    """Fotos do próprio vídeo: banco barato no lugar de imagem baixada de fora."""
    quantas = quantas or FOTOS
    pasta = bruto.parent / "fotos"
    pasta.mkdir(parents=True, exist_ok=True)
    video._rodar(
        ["-i", str(bruto), "-vf", "fps=1/8", "-frames:v", str(quantas), str(pasta / "%02d.jpg")]
    )
    fotos = []
    for arquivo in sorted(pasta.glob("*.jpg")):
        objeto = f"{PASTA_FOTOS}/{item_id}_{arquivo.stem}_{uuid.uuid4().hex[:6]}.jpg"
        if not posts.subir_bytes(objeto, arquivo.read_bytes(), "image/jpeg"):
            continue
        fotos.append({"arquivo": objeto, "link": _publico(objeto), "serie": serie})
    if fotos:
        banco = posts._ler_de(BANCO, Path(BANCO))
        banco.extend(fotos)
        posts._gravar_em(BANCO, Path(BANCO), banco)
    return fotos


def banco() -> list[dict]:
    return posts._ler_de(BANCO, Path(BANCO))


def temporada_aberta(serie: str) -> int:
    """A série em andamento: cada atendimento novo começa uma, mesmo no mesmo tema."""
    itens = [i for i in todas() if str(i.get("serie") or "") == str(serie or "")]
    abertas = [int(i.get("temporada") or 1) for i in itens if not i.get("fechada")]
    if abertas:
        return max(abertas)
    return max((int(i.get("temporada") or 1) for i in itens), default=0) + 1


def prontos(serie: str, temporada: int | None = None) -> int:
    """Quantos episódios a série já tem prontos, contando os blocos cortados."""
    alvo = temporada if temporada is not None else temporada_aberta(serie)
    total = 0
    for item in todas():
        if str(item.get("serie") or "") != str(serie or ""):
            continue
        if int(item.get("temporada") or 1) != int(alvo):
            continue
        total += len(item.get("cortes") or [])
    return total


def falta(serie: str, temporada: int | None = None) -> int:
    return max(0, EPISODIOS - prontos(serie, temporada))


def fechar(item_id: str) -> dict | None:
    """O dono decidiu encerrar a série com o que já tem."""
    itens = todas()
    item = next((i for i in itens if i.get("id") == item_id), None)
    if not item:
        return None
    serie = str(item.get("serie") or "")
    temporada = int(item.get("temporada") or 1)
    def da_mesma_serie(outro: dict) -> bool:
        return (
            str(outro.get("serie") or "") == serie
            and int(outro.get("temporada") or 1) == temporada
        )

    _gravar([{**i, "fechada": True} if da_mesma_serie(i) else i for i in itens])
    return {**item, "fechada": True}


def aviso_da_serie(item: dict) -> str:
    """A pergunta que fecha a conta: encerra com o que tem ou manda mais vídeo?"""
    serie = str(item.get("serie") or "?")
    temporada = int(item.get("temporada") or 1)
    blocos = len(item.get("cortes") or [])
    faltam = falta(serie, temporada)
    etiqueta = f"{serie} #{temporada}"
    if faltam <= 0:
        return f"Série {etiqueta} fechou os {EPISODIOS} episódios. Vai ao ar em {item.get('publica_em') or 'breve'}."
    return (
        f"Cortei {blocos} bloco(s) deste vídeo. Faltam {faltam} pra fechar "
        f"os {EPISODIOS} da série {etiqueta}.\n"
        "1 mandar mais um vídeo\n"
        f"2 encerrar a série com {prontos(serie, temporada)}"
    )


def _avisar(texto: str, serie: str = "", entrada_id: str = "") -> None:
    """O dono recebe a conta no canal que ele usa."""
    import telegram
    import zap

    dono = (os.environ.get("TELEGRAM_DONO") or "").strip()
    if dono and telegram.token():
        telegram.enviar(dono, texto)
        zap.guardar_passo(dono, "fechar_serie", {"serie": serie, "entrada_id": entrada_id})
        return
    zap.enviar(dono, texto)


def _marcar(item_id: str, **campos) -> None:
    itens = todas()
    _gravar([{**i, **campos} if i.get("id") == item_id else i for i in itens])


def publicar_pendentes() -> dict:
    """Quem está cortado e ainda não foi para a grade entra agora."""
    feitos = []
    for item in todas():
        if item.get("situacao") not in ("cortado", "erro") or not item.get("cortes"):
            continue
        if (item.get("caixa") == "caixa-do-dono" or item.get("numero")) and item.get("quando") != "agora":
            continue  # vídeo do dono entra pela esteira, na vaga do horário da série
        tentativas = int(item.get("tentativas_publicacao") or 0)
        if tentativas >= 3:
            continue
        try:
            publicado = publicar(str(item["id"]))
        except Exception as exc:
            print(f"[entrada] não consegui publicar {item.get('id')}: {exc}", flush=True)
            _marcar(str(item["id"]), tentativas_publicacao=tentativas + 1, erro=str(exc)[:300])
            continue
        if publicado.get("posts"):
            feitos.append(item["id"])
        else:
            print(f"[entrada] {item.get('id')} não entrou na grade", flush=True)
            _marcar(
                str(item["id"]),
                tentativas_publicacao=tentativas + 1,
                erro="nenhum bloco entrou na grade",
            )
    return {"ok": True, "publicados": feitos}


def _reabrir_erros(limite: int = 3, espera: int = 30) -> int:
    """Falha passageira (429 do YouTube, rede) não pode matar o vídeo para sempre."""
    itens = todas()
    agora = datetime.now()
    reabertos = 0
    for item in itens:
        if item.get("situacao") != "erro":
            continue
        if item.get("cortes"):
            continue  # já cortado: quem resolve é publicar_pendentes
        if int(item.get("tentativas") or 0) >= limite:
            continue
        try:
            falhou = datetime.fromisoformat(str(item.get("erro_em") or item.get("criado_em") or ""))
        except ValueError:
            falhou = None
        if falhou and (agora - falhou) < timedelta(minutes=espera):
            continue
        item["situacao"] = "na fila"
        item["tentativas"] = int(item.get("tentativas") or 0) + 1
        item["erro_em"] = agora.isoformat(timespec="seconds")
        item["erro"] = ""
        reabertos += 1
    if reabertos:
        _gravar(itens)
        print(f"[entrada] {reabertos} vídeo(s) voltaram para a fila depois do erro", flush=True)
    return reabertos


def trabalhar() -> dict:
    """Uma passada: corta o próximo da fila e apaga o bruto."""
    _reabrir_erros()
    item = proxima()
    if not item:
        return {"ok": True, "recado": "fila vazia"}
    try:
        cortado = cortar(str(item["id"]))
    except Exception as exc:
        itens = todas()
        item = {
            **item,
            "situacao": "erro",
            "erro": str(exc)[:300],
            "erro_em": datetime.now().isoformat(timespec="seconds"),
        }
        _gravar([item if i.get("id") == item["id"] else i for i in itens])
        return {"ok": False, "erro": str(exc)[:300]}
    limpar(str(item["id"]))
    _avisar(aviso_da_serie(cortado), str(cortado.get("serie") or ""))
    return {"ok": True, "id": item["id"], "cortes": len(cortado.get("cortes") or [])}
