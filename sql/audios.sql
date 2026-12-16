-- Áudios salvos pelo autor: o link do Instagram e, quando a API aceitar, o id do áudio.
create table if not exists public.pracinha_audios (
  id uuid primary key default gen_random_uuid(),
  criado_em timestamptz not null default now(),
  nome text not null,
  link text,
  audio_id text,
  tags text[] default '{}',
  nota text,
  usar_em text,
  ativo boolean not null default true
);

create index if not exists pracinha_audios_criado on public.pracinha_audios (criado_em desc);

alter table public.pracinha_audios enable row level security;
