"""Raio-X de segurança: uma pergunta, a resposta do cidadão é registrada e vem a explicação."""

import os
import random
import re
import unicodedata

PERGUNTAS = (
    {
        "id": "senha_repetida",
        "pergunta": "Você usa a mesma senha em mais de um site?",
        "resposta": "Um vazamento derruba dez contas de uma vez. Cada site pede senha própria.",
        "risco_se_sim": True,
    },
    {
        "id": "sem_2fa",
        "pergunta": "Você usa código de verificação no WhatsApp e no e-mail?",
        "resposta": "O código que muda a cada 30 segundos. Sem ele, senha vazada é conta perdida.",
        "risco_se_sim": False,
    },
    {
        "id": "golpe_encomenda",
        "pergunta": "Você já clicou em link de 'encomenda retida' pedindo taxa?",
        "resposta": "Os Correios não cobram taxa por link. Nunca.",
        "risco_se_sim": True,
    },
    {
        "id": "perfil_aberto",
        "pergunta": "Seu perfil mostra sua cidade e onde você trabalha?",
        "resposta": "Cidade, emprego e rotina são o mapa que o golpista usa pra te ligar sabendo seu nome.",
        "risco_se_sim": True,
    },
    {
        "id": "senha_anotada",
        "pergunta": "Você anota senha em papel ou no bloco de notas?",
        "resposta": "Papel não tem senha. Quem pega o celular pega tudo.",
        "risco_se_sim": True,
    },
    {
        "id": "nao_atualiza",
        "pergunta": "Você atualiza o celular quando aparece atualização?",
        "resposta": "Atualização é o conserto de um furo que já descobriram.",
        "risco_se_sim": False,
    },
)

FECHOS = (
    "Se você não sabia de cabeça, não é burrice: ninguém te ensinou.",
    "O problema não é você: é que ninguém te avisou.",
)
CONVITE = " Curso grátis de segurança do governo: {link}"
PALAVRAS_SIM = {"sim", "s", "claro", "uso", "tenho", "ja", "cliquei", "anoto", "aberto", "sempre", "fecho"}
PALAVRAS_NAO = {"nao", "nunca", "nem", "n", "fechado"}
DUVIDA = ("nao sei", "n sei", "talvez", "sei la")

_ultima: dict[str, str] = {}

PEDIDOS = ("seguranca", "raio-x", "raio x", "to vazando", "estou vazando", "exposicao", "me testa")


def _normaliza(texto: str) -> str:
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFD", texto or "") if unicodedata.category(c) != "Mn"
    )
    return re.sub(r"[^a-z0-9 ]", " ", sem_acento.lower()).strip()


def pediu(texto: str) -> bool:
    baixo = _normaliza(texto)
    return any(gatilho in baixo for gatilho in PEDIDOS)


def pediu_link(texto: str) -> bool:
    baixo = " ".join(_normaliza(texto).split())
    if not baixo:
        return False
    if baixo in {"quero", "quero sim", "eu quero", "manda", "manda ai", "quero o link", "link"}:
        return True
    if "link" in baixo and ("curso" in baixo or "hackers" in baixo):
        return True
    return any(
        gatilho in baixo
        for gatilho in ("hackers do bem", "curso do governo", "curso gratis", "curso gratuito", "curso de seguranca")
    )


def resposta_sim_nao(texto: str) -> bool | None:
    """True = sim, False = não, None = não deu pra entender."""
    baixo = _normaliza(texto)
    if any(duvida in baixo for duvida in DUVIDA):
        return None
    palavras = set(baixo.split())
    if palavras & PALAVRAS_NAO:
        return False
    if palavras & PALAVRAS_SIM or "com certeza" in baixo:
        return True
    return None


def por_id(pergunta_id: str) -> dict | None:
    return next((p for p in PERGUNTAS if p["id"] == pergunta_id), None)


def sortear(sender: str) -> dict:
    opcoes = [p for p in PERGUNTAS if p["id"] != _ultima.get(sender)] or list(PERGUNTAS)
    escolhida = random.choice(opcoes)
    _ultima[sender] = escolhida["id"]
    return escolhida


def risco(pergunta: dict, respondeu_sim: bool) -> bool:
    return respondeu_sim is pergunta["risco_se_sim"]


def explicacao(pergunta: dict, respondeu_sim: bool) -> str:
    abertura = "Então tá confirmado:" if risco(pergunta, respondeu_sim) else "Boa:"
    link = os.environ.get("HACKERS_LINK", "").strip()
    convite = CONVITE.format(link=link) if link else ""
    return f"{abertura} {pergunta['resposta']} {random.choice(FECHOS)}{convite}"


def convite_curso() -> str:
    return (
        "Existe um curso de segurança digital de graça, feito com dinheiro público, "
        "para quem quer aprender a se defender sem pagar nada.\n\n"
        "Não é promessa minha: é política pública. O botão leva direto para lá."
    )
