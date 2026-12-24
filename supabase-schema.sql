-- ============================================================================
-- SUT Survey — schéma Supabase complet (installation / remise à niveau)
-- Projet de référence : cyvmkvhnympziikfiqca (Postgres 17)
--
-- À exécuter dans : Supabase Studio → SQL Editor → New query → tout coller → Run.
-- Le script est IDEMPOTENT : ré-exécutable sans perte de données
-- (create ... if not exists, create or replace function, drop policy if exists).
--
-- Contenu : 3 tables · 8 fonctions (RPC) · RLS (dont 2 politiques RESTRICTIVE)
--           · publication Realtime · bucket Storage `rapports` + 4 politiques.
--
-- ⚠ APRÈS L'EXÉCUTION : il reste UNE étape manuelle, le premier administrateur
--   (voir la section « 8. PREMIER ADMINISTRATEUR » en fin de fichier).
-- ============================================================================

begin;

-- ---------- 1. TABLES ----------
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

-- Interrupteur général / contrôle d'accès (une seule ligne)
create table if not exists public.sut_app_control (
  singleton  boolean primary key default true check (singleton),
  enabled    boolean not null default true,
  updated_at timestamptz not null default now()
);
insert into public.sut_app_control(singleton, enabled) values (true, true)
  on conflict (singleton) do nothing;

-- ---------- 2. FONCTIONS (RPC) ----------
-- Toutes les fonctions SECURITY DEFINER ont un search_path épinglé.

-- create_profile
CREATE OR REPLACE FUNCTION public.create_profile(p_username text, p_role text DEFAULT 'user'::text)
 RETURNS public.users
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public', 'auth', 'pg_temp'
AS $function$
declare u public.users; n int;
begin
  if auth.uid() is null then
    raise exception 'Session requise' using errcode = '42501';
  end if;
  select count(*) into n from public.users;
  if p_role = 'admin' and n > 0 and not public.is_admin() then
    raise exception 'Seul un administrateur peut créer un compte admin';
  end if;
  insert into public.users(id, username, role)
  select auth.uid(), p_username, coalesce(p_role, 'user')
  on conflict (id) do update set username = excluded.username, role = excluded.role
  returning * into u;
  return u;
end; $function$;

-- get_profile  (crée le profil au premier appel ; ne fait rien sans session)
CREATE OR REPLACE FUNCTION public.get_profile()
 RETURNS public.users
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public', 'pg_temp'
AS $function$
declare u public.users; v jsonb;
begin
  -- Pas de session : rien à renvoyer, et surtout aucune écriture.
  if auth.uid() is null then
    return null;
  end if;

  select * into u from public.users where id = auth.uid();
  if not found then
    v = coalesce(nullif(current_setting('request.jwt.claims', true), ''), '{}')::jsonb;
    insert into public.users(id, username, role)
    values (auth.uid(), coalesce(v->>'email', 'utilisateur'), 'user')
    returning * into u;
  end if;
  return u;
end; $function$;

-- is_admin
CREATE OR REPLACE FUNCTION public.is_admin()
 RETURNS boolean
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public', 'pg_temp'
AS $function$
begin
  return exists(select 1 from public.users where id = auth.uid() and role = 'admin');
end; $function$;

-- soft_delete_rapport (suppression logique par le propriétaire)
CREATE OR REPLACE FUNCTION public.soft_delete_rapport(p_id uuid)
 RETURNS boolean
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public', 'pg_temp'
AS $function$
begin
  update public.rapports set is_deleted = true, updated_at = now()
  where id = p_id and user_id = auth.uid();
  return found;
end; $function$;

-- hard_delete_rapport (suppression définitive, administrateur uniquement)
CREATE OR REPLACE FUNCTION public.hard_delete_rapport(p_id uuid)
 RETURNS boolean
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public', 'pg_temp'
AS $function$
begin
  if not public.is_admin() then
    raise exception 'Administrateur requis';
  end if;
  delete from public.rapports where id = p_id;
  return true;
end; $function$;

-- delete_user (suppression réelle du compte auth, administrateur uniquement)
CREATE OR REPLACE FUNCTION public.delete_user(p_id uuid)
 RETURNS boolean
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public', 'auth', 'pg_temp'
AS $function$
BEGIN
 IF auth.uid() IS NULL OR NOT public.is_admin() THEN RAISE EXCEPTION 'Administrateur requis' USING ERRCODE='42501'; END IF;
 IF p_id = auth.uid() THEN RAISE EXCEPTION 'Impossible de supprimer votre propre compte'; END IF;
 IF EXISTS(SELECT 1 FROM public.users WHERE id = p_id AND role = 'admin') THEN RAISE EXCEPTION 'Impossible de supprimer un compte administrateur'; END IF;
 DELETE FROM auth.users WHERE id = p_id;
 RETURN FOUND;
END $function$;

-- sut_access_allowed (état de l'interrupteur général ; les admins passent toujours)
CREATE OR REPLACE FUNCTION public.sut_access_allowed()
 RETURNS boolean
 LANGUAGE sql
 STABLE SECURITY DEFINER
 SET search_path TO 'public', 'pg_temp'
AS $function$
 SELECT coalesce((select enabled from public.sut_app_control where singleton = true), false)
        OR public.is_admin()
$function$;

-- sut_set_access (bascule l'interrupteur ; couper déconnecte tous les non-admins)
CREATE OR REPLACE FUNCTION public.sut_set_access(p_enabled boolean)
 RETURNS boolean
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public', 'auth', 'pg_temp'
AS $function$
BEGIN
 IF auth.uid() IS NULL OR NOT public.is_admin() THEN RAISE EXCEPTION 'Administrateur requis' USING ERRCODE='42501'; END IF;
 IF p_enabled IS NULL THEN RAISE EXCEPTION 'État requis'; END IF;
 UPDATE public.sut_app_control SET enabled = p_enabled, updated_at = now() WHERE singleton = true;
 IF NOT p_enabled THEN
  DELETE FROM auth.sessions s WHERE NOT EXISTS (SELECT 1 FROM public.users u WHERE u.id = s.user_id AND u.role = 'admin');
 END IF;
 RETURN p_enabled;
END $function$;

-- ---------- 3. DROITS D'EXÉCUTION DES FONCTIONS ----------
revoke all on function public.create_profile(text, text)   from public;
revoke all on function public.get_profile()                from public;
revoke all on function public.soft_delete_rapport(uuid)    from public;
revoke all on function public.hard_delete_rapport(uuid)    from public;
revoke all on function public.delete_user(uuid)            from public;
revoke all on function public.sut_set_access(boolean)      from public;
revoke all on function public.is_admin()                   from public;
revoke all on function public.sut_access_allowed()         from public;

grant execute on function public.create_profile(text, text) to authenticated;
grant execute on function public.get_profile()              to authenticated;
grant execute on function public.soft_delete_rapport(uuid)  to authenticated;
grant execute on function public.hard_delete_rapport(uuid)  to authenticated;
grant execute on function public.delete_user(uuid)          to authenticated;
grant execute on function public.sut_set_access(boolean)    to authenticated;
-- is_admin() et sut_access_allowed() sont appelées par les politiques RLS :
-- les rôles anon ET authenticated doivent pouvoir les exécuter.
grant execute on function public.is_admin()                 to anon, authenticated;
grant execute on function public.sut_access_allowed()       to anon, authenticated;

-- ---------- 4. PRIVILÈGES TABLES ----------
grant select, insert, update, delete on public.users    to authenticated;
grant select, insert, update, delete on public.rapports to authenticated;
-- L'interrupteur général est en lecture seule pour les clients (RPC uniquement).
grant select on public.sut_app_control to anon, authenticated;
revoke insert, update, delete on public.sut_app_control from anon, authenticated;

-- ---------- 5. RLS ----------
alter table public.users           enable row level security;
alter table public.rapports        enable row level security;
alter table public.sut_app_control enable row level security;

-- 5.a Interrupteur général : lecture seule
drop policy if exists "sut_control_read" on public.sut_app_control;
create policy "sut_control_read" on public.sut_app_control
  for select to anon, authenticated using (true);

-- 5.b Portails d'accès — RESTRICTIVE (obligatoirement combinés en ET avec les
--     politiques de propriété ci-dessous ; sans AS RESTRICTIVE elles seraient
--     permissives, donc OU-ed, et TOUT utilisateur connecté lirait TOUTES les
--     lignes : c'est le point à ne pas casser).
drop policy if exists "sut_reports_access_gate" on public.rapports;
create policy "sut_reports_access_gate" on public.rapports
  as restrictive for all to anon, authenticated
  using (public.sut_access_allowed())
  with check (public.sut_access_allowed());

drop policy if exists "sut_users_access_gate" on public.users;
create policy "sut_users_access_gate" on public.users
  as restrictive for all to anon, authenticated
  using (public.sut_access_allowed())
  with check (public.sut_access_allowed());

-- 5.c rapports : chacun ses rapports, l'admin voit tout
drop policy if exists "rapports_own" on public.rapports;
create policy "rapports_own" on public.rapports
  for all to authenticated
  using ((user_id = auth.uid()) or public.is_admin())
  with check ((user_id = auth.uid()) or public.is_admin());

-- 5.d users
drop policy if exists "sut_users_select" on public.users;
create policy "sut_users_select" on public.users
  for select to authenticated
  using ((id = auth.uid()) or public.is_admin());

drop policy if exists "sut_users_insert" on public.users;
create policy "sut_users_insert" on public.users
  for insert to authenticated
  with check (((id = auth.uid()) and (role = 'user')) or public.is_admin());

drop policy if exists "sut_users_update" on public.users;
create policy "sut_users_update" on public.users
  for update to authenticated
  using ((id = auth.uid()) or public.is_admin())
  with check (((id = auth.uid()) and (role = 'user')) or public.is_admin());

drop policy if exists "sut_users_delete" on public.users;
create policy "sut_users_delete" on public.users
  for delete to authenticated
  using (public.is_admin());

-- ---------- 6. REALTIME ----------
-- L'application écoute les changements en direct : rapports (liste) et
-- sut_app_control (coupure d'accès instantanée).
do $$
begin
  if not exists (select 1 from pg_publication_tables
                 where pubname = 'supabase_realtime' and schemaname = 'public' and tablename = 'rapports') then
    alter publication supabase_realtime add table public.rapports;
  end if;
  if not exists (select 1 from pg_publication_tables
                 where pubname = 'supabase_realtime' and schemaname = 'public' and tablename = 'sut_app_control') then
    alter publication supabase_realtime add table public.sut_app_control;
  end if;
end $$;

-- ---------- 7. STORAGE ----------
-- Bucket public en lecture (les photos sont servies par URL publique) ;
-- l'écriture est réservée au propriétaire du dossier ou à un admin.
-- Convention de chemin : <auth.uid()>/<locality_id|draft-ts>/<slot>-<ts>.jpg
insert into storage.buckets (id, name, public) values ('rapports', 'rapports', true)
  on conflict (id) do update set public = true;

drop policy if exists "rapports_auth_insert" on storage.objects;
create policy "rapports_auth_insert" on storage.objects
  for insert to authenticated
  with check (bucket_id = 'rapports'
              and public.sut_access_allowed()
              and (split_part(name, '/', 1) = auth.uid()::text or public.is_admin()));

drop policy if exists "rapports_auth_update" on storage.objects;
create policy "rapports_auth_update" on storage.objects
  for update to authenticated
  using (bucket_id = 'rapports'
         and public.sut_access_allowed()
         and (split_part(name, '/', 1) = auth.uid()::text or public.is_admin()))
  with check (bucket_id = 'rapports'
              and public.sut_access_allowed()
              and (split_part(name, '/', 1) = auth.uid()::text or public.is_admin()));

drop policy if exists "rapports_auth_delete" on storage.objects;
create policy "rapports_auth_delete" on storage.objects
  for delete to authenticated
  using (bucket_id = 'rapports'
         and public.sut_access_allowed()
         and (split_part(name, '/', 1) = auth.uid()::text or public.is_admin()));

drop policy if exists "rapports_public_read" on storage.objects;
create policy "rapports_public_read" on storage.objects
  for select to public
  using (bucket_id = 'rapports');

commit;

-- ============================================================================
-- 8. PREMIER ADMINISTRATEUR — ÉTAPE MANUELLE (une seule fois)
--
-- Les deux applications créent les profils avec role = 'user' (get_profile)
-- et AUCUNE interface ne permet de s'auto-promouvoir administrateur : c'est
-- volontaire. Pour amorcer le premier admin :
--
--   a) Installer l'APK SUT-Survey-Admin et créer le compte, par ex. « admin »
--      (le message « Ce compte n'est pas administrateur » est normal).
--   b) Exécuter ici, dans le SQL Editor :
--
--          update public.users set role = 'admin' where username = 'admin';
--
--   c) Se reconnecter dans l'APK Admin : la console s'ouvre.
--
-- Variante sans interface (compte + profil d'un coup) :
--
--   select public.create_profile('admin', 'admin');
--     -- fonctionne seulement si la table public.users est ENCORE VIDE
--     -- (ou si l'appelant est déjà administrateur).
-- ============================================================================
