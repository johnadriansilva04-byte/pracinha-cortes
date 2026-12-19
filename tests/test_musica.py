"""Música clássica de uso livre: licença conferida antes de qualquer uso."""

import pytest

import musica


@pytest.fixture
def catalogo(monkeypatch, tmp_path):
    monkeypatch.setattr(musica, "ARQUIVO", str(tmp_path / "musicas.json"))
    monkeypatch.setattr(musica, "PASTA", tmp_path / "musicas")
    return tmp_path


def test_lista_so_traz_licenca_livre(catalogo):
    titulos = [faixa["titulo"] for faixa in musica.listar()]
    assert "Adágio para cordas" not in titulos
    assert any("Gymnopédie" in t for t in titulos)


def test_obra_protegida_e_recusada(catalogo):
    protegida = [f for f in musica.CATALOGO if f["licenca"] == "protegida"][0]
    assert musica.pode_usar(protegida) is False
    assert musica.baixar(protegida) is None


def test_faixa_do_slot_troca_de_faixa_e_tem_fonte(catalogo):
    faixa = musica.faixa_do_slot("15:00")
    assert faixa["fonte"] == "Musopen"
    assert musica.pode_usar(faixa)


def test_contexto_cita_autor_e_titulo(catalogo):
    texto = musica.contexto()
    assert "domínio público" in texto
    assert "Debussy" in texto


def test_arquivo_local_so_existe_depois_de_baixar(catalogo):
    faixa = musica.escolher(0)
    assert musica.arquivo_local(faixa) is None
    destino = catalogo / "musicas" / "teste.mp3"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(b"x")
    assert musica.arquivo_local({"titulo": "teste"}) == destino


def test_rodizio_nao_repete_a_mesma_faixa(catalogo, monkeypatch):
    from pathlib import Path

    faixas = [
        {"titulo": "samba um", "licenca": "dominio_publico"},
        {"titulo": "samba dois", "licenca": "dominio_publico"},
    ]
    monkeypatch.setattr(musica, "listar", lambda somente_livres=True: faixas)
    monkeypatch.setattr(musica, "arquivo_local", lambda f: Path("/tmp") / f"{f['titulo']}.mp3")
    monkeypatch.setattr(musica, "USO", catalogo / "uso.json")
    primeira = musica._proxima_faixa()["titulo"]
    segunda = musica._proxima_faixa()["titulo"]
    assert primeira != segunda
    assert {primeira, segunda} == {"samba um", "samba dois"}


def test_catalogo_brasileiro_e_todo_de_uso_livre():
    import json

    itens = json.loads(open("musicas.json", encoding="utf-8").read())
    assert len(itens) >= 3
    assert all(musica.pode_usar(i) for i in itens)
    assert all(i.get("arquivo") for i in itens)


def test_alvo_de_loudness_e_ducking_sob_a_voz():
    # padrão do dono: voz a -14 LUFS, pico -1, cama abaixa quando a fala entra
    assert musica.ALVO_LUFS == -14
    assert musica.ALVO_TP == -1
    filtro = musica._mixagem_final()
    assert "loudnorm=I=-14:TP=-1" in filtro
    assert "sidechaincompress" in filtro


def test_sem_faixa_entra_cama_de_reserva(monkeypatch, tmp_path):
    # sem faixa baixada o vídeo saía com vinheta e pausas mudas: nunca mais
    chamado = {}
    monkeypatch.setattr(musica, "_duracao", lambda v: 21.0)
    monkeypatch.setattr(musica, "listar", lambda somente_livres=True: [{}] * 50)
    monkeypatch.setattr(musica, "_proxima_faixa", lambda: None)
    monkeypatch.setattr(
        musica, "_cama_sintetica",
        lambda video, destino, total: chamado.update(total=total) or destino,
    )
    destino = tmp_path / "reel.mp4"
    assert musica.trilha(tmp_path / "video.mp4", destino, abertura=2.8) == destino
    assert chamado["total"] == 21.0


def test_cama_de_reserva_audivel_e_ducking_leve():
    # ronco a volume=0.05 com ratio=8 era música presente no papel, ausente no ouvido
    import inspect

    fonte = inspect.getsource(musica._cama_sintetica)
    assert "volume=0.22" in fonte
    assert "volume=0.05" not in fonte
    assert "ratio=3" in musica._mixagem_final()


def test_trilha_entra_em_replica_piloto_e_normal(monkeypatch, tmp_path):
    import editor
    import video

    chamadas = []
    monkeypatch.setattr(video, "montar_replica", lambda *a, **k: chamadas.append("replica"))
    monkeypatch.setattr(video, "montar_piloto", lambda *a, **k: chamadas.append("piloto"))
    monkeypatch.setattr(video, "montar", lambda *a, **k: chamadas.append("normal"))
    monkeypatch.setattr(video, "_duracao", lambda p: 40.0)
    monkeypatch.setattr(musica, "trilha", lambda v, d, abertura=0.0: chamadas.append("trilha") or d)
    for pedido in ({"replica": True}, {"piloto": True, "serie": "guerra"}, {}):
        editor.montar_reel({}, pedido, tmp_path)
    assert chamadas.count("trilha") == 3


def _video_sem_audio(tmp_path):
    import subprocess

    import imageio_ffmpeg

    alvo = tmp_path / "sem-audio.mp4"
    subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-f", "lavfi",
         "-i", "color=c=black:s=270x480:r=30", "-t", "4",
         "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
         "-an", str(alvo)],
        capture_output=True, text=True, check=True, timeout=60,
    )
    return alvo


def test_cama_sem_audio_entra_sozinha_como_trilha(tmp_path):
    """Vídeo sem stream de áudio: [0:a] não existe e a mixagem morria no
    ffmpeg. A cama entra sozinha como trilha, com som de verdade."""
    import subprocess

    import imageio_ffmpeg

    origem = _video_sem_audio(tmp_path)
    assert musica._tem_audio(origem) is False
    destino = tmp_path / "com-trilha.mp4"
    assert musica.trilha(origem, destino, abertura=1.0) == destino
    saida = subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-i", str(destino)],
        capture_output=True, text=True, timeout=30,
    ).stderr
    assert "Audio:" in saida
    assert musica._duracao(destino) >= 3
