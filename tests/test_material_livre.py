"""Fontes livres novas: Commons e NASA sem chave, falha isolada."""

import material_livre


def test_buscar_isola_falha_de_fonte(monkeypatch):
    monkeypatch.setattr(material_livre, "buscar_commons", lambda t: (_ for _ in ()).throw(RuntimeError("fora")))
    monkeypatch.setattr(material_livre, "buscar_nasa", lambda t: [{"titulo": "Lua", "url": "https://x/y", "fonte": "NASA"}])
    achados = material_livre.buscar("lua")
    assert achados and achados[0]["fonte"] == "NASA"


def test_fallback_rapido_nao_espera_segunda_fonte(monkeypatch):
    chamadas = []
    monkeypatch.setattr(material_livre, "buscar_commons",
                        lambda t: chamadas.append("commons") or [{"url": "https://x/1"}])
    monkeypatch.setattr(material_livre, "buscar_nasa",
                        lambda t: chamadas.append("nasa") or [{"url": "https://x/2"}])
    assert material_livre.buscar("lua")[0]["url"] == "https://x/1"
    assert chamadas == ["commons"]  # rendeu: não soma a espera da reserva


def test_fallback_rapido_cai_pra_reserva_se_vazia(monkeypatch):
    monkeypatch.setattr(material_livre, "buscar_fotos_commons", lambda t: [])
    monkeypatch.setattr(material_livre, "buscar_fotos_openverse",
                        lambda t: [{"url": "https://x/foto.jpg"}])
    assert material_livre.buscar_fotos("rio")[0]["url"] == "https://x/foto.jpg"


def test_timeout_curto_e_user_agent_identificavel(monkeypatch):
    visto = {}

    class Resposta:
        def raise_for_status(self): pass
        def json(self): return {"query": {"pages": {}}}

    def get(url, **kw):
        visto.update(kw)
        return Resposta()

    monkeypatch.setattr(material_livre.httpx, "get", get)
    material_livre.buscar_commons("lua")
    assert visto["timeout"] <= 10
    assert "pracinha.online" in visto["headers"]["User-Agent"]


def test_coleta_tematica_nao_soma_espera_das_fontes(monkeypatch):
    import coleta
    import material_livre as ml

    chamadas = []
    monkeypatch.setattr(ml, "buscar_archive",
                        lambda t: chamadas.append("archive") or [{"id": "a", "titulo": "Rio"}])
    monkeypatch.setattr(ml, "buscar_commons",
                        lambda t: chamadas.append("commons") or [{"url": "https://x/1"}])
    coleta._CACHE_BUSCA.clear()
    assert coleta._buscar_tematico("rio-teste")[0]["id"] == "a"
    assert chamadas == ["archive"]


def test_foto_em_movimento_timeout_curto_com_user_agent(monkeypatch, tmp_path):
    import coleta

    visto = {}

    class Resposta:
        status_code = 403
        content = b"<html>robot policy</html>"
        headers = {"content-type": "text/html"}

    def get(url, **kw):
        visto.update(kw)
        return Resposta()

    import httpx
    monkeypatch.setattr(httpx, "get", get)
    assert coleta.foto_em_movimento("https://x/foto.jpg", tmp_path, 0, 5) is None
    assert visto["timeout"] <= 20
    assert "pracinha.online" in visto["headers"]["User-Agent"]
