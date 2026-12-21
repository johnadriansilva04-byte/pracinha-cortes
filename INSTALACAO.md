# Instalação — motor do Pracinha

Este repo é o motor: ele não atende DM, não vende e não publica. A instalação
completa (Supabase, Meta, Mercado Pago, túnel e o bot) está em
[`INSTALACAO.md` do repo `pracinha`](https://github.com/johnadriansilva04-byte/pracinha/blob/main/INSTALACAO.md).

O que importa para o motor:

- Ele roda como serviço `motor` do `docker-compose.local.yml` do repo `pracinha`,
  buildado a partir de `../pracinha-cortes`. Não se sobe sozinho na máquina do dono.
- `CORTES_CHAVE` precisa ser **o mesmo valor** do `.env` do bot. Chave diferente = 403.
- O bot fala com ele por `CORTES_URL=http://motor:8000`, na rede do compose. O motor
  não precisa de endereço público.
- O `Dockerfile` da raiz é o motor novo (`python -m novo servidor-motor`). O
  `Dockerfile.cortes` é o worker antigo e não tem `/pesquisar`, `/baixar`, `/cortar`
  nem `/editar`.
- Precisa de ffmpeg: o `Dockerfile` instala; rodando fora do Docker, tenha no PATH.

Resultado esperado: `GET http://localhost:8001/saude` responde `ok`, e
`POST /ferramentas` (ou `GET`) devolve o manifesto com as rotas do motor.

Nada aqui é nuvem: não existe Render, não existe plano free, não existe hibernação.
