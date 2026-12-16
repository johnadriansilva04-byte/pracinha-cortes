"""Áudios salvos: referência guardada e envio do id quando a API aceitar."""

import pytest

import audios


@pytest.fixture
def catalogo(monkeypatch, tmp_path):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_KEY", raising=False)
    monkeypatch.setattr(audios, "ARQUIVO", str(tmp_path / "audios.jsonl"))
    monkeypatch.delenv("USAR_AUDIO_INSTAGRAM", raising=False)
    return tmp_path


def test_salva_e_lista_audio(catalogo):
    item = audios.salvar("Áudio do documentário", "https://instagram.com/reels/audio/123", tags="pesado, épico")
    assert item["nome"] == "Áudio do documentário"
    assert item["tags"] == ["pesado", "épico"]
    assert audios.listar()[0]["link"].endswith("/audio/123")


def test_audio_sem_nome_e_recusado(catalogo):
    with pytest.raises(ValueError):
        audios.salvar("  ")


def test_sem_id_nao_vai_na_publicacao(catalogo):
    audios.salvar("Áudio bonito", "https://instagram.com/reels/audio/9")
    assert audios.config_do_post("cinema") is None


def test_com_id_e_ligado_entra_no_post(catalogo, monkeypatch):
    audios.salvar("Áudio do canal", "https://instagram.com/reels/audio/9", audio_id="987654", usar_em="cinema")
    monkeypatch.setenv("USAR_AUDIO_INSTAGRAM", "1")
    config = audios.config_do_post("cinema")
    assert config == {"audio_id": "987654", "volume": 100.0}
    assert audios.config_do_post("outra") is None


def test_contexto_avisa_que_nao_baixa(catalogo):
    audios.salvar("Áudio do canal", "link")
    texto = audios.contexto("canal")
    assert "não é baixado" in texto
    assert "Áudio do canal" in texto
