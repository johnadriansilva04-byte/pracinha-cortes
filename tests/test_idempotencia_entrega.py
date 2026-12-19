"""Lei 1 na entrega: retry após timeout cai no mesmo endereço."""

import entrega


class _Resp:
    status_code = 200
    text = ""


def _subir(monkeypatch, dados):
    urls = []
    monkeypatch.setenv("SUPABASE_URL", "https://x.test")
    monkeypatch.setenv("SUPABASE_KEY", "chave-teste")
    monkeypatch.setattr(entrega.httpx, "post", lambda url, **k: urls.append(url) or _Resp())
    return entrega.subir(dados), urls


def test_retry_mesmo_endereco(monkeypatch):
    a, _ = _subir(monkeypatch, b"video-pronto")
    b, _ = _subir(monkeypatch, b"video-pronto")
    assert a == b


def test_video_diferente_endereco_diferente(monkeypatch):
    a, _ = _subir(monkeypatch, b"video-um")
    b, _ = _subir(monkeypatch, b"video-dois")
    assert a != b
