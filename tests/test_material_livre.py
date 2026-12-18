"""Fontes livres novas: Commons e NASA sem chave, falha isolada."""

import material_livre


def test_buscar_isola_falha_de_fonte(monkeypatch):
    monkeypatch.setattr(material_livre, "buscar_commons", lambda t: (_ for _ in ()).throw(RuntimeError("fora")))
    monkeypatch.setattr(material_livre, "buscar_nasa", lambda t: [{"titulo": "Lua", "url": "https://x/y", "fonte": "NASA"}])
    achados = material_livre.buscar("lua")
    assert achados and achados[0]["fonte"] == "NASA"
