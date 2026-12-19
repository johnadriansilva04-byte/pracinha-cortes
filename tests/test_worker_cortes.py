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


def test_reel_sobe_video_e_capa_foto_sem_arte_gerada(monkeypatch):
    import musica
    import video

    subidos = []

    def montar(texto, destino, *argumentos, capa=None):
        Path(destino).write_bytes(b"REEL-SEM-CAPA-COLORIDA")
        return Path(destino)

    def capa_para(serie, pasta, video=None):
        foto = Path(pasta) / "capa.jpg"
        foto.write_bytes(b"foto-da-caixa")
        return foto

    def subir(dados, *argumentos):
        subidos.append(dados)
        return f"https://x.test/{len(subidos)}"

    monkeypatch.setattr(video, "montar", montar)
    monkeypatch.setattr(video, "_duracao", lambda arquivo: 40.0)  # trava do roteiro pobre
    monkeypatch.setattr(musica, "trilha", lambda *a, **k: None)
    monkeypatch.setattr(worker_cortes.coleta, "capa_para", capa_para)
    monkeypatch.setattr(worker_cortes.entrega, "subir", subir)

    resultado = worker_cortes._montar_reel(
        {"pergunta": "Você confere quem pediu o PIX?"},
        {"serie": "questao", "estilo": 0, "edicao": 1},
    )

    assert resultado["video"] == "https://x.test/1"
    assert resultado["capa"] == "https://x.test/2"
    # a capa entregue é a foto, byte a byte: nenhuma arte gerada no meio
    assert subidos == [b"REEL-SEM-CAPA-COLORIDA", b"foto-da-caixa"]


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
    monkeypatch.setattr(worker_cortes.entrega, "subir", lambda dados, *a: "https://x.test/v.mp4")
    monkeypatch.setattr(worker_cortes.cortes, "concluir", lambda *a, **k: None)
    monkeypatch.setattr(worker_cortes.cinema, "marcar_episodio", lambda *a: None)

    resultado = worker_cortes._processar(
        {"id": "abc", "fonte": "cinema:x", "episodio": 1, "duracao": 45}
    )
    assert resultado["ok"] is True
    assert ordem == ["coleta", "editor"]


def test_capa_e_foto_da_caixa_do_dono_antes_da_baixada(monkeypatch, tmp_path):
    import coleta
    import posts

    registros = [
        {"arquivo": "caixa-dos-baixados/cinema/fotos/b.jpg", "serie": "cinema", "caixa": "caixa-dos-baixados"},
        {"arquivo": "caixa-do-dono/cinema/fotos/a.jpg", "serie": "cinema", "caixa": "caixa-do-dono"},
    ]
    monkeypatch.setattr(coleta, "_fotos_registradas", lambda: registros)
    monkeypatch.setattr(posts, "baixar_bytes", lambda objeto: objeto.encode())

    capa = coleta.capa_para("cinema", tmp_path)
    assert capa.read_bytes() == b"caixa-do-dono/cinema/fotos/a.jpg"


def test_sem_foto_a_capa_sai_de_uma_parte_boa_do_video(monkeypatch, tmp_path):
    import coleta

    monkeypatch.setattr(coleta, "_fotos_registradas", lambda: [])
    monkeypatch.setattr(coleta, "_guardar_foto_baixada", lambda capa, serie: None)
    video = tmp_path / "video.mp4"
    # metade preta, metade com detalhe: a capa tem que vir da parte boa
    coleta._rodar(
        [
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", "color=c=black:s=720x1280:d=5:r=30",
            "-f", "lavfi", "-i", "testsrc2=s=720x1280:d=5:r=30",
            "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0[v]",
            "-map", "[v]", "-c:v", "libx264", "-preset", "ultrafast", str(video),
        ]
    )
    capa = coleta.capa_para("cinema", tmp_path, video)
    assert capa is not None and capa.exists()
    assert coleta._nota_do_quadro(capa) > 0


def _cofre_falso(monkeypatch):
    """Cofre em memória: simula o bucket docs sem rede."""
    caixa = {}
    monkeypatch.setattr(worker_cortes.cofre, "ler",
                        lambda c, o, tipo=dict, **k: dict(caixa.get((c, o), {})))
    monkeypatch.setattr(worker_cortes.cofre, "gravar",
                        lambda c, o, dados, **k: caixa.__setitem__((c, o), dict(dados)) or True)
    return caixa


def test_trabalho_concluido_sobrevive_restart(monkeypatch):
    """Render órfão: restart apaga a memória, /reel/{id} acha a URL no cofre."""
    _cofre_falso(monkeypatch)
    worker_cortes._TRABALHOS.clear()
    worker_cortes._registrar_trabalho("abc123", {"pronto": True, "ok": True,
                                                 "video": "https://x/v.mp4", "capa": ""})
    worker_cortes._TRABALHOS.clear()  # restart do motor
    estado = asyncio.run(worker_cortes.reel_estado("abc123"))
    assert estado["pronto"] is True and estado["video"] == "https://x/v.mp4"
    worker_cortes._TRABALHOS.clear()


def test_trabalho_desconhecido_continua_fail_fast(monkeypatch):
    _cofre_falso(monkeypatch)
    worker_cortes._TRABALHOS.clear()
    estado = asyncio.run(worker_cortes.reel_estado("nada"))
    # terminal: pronto True encerra o polling do bot (antes pronto False
    # fazia o bot esperar para sempre por trabalho que não existia)
    assert estado == {"pronto": True, "ok": False, "erro": "trabalho desconhecido"}


def test_persistencia_poda_e_nunca_levanta(monkeypatch):
    caixa = _cofre_falso(monkeypatch)
    worker_cortes._TRABALHOS.clear()
    for i in range(55):
        worker_cortes._registrar_trabalho(f"t{i}", {"pronto": True, "ok": True, "video": "u"})
    salvos = caixa[("docs", "trabalhos-reel.json")]
    assert len(salvos) == 50 and "t54" in salvos and "t0" not in salvos
    # cofre fora do ar: registra na memória e não levanta
    monkeypatch.setattr(worker_cortes.cofre, "ler",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("fora")))
    worker_cortes._registrar_trabalho("zz", {"pronto": False})
    assert worker_cortes._TRABALHOS["zz"]["pronto"] is False
    worker_cortes._TRABALHOS.clear()
