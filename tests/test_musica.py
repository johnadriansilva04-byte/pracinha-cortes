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
