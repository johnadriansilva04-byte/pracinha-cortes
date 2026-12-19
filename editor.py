"""Motor de edição: monta o vídeo final a partir do material que já existe.

Ele não cria imagem do nada e não baixa nada: recebe o corte bruto da
coleta (filme, vídeo ou foto que já existiam) e põe por cima o que é do
Pracinha — roteiro, voz, legenda e trilha. Sem capa colorida e sem
arte gerada sobreposta: o primeiro quadro é o filme/foto do episódio.
"""

from pathlib import Path

import montagem
import narracao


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
    """Corte bruto + narração com legenda = episódio pronto.

    A capa (foto da caixa ou quadro bom) é do post, fora do corpo do
    vídeo: nada de arte colorida na abertura nem sobreposta ao filme.
    """
    return narracao.narrar(
        filme, bruto, pasta / "corte-narrado.mp4", segundos,
        fio=fio, fecho=fecho, dossie=dossie,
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
    """Corte bruto da vitrine + chamada falada, sem capa na frente."""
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
    elif pedido.get("piloto"):
        video.montar_piloto(
            str(pedido.get("serie") or ""), arquivo, bool(pedido.get("voz", True)),
            int(pedido.get("estilo") or 0),
        )
    else:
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
        final = musica.trilha(arquivo, com_musica, abertura=0.0) or arquivo
    except Exception as exc:
        print(f"[editor] trilha não entrou: {exc}", flush=True)
        final = arquivo
    # roteiro pobre entregava reel de ~20s com a mesma frase duas vezes:
    # melhor o bot tentar de novo do que publicar vídeo quebrado
    if not (pedido.get("replica") or pedido.get("piloto")) and video._duracao(final) < 25.0:
        raise RuntimeError(f"reel saiu com {video._duracao(final):.0f}s: roteiro pobre demais")
    return final


def finalizar_dono(bloco: Path, texto: str, serie: str, capa: Path | None = None) -> Path:
    """Bloco do dono editado: voz do Pracinha e trilha, sem capa colorida."""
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
    if falou:
        com_musica = bloco.with_name(bloco.stem + "-musica.mp4")
        trilha = musica.trilha(bloco, com_musica, abertura=0.0, fala=falou)
        if trilha:
            return trilha
    return bloco
