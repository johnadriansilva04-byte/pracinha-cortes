# Pracinha — motor de vídeo

Pesquisa, baixa, corta em clipes de 3–5s, narra, monta e confere o episódio. É o
lado pesado do Pracinha, separado do bot: o bot (`pracinha`) enfileira e publica;
este repo produz o vídeo. Precisa de ffmpeg.

## Como rodar

Roda na máquina do dono, dentro do `docker-compose.local.yml` do repo `pracinha`
(serviço `motor`, porta 8001). Sozinho:

```bash
pip install -r requirements.txt   # precisa de ffmpeg no PATH
python -m novo servidor-motor     # porta 8000
```

O `uvicorn worker_cortes:app` é o worker antigo, sem `/pesquisar`, `/baixar`,
`/cortar` nem `/editar`. Fonte da verdade do deploy:
[`docs/OPERACAO-LOCAL.md`](https://github.com/johnadriansilva04-byte/pracinha/blob/main/docs/OPERACAO-LOCAL.md).

## Como testar

```bash
python -m pytest -q
```

A suíte não fala com Supabase, Mercado Pago nem modelo de verdade: `tests/conftest.py`
apaga as chaves e isola os arquivos de estado em `tmp_path`. Se um teste precisar de
rede, ele está errado. Um teste novo entra no arquivo do módulo que ele cobre
(`tests/test_<modulo>.py`).

Aqui só mora teste do motor. Teste de bot (webhook, painel, vendas, `questao`) fica
no repo do bot: copiado para cá ele não coleta e a suíte fica vermelha de graça.

## Mapa dos módulos

- `novo/servidor.py`: servidor do motor (`http.server`), rotas `/produzir`,
  `/pesquisar`, `/baixar`, `/cortar`, `/editar`, `/imagem`, `/ferramentas` e
  `/saude`. Uma trava só: um render por vez.
- `novo/produzir.py`: o `Motor` — recebe vaga + roteiro e amarra o pipeline.
- `novo/fontes.py`, `novo/melhores.py`, `novo/clipes.py`, `novo/midia.py`:
  busca material licenciado, escolhe o melhor trecho, corta em 3–5s e mexe em
  áudio/vídeo com ffmpeg. `novo/fala.py` normaliza o texto da narração;
  `novo/imagens.py` gera imagem quando o roteiro pede.
- `coleta.py`, `busca.py`, `baixar.py`, `cinema.py`, `video.py`, `montagem.py`:
  a geração antiga da coleta e da montagem, ainda usada pelo `worker_cortes.py`.
- `narracao.py`, `voz_kokoro.py`, `voz_local.py`, `musica.py`, `tema.py`: voz
  (Kokoro como padrão, edge/piper de reserva), trilha e tema visual.
- `roteirista.py`, `series.py`, `vitrine.py`, `material_livre.py`: roteiro,
  catálogo de séries e material de apoio.
- `editor.py`, `entrega.py`, `worker_cortes.py`: o worker antigo (`/reel`,
  `/cortar`, `/trabalhar`). Não é o que está no ar.
- `cofre.py`, `inventario.py`, `posts.py`, `cortes.py`, `vendas.py`: estado no
  Supabase e a fila. Todo módulo de estado delega para `cofre.py`.
- `top.py`, `padrao.py`: cópias mortas herdadas do bot (zap, votos e voz
  já foram removidos).
  do bot. Não são usadas pelo motor.

## Convenções

- Código, nomes e mensagens em português do Brasil; docstring curta explicando o
  porquê, não o como.
- Estado persistente: `def _ler()` e `def _gravar()` delegando para `cofre.ler` /
  `cofre.gravar`. Sem nuvem configurada, `_ler` devolve o vazio do tipo (ou o
  `padrao` que o módulo mantém em memória). Nunca levante exceção por falta de nuvem.
- Rede só com `httpx`; todo cliente tem timeout. Em teste, o cliente é trocado
  por `httpx.MockTransport`.
- Um render por vez: a trava do `novo/servidor.py` responde 409 quando ocupado.
- Segredo que falta fecha a porta (403), não abre.
- **O motor não chama LLM.** Decisão criativa é do Muse; medição é ffmpeg +
  heurística. Se der vontade de importar `modelo.py` dentro de `novo/`, a
  resposta é não: cada vídeo tem que sair sem gastar token.
- Erro de pedido é **422** com `codigo`, `campo`, `acao` e `detalhes`
  (`novo/erros.py`); erro do motor é 500. Quem comanda é uma IA: com 500 ela
  acha que quebrou e repete o mesmo payload; com 422 ela corrige de primeira.
- A legenda se ancora em `voz["frases_tempo"]` (duração real de cada frase),
  nunca na contagem de palavras — é isso que impede a deriva ao longo do vídeo.
- A abertura tem gancho: os 2 primeiros segundos levam push-in de 8% e cor mais
  viva (`GANCHO_S`, `ZOOM_GANCHO` em `novo/midia.py`). O zoom é feito no `scale`
  com `eval=frame`; `crop` trava `w`/`h` no init e não anima.
- A trilha sobe +5dB nos últimos 3s (`SALTO_CTA`), **depois** do
  `sidechaincompress`: subir antes do compressor não muda nada, ele come a
  diferença. A conferência exige o stem acima de -40dB (`musica_audivel_stem`).

## Deploy

Local, sem serviço de nuvem. O motor é o serviço `motor` do
`docker-compose.local.yml` do repo `pracinha` (build em `../pracinha-cortes`,
porta 8001 para fora, 8000 dentro da rede do compose). Não existe `render.yaml`,
não existe plano free, não existe hibernação.

- `Dockerfile` da raiz — motor novo (`python -m novo servidor-motor`).
- `Dockerfile.cortes` — worker antigo, sem as rotas novas. Não use.
- `CORTES_CHAVE` precisa ser **o mesmo valor** no `.env` deste repo e no do bot;
  chave diferente = 403 em tudo.
- `CORTES_URL=http://motor:8000` no bot, dentro da rede do compose.
- `/saude` existe para o healthcheck do compose e para o vigia — não para acordar
  nuvem. O endereço público (`https://app.pracinha.online`) é do bot; o motor não
  precisa de endereço público.

Variáveis em `.env.example`.
