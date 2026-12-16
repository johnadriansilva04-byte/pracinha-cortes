-- Vídeos do próprio autor: acervo separado do que o sistema coleta.
create table if not exists public.pracinha_videos_autor (
  id uuid primary key default gen_random_uuid(),
  criado_em timestamptz not null default now(),
  titulo text not null,
  descricao text,
  arquivo text not null,
  url text,
  tags text[] default '{}',
  gravado_em date,
  duracao text,
  transcricao text
);

create index if not exists pracinha_videos_autor_criado on public.pracinha_videos_autor (criado_em desc);

alter table public.pracinha_videos_autor enable row level security;

-- Bucket do acervo do autor (privado; o sistema lê com a chave do servidor).
insert into storage.buckets (id, name, public)
values ('autor', 'autor', false)
on conflict (id) do nothing;
