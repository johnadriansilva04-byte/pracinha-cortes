import asyncio

import conversas


def test_sem_supabase_nao_grava_nada(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_KEY", raising=False)
    assert conversas._supabase() is None
    asyncio.run(conversas.registrar("instagram", "123", "entrada", "oi"))


def test_pessoa_nao_guarda_o_id_da_conta():
    codigo = conversas.codigo("17841461368500523")
    assert "17841461368500523" not in codigo
    assert len(codigo) == 12
    assert conversas.codigo("17841461368500523") == codigo


def test_texto_vazio_e_ignorado(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://exemplo.supabase.co")
    monkeypatch.setenv("SUPABASE_KEY", "chave")
    asyncio.run(conversas.registrar("instagram", "123", "entrada", "   "))
