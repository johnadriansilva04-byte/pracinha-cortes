"""Pesquisador: varre fonte pública, guarda o material e entrega o contexto do episódio.

É o batedor do Pracinha. Ele não escreve a peça: ele traz o documento, o trecho e a
fonte, para o texto do episódio nascer de material conferido, e não de memória.
"""

import json
import os
import re
import time
import unicodedata
import uuid
from pathlib import Path

import httpx

COFRE, OBJETO = "docs", "pesquisa.json"
UA = {"User-Agent": "Mozilla/5.0 (compatible; Pracinha/1.0)"}
VALIDADE = 6 * 3600
TESE = Path(__file__).with_name("dossie.md")


def _chave() -> tuple[str, str]:
    url = (os.environ.get("SUPABASE_URL") or "").strip().rstrip("/")
    chave = (os.environ.get("SUPABASE_KEY") or "").strip()
    return url, chave


def _ler() -> dict:
    url, chave = _chave()
    if not (url and chave):
        return dict(_MEMORIA)
    try:
        resposta = httpx.get(
            f"{url}/storage/v1/object/{COFRE}/{OBJETO}",
            headers={"apikey": chave, "Authorization": f"Bearer {chave}"},
            params={"t": uuid.uuid4().hex},
            timeout=15,
        )
        if resposta.status_code == 200:
            dados = resposta.json()
            return dados if isinstance(dados, dict) else {}
    except Exception:
        pass
    return dict(_MEMORIA)


def _gravar(dados: dict) -> None:
    _MEMORIA.clear()
    _MEMORIA.update(dados)
    url, chave = _chave()
    if not (url and chave):
        return
    try:
        httpx.post(
            f"{url}/storage/v1/object/{COFRE}/{OBJETO}",
            headers={
                "apikey": chave,
                "Authorization": f"Bearer {chave}",
                "Content-Type": "application/json",
                "x-upsert": "true",
            },
            content=json.dumps(dados, ensure_ascii=False).encode(),
            timeout=15,
        )
    except Exception:
        pass


_MEMORIA: dict = {}


def _limpo(texto: str) -> str:
    return re.sub(r"\s+", " ", texto or "").strip()


def _slug(tema: str) -> str:
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFD", tema.lower()) if unicodedata.category(c) != "Mn"
    )
    return re.sub(r"[^a-z0-9]+", "-", sem_acento).strip("-")[:80]


def _wikitexto(termo: str) -> str:
    """Resumo enciclopédico do assunto, em português, sem inventar."""
    try:
        resposta = httpx.get(
            "https://pt.wikipedia.org/api/rest_v1/page/summary/" + termo.replace(" ", "_"),
            headers=UA,
            timeout=15,
            follow_redirects=True,
        )
        if resposta.status_code == 200:
            return _limpo(resposta.json().get("extract") or "")[:600]
    except Exception:
        pass
    return ""


def _acervo(termo: str) -> list[dict]:
    """Documento de arquivo sobre o tema: filme, jornal e áudio de domínio público."""
    try:
        resposta = httpx.get(
            "https://archive.org/advancedsearch.php",
            params={
                "q": f"{termo} AND mediatype:(movies OR texts)",
                "fl[]": ["identifier", "title", "year"],
                "rows": 3,
                "output": "json",
            },
            headers=UA,
            timeout=20,
        )
        docs = (resposta.json().get("response") or {}).get("docs") or []
    except Exception:
        return []
    return [
        {
            "fonte": "archive.org",
            "titulo": _limpo(str(d.get("title") or d.get("identifier"))),
            "trecho": f"documento de {d.get('year') or 'data não informada'} no acervo",
            "link": f"https://archive.org/details/{d.get('identifier')}",
        }
        for d in docs
    ]


def _noticias(termo: str) -> list[dict]:
    from questao import _noticias as manchetes

    palavras = [p for p in _slug(termo).split("-") if len(p) > 3]
    achados = []
    for noticia in manchetes():
        assunto = f"{noticia['titulo']} {noticia['resumo']}".lower()
        if any(p in assunto for p in palavras):
            achados.append(
                {"fonte": noticia["fonte"], "titulo": noticia["titulo"], "trecho": noticia["resumo"][:220], "link": noticia["link"]}
            )
        if len(achados) >= 3:
            break
    return achados


def fontes(tema: str) -> list[dict]:
    """Material bruto sobre o tema: enciclopédia, acervo e manchete do dia."""
    tema = _limpo(tema)
    if not tema:
        return []
    itens: list[dict] = []
    resumo = _wikitexto(tema) or _wikitexto(" ".join(tema.split()[:2])) or _wikitexto(tema.split()[0])
    if resumo:
        itens.append({"fonte": "wikipedia", "titulo": tema, "trecho": resumo, "link": ""})
    itens += _acervo(tema)
    itens += _noticias(tema)[:2]
    return itens


def _obra(tema: str) -> str:
    """Os artigos do autor entram primeiro: a investigação parte da obra dele."""
    try:
        import artigos

        return artigos.contexto(tema)
    except Exception as exc:
        print(f"[pesquisador] obra do autor indisponivel: {exc}", flush=True)
        return ""


def _contra(tema: str) -> list[dict]:
    """Procura de propósito o que contradiz a tese: crítica, revisão, estudo contrário."""
    achados = []
    for consulta in (f"Críticas a {tema}", f"Controvérsias sobre {tema}"):
        try:
            trecho = _wikitexto(consulta)
        except Exception:
            trecho = ""
        if trecho:
            achados.append({"fonte": "Wikipédia (crítica)", "trecho": trecho[:400]})
        if len(achados) >= 2:
            break
    return achados


def contexto(tema: str, validade: int = VALIDADE) -> str:
    """Bloco de contexto pronto para entrar no pedido do modelo. Fica em cache."""
    chave = _slug(tema)
    if not chave:
        return ""
    dados = _ler()
    guardado = (dados.get("contextos") or {}).get(chave) or {}
    if guardado.get("texto") and time.time() - float(guardado.get("quando") or 0) < validade:
        return guardado["texto"]
    obra = _obra(tema)
    itens = fontes(tema)
    if not itens and not obra:
        return ""
    linhas = [f"- [{i['fonte']}] {i['titulo']}: {i['trecho']}" for i in itens[:5]]
    contra = _contra(tema)
    texto = "MATERIAL PESQUISADO (use só o que estiver aqui e não invente número):\n" + "\n".join(linhas)
    if obra:
        texto = f"{obra}\n\n{texto}"
    if contra:
        texto += "\n\nO QUE DIZEM CONTRA (leia antes de defender a tese):\n" + "\n".join(
            f"- [{c['fonte']}] {c['trecho']}" for c in contra
        )
    contextos = dict(dados.get("contextos") or {})
    contextos[chave] = {"texto": texto, "quando": time.time()}
    dados["contextos"] = dict(list(contextos.items())[-80:])
    _gravar(dados)
    return texto


def ultimos(quantos: int = 5) -> list[dict]:
    """Dossiês já guardados, do mais novo para o mais velho."""
    dossies = (_ler().get("dossies") or {}).values()
    return sorted(dossies, key=lambda d: -float(d.get("quando") or 0))[:quantos]


async def dossie(tema: str) -> dict:
    """Dossiê escrito na voz do Pracinha: o fato, a fonte e a tese que ele defende."""
    import brain

    cliente = brain._client()
    if cliente is None:
        raise RuntimeError("sem modelo configurado (CF_API_TOKEN ou MODEL_API_KEY)")
    modelo, nome = cliente
    tese = TESE.read_text(encoding="utf-8").strip() if TESE.exists() else ""
    pedido = (
        f"Tema do episódio: {tema}\n\n"
        f"{contexto(tema)}\n\n"
        "Monte o dossiê do episódio em JSON, sem comentário:\n"
        '{"resumo": "três frases situando o assunto", '
        '"fatos": [{"fato": "...", "fonte": "..."}], '
        '"tese": "o que isso prova sobre a tese do Pracinha", '
        '"contra": [{"argumento": "...", "fonte": "..."}], '
        '"veredito": "sustenta, enfraquece ou derruba a tese, em uma frase", '
        '"ganchos": ["três aberturas curtas para vídeo"]}'
    )
    resposta = await modelo.chat.completions.create(
        model=nome,
        temperature=0.6,
        max_tokens=900,
        messages=[
            {
                "role": "system",
                "content": (
                    "Você é o pesquisador do Pracinha, veterano da FEB e batedor cientista. "
                    "Defende a tese do dossiê abaixo com documento, nunca com opinião solta. "
                    "A tese vem dos artigos do próprio autor (bloco OBRA DO AUTOR); "
                    "não troque a tese dele por outra. "
                    "Antes de defender, procure o que contradiz: preencha \"contra\" com os "
                    "argumentos contrários e o \"veredito\". Se a evidência derrubar a tese, "
                    "diga que derrubou. "
                    "Português do Brasil, direto, sem sensacionalismo e sem inventar dado.\n\n" + tese
                ),
            },
            {"role": "user", "content": pedido},
        ],
    )
    bruto = resposta.choices[0].message.content or ""
    try:
        dados = json.loads(bruto[bruto.index("{") : bruto.rindex("}") + 1])
    except Exception:
        dados = {"resumo": _limpo(bruto)[:600], "fatos": [], "tese": "", "contra": [], "veredito": "", "ganchos": []}
    dados["tema"] = tema
    guardados = _ler()
    dossies = dict(guardados.get("dossies") or {})
    dossies[_slug(tema)] = {**dados, "quando": time.time()}
    guardados["dossies"] = dict(list(dossies.items())[-40:])
    _gravar(guardados)
    return dados
