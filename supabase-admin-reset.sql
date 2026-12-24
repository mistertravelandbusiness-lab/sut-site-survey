-- ============================================================================
-- SUT Survey — RÉINITIALISATION DU COMPTE ADMINISTRATEUR
-- Projet : cyvmkvhnympziikfiqca
--
-- À exécuter dans : Supabase Studio → SQL Editor → New query → coller → Run.
-- Idempotent : peut être relancé autant de fois que nécessaire.
--
-- Effet :
--   • (re)crée le compte `admin@sut-users.app` s'il a disparu ;
--   • lui redonne le mot de passe   SUTadmin2026!   (bcrypt, format GoTrue) ;
--   • confirme l'adresse e-mail (sinon la connexion est refusée) ;
--   • garantit le profil `public.users` : username = 'admin', role = 'admin'.
--
-- Après exécution : ouvrir l'APK SUT-Survey-Admin → identifiant `admin`
-- → mot de passe `SUTadmin2026!`.  Pensez à le changer ensuite.
-- ============================================================================

create extension if not exists pgcrypto with schema extensions;

do $$
declare
  v_id   uuid;
  v_mail text := 'admin@sut-users.app';
  v_pass text := 'SUTadmin2026!';
begin
  select id into v_id from auth.users where email = v_mail;

  if v_id is null then
    -- Compte auth absent : on le crée comme le ferait GoTrue.
    v_id := gen_random_uuid();
    insert into auth.users (id, instance_id, aud, role, email, encrypted_password,
                            email_confirmed_at, created_at, updated_at,
                            raw_app_meta_data, raw_user_meta_data)
    values (v_id, '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated',
            v_mail, extensions.crypt(v_pass, extensions.gen_salt('bf')),
            now(), now(), now(),
            '{"provider":"email","providers":["email"]}'::jsonb, '{}'::jsonb);
    insert into auth.identities (id, user_id, provider_id, provider, identity_data,
                                 last_sign_in_at, created_at, updated_at)
    values (gen_random_uuid(), v_id, v_id::text, 'email',
            jsonb_build_object('sub', v_id::text, 'email', v_mail, 'email_verified', true),
            now(), now(), now());
    raise notice 'Compte admin créé (%).', v_mail;
  else
    update auth.users
       set encrypted_password = extensions.crypt(v_pass, extensions.gen_salt('bf')),
           email_confirmed_at = coalesce(email_confirmed_at, now()),
           updated_at         = now()
     where id = v_id;
    raise notice 'Mot de passe du compte admin réinitialisé (%).', v_mail;
  end if;

  -- Le nom d'utilisateur `admin` est unique : on libère la place s'il est
  -- détenu par un autre profil, puis on (re)crée le profil administrateur.
  delete from public.users where username = 'admin' and id <> v_id;

  insert into public.users (id, username, role)
  values (v_id, 'admin', 'admin')
  on conflict (id) do update set username = 'admin', role = 'admin';
end $$;

-- Contrôle : doit renvoyer une ligne avec role = 'admin' et confirme = true.
select u.id, u.email,
       (u.email_confirmed_at is not null) as confirme,
       p.username, p.role
  from auth.users u
  left join public.users p on p.id = u.id
 where u.email = 'admin@sut-users.app';
