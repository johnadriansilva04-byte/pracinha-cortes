"""Fluxo comercial: reconhece quem quer comprar e direciona para a oferta certa."""

import json
import os
from datetime import datetime, timezone
from pathlib import Path

import banco
import pagamento

DATA_DIR = Path(os.environ.get("DATA_DIR", str(Path(__file__).parent)))
LEADS = DATA_DIR / "leads.jsonl"

INTENCOES = (
    "preço", "preco", "quanto custa", "quanto é", "quanto e", "valor", "orçamento", "orcamento",
    "contratar", "contrato", "comprar", "compra", "kit", "manual", "quero", "pagar", "pix", "cartão",
    "cartao", "assinatura", "mensalidade", "quanto sai", "me cobra",
)


def detecta_intencao(texto: str) -> bool:
    baixo = (texto or "").lower()
    return any(palavra in baixo for palavra in INTENCOES)


def bloco_oferta() -> str:
    itens = []
    for chave, rotulo in (
        ("OFFER_KIT", "Manual analítico do Método Pracinha (método + checklist + modelo de dossiê)"),
        ("OFFER_AUDITORIA", "Auditoria documental (organização da trajetória em A/B¹/B₂/D)"),
        ("OFFER_BOT", "Atendimento automático para advogados e coletivos"),
    ):
        nome = os.environ.get(f"{chave}_NOME") or rotulo
        preco = os.environ.get(f"{chave}_PRECO")
        if not preco and chave == "OFFER_KIT" and pagamento.preco() > 0:
            preco = f"R$ {pagamento.preco():.2f}".replace(".", ",")
        link = os.environ.get(f"{chave}_LINK")
        if preco:
            linha = f"- {nome}: {preco}"
            if link:
                linha += f" — {link}"
            itens.append(linha)

    if not itens:
        return (
            "Esta pessoa quer comprar ou contratar. Você ainda não tem preço autorizado: diga em uma frase que o Dr. John "
            "passa os valores e peça o nome e o assunto para ele retornar. Não invente preço, desconto nem prazo."
        )

    return (
        "Esta pessoa quer comprar ou contratar. Use SÓ estes valores, sem inventar desconto nem outro preço:\n"
        + "\n".join(itens)
        + "\nResponda em duas frases: diga o valor do que ela pediu e faça uma pergunta para saber o que ela precisa. "
        "Se ela quiser fechar, peça nome e WhatsApp. Nunca prometa resultado nem dê orientação jurídica."
    )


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
