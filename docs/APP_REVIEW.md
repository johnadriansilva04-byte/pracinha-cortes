# App Review da Meta — o que enviar

Objetivo: sair do modo desenvolvimento e atender qualquer pessoa que mande mensagem
no Instagram `@el_john_john04` ou na página "Viciados NO Sucesso".

## 1. Tabelas no Supabase

Rodar uma vez no SQL Editor do projeto (banco que o bot já usa):

```sql
create table if not exists leads (
  id bigserial primary key,
  quando timestamptz not null default now(),
  plataforma text,
  contato text,
  motivo text,
  texto text,
  whatsapp text
);

create table if not exists compras (
  id bigserial primary key,
  quando timestamptz not null default now(),
  referencia text,
  pagamento text unique,
  valor numeric
);

create index if not exists leads_contato_idx on leads (contato);

-- o painel precisa do contato de cada mensagem para responder na mão
alter table mensagens add column if not exists contato text;
```

## 1.1 Senha do painel e resposta manual

- O painel agora abre em `/entrar` e pede senha. A senha é a variável `PAINEL_SENHA`
  (no `.env` da máquina do dono). Se ela não existir, vale o `META_VERIFY_TOKEN`.
- Depois de entrar, o endereço fica limpo: o acesso fica num cookie de 30 dias.
  O link antigo com `?chave=` continua funcionando e já cria o cookie.
- Em **Conversas → clique na pessoa** existe a caixa de resposta. Ela envia pelo direct
  em nome do perfil e aparece na conversa como mensagem enviada.
- Sem a coluna `contato` acima, a caixa não aparece (o banco não guardou pra quem responder).

Sem as tabelas o bot continua funcionando: ele grava em arquivo local e tenta o banco de novo na próxima.

## 2. Permissões a pedir

| Permissão | Justificativa (colar no formulário) |
|---|---|
| `instagram_manage_messages` | O atendimento responde dúvidas sobre um manual vendido pelo perfil e envia o link de pagamento e o arquivo adquirido. Sem essa permissão o atendimento não responde quem escreve. |
| `instagram_manage_comments` | Quando alguém comenta pedindo o material, o atendimento responde publicamente e leva a conversa para o direct, evitando expor dados na postagem. |
| `pages_messaging` | A mesma pessoa também escreve pela página do Facebook; a resposta precisa sair pelo mesmo canal. |

Em inglês, para o formulário:

- `instagram_manage_messages`: "Automated customer support for a paid PDF manual. The assistant answers product questions, sends a checkout link and delivers the purchased file. Messages are answered only after the user writes first."
- `instagram_manage_comments`: "Public comments asking for the material are answered and moved to direct message so personal data stays out of the comment thread."
- `pages_messaging`: "Same support flow for the Facebook Page that belongs to the same owner."

## 3. Pré-requisitos

- [ ] Verificação do negócio aprovada (documento do titular ou CNPJ).
- [ ] Política de privacidade publicada: `https://app.pracinha.online/privacidade`.
- [ ] Ícone do app e categoria preenchidos no painel da Meta.
- [ ] URL de exclusão de dados apontando para a mesma página.
- [ ] Domínio `app.pracinha.online` cadastrado no túnel Cloudflare.

## 4. Roteiro do vídeo (2 a 3 minutos, tela do celular)

1. Abrir o Instagram pelo celular, mostrar o perfil `@el_john_john04`.
2. Tocar em "Mensagem" e escrever: *"quanto custa o manual?"*
3. Mostrar a resposta chegando: o valor, a imagem da capa e o botão de compra.
4. Tocar no botão e mostrar a tela do Mercado Pago com o valor.
5. (Opcional) Pagar um Pix de teste e mostrar o PDF chegando na conversa.
6. Voltar ao perfil, comentar em uma publicação: *"quero o manual"*.
7. Mostrar a resposta pública no comentário e a mensagem privada chegando no direct.
8. Abrir a página do Facebook e repetir uma mensagem simples.

Regras do vídeo: gravar a tela inteira, sem corte no meio de uma ação, mostrando o nome do app
ou o perfil; narrar em voz alta o que está fazendo; nada de edição que esconda etapas.

## 5. Depois de aprovado

- Trocar o app para **Live** no painel da Meta.
- Conferir no log do bot se aparece `[ig] falha ao enviar DM` — se aparecer, o token ou a permissão mudou.
- Rodar um teste real com uma conta de outra pessoa.
