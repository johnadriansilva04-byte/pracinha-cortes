"""Roteiros prontos por série: o vídeo nasce daqui, não do improviso.

Cada roteiro é uma chamada de capa e uma fala curta. O roteiro usado nunca
volta: fica marcado com a data e o post, e a série puxa o próximo.
"""

import json
import os
import threading
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

import posts

OBJETO = "roteiros.json"
CORTES_POR_ROTEIRO = 10
POSTS_POR_DIA = 1

TEMAS = {
    "cinema": "cinema brasileiro antigo, cinejornais, acervo público, o que a câmera guardou",
    "guerra": "FEB, pracinhas na Itália em 1944, o que a guerra deixou em casa",
    "brasil": "documento, cadastro, burocracia que trava a vida do cidadão comum",
    "questao": "pergunta dura ao Estado: quem responde pelo erro do sistema",
    "social": "burocracia como filtro social, fila, tempo perdido, resiliência administrativa",
    "replica": "resposta direta a comentário e crítica de quem acompanha a pesquisa",
    "reversa": "o outro lado: e se o Estado tiver razão, o que muda",
    "eugenia": "eugenia burocrática, seleção sem lei declarada, exclusão civil",
}
ARQUIVO = Path("roteiros.json")
_TRAVA = threading.Lock()


def todos() -> list[dict]:
    return posts._ler_de(OBJETO, ARQUIVO)


def guardar(itens: list[dict]) -> None:
    posts._gravar_em(OBJETO, ARQUIVO, itens)


def por_serie(serie: str = "") -> list[dict]:
    itens = todos()
    if not serie:
        return itens
    return [i for i in itens if i.get("serie") == serie]


def restantes(serie: str = "") -> int:
    return len([i for i in por_serie(serie) if not i.get("usado_em")])


def sortear(serie: str) -> dict | None:
    """O próximo roteiro livre da série, na ordem em que foi escrito."""
    for item in por_serie(serie):
        if not item.get("usado_em"):
            return item
    return None


def usar(item_id: str, post_id: str = "") -> dict | None:
    with _TRAVA:
        itens = todos()
        alvo = None
        for item in itens:
            if item.get("id") == item_id:
                item["usado_em"] = datetime.now().isoformat(timespec="seconds")
                item["post_id"] = post_id
                alvo = item
        if alvo:
            guardar(itens)
        return alvo


def acrescentar(novos: list[dict]) -> int:
    """Aceita lote novo e ignora o que já existe (mesmo título na mesma série)."""
    with _TRAVA:
        itens = todos()
        vistos = {(i.get("serie"), (i.get("titulo") or "").strip().lower()) for i in itens}
        entraram = 0
        for novo in novos:
            chave = (novo.get("serie"), (novo.get("titulo") or "").strip().lower())
            if not chave[0] or not chave[1] or chave in vistos:
                continue
            vistos.add(chave)
            novo.setdefault("id", uuid.uuid4().hex[:12])
            novo.setdefault("usado_em", "")
            novo.setdefault("post_id", "")
            itens.append(novo)
            entraram += 1
        if entraram:
            guardar(itens)
        return entraram


def previsao(serie: str) -> dict:
    """Quantos dias de conteúdo a reserva cobre e até que dia ela chega."""
    restam = restantes(serie)
    dias = int(restam * CORTES_POR_ROTEIRO / max(1, POSTS_POR_DIA))
    return {
        "restam": restam,
        "dias": dias,
        "ate": (date.today() + timedelta(days=dias)).isoformat(),
    }


def _pedir_a_ia(serie: str, quantos: int) -> list[dict]:
    """Pede roteiros novos ao mesmo modelo que atende o direct."""
    import brain

    montado = brain._client()
    if not montado:
        print("[roteiros] sem chave de modelo: não deu para escrever sozinho", flush=True)
        return []
    cliente, modelo = montado
    ja_temos = [i.get("titulo") for i in por_serie(serie)][-60:]
    pedido = (
        "Você escreve roteiros curtos para o Pracinha, personagem que apresenta a pesquisa "
        "do Dr. John A. sobre exclusão civil e eugenia burocrática no Brasil.\n"
        f"Série: {serie} — tema: {TEMAS.get(serie, serie)}.\n"
        f"Escreva {quantos} roteiros novos. Devolva só JSON, lista de objetos com as chaves "
        '"titulo" e "fala".\n'
        '"titulo": 3 a 6 palavras em maiúsculas, é a chamada da capa, não repete a fala.\n'
        '"fala": 2 ou 3 frases em português do Brasil, tom direto e coloquial, sem jargão, '
        "sem inventar número, data ou lei; quando citar fato, use algo público e verificável.\n"
        f"Não repita estes títulos: {json.dumps(ja_temos, ensure_ascii=False)}"
    )
    import asyncio

    resposta = asyncio.run(
        cliente.chat.completions.create(
            model=modelo,
            messages=[{"role": "user", "content": pedido}],
            temperature=0.9,
        )
    )
    texto = (resposta.choices[0].message.content or "").strip()
    if texto.startswith("```"):
        texto = texto.split("```")[1]
        texto = texto.split("\n", 1)[1] if texto.lower().startswith("json") else texto
    try:
        lista = json.loads(texto)
    except json.JSONDecodeError as exc:
        print(f"[roteiros] a IA devolveu texto solto: {exc}", flush=True)
        return []
    novos = []
    for item in lista if isinstance(lista, list) else []:
        titulo = str(item.get("titulo") or "").strip()
        fala = str(item.get("fala") or "").strip()
        if len(titulo) >= 6 and len(fala) >= 40:
            novos.append({"serie": serie, "titulo": titulo, "fala": fala})
    return novos


def repor(serie: str, quantos: int = 20) -> int:
    """Repõe a reserva da série com roteiros novos, sem repetir os que já existem."""
    novos = _pedir_a_ia(serie, quantos)
    if not novos:
        return 0
    entraram = acrescentar(novos)
    print(f"[roteiros] {serie}: {entraram} roteiros novos na reserva", flush=True)
    return entraram


def repor_o_que_falta(minimo: int = 3, quantos: int = 20) -> dict[str, int]:
    """Chamado pelo relógio do bot: série com reserva curta ganha lote novo."""
    saida: dict[str, int] = {}
    for serie in TEMAS:
        if restantes(serie) < minimo:
            entraram = repor(serie, quantos)
            if entraram:
                saida[serie] = entraram
    return saida


def resumo() -> dict[str, dict]:
    """Quanto cada série tem e quanto ainda sobra — é o que o painel desenha."""
    saida: dict[str, dict] = {}
    for item in todos():
        serie = item.get("serie") or ""
        if not serie:
            continue
        conta = saida.setdefault(serie, {"total": 0, "restam": 0})
        conta["total"] += 1
        if not item.get("usado_em"):
            conta["restam"] += 1
    for serie, conta in saida.items():
        conta.update(previsao(serie))
    return saida
