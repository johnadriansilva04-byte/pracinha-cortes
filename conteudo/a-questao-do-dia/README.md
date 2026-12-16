# A Questão do Dia

Série de posts de pergunta única: um card com uma pergunta curta, feita a partir da
notícia do dia de **tecnologia e segurança**, para o seguidor responder nos comentários.

Diferente das outras séries, esta **não é escrita à mão**: `questao.py` lê os feeds
de notícia, o modelo formula a pergunta, o card é desenhado e o post entra na fila.

## Como sai

1. `questao._noticias()` lê os feeds de tecnologia (G1 Tecnologia, Olhar Digital,
   Canaltech, Folha Tec) e só aceita manchete que toque num tema de `TEMAS`
   (golpe, vazamento, privacidade, IA, aplicativo, banco digital...).
2. A manchete escolhida não pode estar em `docs/questoes.json` (bucket `docs` do Supabase),
   que guarda os links já usados.
3. O modelo escreve `pergunta` (até 110 caracteres) e `legenda` (3 a 4 linhas).
4. `questao._card()` desenha o PNG 1080×1080: kicker verde, pergunta em branco, rodapé
   com o nome do Dr. John e o endereço do site.
5. A imagem sobe para o bucket público `posts` e o post entra na fila (`posts.agendar`),
   no próximo horário livre de `POST_HORARIOS`.

## Quando roda

- **Automático:** todo tique de `/tique/posts` chama `questao.do_dia()`, que cria no
  máximo uma questão por dia (controle em `ultimo_dia`). Desligar: `QUESTAO_AUTO=0`.
- **Na mão:** botão "gerar questão do dia" na aba Posts do painel, ou
  `POST /painel/questao?chave=...`.

## Regras da série

- Uma pergunta só, sem alternativa e sem "a) b) c)".
- A pergunta tem que se sustentar sozinha: quem vê o card não leu a notícia.
- Nada de ataque a pessoa, partido ou empresa. Assunto: dinheiro, trabalho, tecnologia,
  comportamento, burocracia.
- A legenda sempre fecha chamando pra comentar e lembrando o manual no link da bio.

## Arquivos

- `questao.py` — gerador (feeds, modelo, card, upload, fila).
- `assets/fontes/` — DejaVu Sans e DejaVu Sans Bold usadas no card.
