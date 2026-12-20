# Extensão do Muse — motor (`pracinha-cortes`)

Este repositório é o **motor** da extensão do Muse. O Muse não fala
com ele direto no fluxo normal: fala com o bot (`pracinha`), que expõe
`/muse/*` e chama estas rotas com `X-Cortes-Chave`. O contrato completo,
com o fluxo de sete passos e os exemplos, está no
[`EXTENSAO-MUSE.md` do bot](https://github.com/johnadriansilva04-byte/pracinha/blob/main/EXTENSAO-MUSE.md).

O motor não cria nada sozinho. Ele só executa requisição: pesquisa,
baixa, corta, edita, entrega. Quem pensa, escolhe e aprova é o Muse.

## Rotas

Todas as ações são `POST` JSON, com o cabeçalho:

```
X-Cortes-Chave: <CORTES_CHAVE>
```

Sem `CORTES_CHAVE` configurada, a rota fica aberta (só para instalação
local); com ela configurada, chave errada responde **403**.

### `GET /ferramentas`

Manifesto dos três motores, sem segredo. Também em `GET /`.

### `POST /pesquisar`

```json
{"roteiro": {"tema": "...", "roteiro": "...", "busca": ["..."],
             "termos": ["..."], "termos_obrigatorios": ["..."],
             "termos_proibidos": [], "cenas": [{"visual": "acao"}],
             "cta": "..."}}
```

Devolve `{"roteiro": {...}, "candidatos": [{identificador, titulo,
licenca, pontos, url_item}]}`. Não baixa nada.

### `POST /baixar`

```json
{"candidato": {"identificador": "...", "titulo": "...",
               "licenca": "...", "pontos": 10},
 "roteiro": { ... o mesmo ... }}
```

Baixa o menor mp4 do item, prova o stream com ffprobe e guarda o
caminho local. Devolve `{identificador, titulo, licenca, duracao_s,
tema_aprovado, aprovado}`.

### `POST /cortar`

```json
{"identificador": "...", "roteiro": { ... },
 "segundos": 50, "tamanho": 4, "maximo": 16}
```

Acha as melhores janelas do filme, corta em clipes de 3–5s em 9:16 e
sobe cada clipe para o cofre. Devolve `{identificador, filme,
janelas_aprovadas, clipes: [{indice, url, inicio_s, duracao_s,
visual, nota}]}`.

### `POST /editar`

```json
{"identificador": "...", "roteiro": { ... },
 "clipes": [1, 3, 4, 7, 9, 10],
 "serie": "brasil", "quando": "2026-12-21T07:00:00-03:00",
 "chave": "brasil-2026-12-21-0700", "nome": "Brasil"}
```

Junta os clipes escolhidos, narra, legenda, monta com música, tira a
capa e confere item a item. Devolve `{chave, serie, nome, quando, tema,
video, capa, duracao_s, filme, licenca_filme, conferencia, clipes,
legenda, origem}`. Se a conferência reprovar, responde **500** com o
motivo; nada é entregue torto em silêncio.

## Um render por vez

O motor tem uma trava única. Se já houver render, as rotas respondem
**409** com `{"erro": "motor ocupado, um render por vez"}`. O bot
devolve o mesmo ao Muse; espere e repita.

## Subir

```bash
pip install -r requirements.txt   # precisa de ffmpeg no PATH
python -m novo servidor-motor     # porta 8000
```

No Render, use o `Dockerfile` da raiz (motor novo). O
`Dockerfile.cortes` é o worker antigo (`/reel`, `/cortar`,
`/trabalhar`) e não tem `/pesquisar`, `/baixar`, `/cortar`,
`/editar` nem `/produzir` do jeito novo.

## Verificação

```bash
curl -s http://127.0.0.1:8000/ferramentas
curl -s http://127.0.0.1:8000/saude
```
