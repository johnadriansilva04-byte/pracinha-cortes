"""Upload do motor: conexão que cai no meio do bloco retoma do ponto."""
import email.message
import io
import json
import urllib.error

from novo import youtube


class Resposta:
    def __init__(self, corpo=b""):
        self.corpo = corpo

    def read(self, *a):
        return self.corpo

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _erro_308(range_):
    cabecalhos = email.message.Message()
    if range_:
        cabecalhos["Range"] = range_
    return urllib.error.HTTPError("https://upload", 308, "resume", cabecalhos,
                                  io.BytesIO(b""))


def _faixa(req):
    return next((v for k, v in req.headers.items()
                 if k.lower() == "content-range"), "")


def test_queda_no_meio_retoma_do_arquivo(tmp_path, monkeypatch):
    video = tmp_path / "video.mp4"
    video.write_bytes(b"x" * (2 * youtube.BLOCO + 100))
    enviados = []

    def falso_urlopen(req, timeout=None):
        faixa = _faixa(req)
        if not req.data:
            raise _erro_308(f"bytes=0-{youtube.BLOCO - 1}")
        if faixa.startswith(f"bytes {youtube.BLOCO}-") and len(enviados) == 1:
            enviados.append("queda")
            raise ConnectionResetError("Broken pipe")
        enviados.append(faixa)
        if int(faixa.split("-")[-1].split("/")[0]) == video.stat().st_size - 1:
            return Resposta(json.dumps({"id": "abc"}).encode())
        return Resposta(b"")

    monkeypatch.setattr(youtube.urllib.request, "urlopen", falso_urlopen)
    monkeypatch.setattr(youtube.time, "sleep", lambda s: None)

    assert youtube._enviar_blocos("https://upload", video, "token") == {
        "id": "abc"}
    assert enviados[1] == "queda"
    # Reenviou exatamente o bloco que caiu, do mesmo byte.
    assert enviados[2].startswith(f"bytes {youtube.BLOCO}-")
    assert enviados[3].split("-")[-1].split("/")[0] == \
        str(video.stat().st_size - 1)


def test_servidor_que_ja_tem_tudo_devolve_o_video(tmp_path, monkeypatch):
    video = tmp_path / "video.mp4"
    video.write_bytes(b"y" * 10)
    pronto = {"id": "final"}

    def falso_urlopen(req, timeout=None):
        if not req.data:
            return Resposta(json.dumps(pronto).encode())
        raise ConnectionResetError("Broken pipe")

    monkeypatch.setattr(youtube.urllib.request, "urlopen", falso_urlopen)
    monkeypatch.setattr(youtube.time, "sleep", lambda s: None)

    assert youtube._enviar_blocos("https://upload", video, "token") == pronto
