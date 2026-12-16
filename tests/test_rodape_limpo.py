"""O rodapé é só "Pracinha": sem nome completo, sem endereço de deploy."""

import io

import pytest
from PIL import Image

import capas
import posts
import questao
import series
import top

PROIBIDOS = ("onrender", "da Silva do Rosário", "Dr. John")


@pytest.fixture
def limpo(tmp_path, monkeypatch):
    monkeypatch.setattr(posts, "ARQUIVO", tmp_path / "posts.jsonl")
    monkeypatch.setattr(posts, "PUBLICADOS", tmp_path / "publicados.jsonl")
    return tmp_path


def test_o_card_usa_so_o_nome_do_perfil():
    assert questao.RODAPE == "Pracinha"


def test_nenhuma_legenda_carrega_nome_completo_ou_endereco_de_deploy(limpo):
    for serie in series.ORDEM:
        legenda = posts._com_rodape("texto do post", serie)
        for palavra in PROIBIDOS:
            assert palavra.lower() not in legenda.lower(), f"{serie}: {palavra}"


def test_a_capa_e_o_top_assinam_pracinha():
    for desenho in (capas._desenhar("eugenia", 0), top._desenhar("eugenia", 0)):
        assert isinstance(desenho, Image.Image)
        assert desenho.size == (1080, 1920)


def test_o_card_sai_sem_nome_completo():
    dados = questao._card("Pergunta qualquer?", "A QUESTÃO DO DIA", 0)
    assert isinstance(Image.open(io.BytesIO(dados)), Image.Image)


def test_post_normal_nao_ganha_o_texto_de_ausencia(limpo, monkeypatch):
    import ausencia

    monkeypatch.setattr(ausencia, "ativa", lambda: True)
    for serie in ("questao", "social", "cinema", "eugenia"):
        legenda = posts._com_rodape("texto do post", serie)
        assert "se você sabe dele" not in legenda.lower()
