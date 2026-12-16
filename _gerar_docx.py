import re
from docx import Document
from docx.shared import Pt, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

SRC = 'peticao-relatorio-ciclo1-12vara.md'
OUT = 'PETICAO-12VARA-RELATORIO-CICLO1.docx'

src = open(SRC, encoding='utf-8').read()
lines = src.split('\n')

title = ''
for ln in lines:
    if ln.startswith('#'):
        title = ln.lstrip('#').strip()
        break

doc = Document()

# ---------- LAYOUT ABNT ----------
sec = doc.sections[0]
sec.top_margin = Cm(2)
sec.bottom_margin = Cm(2)
sec.left_margin = Cm(3)
sec.right_margin = Cm(2)

style = doc.styles['Normal']
style.font.name = 'Times New Roman'
style.font.size = Pt(12)
style.element.rPr.rFonts.set(qn('w:eastAsia'), 'Times New Roman')
style.paragraph_format.line_spacing = 1.5
style.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
style.paragraph_format.space_after = Pt(6)

def set_lang(r):
    r.font.name = 'Times New Roman'
    rPr = r._element.get_or_add_rPr()
    rPr.rFonts.set(qn('w:eastAsia'), 'Times New Roman')
    lang = OxmlElement('w:lang'); lang.set(qn('w:val'), 'pt-BR'); rPr.append(lang)

def para(text, center=False, bold=False, size=None, before=0, after=6, indent=True, spacing=1.5):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER if center else WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.space_before = Pt(before)
    p.paragraph_format.space_after = Pt(after)
    p.paragraph_format.line_spacing = spacing
    if indent and not center:
        p.paragraph_format.first_line_indent = Cm(1.25)
    r = p.add_run(text)
    r.bold = bold
    if size:
        r.font.size = Pt(size)
    set_lang(r)
    return p

def rich(p, text, bold_all=False):
    for part in re.split(r'(\*\*[^*]+\*\*)', text):
        if not part:
            continue
        if part.startswith('**') and part.endswith('**'):
            r = p.add_run(part[2:-2]); r.bold = True
        else:
            r = p.add_run(part)
            if bold_all:
                r.bold = True
        set_lang(r)

def page_break():
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.0
    r = p.add_run()
    r.add_break(WD_BREAK.PAGE)

# ---------- CAPA ----------
para('JOHN ADRIAN DA SILVA DO ROSÁRIO', center=True, bold=True, size=14, before=200, after=12, indent=False, spacing=1.0)
para('ORCID: 0009-0003-6984-8720', center=True, after=24, indent=False, spacing=1.0)
para(title, center=True, bold=True, size=13, after=200, indent=False, spacing=1.0)
para('Processo nº 9000673-60.2025.4.04.7000', center=True, after=12, indent=False, spacing=1.0)
para('FLORIANÓPOLIS - 2026', center=True, after=0, indent=False, spacing=1.0)

page_break()

# ---------- CONTRACAPA ----------
para('JOHN ADRIAN DA SILVA DO ROSÁRIO', center=True, bold=True, size=14, before=120, after=12, indent=False, spacing=1.0)
para('ORCID: 0009-0003-6984-8720', center=True, after=24, indent=False, spacing=1.0)
para(title, center=True, bold=True, size=13, after=120, indent=False, spacing=1.0)
desc = ('Emenda à petição autônoma protocolada em 03/08/2026 (seq. 17 e seguintes), '
        'apresentando a versão fática e a cronologia completa do cumprimento do ANPP, '
        'o confronto com a acusação dos "nove meses", a demonstração dos erros encontrados '
        'pela metodologia própria do requerente — Método Pracinha — e os pedidos de '
        'enfrentamento e informação.')
para(desc, center=False, after=0, indent=False, spacing=1.0)
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
p.paragraph_format.space_before = Pt(200)
p.paragraph_format.space_after = Pt(0)
p.paragraph_format.line_spacing = 1.0
r = p.add_run('FLORIANÓPOLIS - 2026')
set_lang(r)

page_break()

# ---------- CORPO ----------
skip_h1 = True
for line in lines:
    s = line.rstrip()
    if not s.strip():
        continue
    if s.startswith('#'):
        if skip_h1:
            skip_h1 = False
            continue
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_before = Pt(12)
        p.paragraph_format.space_after = Pt(6)
        p.paragraph_format.line_spacing = 1.5
        txt = s.lstrip('#').strip()
        r = p.add_run(txt); r.bold = True
        set_lang(r)
    elif s.startswith('> '):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(6)
        p.paragraph_format.space_after = Pt(12)
        p.paragraph_format.line_spacing = 1.5
        r = p.add_run(s[2:]); r.bold = True
        set_lang(r)
    elif s.lstrip().startswith('- '):
        p = doc.add_paragraph(style='List Bullet')
        p.paragraph_format.line_spacing = 1.5
        p.paragraph_format.left_indent = Cm(1.25)
        rich(p, s.lstrip()[2:])
    else:
        p = doc.add_paragraph()
        p.paragraph_format.line_spacing = 1.5
        p.paragraph_format.first_line_indent = Cm(1.25)
        rich(p, s)

doc.save(OUT)
print('saved')
