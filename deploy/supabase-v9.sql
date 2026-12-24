-- HORUS V9: projects in the account. Run once, after deploy/supabase.sql, in the SQL editor of the same Supabase project.
-- It only adds: no table, function or policy of V8 is changed or removed, so V8 keeps working on the same project.
-- Results are never stored. What a project is worth is calculated again from its specification.

create table if not exists public.projects (
  id uuid primary key,
  user_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
  name text not null check (char_length(name) between 1 and 120),
  version integer not null check (version between 1 and 9999),
  rev integer not null default 1 check (rev > 0),   -- grows with each saved change: who saves must have seen the last one
  updated bigint not null,                           -- milliseconds, set by the browser that wrote it
  body jsonb not null check (octet_length(body::text) <= 40000)
);
create index if not exists projects_owner on public.projects (user_id, updated desc);

create table if not exists public.project_versions (
  project_id uuid not null references public.projects (id) on delete cascade,
  user_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
  n integer not null check (n between 1 and 9999),
  at bigint not null,
  note text not null default '' check (char_length(note) <= 160),
  body jsonb not null check (octet_length(body::text) <= 20000),
  primary key (project_id, n)
);
create index if not exists project_versions_owner on public.project_versions (user_id);

alter table public.projects enable row level security;
alter table public.projects force row level security;
alter table public.project_versions enable row level security;
alter table public.project_versions force row level security;
drop policy if exists "own projects" on public.projects;
create policy "own projects" on public.projects for all to authenticated
  using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
drop policy if exists "own versions" on public.project_versions;
create policy "own versions" on public.project_versions for all to authenticated
  using (user_id = (select auth.uid()))
  with check (user_id = (select auth.uid()) and exists (select 1 from public.projects p where p.id = project_id and p.user_id = (select auth.uid())));
revoke all on public.projects, public.project_versions from anon, authenticated;
grant select, insert, update, delete on public.projects to authenticated;
grant select, insert, delete on public.project_versions to authenticated;   -- a version is never rewritten

-- At most 60 projects per person keep the free plan's storage safe.
create or replace function public.limit_projects() returns trigger language plpgsql set search_path = '' as $$
begin
  perform pg_advisory_xact_lock(hashtext(new.user_id::text));
  if (select count(*) from public.projects where user_id = new.user_id) >= 60 then
    raise exception 'project limit reached';
  end if;
  return new;
end $$;
drop trigger if exists projects_limit on public.projects;
create trigger projects_limit before insert on public.projects
  for each row execute function public.limit_projects();

-- Saves a project and its new versions in one step. p_base is the revision the browser had seen (0: it is new).
-- Returns the new revision, or 0 when somebody saved another change first: then nothing is written.
create or replace function public.save_project(p_id uuid, p_base integer, p_name text, p_version integer, p_updated bigint, p_body jsonb, p_versions jsonb)
returns integer language plpgsql security invoker set search_path = '' as $$
declare now_rev integer;
begin
  if p_base = 0 then
    insert into public.projects (id, name, version, updated, body) values (p_id, p_name, p_version, p_updated, p_body)
      on conflict (id) do nothing returning rev into now_rev;
  else
    update public.projects set name = p_name, version = p_version, updated = p_updated, body = p_body, rev = rev + 1
      where id = p_id and rev = p_base returning rev into now_rev;
  end if;
  if now_rev is null then return 0; end if;
  insert into public.project_versions (project_id, n, at, note, body)
    select p_id, (v->>'n')::integer, (v->>'at')::bigint, v->>'note', v->'body' from jsonb_array_elements(p_versions) v
    on conflict (project_id, n) do nothing;
  delete from public.project_versions where project_id = p_id and n not in
    (select n from public.project_versions where project_id = p_id order by n desc limit 40);
  return now_rev;
end $$;
revoke all on function public.save_project(uuid, integer, text, integer, bigint, jsonb, jsonb) from public, anon;
grant execute on function public.save_project(uuid, integer, text, integer, bigint, jsonb, jsonb) to authenticated;
