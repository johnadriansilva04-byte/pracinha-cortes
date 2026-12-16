"""Inscrição na lista do Pracinha: nome, WhatsApp e o que a pessoa quer receber.

A tabela `leads` do Supabase já existe e recebe tudo: a inscrição entra com motivo
"inscricao" e o WhatsApp preenchido, então a lista sai de uma consulta só.
"""

import re

import banco
import vendas

PALAVRAS = (
    "inscrev",
    "inscrição",
    "inscricao",
    "inscrit",
    "entrar na lista",
    "me bota na lista",
    "botar na lista",
    "quero receber",
    "receber os posts",
    "receber as séries",
    "newsletter",
    "cadastrar",
    "avisos",
)

FONE = re.compile(r"\b(\d{2})\D{0,3}(\d{4,5})\D?(\d{4})\b")


def quer_entrar(texto: str) -> bool:
    baixo = " ".join((texto or "").lower().split())
    return any(palavra in baixo for palavra in PALAVRAS)


def pedido() -> str:
    return (
        "Pra entrar na lista, me manda numa linha:\n"
        "- nome\n"
        "- WhatsApp com DDD\n"
        "- o que quer receber: posts, manual ou auditoria"
    )


def _separar(texto: str) -> tuple[str, str]:
    """Tira nome e WhatsApp do que a pessoa escreveu, sem exigir formato."""
    achado = FONE.search(texto or "")
    if not achado:
        return "", ""
    zap = "".join(achado.groups())
    nome = f"{texto[: achado.start()]} {texto[achado.end():]}"
    nome = " ".join(nome.replace(",", " ").split())[:60]
    return nome, zap


def guardar(plataforma: str, contato: str, texto: str) -> str:
    """Guarda a inscrição e devolve o recado. Sem telefone, devolve o pedido."""
    nome, zap = _separar(texto)
    if not zap:
        return pedido()
    vendas.registrar_lead(plataforma, contato, texto, "inscricao", whatsapp=zap)
    quem = f", {nome.split()[0]}" if nome else ""
    return (
        f"Pronto{quem}. Você entrou na lista.\n"
        "- Post todo dia às 09:00, 12:00, 15:00, 18:00 e 21:00.\n"
        "- O das 12:00 é o intervalo comercial: é onde eu mostro o manual.\n"
        "Se quiser sair, escreve pare."
    )


def lista() -> list[dict]:
    return [i for i in (banco.listar("leads") or []) if (i.get("motivo") or "") == "inscricao"]
