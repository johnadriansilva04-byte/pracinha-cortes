"""Acervo do autor: os vídeos que ele mesmo grava.

Pasta separada do que o sistema coleta. Cada vídeo vai para o bucket `autor` e
ganha uma linha na tabela, com título, descrição, tags e transcrição — o que os
agentes leem depois para contextualizar.

Do terminal:  python3 -c "import autor; autor.enviar('video.mp4', 'meu dia')"
"""

import json
import mimetypes
import os
import uuid
from datetime import datetime
from pathlib import Path

import httpx

COFRE = "autor"
TABELA = "pracinha_videos_autor"
ARQUIVO = "videos_autor.jsonl"
EXTENSOES = (".mp4", ".mov", ".m4v", ".webm", ".mkv", ".mp3", ".m4a", ".wav")


def _cfg() -> tuple[str, str]:
    url = (os.environ.get("SUPABASE_URL") or "").strip().rstrip("/")
    chave = (os.environ.get("SUPABASE_KEY") or "").strip()
    return url, chave


def _cab(chave: str, escrita: bool = False) -> dict:
    cabecalho = {"apikey": chave, "Authorization": f"Bearer {chave}"}
    if escrita:
        cabecalho.update({"Content-Type": "application/json", "Prefer": "return=representation"})
    return cabecalho


def _tags(tags) -> list[str]:
    if isinstance(tags, str):
        return [t.strip() for t in tags.split(",") if t.strip()]
    return [str(t).strip() for t in (tags or []) if str(t).strip()]


def enviar(caminho: str, titulo: str = "", descricao: str = "", tags=None,
           gravado_em: str = "", duracao: str = "", transcricao: str = "") -> dict:
    """Sobe um arquivo do autor para o bucket `autor` e registra na tabela."""
    arquivo = Path(caminho)
    if not arquivo.exists():
        raise FileNotFoundError(f"não achei o arquivo: {caminho}")
    if arquivo.suffix.lower() not in EXTENSOES:
        raise ValueError(f"extensão não aceita: {arquivo.suffix}")
    tipo = mimetypes.guess_type(arquivo.name)[0] or "application/octet-stream"
    nome = f"{datetime.now():%Y%m%d}-{uuid.uuid4().hex[:8]}{arquivo.suffix.lower()}"
    item = {
        "titulo": titulo or arquivo.stem,
        "descricao": descricao,
        "arquivo": nome,
        "tags": _tags(tags),
        "gravado_em": gravado_em or "",
        "duracao": duracao,
        "transcricao": transcricao,
        "criado_em": datetime.now().isoformat(timespec="seconds"),
    }
    url, chave = _cfg()
    if url and chave and arquivo.stat().st_size > 20 * 1024 * 1024:
        # arquivo grande vai em pedaços: o Render tem 512 MB e não aguenta o vídeo inteiro
        import nuvem

        item["url"] = nuvem.subir_grande(arquivo, COFRE, nome)
        _registrar(item)
        return item
    if url and chave:
        conteudo = arquivo.read_bytes()
        subida = httpx.post(
            f"{url}/storage/v1/object/{COFRE}/{nome}",
            headers={"apikey": chave, "Authorization": f"Bearer {chave}",
                     "Content-Type": tipo, "x-upsert": "true"},
            content=conteudo,
            timeout=180,
        )
        if subida.status_code >= 300:
            raise RuntimeError(f"storage recusou: {subida.status_code} {subida.text[:200]}")
        item["url"] = f"{url}/storage/v1/object/{COFRE}/{nome}"
        registrado = _registrar(item)
        if registrado:
            return registrado
    try:
        with open(ARQUIVO, "a", encoding="utf-8") as lista:
            lista.write(json.dumps(item, ensure_ascii=False) + "\n")
    except Exception:
        pass
    return item


def _registrar(item: dict) -> dict | None:
    """Guarda a linha na tabela; devolve o que o Supabase confirmou."""
    url, chave = _cfg()
    if not (url and chave):
        return None
    linha = httpx.post(
        f"{url}/rest/v1/{TABELA}", headers=_cab(chave, escrita=True), json=item, timeout=30
    )
    if linha.status_code < 300:
        dados = linha.json()
        return dados[0] if isinstance(dados, list) and dados else item
    return None


def listar(limite: int = 50) -> list[dict]:
    url, chave = _cfg()
    if url and chave:
        try:
            resposta = httpx.get(
                f"{url}/rest/v1/{TABELA}",
                headers=_cab(chave),
                params={"select": "*", "order": "criado_em.desc", "limit": str(limite)},
                timeout=20,
            )
            if resposta.status_code < 300:
                dados = resposta.json()
                if isinstance(dados, list):
                    return dados
        except Exception:
            pass
    itens = []
    try:
        with open(ARQUIVO, encoding="utf-8") as lista:
            for linha in lista:
                linha = linha.strip()
                if linha:
                    itens.append(json.loads(linha))
    except Exception:
        return []
    return list(reversed(itens))[:limite]


def buscar(termo: str, limite: int = 5) -> list[dict]:
    alvo = (termo or "").strip().lower()
    if not alvo:
        return []
    achados = []
    for item in listar(200):
        texto = " ".join(
            [item.get("titulo") or "", item.get("descricao") or "", " ".join(item.get("tags") or []),
             item.get("transcricao") or ""]
        ).lower()
        if alvo in texto:
            achados.append(item)
        if len(achados) >= limite:
            break
    return achados


def contexto(termo: str = "", limite: int = 5) -> str:
    """Bloco para o prompt: o que o autor gravou, sem inventar o conteúdo."""
    itens = buscar(termo, limite) if termo else listar(limite)
    if not itens:
        return ""
    linhas = []
    for item in itens:
        marcas = ", ".join(item.get("tags") or [])
        linhas.append(
            f"- {item.get('titulo')} ({item.get('gravado_em') or item.get('criado_em', '')[:10]})"
            + (f" · {item['descricao']}" if item.get("descricao") else "")
            + (f" · tags: {marcas}" if marcas else "")
        )
    return "VÍDEOS GRAVADOS PELO PRÓPRIO AUTOR (acervo dele; cite o título):\n" + "\n".join(linhas)


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print(__doc__)
        raise SystemExit(1)
    enviado = enviar(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "", sys.argv[3] if len(sys.argv) > 3 else "")
    print(json.dumps({k: enviado.get(k) for k in ("titulo", "arquivo", "url")}, ensure_ascii=False, indent=2))
