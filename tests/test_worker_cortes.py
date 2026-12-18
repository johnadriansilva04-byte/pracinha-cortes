"""Os dois motores no mesmo serviço: um render por vez, sem estourar a máquina."""

import asyncio
import time
from pathlib import Path

import worker_cortes


def test_um_render_por_vez_entre_os_dois_motores():
    ordem = []

    def render(nome):
        ordem.append(f"{nome}:comecou")
        time.sleep(0.05)
        ordem.append(f"{nome}:terminou")
        return nome

    async def os_dois():
        return await asyncio.gather(
            worker_cortes._renderizar(render, "audiovisual"),
            worker_cortes._renderizar(render, "video"),
        )

    assert asyncio.run(os_dois()) == ["audiovisual", "video"]
    # nunca os dois ffmpeg ao mesmo tempo na máquina free
    assert ordem in (
        ["audiovisual:comecou", "audiovisual:terminou", "video:comecou", "video:terminou"],
        ["video:comecou", "video:terminou", "audiovisual:comecou", "audiovisual:terminou"],
    )


def test_reel_sobe_o_arquivo_com_vinheta(monkeypatch):
    import musica
    import video

    subido = {}

    def montar(texto, destino, *argumentos):
        Path(destino).write_bytes(b"REEL-COM-VINHETA")
        return Path(destino)

    monkeypatch.setattr(video, "montar", montar)
    monkeypatch.setattr(musica, "trilha", lambda *a, **k: None)
    monkeypatch.setattr(
        worker_cortes.questao,
        "_subir",
        lambda dados, *a: subido.update(dados=dados) or "https://x.test/reel.mp4",
    )

    endereco = worker_cortes._montar_reel(
        {"pergunta": "Você confere quem pediu o PIX?"},
        {"serie": "questao", "estilo": 0, "edicao": 1},
    )

    assert endereco == "https://x.test/reel.mp4"
    assert subido["dados"] == b"REEL-COM-VINHETA"


def test_coleta_nao_edita_e_editor_nao_baixa():
    """Quem baixa e corta não edita; quem edita não baixa nem cria do nada."""
    from pathlib import Path as _P

    raiz = _P(__file__).resolve().parent.parent
    coleta = (raiz / "coleta.py").read_text()
    editor = (raiz / "editor.py").read_text()
    for proibido in ("narracao", "vinheta", "montagem", "musica", "editor"):
        assert f"import {proibido}" not in coleta
    for proibido in ("baixar", "coleta", "cinema"):
        assert f"import {proibido}" not in editor


def test_editor_so_comeca_depois_do_ok_da_coleta(monkeypatch):
    import cinema

    ordem = []
    filme = dict(cinema.FILMES[0])
    monkeypatch.setattr(worker_cortes.cinema, "filme_por_id", lambda s, f: filme)

    def corte_do_filme(f, pasta, segundos):
        ordem.append("coleta")
        bruto = pasta / "corte.mp4"
        bruto.write_bytes(b"bruto")
        return bruto

    def finalizar(f, bruto, pasta, segundos, serie, **opcoes):
        ordem.append("editor")
        assert bruto.read_bytes() == b"bruto"
        final = pasta / "final.mp4"
        final.write_bytes(b"final")
        return final

    monkeypatch.setattr(worker_cortes.coleta, "corte_do_filme", corte_do_filme)
    monkeypatch.setattr(worker_cortes.editor, "finalizar_corte", finalizar)
    monkeypatch.setattr(worker_cortes.questao, "_subir", lambda dados, *a: "https://x.test/v.mp4")
    monkeypatch.setattr(worker_cortes.cortes, "concluir", lambda *a: None)
    monkeypatch.setattr(worker_cortes.cinema, "marcar_episodio", lambda *a: None)

    resultado = worker_cortes._processar(
        {"id": "abc", "fonte": "cinema:x", "episodio": 1, "duracao": 45}
    )
    assert resultado["ok"] is True
    assert ordem == ["coleta", "editor"]
