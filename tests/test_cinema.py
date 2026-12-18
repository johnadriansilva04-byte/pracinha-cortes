import re
import subprocess
import asyncio
from pathlib import Path

import pytest

import cinema
import coleta
import cortes
import posts
import questao
import series


@pytest.fixture
def limpo(tmp_path, monkeypatch):
    monkeypatch.setattr(posts, "ARQUIVO", tmp_path / "posts.jsonl")
    monkeypatch.setattr(posts, "PUBLICADOS", tmp_path / "publicados.jsonl")
    monkeypatch.setenv("POST_HORARIOS", "02:00,07:00,12:00,18:00")
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_KEY", raising=False)
    monkeypatch.delenv("CORTES_URL", raising=False)
    memoria = {}
    monkeypatch.setattr(questao, "_memoria", lambda: dict(memoria))
    monkeypatch.setattr(questao, "_guardar_memoria", lambda dados: memoria.update(dados))
    monkeypatch.setattr(questao, "_subir", lambda dados, *a: "https://x.test/card.png")
    guardado = {"itens": []}
    monkeypatch.setattr(cinema, "_ler", lambda *a: dict(guardado))
    monkeypatch.setattr(cinema, "_gravar", lambda dados, *a: guardado.update(dados))
    monkeypatch.setattr(cortes, "_ler", lambda: list(guardado["itens"]))
    monkeypatch.setattr(cortes, "_gravar", lambda itens: guardado.update(itens=itens))
    return guardado


def test_catalogo_so_tem_dominio_publico():
    for filme in cinema.FILMES:
        assert filme["direito"], filme["id"]
        assert "domínio público" in filme["direito"] or "sem direito reservado" in filme["direito"]


def test_temporada_sai_em_ordem_e_sem_repetir(limpo):
    total = len(cinema.temporada())
    vistos = []
    for _ in range(total):
        passo = cinema.proximo_episodio()
        vistos.append(passo["episodio"])
        cinema.marcar_episodio(passo["episodio"])
    assert vistos == list(range(1, total + 1))
    assert cinema.proximo_episodio() is None


def test_pedido_de_corte_nao_duplica(limpo):
    primeiro = cortes.enfileirar("cinema:abc", "cinema", 45, "Aranhas")
    segundo = cortes.enfileirar("cinema:abc", "cinema", 45, "Aranhas")
    assert primeiro["id"] == segundo["id"]
    assert len(cortes.pendentes()) == 1


def test_corte_pronto_vira_post_do_slot_da_madrugada(limpo):
    pedido = cortes.enfileirar("cinema:abc", "cinema", 45, "Aranhas")
    cortes.concluir(pedido["id"], "https://x.test/corte.mp4", "Episódio 1 do Cinema de Arquivo")

    pronto = asyncio.run(questao.do_dia(serie="cinema"))

    assert pronto["imagem"] == "https://x.test/corte.mp4"
    item = posts.listar()[0]
    assert item["serie"] == "cinema"
    assert item["quando"][11:16] == posts._hora_da_serie("cinema")
    assert cortes.prontos("cinema") == []


def test_sem_corte_pronto_vai_o_card_e_o_pedido_fica_na_fila(limpo):
    pronto = asyncio.run(questao.do_dia(serie="cinema"))

    assert pronto["corte"]
    assert posts.listar()[0]["quando"][11:16] == posts._hora_da_serie("cinema")
    assert len(cortes.pendentes()) == 1
    assert "Comenta a palavra ARQUIVO" in posts.listar()[0]["legenda"]


def test_cinema_nao_repete_no_mesmo_dia(limpo):
    asyncio.run(questao.do_dia(serie="cinema"))
    assert asyncio.run(questao.do_dia(serie="cinema")) is None
    assert len(posts.listar()) == 1


def test_corte_em_vertical(monkeypatch, tmp_path):
    monkeypatch.setattr(coleta, "duracao", lambda _arquivo: 600.0)
    chamadas = []

    def rodar(comando):
        chamadas.append(comando)
        Path(comando[-1]).write_bytes(b"corte")

    monkeypatch.setattr(coleta, "_rodar", rodar)
    coleta.cortar_em_vertical(Path("/tmp/filme.mp4"), Path("/tmp/corte.mp4"), 45)

    comando = chamadas[0]
    assert "scale=720:1280:force_original_aspect_ratio=increase" in " ".join(comando)
    assert "-t" in comando and "45" in comando


def test_corte_curto_demais_e_recusado(monkeypatch, tmp_path):
    monkeypatch.setattr(coleta, "duracao", lambda _arquivo: 20.0)
    with pytest.raises(RuntimeError):
        coleta.cortar_em_vertical(Path("/tmp/filme.mp4"), Path("/tmp/corte.mp4"), 45)


def test_vinheta_abre_com_capa_gerada_e_sem_escrita():
    """A capa é arte gerada: muda a cada peça e não repete o título escrito."""
    import io

    import vinheta
    from PIL import Image

    imagem = Image.open(io.BytesIO(vinheta.quadro("cinema")))
    assert imagem.size == (vinheta.LARGURA, vinheta.ALTURA)
    assert vinheta.quadro("cinema", 11) != vinheta.quadro("cinema", 12)
    assert vinheta.quadro("cinema", 11) != vinheta.quadro("reversa", 11)


def test_vinheta_gruda_na_frente_do_video(tmp_path, monkeypatch):
    import shutil

    import vinheta

    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        pytest.skip("sem ffmpeg/ffprobe nesta máquina")
    origem = tmp_path / "conteudo.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc=size=720x1280:rate=30", "-t", "3",
         "-pix_fmt", "yuv420p", str(origem)],
        capture_output=True,
        check=True,
    )
    monkeypatch.setattr(vinheta, "_ffmpeg", lambda: "ffmpeg")
    final = vinheta.aplicar(origem, "cinema", tmp_path / "final.mp4")
    # o ffprobe deste contêiner é o próprio ffmpeg: a duração sai do cabeçalho que ele imprime
    saida = subprocess.run(["ffmpeg", "-i", str(final)], capture_output=True, text=True).stderr
    horas, minutos, segundos = re.search(r"Duration: (\d+):(\d+):([\d.]+)", saida).groups()
    duracao = int(horas) * 3600 + int(minutos) * 60 + float(segundos)
    assert 5.0 < duracao < 6.0


def test_roteiro_da_narracao_cabe_no_corte():
    import narracao

    filme = cinema.FILMES[0]
    texto = narracao.roteiro(filme, 45)
    assert 250 <= len(texto) <= 45 * 14
    assert "1938" in texto


def test_roteiro_sem_a_etiqueta_do_acervo():
    """O que o dono reclamou: falar de arquivo e domínio público no lugar da história."""
    import narracao

    texto = narracao.roteiro(cinema.FILMES[0], 45).lower()
    for palavra in ("acervo", "domínio público", "arquivo público"):
        assert palavra not in texto


def test_voz_curta_nao_deixa_o_fim_do_video_mudo(tmp_path):
    """O áudio tem de chegar ao fim: se a fala é curta, o vídeo acaba com ela."""
    import shutil

    import narracao

    if not shutil.which("ffmpeg"):
        pytest.skip("sem ffmpeg nesta máquina")
    video = tmp_path / "longo.mp4"
    voz = tmp_path / "curta.mp3"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc=size=720x1280:rate=30", "-t", "30",
         "-pix_fmt", "yuv420p", str(video)], capture_output=True, check=True)
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=440", "-t", "8", str(voz)],
        capture_output=True, check=True)
    final = narracao.misturar(video, voz, tmp_path / "final.mp4")
    assert abs(narracao.duracao(final) - narracao.duracao(voz)) < 2.5


def test_misturar_sem_som_do_original(tmp_path):
    import shutil

    import narracao

    if not shutil.which("ffmpeg"):
        pytest.skip("sem ffmpeg nesta máquina")
    video = tmp_path / "mudo.mp4"
    voz = tmp_path / "voz.mp3"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc=size=720x1280:rate=30", "-t", "3",
         "-pix_fmt", "yuv420p", str(video)], capture_output=True, check=True)
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=440", "-t", "2", str(voz)],
        capture_output=True, check=True)
    final = narracao.misturar(video, voz, tmp_path / "final.mp4")
    assert narracao.tem_som(final)


def test_card_do_cinema_segue_a_numeracao_da_temporada(limpo):
    asyncio.run(questao.do_dia(serie="cinema"))
    legenda = posts.listar()[0]["legenda"]
    assert "Episódio 1" in legenda and "Aranhas" in legenda

    cinema.marcar_episodio(1)
    segundo = cinema.proximo_episodio()
    assert segundo["episodio"] == 2
    assert segundo["filme"]["titulo"] == "Orquídeas"
    assert "No episódio passado" in cinema.legenda(segundo["filme"], 2, "cta", segundo["fio"])


def test_nao_sai_dois_posts_de_cinema_no_mesmo_dia(limpo, monkeypatch):
    quando = "2026-12-20T02:00:00-03:00"
    monkeypatch.setattr(questao, "quando_da_serie", lambda *a, **k: quando)
    posts.agendar("https://x.test/ja.mp4", "episódio de hoje", quando, serie="cinema")
    assert asyncio.run(questao.do_dia(serie="cinema")) is None
    assert len(posts.listar()) == 1


def test_fila_do_corte_guarda_o_episodio(limpo):
    pedido = cortes.enfileirar("cinema:x", "cinema", 45, "Orquídeas", episodio=2)
    assert pedido["episodio"] == 2


def test_corte_pronto_troca_o_card_no_mesmo_horario(limpo):
    quando = f"2026-12-21T{posts._hora_da_serie('cinema')}:00-03:00"
    card = posts.agendar(
        "https://x.test/card-orquideas.png",
        cinema.legenda(cinema.FILMES[1], 2, "cta", cinema.fio("cinema", 2)),
        quando,
        serie="cinema",
    )
    pedido = cortes.enfileirar("cinema:modulo-19-orchidas-1937-ince", "cinema", 45, "Orquídeas", episodio=2)
    cortes.concluir(pedido["id"], "https://x.test/corte-orquideas.mp4", "legenda do corte")

    resultado = asyncio.run(questao.do_dia(serie="cinema"))

    assert resultado["imagem"] == "https://x.test/corte-orquideas.mp4"
    assert len(posts.listar()) == 1
    assert posts.por_id(card["id"])["imagem"] == "https://x.test/corte-orquideas.mp4"
    assert posts.por_id(card["id"])["quando"] == quando
    assert cortes.prontos("cinema") == []

def test_legenda_do_video_tem_no_maximo_duas_linhas():
    """Legenda que cobre meia tela não deixa ver o filme."""
    import narracao

    texto = (
        "Em 1938 o caminhão do INCE parava na porta da escola. "
        "A criançada via a aranha na tela antes de ver a aranha de verdade."
    )
    ass = narracao.legendas(texto, 12.0)
    falas = [linha for linha in ass.splitlines() if linha.startswith("Dialogue:")]
    assert len(falas) >= 2
    for fala in falas:
        assert fala.count("\\N") <= 1
    assert "0:00:00.00" in falas[0]
