# Instalação — o Pracinha no seu nome

Este arquivo é a especificação da instalação. Quem lê é o agente de IA que vai
montar o sistema: cada passo tem o resultado esperado, para o agente conferir se
deu certo antes de seguir.

São dois serviços no Render, um projeto no Supabase e dois aplicativos na Meta.

## O que você vai precisar

- Conta no GitHub, no Render, no Supabase e no Mercado Pago.
- Página do Facebook e conta do Instagram profissional (para o chat).
- Uma chave de modelo compatível com a API da OpenAI (Cloudflare, OpenAI ou outra).
- O código deste repositório.

## Passo 1 — Supabase

1. Crie um projeto. Guarde `SUPABASE_URL` e a chave de serviço em `SUPABASE_KEY`.
2. Abra o SQL Editor e rode `sql/esquema.sql`. Resultado: as tabelas `leads`,
   `compras` e `mensagens` aparecem no Table Editor, vazias.
3. Em Storage, crie dois buckets:
   - `posts`, **público** — recebe as imagens e os vídeos dos posts.
   - `docs`, **privado** — guarda o PDF do kit, entregue por link assinado.
4. Suba o PDF do kit em `docs` com o nome `metodo-pracinha-manual-analitico.pdf`
   (ou ajuste `KIT_OBJETO`).

## Passo 2 — Render, serviço do bot

Serviço web, runtime Docker, a partir deste repositório. O `Dockerfile` já traz
ffmpeg, fontes e as dependências.

Variáveis obrigatórias:

| Variável | Para que serve |
| --- | --- |
| `SUPABASE_URL`, `SUPABASE_KEY` | banco e Storage |
| `PUBLIC_URL` | endereço público deste serviço |
| `PAINEL_SENHA` | senha do painel e do endpoint de publicação |
| `POSTS_SEGREDO` | assina os links de publicação do painel |
| `META_VERIFY_TOKEN` | verificação do webhook da Meta |
| `APP_SECRET` | valida a assinatura das mensagens da Meta |
| `IG_ID`, `IG_ACCESS_TOKEN` | publicar e responder no Instagram |
| `PAGE_ID`, `PAGE_ACCESS_TOKEN` | página do Facebook |
| `LLM_MODEL`, `LLM_BASE_URL`, `CF_API_TOKEN` ou `MODEL_API_KEY` | modelo que escreve as legendas |
| `CORTES_URL`, `CORTES_CHAVE` | motor de vídeo (passo 3) |
| `MP_ACCESS_TOKEN`, `MP_WEBHOOK_SECRET` | Mercado Pago |
| `KIT_PRECO_VALOR`, `KIT_SEGREDO` | preço do kit e assinatura do link de entrega |
| `MANUAL_LINK` | link do manual que o chat oferece (opcional) |

Resultado esperado: `GET /healthz` responde 200 e o painel abre em `/painel`.

## Passo 3 — Render, serviço do motor de vídeo

Segundo serviço web, mesmo repositório, comando de início:

```
uvicorn worker_cortes:app --host 0.0.0.0 --port $PORT
```

Variáveis: `CORTES_CHAVE` (**o mesmo valor** do serviço do bot), `SUPABASE_URL`,
`SUPABASE_KEY`.

O motor é quem grava todo vídeo: corta filme do acervo em 9:16, monta o reel com
narração e sobe o mp4 no bucket `posts`. O bot só pede e recebe o endereço.

Resultado esperado: `GET /saude` responde `{"ok": true, "filmes": N}` e
`POST /reel` com a chave devolve `{"ok": true, "video": "https://..."}`.

## Passo 4 — Meta

1. Crie o aplicativo no Meta for Developers, tipo empresa.
2. Adicione o produto Instagram Graph API e conecte a conta profissional.
3. Webhook: `https://SEU-BOT.onrender.com/webhook`, com o mesmo
   `META_VERIFY_TOKEN` das variáveis. Assine os eventos de mensagem.
4. Peça as permissões de mensagem e de publicação de conteúdo.
5. Gere o token de longa duração e ponha em `IG_ACCESS_TOKEN`.

Resultado esperado: mandar "oi" no direct faz o bot responder em segundos.

## Passo 5 — Mercado Pago

1. Crie a aplicação e copie o access token para `MP_ACCESS_TOKEN`.
2. Webhook de pagamento para `https://SEU-BOT.onrender.com/mp/webhook`.
3. Guarde o segredo do webhook em `MP_WEBHOOK_SECRET`.

Resultado esperado: uma compra de teste aparece em `compras` e o comprador
recebe o link assinado do PDF.

## Passo 6 — Conferir se está tudo de pé

- `GET /healthz` → 200.
- `GET /saude` no motor → `ok`.
- Painel: contadores de leads, inscritos, compras e receita aparecem.
- Um post de teste sai com imagem ou vídeo do bucket `posts`.

Se algum passo falhar, o motivo aparece no log do serviço: cada módulo imprime o
que faltou antes de desistir.
