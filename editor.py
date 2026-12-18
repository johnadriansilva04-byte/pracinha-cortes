"""Motor de edição: monta o vídeo final a partir do material que já existe.

Ele não cria imagem do nada e não baixa nada: recebe o corte bruto da
coleta (filme, vídeo ou foto que já existiam) e põe por cima o que é do
Pracinha — roteiro, voz, legenda, cartões, vinheta e trilha.
"""

from pathlib import Path

import montagem
import narracao
import vinheta


def finalizar_corte(
    filme: dict,
    bruto: Path,
    pasta: Path,
    segundos: int,
    serie: str,
    fio: str = "",
    fecho: str = "",
    dossie: dict | None = None,
    capa: Path | None = None,
) -> Path:
    """Corte bruto + narração com legenda + vinheta = episódio pronto."""
    narrado = narracao.narrar(
        filme, bruto, pasta / "corte-narrado.mp4", segundos,
        fio=fio, fecho=fecho, dossie=dossie,
    )
    return vinheta.aplicar(
        narrado, serie, pasta / "corte-com-vinheta.mp4",
        titulo=str(filme.get("titulo") or ""), capa=capa,
    )


def finalizar_vitrine(
    bruto: Path,
    categoria: str,
    segundos: int,
    destino: Path,
    ideia: str = "",
    indice: int = 0,
    ultimo: bool = False,
    capa: Path | None = None,
) -> Path:
    """Corte bruto da vitrine + foto de capa + chamada falada."""
    return montagem.montar_corte(bruto, categoria, segundos, destino, ideia, indice, ultimo, capa=capa)


def montar_reel(texto: dict, pedido: dict, pasta: Path, capa: Path | None = None) -> Path:
    """Edita o episódio sobre fotos e trechos existentes: cenas, voz e trilha."""
    import musica
    import video

    arquivo = pasta / "reel.mp4"
    if pedido.get("replica"):
        video.montar_replica(
            pedido.get("dados") or {}, arquivo, bool(pedido.get("voz", True)),
            int(pedido.get("estilo") or 0), 1,
        )
        return arquivo
    if pedido.get("piloto"):
        video.montar_piloto(
            str(pedido.get("serie") or ""), arquivo, bool(pedido.get("voz", True)),
            int(pedido.get("estilo") or 0),
        )
        return arquivo
    video.montar(
        texto,
        arquivo,
        bool(pedido.get("voz", True)),
        int(pedido.get("estilo") or 0),
        int(pedido.get("edicao") or 1),
        str(pedido.get("kicker") or ""),
        str(pedido.get("bordao") or ""),
        str(pedido.get("serie") or ""),
        bool(pedido.get("final")),
        capa=capa,
    )
    com_musica = pasta / "reel-musica.mp4"
    try:
        return musica.trilha(arquivo, com_musica, abertura=vinheta.DURACAO) or arquivo
    except Exception as exc:
        print(f"[editor] trilha não entrou: {exc}", flush=True)
        return arquivo


def finalizar_dono(bloco: Path, texto: str, serie: str, capa: Path | None = None) -> Path:
    """Bloco do dono editado: voz do Pracinha, vinheta com foto de capa e trilha."""
    import musica
    import vitrine

    if texto == "audio":
        texto = ""
    elif serie == "comercial" and texto in ("", "pronto"):
        texto = vitrine.roteiro(int(narracao.duracao(bloco) or 30), 0, "", "", venda=True)
    falou = 0.0
    if texto:
        voz = bloco.with_name(bloco.stem + "-voz.mp3")
        if narracao.falar_sincrono(texto, voz):
            bloco = narracao.misturar(bloco, voz, bloco.with_name(bloco.stem + "-falado.mp4"))
            falou = narracao.duracao(voz)
    try:
        bloco = vinheta.aplicar(bloco, serie, bloco.with_name(bloco.stem + "-vinheta.mp4"), capa=capa)
    except Exception as exc:
        print(f"[editor] vinheta não entrou: {exc}", flush=True)
    if falou:
        com_musica = bloco.with_name(bloco.stem + "-musica.mp4")
        trilha = musica.trilha(bloco, com_musica, abertura=vinheta.DURACAO, fala=falou)
        if trilha:
            return trilha
    return bloco
