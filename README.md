# Pracinha — motor de vídeo

> **Onde roda:** na máquina do dono, como serviço `motor` do
> `docker-compose.local.yml` do repo `pracinha` (porta 8001 para fora, 8000 dentro
> da rede do compose). Sem nuvem, sem mensalidade, sem hibernação. O endereço
> público `https://app.pracinha.online` é do bot; o motor não precisa de endereço
> público. Fonte da verdade: `docs/OPERACAO-LOCAL.md` no repo `pracinha`.

Este repo não atende DM, não vende e não publica nada. Ele é o lado pesado da
extensão do Muse: pesquisa, baixa, corta em clipes de 3–5s, narra, monta e
confere. Quem enfileira e publica é o bot, no repo `pracinha`.

## O que faz

- `POST /pesquisar` — procura material licenciado (archive.org, Pexels, Pixabay)
  e devolve candidatos com título, licença e id.
- `POST /baixar` — baixa o candidato escolhido e informa duração e licença.
- `POST /cortar` — corta o filme em clipes de 3–5s de partes diferentes.
- `POST /editar` — narra, queima legenda, monta 9:16, põe trilha, tira capa e
  confere item a item.
- `POST /imagem` — gera imagem quando o roteiro pede (nunca no lugar de vídeo).
- `POST /produzir` — pipeline completo a partir de vaga + roteiro aprovado.
- `GET /ferramentas` — manifesto das rotas. `GET /saude` — healthcheck.

Um render por vez: ocupado responde 409 na hora, em vez de enfileirar trabalho
invisível.

## Como rodar

O caminho normal é pelo compose do bot, dentro da pasta `pracinha`:

```bash
./atualizar.sh          # Windows: .\atualizar.ps1
```

Ele clona ou atualiza este repo ao lado e sobe o motor junto. Sozinho:

```bash
pip install -r requirements.txt   # precisa de ffmpeg no PATH
python -m novo servidor-motor     # porta 8000
```

O `uvicorn worker_cortes:app` é o worker antigo (`/reel`, `/cortar`,
`/trabalhar`): não tem `/produzir`, `/pesquisar`, `/baixar`, `/cortar` nem
`/editar` do jeito novo. O `Dockerfile.cortes` também é o antigo — o deploy usa o
`Dockerfile` da raiz.

## Variáveis

- `CORTES_CHAVE` — **o mesmo valor** do `.env` do bot. Chave diferente = 403.
- `SUPABASE_URL`, `SUPABASE_KEY` — cofre dos JSONs e bucket público dos vídeos.
- `PEXELS_KEY`, `PIXABAY_KEY` — opcionais; sem elas sobra o archive.org.
- `PIPER_MODEL`, `PIPER_TETO_SEG` — voz local de reserva.
- `VOZ_RATE`, `VOZ_PITCH`, `LEGENDAS_NO_VIDEO` — voz e legenda queimada.
- `PRACINHA_TETO_RENDER_SEG`, `PRACINHA_TETO_TRABALHO_SEG` — tetos de tempo.
- `LLM_RESERVA_URL`, `LLM_RESERVA_KEY`, `LLM_RESERVA_MODEL` — modelo de reserva
  do `modelo.py`.
- `DATA_DIR` — onde ficam os arquivos de trabalho (no compose, `/data`).

Lista completa e comentada em [`.env.example`](.env.example).

## Testes

```bash
python -m pytest tests -q
```

Nenhum teste fala com Supabase, Mercado Pago ou modelo de verdade
(`tests/conftest.py` apaga as chaves). Parte da suíte ainda importa módulos do bot
(`app`, `questao`, `pagamento`...) e não coleta neste repo — veja a pendência no
`AGENTS.md`.

## Documentos

- [`EXTENSAO-MUSE.md`](EXTENSAO-MUSE.md) — contrato das rotas `/muse/*` e `/pesquisar`, `/baixar`, `/cortar`, `/editar`.
- `docs/APP_REVIEW.md` — SQL do banco, permissões da Meta, roteiro do vídeo de revisão.
- `AGENTS.md` — convenções para quem for mexer no código.
