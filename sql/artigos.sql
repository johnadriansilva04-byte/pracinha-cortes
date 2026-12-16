-- Artigos científicos do autor: fonte primária do pesquisador.
create table if not exists public.artigos (
  id uuid primary key default gen_random_uuid(),
  titulo text not null,
  resumo text,
  trecho text,
  palavras text,
  ano int,
  doi text,
  link text,
  created_at timestamptz not null default now()
);

alter table public.artigos enable row level security;

insert into public.artigos (titulo, resumo, link) values
  ('A eugenia burocrática: a metamorfose da seleção estatal no Brasil contemporâneo',
   'Artigo-âncora: a seleção estatal sem ato explícito.', 'https://zenodo.org/records/24577717'),
  ('A dor de peticionar / The pain of petitioning',
   'A vitimização secundária como arquitetura institucional.', 'https://zenodo.org/records/24577717'),
  ('O Método Pracinha: uma fórmula de auditoria da confrontação entre teses',
   'Separar o que o documento prova do que é interpretação.', 'https://zenodo.org/records/24577717')
on conflict do nothing;
