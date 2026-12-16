"""O botão do celular: soltar e recolher os cachorros, e o painel instalável."""

import pytest
from fastapi.testclient import TestClient

import app as app_module
import emergencia
import presenca


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("META_VERIFY_TOKEN", "tok")
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_KEY", raising=False)
    monkeypatch.setattr(presenca, "ARQUIVO", str(tmp_path / "presenca.json"))
    monkeypatch.setattr(emergencia, "ARQUIVO", str(tmp_path / "emergencia.json"))
    monkeypatch.setattr(app_module, "_postar_pedido", lambda: None)
    monkeypatch.setattr(emergencia, "publicar_agora", lambda: {"post": {"id": "1"}})
    return TestClient(app_module.app)


def test_soltar_ativa_ausencia_e_emergencia(client):
    resposta = client.post("/painel/simples?chave=tok", json={"acao": "soltar"})
    assert resposta.status_code == 200
    assert resposta.json()["estado"] == "ausente"
    assert emergencia.ativo() is True
    assert presenca.estado()["estado"] == presenca.AUSENTE


def test_recolher_volta_ao_normal(client):
    client.post("/painel/simples?chave=tok", json={"acao": "soltar"})
    resposta = client.post("/painel/simples?chave=tok", json={"acao": "recolher"})
    assert resposta.json()["estado"] == "presente"
    assert emergencia.ativo() is False
    assert presenca.estado()["estado"] == presenca.PRESENTE


def test_botao_exige_chave(client):
    assert client.post("/painel/simples?chave=errada", json={"acao": "soltar"}).status_code == 403


def test_painel_e_instalavel(client):
    html = client.get("/painel?chave=tok").text
    assert 'rel="manifest"' in html
    assert "SOLTAR OS CACHORROS" in html
    manifest = client.get("/manifest.webmanifest")
    assert manifest.status_code == 200
    assert manifest.json()["display"] == "standalone"
    assert client.get("/sw.js").status_code == 200
    icone = client.get("/icone-192.png")
    assert icone.status_code == 200 and icone.headers["content-type"] == "image/png"
