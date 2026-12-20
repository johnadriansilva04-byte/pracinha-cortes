"""Pesquisador busca fontes pelo tema: filme livre, sem banido.

Licença declarada ou coleção de domínio público conhecida. Sem licença,
não entra. Banido nunca volta. Teto de tempo em tudo (Lei 1).
"""
import json
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path

# Material gasto nomeado. "ince" generico saiu: banir o catalogo
# inteiro foi largo demais (correcao do dono 19/12); banido de
# verdade e o id no registro material-banido.json do cofre, que
# sobrevive a reset e e lido em carregar_banidos().
BANIDOS = ("aranhas", "orchidas", "orquideas", "victoria-regia",
           "vitoria-regia", "kamayura", "flores-do-campo")
COLECOES_PD = {"prelinger", "prelingerhomemovies", "usgovfilms", "FedFlix"}
UA = {"User-Agent": "PracinhaNovo/1.0"}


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


def _tema_confere(roteiro, texto):
    """Filme fora do tema reprova aqui, antes de baixar/enfileirar.

    termos_obrigatorios: pelo menos um tem que estar no titulo ou na
    descricao. termos_proibidos: nenhum pode estar. Sem os campos,
    vale o casamento de termos de sempre (pontos > 0 em buscar).
    """
    obrigatorios = [t.lower() for t in roteiro.get("termos_obrigatorios") or []]
    proibidos = [t.lower() for t in roteiro.get("termos_proibidos") or []]
    if obrigatorios and not any(t in texto for t in obrigatorios):
        return False
    return not any(t in texto for t in proibidos)


def carregar_banidos(cfg, registro):
    """Ids banidos do cofre (material-banido.json). Fail-closed:
    cofre ligado e registro ilegivel = erro alto, nao libera."""
    if not cfg.cofre_ligado:
        return []
    url = (f"{cfg.supabase_url}/storage/v1/object/docs/"
           "material-banido.json")
    req = urllib.request.Request(url, headers={
        "apikey": cfg.supabase_key,
        "Authorization": f"Bearer {cfg.supabase_key}"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            dados = json.loads(r.read().decode("utf-8"))
    except Exception as exc:
        raise RuntimeError(
            f"fontes: registro de banidos ilegivel, nao produzo "
            f"as cegas: {exc}")
    ids = [str(i).lower() for i in dados.get("ids") or [] if i]
    registro.gravar("fontes", "BANIDOS", f"{len(ids)} ids do cofre")
    return ids


def buscar(roteiro, registro, banidos_ids=()):
    """Candidatos pontuados pelo tema; fora do tema nem entra."""
    candidatos = {}
    for termo in roteiro["busca"]:
        q = urllib.parse.urlencode(
            {"q": f"{termo} AND mediatype:movies",
             "fl[]": ["identifier", "title", "description", "licenseurl", "collection", "date"],
             "rows": 10, "output": "json"}, doseq=True)
        try:
            docs = _get_json(f"https://archive.org/advancedsearch.php?{q}")["response"]["docs"]
        except Exception as exc:
            registro.gravar("fontes", "ERRO", f"busca '{termo}': {exc}")
            continue
        for doc in docs:
            ident = doc.get("identifier", "")
            texto = (ident + " " + (doc.get("title") or "") + " "
                     + str(doc.get("description") or "")).lower()
            if not _tema_confere(roteiro, texto):
                continue
            if ident.lower() in set(banidos_ids):
                continue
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


def baixar(candidato, destino_dir: Path, registro, teto=240, roteiro=None):
    """Baixa o menor mp4 do item; prova stream com ffprobe."""
    ident = candidato["identifier"]
    meta = _get_json(f"https://archive.org/metadata/{ident}", teto=30)
    if roteiro is not None:
        md = meta.get("metadata") or {}
        texto = (ident + " " + str(md.get("title") or "") + " "
                 + str(md.get("description") or "")).lower()
        if not _tema_confere(roteiro, texto):
            raise RuntimeError(
                f"{ident}: filme fora do tema (titulo/descricao nao "
                "casam com o roteiro) - reprovado antes de baixar")
    mp4s = [f for f in meta.get("files", [])
            if f["name"].lower().endswith(".mp4") and int(f.get("size") or 0) > 100_000]
    if not mp4s:
        raise RuntimeError(f"{ident}: sem mp4 aproveitavel")
    arquivo = min(mp4s, key=lambda f: int(f.get("size") or 0))
    destino_dir.mkdir(parents=True, exist_ok=True)
    destino = destino_dir / f"{ident}.mp4"
    if not destino.exists() or destino.stat().st_size != int(arquivo.get("size") or -1):
        url = f"https://archive.org/download/{ident}/{urllib.parse.quote(arquivo['name'])}"
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=teto) as r, destino.open("wb") as f:
            while True:
                bloco = r.read(1 << 20)
                if not bloco:
                    break
                f.write(bloco)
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
        "tema_aprovado": True,
        "aprovado": True,
    }
