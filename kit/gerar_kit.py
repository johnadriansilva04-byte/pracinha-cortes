"""Gera o PDF do Método Pracinha — manual analítico."""

import re

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.lib.pagesizes import A5
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

TINTA = colors.HexColor("#1B2A24")
VERDE = colors.HexColor("#1F3A2E")
AREIA = colors.HexColor("#E8DCC8")
CINZA = colors.HexColor("#5A6B62")

base = getSampleStyleSheet()
titulo = ParagraphStyle("titulo", parent=base["Title"], fontName="Helvetica-Bold", fontSize=22, leading=26, textColor=VERDE, spaceAfter=6)
sub = ParagraphStyle("sub", parent=base["Normal"], fontName="Helvetica", fontSize=10.5, leading=15, textColor=CINZA, alignment=TA_CENTER)
h1 = ParagraphStyle("h1", parent=base["Heading1"], fontName="Helvetica-Bold", fontSize=15, leading=19, textColor=VERDE, spaceBefore=10, spaceAfter=6)
h2 = ParagraphStyle("h2", parent=base["Heading2"], fontName="Helvetica-Bold", fontSize=11, leading=14, textColor=TINTA, spaceBefore=8, spaceAfter=4)
corpo = ParagraphStyle("corpo", parent=base["Normal"], fontName="Helvetica", fontSize=9.8, leading=14.5, textColor=TINTA, alignment=TA_JUSTIFY, spaceAfter=6)
item = ParagraphStyle("item", parent=corpo, leftIndent=10, bulletIndent=2, spaceAfter=3)
formula = ParagraphStyle("formula", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=17, leading=22, textColor=VERDE, alignment=TA_CENTER, spaceBefore=8, spaceAfter=8)
legenda = ParagraphStyle("legenda", parent=base["Normal"], fontName="Helvetica-Oblique", fontSize=8.5, leading=12, textColor=CINZA, alignment=TA_CENTER)


_SOBRE = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")
_ABAIXO = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")


def notacao(txt):
    """Converte B¹/B₂ unicode em marcação: a Helvetica não tem esses glifos."""
    txt = re.sub(r"([A-Za-z])([⁰¹²³⁴⁵⁶⁷⁸⁹]+)",
                 lambda m: f"{m.group(1)}<super>{m.group(2).translate(_SOBRE)}</super>", txt)
    return re.sub(r"([A-Za-z])([₀₁₂₃₄₅₆₇₈₉]+)",
                  lambda m: f"{m.group(1)}<sub>{m.group(2).translate(_ABAIXO)}</sub>", txt)


def p(txt, estilo=corpo):
    return Paragraph(notacao(txt), estilo)


def bullet(txt):
    return Paragraph(notacao(txt), item, bulletText="•")


def caixa(txt, fundo=AREIA):
    tabela = Table([[Paragraph(notacao(txt), ParagraphStyle("cx", parent=corpo, spaceAfter=0))]], colWidths=[112 * mm])
    tabela.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), fundo),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    return tabela


def capa():
    return [
        Spacer(1, 28 * mm),
        p("MÉTODO PRACINHA<br/>MANUAL ANALÍTICO", titulo),
        Spacer(1, 3 * mm),
        p("Como organizar informações e se proteger do mundo podre<br/>em fatos, teses e decisões — sem depender de interpretação.", sub),
        Spacer(1, 12 * mm),
        p("A + B<super>1</super>/B<sub>n</sub> = D", formula),
        Spacer(1, 10 * mm),
        caixa(
            "<b>John Adrian da Silva do Rosário</b><br/>"
            "Pesquisador independente — Florianópolis/SC<br/>"
            "ORCID 0009-0003-6984-8720<br/><br/>"
            "Método protocolado no Escritório de Direitos Autorais da Fundação Biblioteca Nacional<br/>"
            "em 19/05/2026 (protocolo 2026041857665).<br/>"
            "Registro indeferido em 05/10/2026 com base no art. 8º, I, da Lei 9.610/98."
        ),
        Spacer(1, 8 * mm),
        p("Edição 1 — 2026", legenda),
        PageBreak(),
    ]


def pagina_metodo():
    return [
        p("1. O que é o método", h1),
        p("O Método Pracinha é um modelo lógico que organiza a trajetória institucional de uma pessoa de forma "
          "documental, cronológica, argumentativa e rastreável. Ele serve para responder à pergunta que quase "
          "ninguém consegue formular: <b>em que ponto exato o direito deixou de ser considerado?</b>"),
        p("A sensação comum é de “burocracia”, “má vontade” ou “azar”. O método troca a sensação por estrutura: "
          "separa o que aconteceu, o que o cidadão alegou, o que o Estado alegou e o que foi decidido. Com essas "
          "quatro peças na mesa, o desvio fica visível — e mensurável."),
        p("2. A fórmula", h1),
        p("A + B<super>1</super>/B<sub>n</sub> = D", formula),
        p("<b>A</b> — realidade factual: acontecimentos, documentos, registros e elementos concretos da situação.", corpo),
        p("<b>B¹</b> — tese do cidadão: interpretação, argumentos, requerimentos e fundamentos apresentados sobre A.", corpo),
        p("<b>B₂</b> — tese do Estado: interpretação, argumentos, fundamentos e posicionamentos da instituição sobre a mesma A.", corpo),
        p("<b>D</b> — decisão institucional: resultado produzido pela autoridade após o confronto das teses.", corpo),
        Spacer(1, 3 * mm),
        p("3. As regras de numeração", h1),
        bullet("Os Bs são pares sequenciais: B¹ contra B₂, B³ contra B₄, B⁵ contra B₆."),
        bullet("O ímpar (cidadão) fica sempre em cima; o par (Estado) fica sempre embaixo. Sem exceção."),
        bullet("A posição não é arbitrária: todo poder emana do povo (art. 1º, parágrafo único, da CF). O cidadão é o fim; o Estado é o instrumento."),
        bullet("A barra da fração não é divisão aritmética: é o confronto, o impasse entre as duas teses no mesmo espaço jurídico."),
        PageBreak(),
    ]


def pagina_admissibilidade():
    return [
        p("4. A condição de admissibilidade de A", h1),
        p("Esta é a regra que faz o método funcionar ou desmoronar:"),
        caixa("<b>A é o direito que todo mundo tem no dia a dia e que qualquer um reconhece como real — "
              "menos o cidadão a quem ele é negado.</b> Não é interpretação, não é conveniência, não é tese "
              "disputada: é o mínimo que o Estado tem que fazer."),
        Spacer(1, 4 * mm),
        p("Serve como A: nome registrado em cartório, data de nascimento, condição declarada em boletim de "
          "ocorrência, artigo da Constituição, estatuto vigente, cláusula escrita em acordo."),
        p("Não serve como A: intenção de um agente, “vontade” por trás de uma omissão, expectativa de resultado, "
          "qualquer coisa que dependa de interpretação."),
        p("Se A for fluido, a fórmula não mede nada — há apenas tese contra tese. Não se audita um sistema contra "
          "um parâmetro que ele mesmo pode contestar."),
        p("Quando A é um direito que todos exercem sem perceber, um B₂ que contradiz A já é, ele mesmo, o desvio "
          "que o método registra: o Estado que precisa argumentar contra o óbvio não está interpretando a lei — "
          "está produzindo o D do caso."),
        Spacer(1, 4 * mm),
        p("5. Os dois modos", h1),
        p("<b>Modo direto (preditivo)</b> — parte de A e projeta B¹, B₂ e os cenários de D. É análise de cenários, "
          "nunca garantia de resultado. Tem duas orientações:", corpo),
        bullet("<b>Ofensiva</b>: o cidadão reivindica um direito — retificação, readequação, benefício."),
        bullet("<b>Defensiva</b>: o cidadão se protege de uma imputação ou decisão que se aproxima."),
        p("<b>Modo inverso (engenharia reversa)</b> — parte de D e retorna às teses: quais argumentos foram "
          "apresentados, quais foram efetivamente enfrentados, quais documentos foram considerados, quais não "
          "receberam resposta identificável. A lacuna encontrada é a matéria-prima do B¹ inverso: a réplica do "
          "cidadão construída sobre o que a instituição deixou de enfrentar."),
        p("O modo inverso distingue três situações diferentes: ausência de menção, ausência de consideração "
          "demonstrável e efetiva contradição documental."),
        PageBreak(),
    ]


def pagina_ciclo():
    return [
        p("6. O ciclo cumulativo", h1),
        p("PREDITIVO → DECISÃO → ENGENHARIA REVERSA → RECURSO → NOVO PREDITIVO", formula),
        p("Cada decisão anterior passa a integrar o histórico documental e argumentativo da etapa seguinte. Nada é "
          "apagado e o caso nunca é reconstruído do zero: a cada nova manifestação, identifica-se o que mudou, o "
          "que foi respondido e o que continua pendente."),
        p("7. O filtro de fracionamento", h1),
        p("Categoria central de análise: a demanda do cidadão é recortada em pequenos processos isolados por "
          "órgãos diferentes. Ao separar o erro de identidade da falha de assistência, ou o erro cronológico em "
          "um único ofício, o Estado dilui a responsabilidade e impede que a exclusão seja vista como um todo."),
        p("Reconhecer o fracionamento é o que permite somar o que o Estado insiste em tratar separado."),
        p("8. Limites declarados", h1),
        bullet("É estudo qualitativo: não generaliza estatisticamente."),
        bullet("Não pressupõe intenção subjetiva dos agentes — mede a eficácia do sistema em produzir o resultado registrado."),
        bullet("Não substitui advogado nem parecer jurídico: organiza fatos e teses para que a peça seja construída sobre base sólida."),
        Spacer(1, 5 * mm),
        p("9. Checklist de uso (imprima e preencha)", h1),
    ] + [
        p(f"{i}. " + pergunta) for i, pergunta in enumerate([
            "Qual é o direito que qualquer um reconhece como real neste caso? (este é o A)",
            "Qual documento primário prova esse A? (certidão, boletim, contrato, artigo de lei)",
            "O A é incontroverso? Se depende de interpretação, troque o A por outro fato.",
            "Qual é a tese do cidadão, em uma frase? (B¹)",
            "Qual documento sustenta essa tese?",
            "Qual foi a tese do Estado, em uma frase? (B₂)",
            "O Estado enfrentou cada ponto de B¹ ou só respondeu de forma genérica?",
            "Qual foi a decisão? (D)",
            "O que a decisão deixou de enfrentar? (a lacuna vira o próximo B¹)",
            "O caso foi fracionado em órgãos diferentes? Quais?",
        ], start=1)
    ] + [PageBreak()]


def pagina_modelo():
    cabecalho = ["A — realidade factual", "B¹ — tese do cidadão", "B₂ — tese do Estado", "D — decisão"]
    estilo_cabecalho = ParagraphStyle("th", parent=corpo, fontName="Helvetica-Bold", fontSize=7.5, leading=9.5,
                                     textColor=colors.white, alignment=TA_CENTER)
    linhas = [[Paragraph(notacao(c), estilo_cabecalho) for c in cabecalho]] + [["", "", "", ""] for _ in range(4)]
    tabela = Table(linhas, colWidths=[28 * mm, 28 * mm, 28 * mm, 28 * mm], rowHeights=[10 * mm] + [22 * mm] * 4)
    tabela.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), VERDE),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7.5),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.6, CINZA),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
    ]))
    return [
        p("10. Modelo de dossiê", h1),
        p("Uma linha por confronto. O ímpar sempre em cima do par — aqui, na prática, B¹ na coluna à esquerda de B₂."),
        Spacer(1, 3 * mm),
        tabela,
        Spacer(1, 6 * mm),
        p("11. Onde estão os artigos", h1),
        p("Os artigos que sustentam o método estão publicados com DOI no Zenodo e no ScienceChat:"),
        bullet("A eugenia burocrática: a metamorfose da seleção estatal no Brasil contemporâneo (artigo-âncora)"),
        bullet("A dor de peticionar / The pain of petitioning"),
        bullet("O Método Pracinha: uma fórmula de auditoria da confrontação entre teses"),
        Spacer(1, 3 * mm),
        p("zenodo.org/records/24577717", legenda),
        Spacer(1, 8 * mm),
        caixa("Este manual organiza informações. Não é parecer jurídico, não promete resultado e não substitui "
              "advogado. O que ele faz é deixar a trajetória visível — para que quem assina a peça saiba "
              "exatamente onde o direito parou."),
    ]


def rodape(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(CINZA)
    canvas.drawString(14 * mm, 9 * mm, "Método Pracinha — manual analítico · John Adrian da Silva do Rosário")
    canvas.drawRightString(A5[0] - 14 * mm, 9 * mm, str(doc.page))
    canvas.restoreState()


def main():
    doc = SimpleDocTemplate(
        "/workspace/project/kit/metodo-pracinha-manual-analitico.pdf",
        pagesize=A5,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=14 * mm,
        bottomMargin=16 * mm,
        title="Método Pracinha — manual analítico",
        author="John Adrian da Silva do Rosário",
    )
    historia = capa() + pagina_metodo() + pagina_admissibilidade() + pagina_ciclo() + pagina_modelo()
    doc.build(historia, onFirstPage=rodape, onLaterPages=rodape)
    print("pdf gerado")


if __name__ == "__main__":
    main()
