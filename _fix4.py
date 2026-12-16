# -*- coding: utf-8 -*-
p = 'peticao-relatorio-ciclo1-12vara.md'
s = open(p, encoding='utf-8').read()

old = '**coincidências que só se explicam assim**: o Ofício parece ter narrado os próprios atos processuais como se fossem conduta do executado. As datas declaradas **coincidem com o andamento processual**, não com os contatos reais de 07 e 08/05.'
new = '**coincidências que só se explicam assim**: o Ofício, juntado em 12/05, narra como decorridos atos que só se realizaram em 14 e 15/05 — o que só é possível de duas formas: redigido após esses eventos com datas retroagidas, ou tendo por "fatos" os próprios atos processuais (a manifestação ministerial e a devolução ordenada) travestidos de conduta do executado. Em qualquer das hipóteses, **a base fática do Ofício é fabricada**. As datas declaradas **coincidem com o andamento processual**, não com os contatos reais de 07 e 08/05.'

assert old in s
s = s.replace(old, new, 1)
open(p, 'w', encoding='utf-8').write(s)
print('done')
