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
