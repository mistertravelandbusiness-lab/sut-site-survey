-- ============================================================================
-- SUT Survey — DIAGNOSTIC À DISTANCE (à coller dans SQL Editor → Run)
--
-- Crée une fonction `public.sut_diag()` que l'agent peut appeler depuis
-- l'extérieur (clé anon) pour lire l'état RÉEL de la base : est-ce bien le
-- même projet que celui qu'on interroge par l'API ? Quelle version de
-- `get_profile()` est réellement en place ? Pourquoi la connexion `admin`
-- échoue-t-elle (mot de passe, e-mail confirmé, doublons, identités) ?
--
-- Sans effet sur les données. À supprimer ensuite :
--     drop function if exists public.sut_diag();
--
-- N'expose aucun secret : ni mot de passe, ni jeton, seulement des
-- indicateurs (longueur de l'empreinte, oui/non, compteurs).
-- ============================================================================

create or replace function public.sut_diag()
returns jsonb
language plpgsql
security definer
set search_path = public, auth, extensions, pg_temp
as $$
declare
  v_mdp     boolean;
  v_fonctions jsonb;
  v_comptes jsonb;
  res       jsonb;
begin
  -- le mot de passe stocké correspond-il à SUTadmin2026! ? (test bcrypt)
  begin
    select coalesce(bool_or(extensions.crypt('SUTadmin2026!', encrypted_password) = encrypted_password), false)
      into v_mdp
      from auth.users
     where lower(email) = 'admin@sut-users.app';
  exception when others then
    v_mdp := null;                       -- pgcrypto indisponible dans ce schéma
  end;

  select coalesce(jsonb_agg(jsonb_build_object(
           'schema', n.nspname,
           'arguments', pg_get_function_identity_arguments(p.oid),
           'corrigee', p.prosrc like '%auth.uid() is null%',
           'extrait', left(regexp_replace(p.prosrc, '\s+', ' ', 'g'), 140)
         )), '[]'::jsonb)
    into v_fonctions
    from pg_proc p join pg_namespace n on n.oid = p.pronamespace
   where p.proname = 'get_profile';

  select coalesce(jsonb_agg(jsonb_build_object(
           'id', u.id,
           'email', u.email,
           'aud', u.aud,
           'email_confirme', u.email_confirmed_at is not null,
           'hash_debut', left(coalesce(u.encrypted_password, ''), 7),
           'hash_longueur', length(u.encrypted_password),
           'mdp_est_SUTadmin2026', v_mdp,
           'banni_jusqua', u.banned_until,
           'supprime_le', u.deleted_at,
           'cree_le', u.created_at,
           'derniere_connexion', u.last_sign_in_at,
           'identites', (select count(*) from auth.identities i where i.user_id = u.id),
           'profil', (select jsonb_build_object('username', p.username, 'role', p.role)
                        from public.users p where p.id = u.id)
         )), '[]'::jsonb)
    into v_comptes
    from auth.users u
   where lower(u.email) = 'admin@sut-users.app';

  select jsonb_build_object(
           'jeton', 'SUT-DIAG-2026-12-24',
           'quand', now(),
           'base', current_database(),
           'serveur', inet_server_addr()::text,
           'fonctions_get_profile', v_fonctions,
           'nb_get_profile_corrigees', (select count(*) from pg_proc
                                         where proname = 'get_profile'
                                           and prosrc like '%auth.uid() is null%'),
           'comptes_admin', v_comptes,
           'profils_admin', (select coalesce(jsonb_agg(jsonb_build_object(
                                      'id', p.id, 'username', p.username, 'role', p.role,
                                      'existe_dans_auth', exists (select 1 from auth.users u where u.id = p.id)
                                    )), '[]'::jsonb)
                               from public.users p where p.username = 'admin' or p.role = 'admin'),
           'nb_profils_username_admin', (select count(*) from public.users where username = 'admin'),
           'realtime_tables', (select count(*) from pg_publication_tables
                                where pubname = 'supabase_realtime'
                                  and tablename in ('rapports', 'sut_app_control')),
           'nb_rapports', (select count(*) from public.rapports),
           'nb_comptes_total', (select count(*) from auth.users)
         )
    into res;

  return res;
end;
$$;

revoke all on function public.sut_diag() from public;
grant execute on function public.sut_diag() to anon, authenticated;

-- Appel direct depuis cet éditeur (facultatif) :
select public.sut_diag();
