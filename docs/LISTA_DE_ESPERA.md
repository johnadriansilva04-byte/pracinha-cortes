# Lista de espera — "Adote um Pracinha" (handoff)

Spec para implementar no bot. O PDF do Método Pracinha (versão nova, já no
Supabase) revela no último capítulo uma palavra-senha e o fluxo de fila.

## Modelo do produto (importante — mudou)

- **Método Pracinha (PDF)** — à venda agora. É a camada de informação E a
  especificação: o livro ensina o método e o caminho de instalação.
- **O código-fonte do sistema** — liberado para a fila a partir de
  **4 de maio de 2027**. NÃO é plataforma/assinatura: o comprador recebe
  o código e instala o próprio Pracinha no próprio Instagram/Facebook,
  geralmente entregando PDF + código a um agente de IA que instala.
- A fila "adote um pracinha" é para a **liberação do código**.

## A palavra-senha

**`prova viva`** — só existe no final do PDF. **Não publicar em post,
comentário, legenda ou story**: ela é a prova de que a pessoa leu o livro
até o fim. Se vazar, a fila perde o filtro.

## O fluxo

1. A pessoa manda a palavra no direct do Instagram (ou Messenger).
2. O Pracinha responde com **dois comandos/botões**:
   - **Adotar um Pracinha**
   - **Agora não**
3. Se "adotar": o bot pede **somente nome e e-mail** (o mínimo para
   contato). Nada mais. Nada é cobrado antes da liberação do código.
4. Confirmar o cadastro e dizer que a pessoa está na fila — a partir de
   **4 de maio de 2027** o código começa a ser liberado, na ordem da
   fila, e ela recebe o acesso direto.
5. Se "agora não": encerrar com educação, sem pressão. (Se a pessoa
   mandar a palavra de novo depois, o fluxo reabre.)

## Onde guardar

Sugestão: arquivo `espera.jsonl` + tabela Supabase (ex.: `pracinha_espera`)
com colunas `nome`, `email`, `plataforma`, `sender`, `criado_em`. Expor
no painel (aba própria ou seção em Leads) para o dono ver a fila crescer.

## Renomeação do produto (aproveitar o mesmo deploy)

O produto vendido hoje é o **Método Pracinha** (o PDF). Não é "manual".
Trocar nos textos voltados ao cliente:

- "Comprar o manual" / "Ver o manual" / "manual analítico" →
  "Método Pracinha" / "o método"
- `comercial.py`: "Manual analítico do Método Pracinha" → "Método
  Pracinha"
- `arco.py`: "chamando para o manual" → "chamando para o método"
- `app.py`: mensagem de entrega "manual analítico" → "Método Pracinha";
  `filename=` do PDF → `metodo-pracinha.pdf`
- `painel.py`: cartão "MANUAL DO MÉTODO" → "MÉTODO PRACINHA"
- Manter `manual` como palavra-gatilho em `palavras.py` (clientes antigos
  ainda vão digitar), mas o fluxo se chama `metodo`.
- Nomes internos (`KIT_PDF`, `link_do_manual`, objeto
  `metodo-pracinha-manual-analitico.pdf` no bucket) podem ficar — são
  invisíveis pro cliente.

## Testes

- Palavra exata "prova viva" (e variações de caixa/acento) abre o fluxo.
- "Adotar" → pede nome → pede e-mail → grava → confirma.
- "Agora não" → encerra sem gravar.
- Palavra no meio de frase longa também deve pegar (match por
  substring normalizada, como os outros gatilhos).
