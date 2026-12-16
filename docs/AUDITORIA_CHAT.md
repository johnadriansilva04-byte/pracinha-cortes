# Auditoria do chat

Um assunto por mensagem. Quem chega primeiro na lista vence, e o app responde só
por aquele caminho. Esta tabela é gerada do próprio código: se uma palavra mudar
lá, ela muda aqui.

## Ordem de precedência

1. `pessoa`
2. `brio`
3. `bot`
4. `identidade`
5. `inscricao`
6. `serie`
7. `venda`
8. `seguranca`
9. `curso`
10. `pesquisa`
11. `grade`
12. `saudacao`

## Palavras e o que elas abrem

| Palavra | Assunto | Quem responde |
| --- | --- | --- |
| brio, brioooo, brioo | brio | brio |
| seguranca, raio x, raio-x, exposicao, to vazando, me testa | fluxo | seguranca |
| curso, hackers, hackers do bem | fluxo | curso |
| metodo, kit, manual | venda (kit) | bloco de venda |
| pesquisa, artigo, artigos, dossie, zenodo | fluxo | pesquisa |
| REPLICA | série replica | direct da série |
| ARQUIVO | série cinema | direct da série |
| TRINCHEIRA | série guerra | direct da série |
| PAIS | série brasil | direct da série |
| FUTURO | série questao | direct da série |
| GOLPE | série social | direct da série |
| CAIXA | série reversa | direct da série |
| EUGENIA | série eugenia | direct da série |
| manual, metodo, kit, pdf, apostila | venda OFFER_KIT | bloco de venda |
| auditoria, auditar, analise do caso, meu caso, meu processo | venda OFFER_AUDITORIA | bloco de venda |
| bot, atendimento automatico, chatbot, automacao, robo | venda OFFER_BOT | bloco de venda |
| brio, desafio, me testa, testa meu, testa minha, quero ver | brio | teste de três desafios |
| falar com o dr, falar com dr, falar com o doutor, falar com doutor, chamar o dr, chamar o doutor, falar com o john, chamar o john, atendente, humano, me liga, pode me ligar, ligar para mim, me chama no zap, me chama no whatsapp | pessoa | aviso ao Dr. John |
| quero me inscrever, me cadastra | inscricao | formulário de inscrição |

## O que o bot nunca faz

- Não fala de item que não está pronto: sem preço ou link, a oferta não entra no
  prompt, não entra no intervalo comercial e não vira link de pagamento.
- Não dá link de pagamento de um produto quando a pessoa pediu outro: só o kit tem
  checkout; auditoria e atendimento passam pelo Dr. John.
- Não herda link: cada peça comercial leva o link do seu próprio item.
- Não cita preço fixo no código: o valor vem de `KIT_PRECO_VALOR`, o mesmo do
  checkout. Sem preço, a frase do valor sai da resposta.
- Não vende no meio do teste do brio, nem no meio da inscrição, nem para quem pediu
  para falar com o Dr. John.
- Não inventa desconto, prazo, resultado nem orientação jurídica.

## Como entra um item novo (afiliado)

1. Acrescente o item em `vendas.CATALOGO`, com `chave`, `nome`, `palavras`,
   `preco_env` e `link_env`.
2. Defina as variáveis: `<CHAVE>_PRECO` e `<CHAVE>_LINK` (ou `<CHAVE>_NOME`).
3. Enquanto não houver preço ou link, o item fica invisível para o chat.
4. Para o intervalo comercial, acrescente a peça em `comercial.PECAS` com a mesma
   `chave`: ela só vai ao ar quando o item estiver pronto.
5. Rode `python3 -m assunto` e confira a tabela; rode os testes.
