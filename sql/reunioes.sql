-- Agenda do autor (Pracinha). Rode no SQL Editor do Supabase.
create table if not exists public.pracinha_meetings (
  id text primary key,
  contact_name text not null,
  contact_identifier text,
  contact_phone text,
  meeting_subject text,
  meeting_date date not null,
  start_time text not null,
  end_time text not null,
  timezone text not null default 'America/Sao_Paulo',
  status text not null default 'confirmed',
  source text,
  notified_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint pracinha_meetings_status check (status in ('pending','confirmed','cancelled','completed','no_show'))
);

-- Impede duas reservas no mesmo dia e horário, mesmo com dois pedidos simultâneos.
create unique index if not exists pracinha_meetings_slot_unico
  on public.pracinha_meetings (meeting_date, start_time)
  where status in ('pending','confirmed');

create index if not exists pracinha_meetings_dia on public.pracinha_meetings (meeting_date);

-- A tabela é do servidor: só a chave de serviço (service_role) escreve. Nada de anon.
alter table public.pracinha_meetings enable row level security;
