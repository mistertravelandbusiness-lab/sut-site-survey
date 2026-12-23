-- ============================================================================
-- SUT Survey — Supabase schema (reference dump of project cyvmkvhnympziikfiqca)
-- Regenerated 2026-12-23 from the live database. Idempotent: safe to re-run.
-- ============================================================================

-- ---------- TABLES ----------
create table if not exists public.users (
  id          uuid primary key references auth.users(id) on delete cascade,
  username    text not null,
  role        text not null default 'user' check (role in ('user','admin')),
  created_at  timestamptz not null default now()
);
create unique index if not exists users_username_uidx on public.users(username);

create table if not exists public.rapports (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  locality_id text, locality_name text, site_type text, region text, commune text,
  rt_possible text, longitude text, latitude text, altitude text, agglo_name text,
  site_acq_phone text, site_acq_email text, village_contact text, land_owner text,
  rural_height text, space_required text, space_available text, access_road text,
  road_width text, road_distance text, soil_type text, site_surface text,
  main_power text, surface_relief text, rainy_season text, site_access text,
  surrounding_remark text, land_acquisition text, matrilas_delivery text,
  voice_network text, voice_quality text, data_network text, speed_test text,
  subcontractor_rep text, huawei_rep text, "date" text,
  is_deleted boolean not null default false,
  photo_slots text[] not null default '{}',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index if not exists rapports_user_idx    on public.rapports(user_id);
create index if not exists rapports_deleted_idx on public.rapports(is_deleted);
create index if not exists rapports_updated_idx on public.rapports(updated_at desc);

-- Single-row kill switch / access gate
create table if not exists public.sut_app_control (
  singleton  boolean primary key default true check (singleton),
  enabled    boolean not null default true,
  updated_at timestamptz not null default now()
);
insert into public.sut_app_control(singleton, enabled) values (true, true)
  on conflict (singleton) do nothing;

-- ---------- FUNCTIONS / RPCs ----------
-- create_profile
CREATE OR REPLACE FUNCTION public.create_profile(p_username text, p_role text DEFAULT 'user'::text)
 RETURNS users
 LANGUAGE plpgsql
 SECURITY DEFINER
AS $function$
declare u public.users; n int;
begin
  select count(*) into n from public.users;
  if p_role='admin' and n>0 and not public.is_admin() then
    raise exception 'Seul un administrateur peut créer un compte admin';
  end if;
  insert into public.users(id, username, role)
  select auth.uid(), p_username, coalesce(p_role,'user')
  on conflict (id) do update set username=excluded.username, role=excluded.role
  returning * into u;
  return u;
end; $function$;

-- delete_user
CREATE OR REPLACE FUNCTION public.delete_user(p_id uuid)
 RETURNS boolean
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public', 'auth', 'pg_temp'
AS $function$
BEGIN
 IF auth.uid() IS NULL OR NOT public.is_admin() THEN RAISE EXCEPTION 'Administrateur requis' USING ERRCODE='42501'; END IF;
 IF p_id=auth.uid() THEN RAISE EXCEPTION 'Impossible de supprimer votre propre compte'; END IF;
 IF EXISTS(SELECT 1 FROM public.users WHERE id=p_id AND role='admin') THEN RAISE EXCEPTION 'Impossible de supprimer un compte administrateur'; END IF;
 DELETE FROM auth.users WHERE id=p_id;
 RETURN FOUND;
END $function$;

-- get_profile
CREATE OR REPLACE FUNCTION public.get_profile()
 RETURNS users
 LANGUAGE plpgsql
 SECURITY DEFINER
AS $function$
declare u public.users; v jsonb;
begin
  select * into u from public.users where id = auth.uid();
  if not found then
    v = coalesce(current_setting('request.jwt.claims', true),'{}')::jsonb;
    insert into public.users(id, username, role)
    values (auth.uid(), coalesce(v->>'email','utilisateur'), 'user')
    returning * into u;
  end if;
  return u;
end; $function$;

-- hard_delete_rapport
CREATE OR REPLACE FUNCTION public.hard_delete_rapport(p_id uuid)
 RETURNS boolean
 LANGUAGE plpgsql
 SECURITY DEFINER
AS $function$
begin
  if not public.is_admin() then
    raise exception 'Administrateur requis';
  end if;
  delete from public.rapports where id=p_id;
  return true;
end; $function$;

-- is_admin
CREATE OR REPLACE FUNCTION public.is_admin()
 RETURNS boolean
 LANGUAGE plpgsql
 SECURITY DEFINER
AS $function$
begin
  return exists(select 1 from public.users where id=auth.uid() and role='admin');
end; $function$;

-- soft_delete_rapport
CREATE OR REPLACE FUNCTION public.soft_delete_rapport(p_id uuid)
 RETURNS boolean
 LANGUAGE plpgsql
 SECURITY DEFINER
AS $function$
begin
  update public.rapports set is_deleted=true, updated_at=now()
  where id=p_id and user_id=auth.uid();
  return found;
end; $function$;

-- sut_access_allowed
CREATE OR REPLACE FUNCTION public.sut_access_allowed()
 RETURNS boolean
 LANGUAGE sql
 STABLE SECURITY DEFINER
 SET search_path TO 'public', 'pg_temp'
AS $function$
 SELECT coalesce((select enabled from public.sut_app_control where singleton=true),false) OR public.is_admin()
$function$;

-- sut_set_access
CREATE OR REPLACE FUNCTION public.sut_set_access(p_enabled boolean)
 RETURNS boolean
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public', 'auth', 'pg_temp'
AS $function$
BEGIN
 IF auth.uid() IS NULL OR NOT public.is_admin() THEN RAISE EXCEPTION 'Administrateur requis' USING ERRCODE='42501'; END IF;
 IF p_enabled IS NULL THEN RAISE EXCEPTION 'État requis'; END IF;
 UPDATE public.sut_app_control SET enabled=p_enabled,updated_at=now() WHERE singleton=true;
 IF NOT p_enabled THEN
  DELETE FROM auth.sessions s WHERE NOT EXISTS (SELECT 1 FROM public.users u WHERE u.id=s.user_id AND u.role='admin');
 END IF;
 RETURN p_enabled;
END $function$;

-- ---------- RLS: public ----------
alter table public.users            enable row level security;
alter table public.rapports         enable row level security;
alter table public.sut_app_control  enable row level security;

-- rapports.rapports_own [ALL]
drop policy if exists "rapports_own" on public.rapports;
create policy "rapports_own" on public.rapports for all to public using (((user_id = auth.uid()) OR is_admin())) with check (((user_id = auth.uid()) OR is_admin()));
-- rapports.sut_reports_access_gate [ALL]
drop policy if exists "sut_reports_access_gate" on public.rapports;
create policy "sut_reports_access_gate" on public.rapports for all to anon,authenticated using (sut_access_allowed()) with check (sut_access_allowed());
-- sut_app_control.sut_control_read [SELECT]
drop policy if exists "sut_control_read" on public.sut_app_control;
create policy "sut_control_read" on public.sut_app_control for select to anon,authenticated using (true);
-- users.sut_users_access_gate [ALL]
drop policy if exists "sut_users_access_gate" on public.users;
create policy "sut_users_access_gate" on public.users for all to anon,authenticated using (sut_access_allowed()) with check (sut_access_allowed());
-- users.sut_users_delete [DELETE]
drop policy if exists "sut_users_delete" on public.users;
create policy "sut_users_delete" on public.users for delete to authenticated using (is_admin());
-- users.sut_users_insert [INSERT]
drop policy if exists "sut_users_insert" on public.users;
create policy "sut_users_insert" on public.users for insert to authenticated with check ((((id = auth.uid()) AND (role = 'user'::text)) OR is_admin()));
-- users.sut_users_select [SELECT]
drop policy if exists "sut_users_select" on public.users;
create policy "sut_users_select" on public.users for select to authenticated using (((id = auth.uid()) OR is_admin()));
-- users.sut_users_update [UPDATE]
drop policy if exists "sut_users_update" on public.users;
create policy "sut_users_update" on public.users for update to authenticated using (((id = auth.uid()) OR is_admin())) with check ((((id = auth.uid()) AND (role = 'user'::text)) OR is_admin()));

-- ---------- STORAGE ----------
insert into storage.buckets(id, name, public) values ('rapports','rapports', true)
  on conflict (id) do update set public = true;
drop policy if exists "rapports_auth_delete" on storage.objects;
create policy "rapports_auth_delete" on storage.objects for delete to authenticated using (((bucket_id = 'rapports'::text) AND sut_access_allowed() AND ((split_part(name, '/'::text, 1) = (auth.uid())::text) OR is_admin())));
drop policy if exists "rapports_auth_insert" on storage.objects;
create policy "rapports_auth_insert" on storage.objects for insert to authenticated with check (((bucket_id = 'rapports'::text) AND sut_access_allowed() AND ((split_part(name, '/'::text, 1) = (auth.uid())::text) OR is_admin())));
drop policy if exists "rapports_auth_update" on storage.objects;
create policy "rapports_auth_update" on storage.objects for update to authenticated using (((bucket_id = 'rapports'::text) AND sut_access_allowed() AND ((split_part(name, '/'::text, 1) = (auth.uid())::text) OR is_admin()))) with check (((bucket_id = 'rapports'::text) AND sut_access_allowed() AND ((split_part(name, '/'::text, 1) = (auth.uid())::text) OR is_admin())));
drop policy if exists "rapports_public_read" on storage.objects;
create policy "rapports_public_read" on storage.objects for select to public using ((bucket_id = 'rapports'::text));

-- Stored-photo convention: <auth.uid()>/<locality_id|draft-ts>/<key>-<ts>.jpg
-- photo_slots entries: "<slot_key>|<storage path>"
