# -*- coding: utf-8 -*-
p = 'peticao-relatorio-ciclo1-12vara.md'
s = open(p, encoding='utf-8').read()

def rep(old, new):
    global s
    assert old in s, 'NAO ACHOU: ' + old[:60]
    s = s.replace(old, new, 1)

old21 = '21. **Impossibilidade cronológica do Ofício 02/2026 — quatro marcas** — (i) datado de 11/05/2026, descreve como pretérito fatos de 14 e 15/05; (ii) juntado em 12/05/2026, dois dias antes do primeiro evento — **impossibilidades estritas**: o documento narra como passado o que ainda não acontecera; (iii) o MPF manifestou-se em 14/05, no dia da suposta visita; (iv) o Juízo deprecante ordenou devolução urgente em 15/05, no dia da suposta mensagem — **coincidências que só se explicam assim**: o Ofício, juntado em 12/05, narra como decorridos atos que só se realizaram em 14 e 15/05 — o que só é possível de duas formas: redigido após esses eventos com datas retroagidas, ou tendo por "fatos" os próprios atos processuais (a manifestação ministerial e a devolução ordenada) travestidos de conduta do executado. Em qualquer das hipóteses, **a base fática do Ofício é fabricada**. As datas declaradas **coincidem com o andamento processual**, não com os contatos reais de 07 e 08/05. **A alegação estatal perde sua base fática** — o ônus de explicar a divergência recai sobre quem produziu o documento.'

new21 = '21. **A impossibilidade cronológica em três camadas** — **primeira camada, o erro sanável**: o Ofício 02/2026 (Seq. 63.5), datado de 11/05 e juntado em 12/05/2026, narra como decorridos fatos de 14 e 15/05 — a visita com "exigência" de documento, a negativa do jurídico e a mensagem de WhatsApp com "conversa anexa". Impossível — mas, em tese, sanável: quem recebesse o pacote podia notar que o Ofício falava de "amanhã". **Segunda camada, erros independentes em esferas que não se comunicam**: (a) o MPF não sanou o erro — manifestou-se em peça datada de 13/05 e assinada em 14/05, no próprio dia da suposta visita, requerendo intimação sob pena de rescisão como se o fato narrado fosse real; (b) o juízo deprecante, em 15/05 — o dia da suposta mensagem — reproduziu como fato o conteúdo do Ofício impossível, inclusive a "conversa anexa" de WhatsApp que não poderia constar de documento juntado três dias antes, e ordenou a devolução urgente da carta precatória. **Terceira camada, a coincidência**: três atos processuais cronologicamente impossíveis como descrição da realidade — um na entidade, dois no Estado — caem exatamente sobre os dias dos atos que moveram a execução contra o executado, não sobre os contatos reais de 07 e 08/05. **A alegação estatal perde sua base fática** — o ônus de explicar a divergência recai sobre quem produziu o documento.'

rep(old21, new21)
rep('impossibilidade cronológica do Ofício 02/2026 — quatro marcas', 'impossibilidade cronológica do Ofício 02/2026 — três camadas')

open(p, 'w', encoding='utf-8').write(s)
print('done')
