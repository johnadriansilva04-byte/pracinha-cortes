-- A tese inteira do autor, seção por seção, para os agentes citarem com fonte.
create table if not exists public.pracinha_tese (
  id uuid primary key default gen_random_uuid(),
  criado_em timestamptz not null default now(),
  versao text not null,
  hash text not null,
  titulo text,
  secao text not null,
  ordem int not null,
  texto text not null,
  palavras int not null default 0
);

create index if not exists pracinha_tese_versao on public.pracinha_tese (versao, ordem);
create index if not exists pracinha_tese_busca on public.pracinha_tese using gin (to_tsvector('portuguese', texto));

alter table public.pracinha_tese enable row level security;
