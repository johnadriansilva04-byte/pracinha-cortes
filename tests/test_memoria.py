"""Vídeo de memória: a foto do pai, quatro falas e o áudio do autor."""

from io import BytesIO

import pytest
from PIL import Image

import memoria


@pytest.fixture
def foto(tmp_path):
    caminho = tmp_path / "pai.jpg"
    Image.new("RGB", (900, 1200), "#3a3028").save(caminho)
    return caminho


def test_roteiro_fala_do_pai_e_do_documento():
    texto = " ".join(fala for _, fala in memoria.ROTEIRO_PADRAO).lower()
    assert "14 de maio" in texto
    assert "sem o que comer" in texto
    assert "sem documento civil" in texto


def test_cena_com_foto_vira_png_no_tamanho_do_reel(foto):
    dados = memoria.cena_com_foto(foto, "Memória", "Dia 16. No dia 14 de maio eu saí por aí.", "Pracinha")
    assert dados.startswith(b"\x89PNG")
    assert Image.open(BytesIO(dados)).size == (memoria.LARGURA, memoria.ALTURA)


def test_foto_inexistente_avisa(tmp_path):
    with pytest.raises(FileNotFoundError):
        memoria.montar_memoria(tmp_path / "nao-existe.jpg", tmp_path / "saida.mp4")


def test_audio_fica_como_referencia(monkeypatch, tmp_path):
    import audios

    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_KEY", raising=False)
    monkeypatch.setattr(audios, "ARQUIVO", str(tmp_path / "audios.jsonl"))
    item = memoria.salvar_referencia_do_audio("https://instagram.com/reels/audio/1")
    assert item["usar_em"] == "memoria"
    assert "pai" in item["tags"]
