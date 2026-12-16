"""Um assunto por mensagem.

O bot só pode estar em um papo de cada vez. Aqui a mensagem é classificada em um
único assunto, na ordem de precedência, e o app responde só por aquele caminho:
nada de venda no meio do teste, nem teste no meio da venda.
"""

import brio
import contato
import inscricao
import palavras
import series
import vendas

# Quem aparece antes vence. Mexer nesta ordem muda o comportamento do chat inteiro.
PRECEDENCIA = (
    "pessoa",      # pediu gente de verdade: nada de venda
    "brio",        # no meio do teste, a resposta é do teste
    "bot",
    "identidade",
    "inscricao",
    "serie",
    "venda",
    "seguranca",
    "curso",
    "pesquisa",
    "grade",
    "saudacao",
)

FLUXOS = ("seguranca", "curso", "pesquisa")


def classificar(texto: str, sender: str = "", comentario: bool = False) -> tuple[str, str]:
    """Devolve (assunto, detalhe). Detalhe é a série, a chave da oferta ou o fluxo."""
    if palavras.quer_falar_com_o_doutor(texto):
        return "pessoa", ""
    if sender and brio.ativo(sender):
        return "brio", "ativo"
    if contato.pergunta_se_e_bot(texto):
        return "bot", ""
    if contato.pergunta_quem_e(texto):
        return "identidade", ""
    if inscricao.quer_entrar(texto):
        return "inscricao", ""

    fluxo = palavras.fluxo(texto, comentario=comentario)
    if fluxo and fluxo.startswith("serie:"):
        return "serie", fluxo.split(":", 1)[1]
    if fluxo == "brio" or brio.pediu(texto):
        return "brio", "novo"
    if vendas.detecta_intencao(texto):
        citado = vendas.produto(texto)
        return "venda", citado["chave"] if citado else ""
    if fluxo == "metodo":
        # no direct, "manual" e "método" são a venda do kit, não página estática
        return "venda", "OFFER_KIT"
    if fluxo in FLUXOS:
        return "fluxo", fluxo
    if palavras.quer_saber_da_grade(texto):
        return "grade", ""
    if contato.saudacao(texto):
        return "saudacao", ""
    return "livre", ""


def tabela() -> str:
    """A auditoria em texto: cada palavra, o assunto que ela abre e quem responde."""
    linhas = ["| Palavra | Assunto | Quem responde |", "| --- | --- | --- |"]
    for nome, gatilhos in palavras.GATILHOS:
        assunto = "venda (kit)" if nome == "metodo" else ("fluxo" if nome in FLUXOS else nome)
        linhas.append(f"| {', '.join(gatilhos)} | {assunto} | {'bloco de venda' if assunto.startswith('venda') else nome} |")
    for nome, dados in series.SERIES.items():
        linhas.append(f"| {dados.get('palavra', '')} | série {nome} | direct da série |")
    for item in vendas.CATALOGO:
        linhas.append(f"| {', '.join(item['palavras'])} | venda {item['chave']} | bloco de venda |")
    linhas.append("| " + ", ".join(brio.GATILHOS) + " | brio | teste de três desafios |")
    linhas.append("| " + ", ".join(palavras.PEDIDOS_DE_GENTE) + " | pessoa | aviso ao Dr. John |")
    linhas.append("| quero me inscrever, me cadastra | inscricao | formulário de inscrição |")
    return "\n".join(linhas)


if __name__ == "__main__":
    print(tabela())
