"""O teto do dia conta o que saiu, não o que entrou na fila."""

import pytest

import autonomia
import posts


@pytest.fixture
def limpo(tmp_path, monkeypatch):
    monkeypatch.setattr(posts, "ARQUIVO", tmp_path / "posts.jsonl")
    monkeypatch.setattr(posts, "PUBLICADOS", tmp_path / "publicados.jsonl")
    monkeypatch.setattr(autonomia, "_MEMORIA", {})
    return tmp_path


def test_enfileirar_nao_gasta_o_teto(limpo):
    for indice in range(20):
        posts.agendar(f"https://x.test/{indice}.png", f"texto {indice}", "2026-12-20T09:00:00-03:00", serie="questao")

    assert autonomia.consumo()["posts"] == 0
    assert autonomia.pode("posts")


def test_publicar_gasta_o_teto(limpo):
    item = posts.agendar("https://x.test/a.png", "texto do post", "2026-12-20T09:00:00-03:00", serie="questao")
    posts.marcar_publicado(item["id"])

    assert autonomia.consumo()["posts"] == 1


def test_recontar_conserta_contador_inflado(limpo):
    autonomia.registrar("posts")
    autonomia.registrar("posts")
    autonomia.registrar("videos")
    item = posts.agendar("https://x.test/b.png", "outro texto", "2026-12-20T12:00:00-03:00", serie="questao")
    posts.marcar_publicado(item["id"])

    assert autonomia.consumo()["posts"] == 3

    autonomia.recontar()

    assert autonomia.consumo()["posts"] == 1
    assert autonomia.consumo()["videos"] == 0
