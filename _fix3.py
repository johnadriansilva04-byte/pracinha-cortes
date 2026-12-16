# -*- coding: utf-8 -*-
p = 'peticao-relatorio-ciclo1-12vara.md'
s = open(p, encoding='utf-8').read()

def rep(old, new, count=1):
    global s
    assert old in s, 'NAO ACHOU: ' + old[:60]
    s = s.replace(old, new, count)

# item 21: impossibilidade estrita (i-ii) + coincidencias que so se explicam assim (iii-iv)
rep('21. **Impossibilidade cronológica quádrupla do Ofício 02/2026** — (i) datado de 11/05/2026, descreve como pretérito fatos de 14 e 15/05; (ii) juntado em 12/05/2026, dois dias antes do primeiro evento; (iii) o MPF manifestou-se em 14/05, no dia da suposta visita; (iv) o Juízo deprecante ordenou devolução urgente em 15/05, no dia da suposta mensagem. As datas declaradas **coincidem com o andamento processual**, não com os contatos reais de 07 e 08/05. **A alegação estatal perde sua base fática** — o ônus de explicar a divergência recai sobre quem produziu o documento.',
    '21. **Impossibilidade cronológica do Ofício 02/2026 — quatro marcas** — (i) datado de 11/05/2026, descreve como pretérito fatos de 14 e 15/05; (ii) juntado em 12/05/2026, dois dias antes do primeiro evento — **impossibilidades estritas**: o documento narra como passado o que ainda não acontecera; (iii) o MPF manifestou-se em 14/05, no dia da suposta visita; (iv) o Juízo deprecante ordenou devolução urgente em 15/05, no dia da suposta mensagem — **coincidências que só se explicam assim**: o Ofício parece ter narrado os próprios atos processuais como se fossem conduta do executado. As datas declaradas **coincidem com o andamento processual**, não com os contatos reais de 07 e 08/05. **A alegação estatal perde sua base fática** — o ônus de explicar a divergência recai sobre quem produziu o documento.')

# item 26 (amostra): acompanha o novo rotulo
rep('impossibilidade cronológica quádrupla do Ofício 02/2026', 'impossibilidade cronológica do Ofício 02/2026 — quatro marcas')

# item 29: §10 nao contem "injustificado" — e exigencia jurisprudencial
rep('na forma do art. 28-A, § 10, do CPP, que exige **descumprimento injustificado** para a rescisão',
    'nos termos do art. 28-A, § 10, do CPP — que prevê a rescisão pelo descumprimento das condições — e da jurisprudência que exige **descumprimento injustificado**')

open(p, 'w', encoding='utf-8').write(s)
print('done')
