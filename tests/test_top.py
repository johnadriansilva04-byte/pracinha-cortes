"""O top: abre a temporada com o mecanismo e fecha ligando ao caso."""

import io

import pytest
from PIL import Image

import posts
import top


def test_o_top_sai_como_imagem_vertical():
    dados = top.gerar("eugenia")
    imagem = Image.open(io.BytesIO(dados))
    assert imagem.size == (1080, 1920)
    assert len(dados) > 40_000


def test_o_top_tem_cinco_linhas_presas_em_documento():
    plano = top.TOPS["eugenia"]
    assert len(plano["itens"]) == 5
    assert "Confere no processo inteiro" in plano["fecho"]


def test_a_legenda_comeca_na_eugenia_e_termina_no_caso():
    texto = top.legenda("eugenia")
    assert texto.startswith("Eugenia não é só ideia")
    assert "doi.org/10.5281/zenodo.24755871" in texto


def test_o_horario_do_top_e_duas_e_meia():
    assert top.HORA_DO_TOP == "02:30"
    assert top.proximo("eugenia").endswith("02:30:00-03:00")


def test_top_nao_entra_duas_vezes(tmp_path, monkeypatch):
    monkeypatch.setattr(posts, "ARQUIVO", tmp_path / "posts.jsonl")
    monkeypatch.setattr(posts, "PUBLICADOS", tmp_path / "publicados.jsonl")
    monkeypatch.setenv("SUPABASE_URL", "")
    monkeypatch.setenv("SUPABASE_KEY", "")
    monkeypatch.setattr(top.questao, "_subir", lambda dados, *a: "https://x.test/top.jpg")
    primeiro = top.agendar("eugenia")
    segundo = top.agendar("eugenia")
    assert primeiro is not None
    assert segundo is None
    assert len(posts.listar()) == 1
