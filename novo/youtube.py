"""Upload direto pro YouTube: o vídeo longo não passa pelo Supabase.

O token OAuth é o mesmo do bot — mora no cofre (docs/youtube-token.json)
e este módulo lê e renova por aqui, com YOUTUBE_CLIENT_ID/SECRET no
.env do motor. Upload retomável em blocos: filme de 5 min passa de
100 MB e um POST único morreria no meio.
"""
import json
import mimetypes
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import cofre

TOKEN_URL = "https://oauth2.googleapis.com/token"
UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos"
THUMB_URL = "https://www.googleapis.com/upload/youtube/v3/thumbnails/set"
COFRE, OBJETO = "docs", "youtube-token.json"
BLOCO = 8 * 1024 * 1024


def _client_id() -> str:
    return (os.environ.get("YOUTUBE_CLIENT_ID") or "").strip()


def _client_secret() -> str:
    return (os.environ.get("YOUTUBE_CLIENT_SECRET") or "").strip()


def configurado() -> bool:
    dados = _tokens()
    return bool(dados.get("refresh_token")
                and _client_id() and _client_secret())


def _tokens() -> dict:
    dados = cofre.ler(COFRE, OBJETO, dict, padrao={})
    return dados if isinstance(dados, dict) else {}


def _access_token() -> str:
    """Access token válido; renova com o refresh quando vence."""
    dados = _tokens()
    if not dados.get("refresh_token"):
        raise RuntimeError("youtube: sem autorização do dono "
                           "(faça /youtube/auth no bot primeiro)")
    if dados.get("access_token") and \
            float(dados.get("expira_em") or 0) > time.time() + 60:
        return dados["access_token"]
    corpo = urllib.parse.urlencode({
        "refresh_token": dados["refresh_token"],
        "client_id": _client_id(),
        "client_secret": _client_secret(),
        "grant_type": "refresh_token",
    }).encode()
    req = urllib.request.Request(TOKEN_URL, data=corpo, method="POST",
                                 headers={"Content-Type":
                                          "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=30) as r:
        novo = json.loads(r.read().decode() or "{}")
    if not novo.get("access_token"):
        raise RuntimeError("youtube: refresh recusado "
                           f"({novo.get('error') or 'sem token'})")
    dados.update({
        "access_token": novo["access_token"],
        "expira_em": time.time() + float(novo.get("expires_in") or 3600),
    })
    cofre.gravar(COFRE, OBJETO, dados)
    return dados["access_token"]


def _sessao_resumivel(token: str, caminho: Path, metadados: dict) -> str:
    """Abre a sessão retomável e devolve a URI de upload."""
    corpo = json.dumps(metadados).encode()
    req = urllib.request.Request(
        f"{UPLOAD_URL}?uploadType=resumable&part=snippet,status",
        data=corpo, method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json; charset=UTF-8",
            "X-Upload-Content-Type": "video/mp4",
            "X-Upload-Content-Length": str(caminho.stat().st_size),
        })
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.headers.get("Location") or ""
    except urllib.error.HTTPError as exc:
        detalhe = exc.read().decode("utf-8", "replace")[:400]
        raise RuntimeError(f"youtube sessão HTTP {exc.code}: {detalhe}")


def _retomar_em(uri: str, token: str, tamanho: int):
    """Pergunta ao YouTube até onde ele recebeu: (próximo byte, final).

    `final` vem preenchido quando o servidor já tem o arquivo inteiro —
    o PUT anterior chegou e só a resposta se perdeu.
    """
    req = urllib.request.Request(
        uri, data=b"", method="PUT",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Length": "0",
            "Content-Range": f"bytes */{tamanho}",
        })
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return tamanho, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as exc:
        if exc.code == 308:
            faixa = (exc.headers.get("Range") or "").strip()
            if faixa.startswith("bytes=0-"):
                return int(faixa.split("-")[-1]) + 1, None
            return 0, None
        raise


def _enviar_blocos(uri: str, caminho: Path, token: str,
                   quedas: int = 5) -> dict:
    """PUT em blocos de 8 MB com Content-Range; o último devolve o vídeo.

    Conexão que cai no meio do bloco não perde o upload: pergunta ao
    servidor quanto ele já tem e continua dali (broken pipe era o que
    derrubava o envio do reel inteiro).
    """
    tamanho = caminho.stat().st_size
    with caminho.open("rb") as f:
        inicio = 0
        falhas = 0
        while inicio < tamanho:
            bloco = f.read(BLOCO)
            fim = inicio + len(bloco) - 1
            req = urllib.request.Request(
                uri, data=bloco, method="PUT",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "video/mp4",
                    "Content-Length": str(len(bloco)),
                    "Content-Range": f"bytes {inicio}-{fim}/{tamanho}",
                })
            try:
                with urllib.request.urlopen(req, timeout=600) as r:
                    if fim == tamanho - 1:
                        return json.loads(r.read().decode() or "{}")
                    inicio = fim + 1
                    falhas = 0
            except urllib.error.HTTPError as exc:
                if exc.code in (308,):
                    # Processando: o Range da resposta diz onde retomar.
                    faixa = (exc.headers.get("Range") or "").strip()
                    if faixa.startswith("bytes=0-"):
                        inicio = int(faixa.split("-")[-1]) + 1
                        f.seek(inicio)
                        continue
                    f.seek(0)
                    inicio = 0
                    continue
                detalhe = exc.read().decode("utf-8", "replace")[:400]
                raise RuntimeError(f"youtube upload HTTP {exc.code}: {detalhe}")
            except Exception as exc:
                falhas += 1
                if falhas > quedas:
                    raise RuntimeError(
                        f"youtube upload caiu {falhas}x no mesmo envio: {exc}")
                time.sleep(min(2 ** falhas, 20))
                inicio, pronto = _retomar_em(uri, token, tamanho)
                if pronto is not None:
                    return pronto
                f.seek(inicio)
    raise RuntimeError("youtube upload: arquivo vazio")


def _thumb(video_id: str, capa: Path, token: str) -> None:
    """Capa própria no vídeo. Falha aqui não derruba a publicação."""
    dados = capa.read_bytes()
    tipo = mimetypes.guess_type(str(capa))[0] or "image/jpeg"
    req = urllib.request.Request(
        f"{THUMB_URL}?videoId={video_id}&uploadType=media",
        data=dados, method="POST",
        headers={"Authorization": f"Bearer {token}",
                 "Content-Type": tipo})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            r.read()
    except Exception as exc:
        print(f"[youtube] capa não subiu em {video_id}: {exc}", flush=True)


def publicar(caminho, titulo: str, descricao: str, capa=None) -> dict:
    """Sobe o mp4 do disco pro canal e devolve {url, id} do YouTube."""
    caminho = Path(caminho)
    if not caminho.exists():
        raise RuntimeError(f"youtube: arquivo não existe: {caminho}")
    token = _access_token()
    metadados = {
        "snippet": {
            "title": (titulo or "Pracinha")[:100],
            "description": (descricao or "")[:5000],
            "categoryId": "27",  # Educação
            "defaultLanguage": "pt-BR",
        },
        "status": {
            "privacyStatus": "public",
            "selfDeclaredMadeForKids": False,
        },
    }
    uri = _sessao_resumivel(token, caminho, metadados)
    if not uri:
        raise RuntimeError("youtube: sessão retomável sem Location")
    dados = _enviar_blocos(uri, caminho, token)
    vid = dados.get("id")
    if not vid:
        raise RuntimeError(f"youtube upload sem id: {str(dados)[:300]}")
    if capa:
        try:
            _thumb(vid, Path(capa), token)
        except Exception as exc:
            print(f"[youtube] capa falhou: {exc}", flush=True)
    return {"id": vid,
            "url": f"https://www.youtube.com/watch?v={vid}"}
