"""Lei do dono: tempo em toda requisição, estourou pula pra próxima."""


def test_cofre_nao_engole_erro_calado(capsys, monkeypatch):
    import cofre

    monkeypatch.setenv("SUPABASE_URL", "https://exemplo.invalid")
    monkeypatch.setenv("SUPABASE_KEY", "chave-de-teste")

    def explodir(*a, **k):
        raise TimeoutError("pendurou")

    monkeypatch.setattr(cofre.httpx, "get", explodir)
    assert cofre.ler("docs", "fila.json") == {}
    assert "[cofre]" in capsys.readouterr().out
