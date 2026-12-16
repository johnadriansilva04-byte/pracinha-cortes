from test_automacao import client  # noqa: F401  (fixture compartilhada)


def _fila():
    return [
        {
            "pessoa": "a855200574f1",
            "contato": "999",
            "plataforma": "instagram",
            "texto": "quero falar com o Dr. John",
            "quando": "2026-12-15T12:00:00-03:00",
            "posicao": 1,
        }
    ]


def test_aba_me_responder_mostra_a_fila(client, monkeypatch):
    import painel as painel_mod

    async def fila():
        return _fila()

    monkeypatch.setattr(painel_mod, "fila_de_gente", fila)

    html = client.get("/painel?chave=tok").text
    assert 'data-aba="chamados"' in html
    assert "Me responder" in html

    dados = client.get("/painel/dados?chave=tok&tipo=chamados").json()
    assert dados["abertos"] == 1
    assert dados["chamados"][0]["contato"] == "999"


def test_respondi_marca_o_lead_como_atendido(client, monkeypatch):
    import vendas

    registros = []
    monkeypatch.setattr(vendas, "registrar_lead", lambda *a, **k: registros.append(a))

    resposta = client.post("/painel/chamado?chave=tok", json={"contato": "999", "plataforma": "instagram"})
    assert resposta.json()["ok"] is True
    assert registros == [("instagram", "999", "", "atendido")]


def test_respondi_sem_contato_nao_grava(client, monkeypatch):
    import vendas

    registros = []
    monkeypatch.setattr(vendas, "registrar_lead", lambda *a, **k: registros.append(a))

    resposta = client.post("/painel/chamado?chave=tok", json={"contato": ""})
    assert resposta.json()["ok"] is False
    assert registros == []


def test_aba_exige_chave(client):
    assert client.post("/painel/chamado", json={"contato": "999"}).status_code == 403
