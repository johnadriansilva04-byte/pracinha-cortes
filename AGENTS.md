# Pracinha

Bot de Instagram/Facebook que atende no direct, vende o Método Pracinha pelo
Mercado Pago e publica vídeos sozinho. O painel do dono é a mesma aplicação
FastAPI: uma página só, servida em `/painel`.

## Como rodar

```bash
pip install -r requirements.txt
uvicorn app:app --reload          # bot + painel
python configurar.py https://seu-dominio   # valida o token e assina o webhook
```

O motor de cortes é um serviço separado (precisa de ffmpeg):

```bash
uvicorn worker_cortes:app --reload
```

## Como testar

```bash
python -m pytest -q
```

A suíte não fala com Supabase, Mercado Pago nem modelo de verdade: `tests/conftest.py`
apaga as chaves e isola os arquivos de estado em `tmp_path`. Se um teste precisar de
rede, ele está errado. Um teste novo entra no arquivo do módulo que ele cobre
(`tests/test_<modulo>.py`).

## Mapa dos módulos

- `app.py`: webhooks da Meta, rotas do painel, fila de publicação e o laço do dia.
- `painel.py`: monta os números do painel; `painel_arte.py` guarda o HTML/CSS/JS.
- `publicacao.py`: fala com o Graph (container, carrossel, reels, Página).
- `cofre.py`: lê e grava os JSONs no Supabase Storage. Todo módulo delega para cá.
- `posts.py`, `cortes.py`, `lotes.py`, `inventario.py`: fila, pedidos e esteira.
- `cinema.py`, `roteirista.py`, `narracao.py`: o vídeo (dossiê, voz,
  legenda queimada). Sem capa colorida nem arte gerada na abertura:
  primeiro quadro é filme/foto e a capa é foto da caixa ou quadro bom.
  `worker_cortes.py` amarra o pipeline.
- `novo/clipes.py`: pedaços de 3–5s do filme para o Muse conferir antes
  da edição. `novo/produzir.py` ganhou `pesquisar`, `baixar`, `cortar`
  e `editar`; `novo/servidor.py` expõe as rotas da extensão. Contrato
  em `EXTENSAO-MUSE.md`.
- `brain.py`, `inspecao.py`, `palavras.py`: resposta do bot e defesa contra prompt.
- `metodo.py`, `pagamento.py`, `vendas.py`: produto, checkout e entrega.
- `emergencia.py`, `presenca.py`, `ausencia.py`, `autonomia.py`: freios e limites.

## Convenções

- Código, nomes e mensagens em português do Brasil; docstring curta explicando o
  porquê, não o como.
- Estado persistente: `def _ler()` e `def _gravar()` delegando para `cofre.ler` /
  `cofre.gravar`. Sem nuvem configurada, `_ler` devolve o vazio do tipo (ou o
  `padrao` que o módulo mantém em memória). Nunca levante exceção por falta de nuvem.
- Rede só com `httpx`; todo cliente tem timeout. Em teste, o cliente do app é
  trocado por `httpx.MockTransport`.
- Nada de publicar duas vezes: a fila usa `posts.reservar` e os canais já feitos
  ficam em `canais_ok`.
- Segredo que falta fecha a porta (403), não abre.

## Deploy

`render.yaml` sobe o motor com o `Dockerfile` da raiz
(`python -m novo servidor-motor`). O bot é o outro repo, `pracinha`.
O `Dockerfile.cortes` é o worker antigo e não tem as rotas novas.
Variáveis em `.env.example`. O plano free dorme: o `/saude` do motor
existe para o Render acordar o serviço.
