-- ============================================================================
-- FarmEZ Supabase (PostgreSQL Free Tier) Schema
-- Run this once in the Supabase SQL Editor (https://supabase.com/dashboard)
-- ============================================================================

create table if not exists public.users (
  id bigint generated always as identity primary key,
  user_uuid text not null unique,
  username text not null unique,
  email text not null unique,
  password_hash text not null,
  created_at timestamptz not null default now(),
  last_login timestamptz,
  is_active boolean not null default true
);

create table if not exists public.user_events (
  id bigint generated always as identity primary key,
  user_uuid text not null references public.users(user_uuid) on delete cascade,
  crop_name text not null,
  plant_date text not null,
  soil_type text not null,
  created_at timestamptz not null default now()
);

create index if not exists idx_user_events_user
  on public.user_events (user_uuid, created_at desc);

create table if not exists public.chat_sessions (
  session_id text primary key,
  user_uuid text not null references public.users(user_uuid) on delete cascade,
  username text not null,
  title text not null default 'New Chat',
  compressed_summary text,
  compressed_through_id bigint default 0,
  updated_at timestamptz not null default now(),
  created_at timestamptz not null default now()
);

create index if not exists idx_chat_sessions_user
  on public.chat_sessions (user_uuid, updated_at desc);

create table if not exists public.chat_messages (
  id bigint generated always as identity primary key,
  session_id text not null references public.chat_sessions(session_id) on delete cascade,
  username text not null,
  sender text not null check (sender in ('user', 'ai')),
  content text not null,
  created_at timestamptz not null default now()
);

create index if not exists idx_chat_messages_session
  on public.chat_messages (session_id, id asc);

create index if not exists idx_chat_messages_username
  on public.chat_messages (username, session_id, id asc);

-- Disable RLS when accessed strictly via server-side SUPABASE_SERVICE_ROLE_KEY,
-- or keep RLS enabled with no anon access (service_role bypasses RLS automatically).
alter table public.users enable row level security;
alter table public.user_events enable row level security;
alter table public.chat_sessions enable row level security;
alter table public.chat_messages enable row level security;

-- Ensure service_role has full access to tables and identity sequences
grant usage on schema public to service_role;
grant all privileges on table public.users, public.user_events, public.chat_sessions, public.chat_messages to service_role;
grant usage, select on all sequences in schema public to service_role;

-- Reload PostgREST schema cache immediately
notify pgrst, 'reload schema';
