-- HORUS IA: conversations and daily allowance. Run once in the SQL editor of a Supabase project (free plan).
-- The API uses the publishable (anon) key plus each person's own token, so these policies are the protection.

create table if not exists public.conversations (
  id uuid primary key,
  user_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
  title text not null check (char_length(title) between 1 and 160),
  space text not null default 'general' check (char_length(space) <= 30),
  updated bigint not null,                        -- milliseconds, set by the browser that wrote it
  body jsonb not null check (octet_length(body::text) <= 700000)
);
create index if not exists conversations_owner on public.conversations (user_id, updated desc);

alter table public.conversations enable row level security;
alter table public.conversations force row level security;
drop policy if exists "own conversations" on public.conversations;
create policy "own conversations" on public.conversations for all to authenticated
  using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
revoke all on public.conversations from anon, authenticated;
grant select, insert, update, delete on public.conversations to authenticated;

-- At most 200 conversations per person keep the free plan's storage safe.
create or replace function public.limit_conversations() returns trigger language plpgsql set search_path = '' as $$
begin
  if (select count(*) from public.conversations where user_id = new.user_id) >= 200
     and not exists (select 1 from public.conversations where id = new.id) then
    raise exception 'conversation limit reached';
  end if;
  return new;
end $$;
drop trigger if exists conversations_limit on public.conversations;
create trigger conversations_limit before insert on public.conversations
  for each row execute function public.limit_conversations();

create table if not exists public.message_count (
  user_id uuid not null references auth.users (id) on delete cascade,
  day date not null,
  used integer not null default 0,
  primary key (user_id, day)
);
alter table public.message_count enable row level security;   -- no policy: only the function below touches it
revoke all on public.message_count from anon, authenticated;

create or replace function public.take_message(allowed integer) returns boolean
language plpgsql security definer set search_path = '' as $$
declare total integer;
begin
  if auth.uid() is null then return false; end if;
  insert into public.message_count as m (user_id, day, used) values (auth.uid(), current_date, 1)
    on conflict (user_id, day) do update set used = m.used + 1
    returning used into total;
  return total <= allowed;
end $$;
revoke all on function public.take_message(integer) from public, anon;
grant execute on function public.take_message(integer) to authenticated;
