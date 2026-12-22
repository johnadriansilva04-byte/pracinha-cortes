from pathlib import Path

import pytest
from PIL import Image

import video


@pytest.fixture
def reel_curto(monkeypatch):
    monkeypatch.setattr(video, "LARGURA", 270)
    monkeypatch.setattr(video, "ALTURA", 480)
    monkeypatch.setattr(video, "MINIMO", 4.0)
    monkeypatch.setattr(video, "CENA_MINIMA", 1.0)

    async def sem_voz(texto, destino):
        return False

    monkeypatch.setattr(video, "_voz", sem_voz)


ROTEIRO = {
    "pergunta": "Você confere quem pediu o PIX?",
    "fato": "Golpista clona o WhatsApp e pede PIX em nome do dono.",
    "dica": "Ligue no número antigo antes de transferir.",
}


def test_cena_e_vertical_do_reels():
    imagem = Image.open(__import__("io").BytesIO(video._cena("A questão do dia", "Pergunta?")))
    assert imagem.size == (video.LARGURA, video.ALTURA)
    assert video.ALTURA > video.LARGURA


def test_nao_grava_com_memoria_curta(monkeypatch, tmp_path):
    monkeypatch.setattr(video, "_memoria_livre_mb", lambda: 100)
    with pytest.raises(RuntimeError, match="memória curta"):
        video.montar(ROTEIRO, tmp_path / "x.mp4", voz=False)


def test_roteiro_comeca_pelo_gancho_e_fecha_pedindo_resposta():
    cenas = video.roteiro(ROTEIRO)
    # gancho de cara, sem saudação nem "Aqui é o Pracinha" atrasando
    assert cenas[0][1] == ROTEIRO["pergunta"]
    assert not any("Aqui é o Pracinha" in texto for _, texto in cenas)
    textos = [texto for _, texto in cenas]
    assert ROTEIRO["fato"] in textos
    assert ROTEIRO["dica"] in textos
    # fecho específico do episódio, sem frase pronta repetida em toda série
    assert "sim ou não" not in " ".join(textos)
    assert cenas[-1][0] == "Sua vez"
    assert ROTEIRO["pergunta"] in cenas[-1][1]


def test_gancho_prefere_frase_com_numero():
    pronto = {
        "pergunta": "Uma guerra longa demais sempre termina em regra nova?",
        "fato": "A Guerra dos Trinta Anos matou 8 milhões de pessoas.",
        "dica": "Confira a regra antes de assinar qualquer papel.",
    }
    assert "8 milhões" in video._gancho(pronto)
    assert video.roteiro(pronto)[0][1] == video._gancho(pronto)


def test_historia_ganha_cena_de_fato_e_dica():
    pronto = dict(ROTEIRO, historia=[f"Fato número {i} do caso." for i in range(5)])
    rotulos = [rotulo for rotulo, _ in video.roteiro(pronto)]
    assert "O fato" in rotulos and "Na prática" in rotulos


def test_ultimo_episodio_chama_quem_quer_aprender_a_fazer_serie():
    cenas = video.roteiro(ROTEIRO, 15, final=True)
    assert cenas[-1][0] == "Fim da temporada"
    assert "comenta QUERO" in cenas[-1][1]


def test_fecho_sem_frase_pronta_e_um_cta_so():
    cenas = video.roteiro(ROTEIRO, serie="questao", bordao="Quem responde não cai.")
    fecho = cenas[-1][1]
    assert "sim ou não" not in fecho
    assert "Você sabia que isso ainda pesa hoje" not in fecho
    assert fecho.count("Comenta a palavra") == 1
    assert ROTEIRO["pergunta"] in fecho


def test_frase_longa_nao_termina_em_palavra_cortada():
    longa = "A patente registrada em outubro mostra dobradiça nova e tela sem vinco, o que empurraria o lançamento."
    curta = video._curto(longa)
    assert len(curta) <= 100
    assert curta.endswith((".", "?", "!"))
    assert "empurraria o." not in curta


def test_monta_mp4_sem_voz(reel_curto, tmp_path):
    destino = tmp_path / "reel.mp4"
    video.montar(ROTEIRO, destino, voz=False)
    assert destino.exists()
    assert destino.stat().st_size > 2000
    # cada cena é cortada com 2 decimais e fecha em quadro inteiro: o total
    # chega ao mínimo com alguns centésimos a menos
    assert video._duracao(destino) >= video.MINIMO - 0.2


def test_monta_mp4_com_voz(reel_curto, tmp_path, monkeypatch):
    import imageio_ffmpeg

    audio = tmp_path / "voz.mp3"
    origem = tmp_path / "silencio.mp3"
    video._rodar(
        [
            "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", "5",
            "-c:a", "libmp3lame", str(origem),
        ]
    )
    audio.write_bytes(origem.read_bytes())

    async def voz(texto, destino):
        destino.write_bytes(audio.read_bytes())
        return True

    monkeypatch.setattr(video, "_voz", voz)
    destino = tmp_path / "reel-com-voz.mp4"
    video.montar(ROTEIRO, destino, voz=True)
    assert destino.exists()
    saida = __import__("subprocess").run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-i", str(destino)], capture_output=True, text=True
    ).stderr
    assert "Audio: aac" in saida


def test_cena_sem_caixa_moldura_barrinha_nem_assinatura():
    """Trava do dono: texto solto sobre o filme, nada de caixa preta.

    O véu transparente só pode pintar as letras (nome da série em cima,
    legenda embaixo): onde ficavam caixa, barrinha verde, moldura e a
    assinatura "Pracinha" tem que continuar transparente.
    """
    import io

    from PIL import Image

    imagem = Image.open(io.BytesIO(video._cena(
        "Cinema de arquivo", "O que o filme mostra de verdade aqui?", 1, 2, veu=True)))
    assert imagem.mode == "RGBA"
    assert imagem.size == (video.LARGURA, video.ALTURA)
    assert not hasattr(video, "ASSINATURA")
    alfa = imagem.getchannel("A")
    pintados = sum(1 for v in alfa.tobytes() if v > 10)
    assert pintados < imagem.width * imagem.height * 0.05  # só as letras
    for xy in [(20, 20), (video.LARGURA - 20, 20), (20, video.ALTURA - 20),
               (36, video.ALTURA - 160), (52, video.ALTURA - 200),
               (video.LARGURA // 2, 145), (video.LARGURA // 2, video.ALTURA - 108),
               (10, video.ALTURA // 2)]:
        assert imagem.getpixel(xy)[3] == 0, xy


def test_legenda_ass_sem_caixa_so_contorno_e_sombra():
    """BorderStyle 1 = contorno/sombra; 3 seria a caixa opaca atrás da legenda."""
    import narracao

    estilo = [l for l in narracao._cabecalho_ass() if l.startswith("Style:")][0]
    campos = estilo.split(",")
    assert campos[-8] == "1"


def test_sem_capa_colorida_no_destino(reel_curto, tmp_path):
    """Nada de arte gerada na abertura: destino é o reel, sem arquivo irmão."""
    destino = tmp_path / "reel.mp4"
    retorno = video.montar(ROTEIRO, destino, voz=False, serie="cinema")

    assert retorno == destino
    assert destino.exists() and destino.stat().st_size > 2000
    assert not (tmp_path / "reel-vinheta.mp4").exists()


def test_cena_sem_filme_nao_gera_arte_colorida():
    # semente diferente não muda o fundo: sem filme é fundo neutro, não arte
    a = video._cena("Cinema", "O que o filme mostra?", 0, 1)
    b = video._cena("Cinema", "O que o filme mostra?", 0, 99)
    assert a == b


def test_voz_do_reel_e_a_mesma_da_narracao(tmp_path, monkeypatch):
    import asyncio
    import sys
    import types

    visto = {}

    class Comunicacao:
        def __init__(self, texto, voz, rate=None, pitch=None):
            visto.update(texto=texto, voz=voz, rate=rate, pitch=pitch)

        async def save(self, destino):
            Path(destino).write_bytes(b"x" * 2048)

    falso = types.SimpleNamespace(Communicate=Comunicacao)
    monkeypatch.setitem(sys.modules, "edge_tts", falso)
    monkeypatch.delenv("VOZ_RATE", raising=False)
    monkeypatch.delenv("VOZ_PITCH", raising=False)

    assert asyncio.run(video._voz("Aqui é o Pracinha.", tmp_path / "voz.mp3"))
    assert visto["rate"] == "+8%"
    assert visto["pitch"] == "-4Hz"


def test_pergunta_sem_fato_e_dica_nao_repete_na_fala():
    cenas = video._sem_cenas_repetidas(video.roteiro({"pergunta": "Quem assinou isso?"}, serie="guerra"))
    falas = " ".join(texto for _, texto in cenas)
    assert falas.count("Quem assinou isso?") == 1


def test_bordao_na_historia_nao_repete_no_fecho():
    roteiro = {
        "pergunta": "Quem assinou?",
        "historia": ["O documento chegou sem assinatura.", "Não queremos dominar ninguém."],
    }
    cenas = video._sem_cenas_repetidas(video.roteiro(roteiro, bordao="Não queremos dominar ninguém.", serie="maquinas"))
    falas = " ".join(texto for _, texto in cenas)
    assert falas.count("Não queremos dominar ninguém.") == 1


def test_mudo_reprova_alto(monkeypatch, tmp_path):
    """Voz pedida e nenhuma fonte saiu: RuntimeError, nunca episódio mudo ok."""
    monkeypatch.setattr(video, "_memoria_livre_mb", lambda: 9999)

    async def sem_voz(texto, destino):
        return False

    monkeypatch.setattr(video, "_voz", sem_voz)
    with pytest.raises(RuntimeError, match="mudo"):
        video._gravar_cenas(
            [("K", "gancho forte do episódio")], tmp_path / "reel.mp4",
            True, 0, "", "guerra",
        )


def test_fundo_sem_video_nao_mata_o_episodio(monkeypatch, tmp_path):
    """Fundo sem stream de vídeo/overlay falhando: cartão zoompan e segue."""
    monkeypatch.setattr(video, "_memoria_livre_mb", lambda: 9999)
    monkeypatch.setattr(video, "LARGURA", 270)
    monkeypatch.setattr(video, "ALTURA", 480)
    monkeypatch.setattr(video, "MINIMO", 4.0)
    monkeypatch.setattr(video, "CENA_MINIMA", 1.0)

    def fundo_quebrado(pasta, indice, duracao, semente, serie="",
                       tema_texto="", usados=None, teto_seg=150.0):
        # arquivo de áudio disfarçado de fundo: não tem stream de vídeo,
        # o overlay do ffmpeg morre — e o episódio tem que nascer mesmo assim
        alvo = pasta / f"bruto{indice}.mp4"
        video._rodar([
            "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", "2",
            "-c:a", "aac", str(alvo),
        ])
        return alvo

    monkeypatch.setattr(video, "_bruto", fundo_quebrado)
    destino = tmp_path / "reel.mp4"
    video._gravar_cenas(
        [("K", "primeira cena do episódio"), ("K", "segunda cena do episódio")],
        destino, False, 0, "", "guerra",
    )
    assert destino.exists() and destino.stat().st_size > 2000
    assert video._duracao(destino) >= 3
