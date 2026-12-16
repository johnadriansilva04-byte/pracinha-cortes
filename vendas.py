"""O que a casa vende: um catálogo só, com as palavras de cada item.

Regra: o chat só fala de item que está pronto (tem preço ou link). Item sem preço
não entra na conversa nem vira link de pagamento de outro produto.
"""

import os
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

import banco
import pagamento

DATA_DIR = Path(os.environ.get("DATA_DIR", str(Path(__file__).parent)))
LEADS = DATA_DIR / "leads.jsonl"

CATALOGO = (
    {
        "chave": "OFFER_KIT",
        "nome": "Manual analítico do Método Pracinha (método + checklist + modelo de dossiê)",
        "palavras": ("manual", "metodo", "kit", "pdf", "apostila"),
        "preco_env": "OFFER_KIT_PRECO",
        "link_env": ("OFFER_KIT_LINK", "MANUAL_LINK"),
        "checkout": True,
    },
    {
        "chave": "OFFER_AUDITORIA",
        "nome": "Auditoria documental (organização da trajetória em A/B¹/B₂/D)",
        "palavras": ("auditoria", "auditar", "analise do caso", "meu caso", "meu processo"),
        "preco_env": "OFFER_AUDITORIA_PRECO",
        "link_env": ("OFFER_AUDITORIA_LINK",),
        "checkout": False,
    },
    {
        "chave": "OFFER_BOT",
        "nome": "Atendimento automático para advogados e coletivos",
        "palavras": ("bot", "atendimento automatico", "chatbot", "automacao", "robo"),
        "preco_env": "OFFER_BOT_PRECO",
        "link_env": ("OFFER_BOT_LINK",),
        "checkout": False,
    },
)

# Palavras de compra que valem sozinhas, sem citar produto.
INTENCOES = (
    "preco", "quanto custa", "quanto e", "quanto sai", "quanto fica", "valor",
    "orcamento", "comprar", "compra", "contratar", "contrato", "pagar", "pagamento",
    "pix", "cartao", "assinatura", "mensalidade", "me cobra",
)


def _normaliza(texto: str) -> str:
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFD", texto or "") if unicodedata.category(c) != "Mn"
    )
    return " ".join(sem_acento.lower().replace("?", " ").replace("!", " ").split())


def _item(chave: str) -> dict | None:
    return next((i for i in CATALOGO if i["chave"] == chave), None)


def preco(item: dict) -> str:
    """Preço autorizado do item. O kit lê o mesmo valor que o checkout usa."""
    proprio = (os.environ.get(item["preco_env"]) or "").strip()
    if proprio:
        return proprio
    if item["chave"] == "OFFER_KIT" and pagamento.preco() > 0:
        return f"R$ {pagamento.preco():.2f}".replace(".", ",")
    return ""


def link(item: dict) -> str:
    for chave in item["link_env"]:
        valor = (os.environ.get(chave) or "").strip()
        if valor:
            return valor
    return ""


def pronta(chave: str) -> bool:
    """Só item com preço ou link entra na conversa e no intervalo comercial."""
    item = _item(chave)
    return bool(item and (preco(item) or link(item)))


def produto(texto: str) -> dict | None:
    """Qual item a pessoa citou. A palavra mais longa vence, para não trocar item."""
    baixo = _normaliza(texto)
    achado, tamanho = None, 0
    for item in CATALOGO:
        for palavra in item["palavras"]:
            alvo = _normaliza(palavra)
            if alvo and f" {alvo} " in f" {baixo} " and len(alvo) > tamanho:
                achado, tamanho = item, len(alvo)
    return achado


def detecta_intencao(texto: str) -> bool:
    """Quer comprar? Vale quando cita um item nosso ou usa palavra de compra."""
    baixo = _normaliza(texto)
    if not baixo:
        return False
    if produto(texto) is not None:
        return True
    return any(f" {p} " in f" {baixo} " for p in INTENCOES)


def _linhas() -> list[str]:
    itens = []
    for item in CATALOGO:
        valor = preco(item)
        if not valor:
            continue
        linha = f"- {item['nome']}: {valor}"
        endereco = link(item)
        if endereco:
            linha += f" — {endereco}"
        itens.append(linha)
    return itens


def ofertas() -> str:
    """O que a casa vende hoje, para o chat saber responder sem inventar."""
    itens = _linhas()
    if not itens:
        return ""
    return "O que a casa oferece hoje (só estes itens e só estes preços):\n" + "\n".join(itens)


def bloco_oferta(texto: str = "") -> str:
    """Instrução para o modelo: fale de UM item, o que a pessoa citou."""
    citado = produto(texto)
    itens = _linhas()

    if citado is not None and not preco(citado) and not link(citado):
        return (
            f"Esta pessoa falou do item {citado['nome']}, que ainda não tem preço autorizado. "
            "Diga em uma frase que o Dr. John passa o valor e peça nome e WhatsApp. "
            "Não invente preço, desconto nem prazo."
        )

    if not itens:
        return (
            "Esta pessoa quer comprar ou contratar. Você ainda não tem preço autorizado: diga em uma frase que o Dr. John "
            "passa os valores e peça o nome e o assunto para ele retornar. Não invente preço, desconto nem prazo."
        )

    alvo = f"Fale só deste item: {citado['nome']}." if citado else "Fale só do item que ela citou."
    return (
        f"Esta pessoa quer comprar. {alvo} Use SÓ estes valores, sem inventar desconto nem outro preço:\n"
        + "\n".join(itens)
        + "\nResponda em duas frases: diga o valor do que ela pediu e faça uma pergunta para saber o que ela precisa. "
        "Se ela quiser fechar, peça nome e WhatsApp. Nunca prometa resultado nem dê orientação jurídica."
    )


def item_para_link(texto: str) -> str:
    """Só o kit tem checkout próprio: os outros itens passam pelo Dr. John."""
    citado = produto(texto)
    if citado is not None and not citado["checkout"]:
        return ""
    return "OFFER_KIT"


def registrar_lead(platform: str, sender: str, texto: str, motivo: str, whatsapp: str = "") -> None:
    linha = {
        "quando": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "plataforma": platform,
        "contato": sender,
        "motivo": motivo,
        "texto": (texto or "")[:400],
        "whatsapp": whatsapp,
    }
    banco.inserir("leads", linha, LEADS)
