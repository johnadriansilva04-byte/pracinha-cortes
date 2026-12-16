"""Os documentos do caso: leitura, busca e o que pode ser dito em público.

Os arquivos ficam em `caso/` (fora do git, porque são dados processuais) e são
empacotados para o Supabase para o sistema ler no ar. O que sai daqui é sempre
documento com fonte: o que não está escrito não é afirmado.
"""

import json
import os
import re
import uuid
from pathlib import Path

import httpx

PASTA = Path("caso")
COFRE, OBJETO = "docs", "caso.json"
EXTENSOES = (".txt", ".md")
MINIMO = 200

PALAVRAS_DO_CASO = (
    "prisao", "prisão", "preso", "rescisao", "rescisão", "anpp", "acordo", "dpu", "mpf",
    "denuncia", "denúncia", "processo", "audiencia", "audiência", "familia", "família",
    "violencia", "violência", "ameaça", "ameaca", "estelionato", "dossie", "dossiê",
)


def _cfg() -> tuple[str, str]:
    url = (os.environ.get("SUPABASE_URL") or "").strip().rstrip("/")
    chave = (os.environ.get("SUPABASE_KEY") or "").strip()
    return url, chave


def _limpar(texto: str) -> str:
    texto = (texto or "").replace("\x00", " ")
    texto = re.sub(r"[ \t]+", " ", texto)
    return re.sub(r"\n{3,}", "\n\n", texto).strip()


def _data_do_nome(nome: str) -> str:
    achado = re.search(r"(\d{4})-(\d{2})-(\d{2})", nome)
    return achado.group(0) if achado else ""


def _local() -> list[dict]:
    if not PASTA.exists():
        return []
    itens = []
    for caminho in sorted(PASTA.iterdir()):
        if caminho.suffix.lower() not in EXTENSOES or not caminho.is_file():
            continue
        try:
            texto = _limpar(caminho.read_text(encoding="utf-8", errors="ignore"))
        except Exception:
            continue
        if len(texto) < MINIMO:
            continue
        itens.append({"nome": caminho.name, "data": _data_do_nome(caminho.name), "texto": texto})
    return itens


def _remoto() -> list[dict] | None:
    url, chave = _cfg()
    if not url or not chave:
        return None
    try:
        resposta = httpx.get(
            f"{url}/storage/v1/object/{COFRE}/{OBJETO}",
            headers={"apikey": chave, "Authorization": f"Bearer {chave}"},
            params={"t": uuid.uuid4().hex},
            timeout=20,
        )
        if resposta.status_code == 200:
            dados = resposta.json()
            if isinstance(dados, list) and dados:
                return dados
    except Exception:
        pass
    return None


def documentos() -> list[dict]:
    return _local() or _remoto() or []


def empacotar() -> int:
    """Manda os arquivos locais para o Supabase, para o sistema ler no ar."""
    itens = _local()
    url, chave = _cfg()
    if not (itens and url and chave):
        return 0
    resposta = httpx.post(
        f"{url}/storage/v1/object/{COFRE}/{OBJETO}",
        headers={"apikey": chave, "Authorization": f"Bearer {chave}",
                 "Content-Type": "application/json", "x-upsert": "true"},
        content=json.dumps(itens, ensure_ascii=False).encode(),
        timeout=60,
    )
    return len(itens) if resposta.status_code < 300 else 0


def _sem_acento(texto: str) -> str:
    import unicodedata

    return "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")


def buscar(termo: str, limite: int = 4) -> list[dict]:
    """Trechos com o nome do arquivo, para citar sem inventar."""
    alvo = _sem_acento(termo or "").strip()
    if not alvo:
        return []
    pedacos = [p for p in alvo.split() if len(p) > 3] or [alvo]
    achados = []
    for item in documentos():
        texto = _sem_acento(item["texto"])
        for pedaco in pedacos:
            posicao = texto.find(pedaco)
            if posicao < 0:
                continue
            inicio = max(0, posicao - 220)
            trecho = item["texto"][inicio : posicao + 320].strip()
            achados.append({"documento": item["nome"], "data": item.get("data", ""), "trecho": _limpar(trecho)})
            break
        if len(achados) >= limite:
            break
    return achados


def tem_material() -> bool:
    return bool(documentos())


def fala_do_caso(texto: str) -> bool:
    limpo = _sem_acento(texto or "")
    return any(_sem_acento(p) in limpo for p in PALAVRAS_DO_CASO)


def contexto(termo: str = "", limite: int = 4) -> str:
    """Bloco para o prompt: só o que está nos autos, com o nome do arquivo."""
    itens = documentos()
    if not itens:
        return ""
    trechos = buscar(termo, limite) if termo else []
    linhas = [f"- {i['nome']} ({len(i['texto'])} caracteres)" for i in itens[:8]]
    bloco = (
        "DOCUMENTOS DO CASO (arquivo do autor; cite o nome do arquivo e não afirme o que "
        "não estiver aqui):\n" + "\n".join(linhas)
    )
    if trechos:
        bloco += "\n\nTRECHOS RELACIONADOS:\n" + "\n".join(
            f"- [{t['documento']}] ...{t['trecho'][:300]}..." for t in trechos
        )
    return bloco


def _citacao(termo: str, preferir: tuple[str, ...] = ()) -> dict | None:
    """Primeiro trecho do termo, preferindo o documento mais direto sobre o assunto."""
    achados = buscar(termo, 8)
    for pedaco in preferir:
        for achado in achados:
            if pedaco in achado["documento"]:
                return achado
    return achados[0] if achados else None


def resumo_publico() -> str:
    """O que pode ser dito em público: documento, data e o que não está provado."""
    itens = documentos()
    if not itens:
        return ""
    linhas = ["O que está documentado no arquivo do autor:"]
    decisao = _citacao("rescindido", ("decisao",))
    if decisao:
        linhas.append(
            f"- Decisão nos autos cita a rescisão do acordo de não persecução penal "
            f"(documento: {decisao['documento']})."
        )
    mpf = _citacao("retomada", ("mpf",))
    if mpf:
        linhas.append(
            f"- O Ministério Público Federal pediu a retomada do trâmite da ação penal "
            f"(documento: {mpf['documento']})."
        )
    dpu = _citacao("Defensoria", ("dpu", "oficio"))
    if dpu:
        linhas.append(f"- Há peça da Defensoria Pública da União no arquivo (documento: {dpu['documento']}).")
    linhas.append(f"- Total de documentos no arquivo: {len(itens)}.")
    linhas.append("")
    linhas.append("O que não está confirmado:")
    linhas.append("- Prisão, detenção ou paradeiro atual não constam deste arquivo.")
    linhas.append("- Qualquer conclusão sobre violência contra a família depende de documento próprio e de revisão.")
    linhas.append("")
    linhas.append(
        "Este alerta foi programado pelo próprio autor: se ele ficasse sem responder à conferência "
        "de presença, o sistema avisaria e pediria revisão humana. Não é acusação nem sentença."
    )
    return "\n".join(linhas)


def datas_do_texto() -> list[dict]:
    """Toda data dd/mm/aaaa que aparece nos autos, com o documento de onde saiu."""
    achados = []
    for item in documentos():
        for dia, mes, ano in re.findall(r"\b(\d{2})/(\d{2})/(\d{4})\b", item["texto"]):
            achados.append({"data": f"{ano}-{mes}-{dia}", "documento": item["nome"]})
    return achados


def linha_do_tempo() -> list[dict]:
    """Ordem dos fatos pelos documentos, do mais antigo ao mais recente."""
    por_data: dict[str, set[str]] = {}
    for item in documentos():
        if item.get("data"):
            por_data.setdefault(item["data"], set()).add(item["nome"])
    for achado in datas_do_texto():
        por_data.setdefault(achado["data"], set()).add(achado["documento"])
    return [
        {"data": data, "documentos": sorted(nomes)}
        for data, nomes in sorted(por_data.items())
    ]


def cronologia() -> str:
    """A linha do tempo em texto, para o Pracinha narrar sem inventar."""
    itens = linha_do_tempo()
    if not itens:
        return ""
    linhas = []
    for item in itens:
        dia = "/".join(reversed(item["data"].split("-")))
        linhas.append(f"- {dia} · {', '.join(item['documentos'][:3])}")
    return "LINHA DO TEMPO DOS AUTOS:\n" + "\n".join(linhas[:20])
