-- =====================================================================
-- 20261223_fix_get_profile.sql
--
-- Correctif de get_profile() : appelée SANS session (auth.uid() NULL), la
-- version précédente faisait
--     insert into public.users(id, username, role) values (NULL, ...)
-- ce qui produisait une erreur 23502 (not-null violation) et un HTTP 400
-- dans les journaux. On sort désormais immédiatement quand il n'y a pas de
-- session.
--
-- Aucune donnée lue ni écrite pour les appelants authentifiés : le
-- comportement d'un utilisateur connecté est strictement identique.
-- Uniquement la définition de la fonction change (CREATE OR REPLACE),
-- aucune ligne de users/rapports n'est touchée.
-- =====================================================================
BEGIN;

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

COMMIT;
