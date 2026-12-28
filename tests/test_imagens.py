"""Imagem gerada: o assunto do vídeo manda, e nada de letra no quadro."""
from novo import imagens


def test_assunto_vem_primeiro_e_estilo_fecha():
    pedido = imagens.montar_prompt("campo aberto", assunto="desmatamento na Amazônia")

    assert pedido.startswith("desmatamento na Amazônia")
    assert "campo aberto" in pedido
    assert "sem fórmula" in pedido and "sem gráfico" in pedido


def test_cena_entra_sem_repetir_o_assunto():
    pedido = imagens.montar_prompt("avião no céu", assunto="avião",
                                   cena="avião")

    assert pedido.count("avião") == 2  # assunto + prompt, cena repetida sai


def test_prompt_vazio_sem_assunto_e_erro():
    assert imagens.montar_prompt("   ") == ""


def test_gerar_recusa_prompt_vazio(tmp_path):
    class Cfg:
        data_dir = tmp_path
        cofre_ligado = False

    try:
        imagens.gerar("", Cfg())
    except RuntimeError as exc:
        assert "vazio" in str(exc)
    else:
        raise AssertionError("deveria reprovar prompt vazio")


def test_corta_faixa_da_marca_pollinations(tmp_path):
    import subprocess
    arquivo = tmp_path / "cena.jpg"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                    "-i", "color=blue:s=200x400:d=0.1", "-frames:v", "1",
                    str(arquivo)], check=True)
    imagens._cortar_faixa_da_marca(arquivo)
    saida = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=height",
         "-of", "csv=p=0", str(arquivo)],
        capture_output=True, text=True, check=True).stdout.strip()
    assert saida == "360"
