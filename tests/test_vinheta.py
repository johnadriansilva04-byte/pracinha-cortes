"""A capa é o personagem oficial sobre a chuva de código na cor da série."""

import io

from PIL import Image

import vinheta


def test_quadro_da_capa_tem_o_personagem():
    arte = Image.open(io.BytesIO(vinheta.quadro("guerra", semente=7)))
    assert arte.size == (vinheta.LARGURA, vinheta.ALTURA)
    # azul dos olhos/sorriso e âmbar da chuva de guerra presentes na arte
    cores = arte.convert("RGB").getcolors(maxcolors=1_000_000)
    tem_azul = any(b > 180 and g > 90 and r < 90 for _, (r, g, b) in cores)
    tem_ambar = any(r > 150 and 60 < g < 170 and b < 90 for _, (r, g, b) in cores)
    assert tem_azul and tem_ambar


def _cores(serie, semente=7):
    arte = Image.open(io.BytesIO(vinheta.quadro(serie, semente=semente))).convert("RGB")
    return [cor for _, cor in arte.getcolors(maxcolors=1_000_000)]


def test_cada_serie_tem_sua_cor_de_chuva():
    # guerra âmbar/vermelho, eugenia roxo, maquinas verde-ciano:
    # a chuva muda de série pra série, o personagem azul fica
    guerra = _cores("guerra")
    assert any(r > 150 and 60 < g < 170 and b < 90 for r, g, b in guerra)
    eugenia = _cores("eugenia")
    assert any(b > 150 and r > 90 and g < 170 for r, g, b in eugenia)
    maquinas = _cores("maquinas")
    assert any(g > 180 and b > 120 and r < 90 for r, g, b in maquinas)
    for cores in (guerra, eugenia, maquinas):
        assert any(b > 180 and g > 90 and r < 90 for r, g, b in cores)  # azul da marca


def test_temas_diferentes_entre_series():
    acentos = {vinheta.tema(s)["acento"] for s in
               ("guerra", "cinema", "maquinas", "eugenia", "brasil", "questao", "replica")}
    assert len(acentos) == 7
    assert vinheta.tema("desconhecida") == vinheta.TEMA_PADRAO


def test_episodio_varia_com_a_semente():
    assert vinheta.quadro("guerra", semente=7) != vinheta.quadro("guerra", semente=8)


def test_quadro_com_fundo_do_episodio():
    fundo = Image.new("RGB", (720, 1280), (120, 90, 60))
    arte = Image.open(io.BytesIO(vinheta.quadro("cinema", semente=3, fundo=fundo)))
    assert arte.size == (vinheta.LARGURA, vinheta.ALTURA)
    cores = [cor for _, cor in arte.convert("RGB").getcolors(maxcolors=1_000_000)]
    assert any(b > 180 and g > 90 and r < 90 for r, g, b in cores)  # personagem presente


def test_maquinas_nao_vira_questao_na_capa():
    # maquinas não está no series.py do motor; a capa tem que dizer o nome dela
    import inspect
    fonte = inspect.getsource(vinheta._marca)
    assert "A VOZ DAS MÁQUINAS" in fonte


def test_assinatura_nao_atrasa_o_gancho(tmp_path):
    """Nada de capa colorida na frente: duração e áudio ficam os do conteúdo."""
    import subprocess

    import imageio_ffmpeg

    conteudo = tmp_path / "conteudo.mp4"
    subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-f", "lavfi",
         "-i", "testsrc2=size=720x1280:rate=30:duration=3",
         "-f", "lavfi", "-i", "sine=frequency=440:duration=3",
         "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
         "-shortest", str(conteudo)],
        capture_output=True, check=True, timeout=120,
    )
    destino = tmp_path / "assinado.mp4"
    vinheta.aplicar(conteudo, "guerra", destino)
    saida = subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-i", str(destino)],
        capture_output=True, text=True,
    ).stderr
    assert vinheta.DURACAO == 0.0
    assert "Duration: 00:00:03" in saida
    assert "Audio: aac" in saida
