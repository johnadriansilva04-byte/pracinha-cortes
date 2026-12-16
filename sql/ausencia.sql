-- Relatos do público durante a ausência do autor: quem viu, quem falou, quem tem notícia.
create table if not exists public.pracinha_ausencia_relatos (
  id uuid primary key default gen_random_uuid(),
  criado_em timestamptz not null default now(),
  canal text not null default 'instagram',
  autor text,
  contato text,
  relato text not null,
  ultima_vez text,
  lido boolean not null default false
);

create index if not exists pracinha_ausencia_relatos_criado on public.pracinha_ausencia_relatos (criado_em desc);

alter table public.pracinha_ausencia_relatos enable row level security;

-- Arquivo da ausência: tudo o que chega depois do sumiço, sem perder nada.
create table if not exists public.pracinha_ausencia_eventos (
  id uuid primary key default gen_random_uuid(),
  criado_em timestamptz not null default now(),
  tipo text not null,
  canal text,
  autor text,
  texto text not null,
  meta jsonb
);

create index if not exists pracinha_ausencia_eventos_criado on public.pracinha_ausencia_eventos (criado_em desc);

alter table public.pracinha_ausencia_eventos enable row level security;
