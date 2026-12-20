# Pracinha

> **Motor novo (extensão do Muse, local):** rode
> `PORT=8001 python -m novo servidor-motor`. O
> `uvicorn worker_cortes:app` é o worker antigo: ele não tem
> `/produzir`, `/pesquisar`, `/baixar`, `/cortar` nem `/editar`.

Atendimento automático das DMs do Instagram (`@el_john_john04`) e da página do Facebook,
com venda do "Método Pracinha — manual analítico" por Mercado Pago.

## O que faz

- Responde DM e comentário (texto, imagem, áudio não), com resposta humana e fallback.
- Qualifica a conversa: detecta intenção de compra, manda a capa, o botão de pagamento e o link.
- Entrega o PDF depois do pagamento (anexo no direct ou link assinado com validade de 24h).
- Fila de lembretes: follow-up de 60 min e Pix parado de 40 min (cancela quando a pessoa paga).
- Pede o WhatsApp para o Dr. John retornar e guarda o lead.
- Painel do dono em `/painel`: funil, conversas, raio-x, laboratório, posts, pausar bot e responder na mão.
- Fila de posts do feed: o dono joga foto + legenda no painel e o sistema publica sozinho
  nos horários configurados (`POST_HORARIOS`, padrão `08:00,12:00,19:00`, fuso de Brasília).
  Foto pode ser enviada pelo painel (vai para o bucket `posts` do Supabase) ou colada como URL.

## Como rodar

```bash
pip install -r requirements.txt
# motor novo (extensão do Muse):
python -m novo servidor-motor
# worker antigo (sem /produzir, /pesquisar, /baixar, /cortar, /editar):
uvicorn worker_cortes:app --reload --port 8001
```

Variáveis obrigatórias: `META_VERIFY_TOKEN`, `IG_ID`, `IG_ACCESS_TOKEN`, `APP_SECRET`,
`PUBLIC_URL`, `SUPABASE_URL`, `SUPABASE_KEY`, `MP_ACCESS_TOKEN`, `MP_WEBHOOK_SECRET`,
`KIT_PRECO_VALOR`. Opcionais: `PAINEL_SENHA`, `ALERTA_WEBHOOK`, `DATA_DIR`, `DRY_RUN`,
`OFFER_AUDITORIA_PRECO`, `POST_HORARIOS`, `POSTS_SEGREDO`. Opcionais de posts:
`POST_HORARIOS` (lista `HH:MM` separada por vírgula) e `POSTS_SEGREDO` (chave do tique
externo; sem ela vale `PAINEL_SENHA`).

## Publicação agendada no Instagram

O Render gratuito hiberna sem tráfego, então o relógio dos posts não pode ser só o loop
interno. Solução: um cron externo grátis (cron-job.org) chama o tique a cada 5 minutos:

```
GET https://SEU-SITE/tique/posts
```

O endpoint acorda o serviço, publica o que venceu e devolve `{"ok": true, "pendentes": N}`.
Sem `POSTS_SEGREDO` o tique é aberto — ele só publica post cuja hora já passou, então não
dá para adiantar publicação por ele. Definindo `POSTS_SEGREDO`, o tique passa a exigir
`?chave=...`. O loop interno (`_loop_agenda`) e o webhook também processam a fila quando o
serviço está acordado — o tique é só a garantia de que ele acorde.

A fila fica no bucket `docs` do Supabase (`fila-posts.json`), porque o disco do Render é
apagado a cada publicação. Antes de publicar, o post é reservado (`status=publicando`),
para que dois pedidos simultâneos não publiquem o mesmo post duas vezes.

O token do Instagram precisa da permissão `instagram_content_publish` e o `IG_ID` deve
ser o ID numérico do usuário profissional (não `me`) para a publicação funcionar.

## Aviso quando o bot falha

Quando um envio é recusado, a fila de lembretes trava ou uma rota estoura, o bot manda uma
mensagem no WhatsApp do dono com o tipo do erro. O número fica em `ALERTA_WHATSAPP`
(padrão `554899880030`, o número que o CallMeBot ativou) e precisa de um canal configurado:

- **CallMeBot** (grátis, 2 minutos): mande `I allow callmebot to send me messages` para
  `+34 644 66 32 62` no WhatsApp, receba a chave e coloque em `CALLMEBOT_KEY`.
- **WhatsApp Cloud API**: `WA_PHONE_ID` + `WA_TOKEN`.
- **Sem WhatsApp**: `ALERTA_WEBHOOK` (Discord, Slack, Telegram) recebe o mesmo texto.

O mesmo aviso não repete por 5 minutos, para não virar enxurrada quando a Meta cai.

## Limites conhecidos

- Roda em **uma instância só**: dedup de mensagem, histórico curto, limite de ritmo e mute
  ficam em memória. O estado do WhatsApp e a fila de lembretes vão para arquivo.
- Áudio não é transcrito: o modelo usado só entende texto.
- O arquivo de estado vive no disco do Render, que é recriado a cada deploy.

## Extensão do Muse

O motor é o lado pesado da extensão: o Muse manda a requisição e ele
pesquisa, baixa, corta em clipes de 3–5s, narra, monta e confere. As
rotas são `GET /ferramentas`, `POST /pesquisar`, `POST /baixar`,
`POST /cortar` e `POST /editar`, com `X-Cortes-Chave`. O contrato
completo está em [`EXTENSAO-MUSE.md`](EXTENSAO-MUSE.md); o fluxo do
Muse e a fila/publicação ficam no repo `pracinha`.

```bash
python -m novo servidor-motor
```

Se o bot estiver na mesma máquina, suba o motor em outra porta
(`PORT=8001 python -m novo servidor-motor`) e ponha
`CORTES_URL=http://127.0.0.1:8001` no bot. No Render, cada serviço tem
a própria URL e a porta 8000 interna.

## Testes

```bash
python -m pytest tests -q
```

Nenhum teste fala com Supabase, Mercado Pago ou modelo de verdade (`tests/conftest.py`).

## Documentos

- `docs/APP_REVIEW.md` — SQL do banco, permissões da Meta, roteiro do vídeo de revisão.
- `AGENTS.md` — convenções para quem for mexer no código.
