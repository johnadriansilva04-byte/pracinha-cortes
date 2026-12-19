"""Pesquisador busca fontes pelo tema: filme livre, sem banido.

Licença declarada ou coleção de domínio público conhecida. Sem licença,
não entra. Banido nunca volta. Teto de tempo em tudo (Lei 1).
"""
import json
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path

BANIDOS = ("aranhas", "orchidas", "orquideas", "victoria-regia",
           "vitoria-regia", "kamayura", "flores-do-campo", "ince")
COLECOES_PD = {"prelinger", "prelingerhomemovies", "usgovfilms", "FedFlix"}
UA = {"User-Agent": "PracinhaNovo/1.0"}
# Teto do mp4: candidato acima disso é pulado pro próximo aprovado,
# nunca baixa arquivo gigante que estoura o tempo da vaga (Lei 1).
TETO_MP4_BYTES = 250_000_000


def _get_json(url, teto=30):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=teto) as r:
        return json.load(r)


def _licenca(doc):
    lic = doc.get("licenseurl") or ""
    if lic:
        return lic
    cols = doc.get("collection") or []
    if isinstance(cols, str):
        cols = [cols]
    if COLECOES_PD & set(cols):
        return "dominio_publico (colecao " + ",".join(sorted(COLECOES_PD & set(cols))) + ")"
    return ""


def buscar(roteiro, registro):
    """Candidatos pontuados pelo tema; devolve o melhor aprovado."""
    candidatos = {}
    for termo in roteiro["busca"]:
        q = urllib.parse.urlencode(
            {"q": f"{termo} AND mediatype:movies",
             "fl[]": ["identifier", "title", "licenseurl", "collection", "date"],
             "rows": 10, "output": "json"}, doseq=True)
        try:
            docs = _get_json(f"https://archive.org/advancedsearch.php?{q}")["response"]["docs"]
        except Exception as exc:
            registro.gravar("fontes", "ERRO", f"busca '{termo}': {exc}")
            continue
        for doc in docs:
            ident = doc.get("identifier", "")
            texto = (ident + " " + (doc.get("title") or "")).lower()
            if any(b in texto for b in BANIDOS):
                continue
            lic = _licenca(doc)
            if not lic:
                continue
            pontos = sum(5 for t in roteiro["termos"] if t in texto)
            if pontos <= 0:
                continue
            doc["licenca"] = lic
            doc["pontos"] = max(pontos, candidatos.get(ident, {}).get("pontos", 0))
            candidatos[ident] = doc
    ordenados = sorted(candidatos.values(), key=lambda d: -d["pontos"])
    registro.gravar("fontes", "OK", f"{len(ordenados)} candidatos com licenca")
    return ordenados


def baixar(candidato, destino_dir: Path, registro, teto=240):
    """Baixa o menor mp4 do item; prova stream com ffprobe."""
    ident = candidato["identifier"]
    meta = _get_json(f"https://archive.org/metadata/{ident}", teto=30)
    mp4s = [f for f in meta.get("files", [])
            if f["name"].lower().endswith(".mp4")
            and 100_000 < int(f.get("size") or 0) <= TETO_MP4_BYTES]
    if not mp4s:
        raise RuntimeError(
            f"{ident}: sem mp4 aproveitavel dentro do teto "
            f"de {TETO_MP4_BYTES // 1_000_000}MB")
    arquivo = min(mp4s, key=lambda f: int(f.get("size") or 0))
    destino_dir.mkdir(parents=True, exist_ok=True)
    destino = destino_dir / f"{ident}.mp4"
    if not destino.exists() or destino.stat().st_size != int(arquivo.get("size") or -1):
        url = f"https://archive.org/download/{ident}/{urllib.parse.quote(arquivo['name'])}"
        req = urllib.request.Request(url, headers=UA)
        prazo = time.monotonic() + teto
        try:
            with urllib.request.urlopen(req, timeout=teto) as r, destino.open("wb") as f:
                while True:
                    if time.monotonic() > prazo:
                        raise RuntimeError(
                            f"{ident}: download estourou o teto de {teto}s")
                    bloco = r.read(1 << 20)
                    if not bloco:
                        break
                    f.write(bloco)
        except Exception:
            destino.unlink(missing_ok=True)
            raise
    prova = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height,codec_name",
         "-show_entries", "format=duration", "-of", "json", str(destino)],
        capture_output=True, text=True, timeout=60)
    dados = json.loads(prova.stdout or "{}")
    if not dados.get("streams"):
        raise RuntimeError(f"{ident}: sem stream de video")
    registro.gravar("fontes", "OK", f"{ident} {destino.stat().st_size} bytes")
    return {
        "identificador": ident,
        "titulo": candidato.get("title"),
        "licenca": candidato["licenca"],
        "url_item": f"https://archive.org/details/{ident}",
        "arquivo": str(destino),
        "duracao_s": float(dados["format"]["duration"]),
        "pontos": candidato["pontos"],
        "aprovado": True,
    }
