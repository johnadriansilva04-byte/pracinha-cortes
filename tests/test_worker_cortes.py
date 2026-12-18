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
