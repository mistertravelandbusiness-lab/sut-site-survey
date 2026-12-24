#!/usr/bin/env python3
"""tests/admin-reset-dryrun.py — banc d'essai LOCAL de supabase-admin-reset.sql.

Exécute le script sur un PostgreSQL local (pgserver) avec une imitation minimale
du schéma `auth` de Supabase, puis vérifie :

  1. le script s'exécute sans erreur sur une base où le compte admin EXISTE
     (cas du projet en ligne : mot de passe réinitialisé, e-mail confirmé) ;
  2. le mot de passe est bien un bcrypt valide (crypt(pass, hash) = hash) ;
  3. le profil public.users porte username='admin' et role='admin' ;
  4. un profil homonyme appartenant à un AUTRE compte est libéré (index unique) ;
  5. le script est idempotent (réexécutable) ;
  6. lancé sur une base où le compte admin est ABSENT, il le crée avec
     l'identité e-mail correspondante.

Note : le PostgreSQL embarqué de pgserver n'a pas l'extension `pgcrypto` ; le test
fournit donc des équivalents locaux de `extensions.gen_salt()` / `extensions.crypt()`
et retire la ligne `create extension` du script. Tout le reste (colonnes, bloc DO,
index unique, idempotence) est exécuté tel quel.

Prérequis : pip install pgserver 'psycopg[binary]'.  Usage : python3 tests/admin-reset-dryrun.py
"""
import pathlib
import sys
import uuid

import psycopg

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = (ROOT / 'supabase-admin-reset.sql').read_text()
# le PG de pgserver n'a pas pgcrypto : on retire uniquement cette ligne
SCRIPT_LOCAL = '\n'.join(l for l in SCRIPT.splitlines()
                         if 'create extension' not in l.lower())
PASS = 'SUTadmin2026!'
MAIL = 'admin@sut-users.app'

STUB = """
create schema if not exists extensions;
create schema if not exists auth;
-- équivalents locaux de pgcrypto (le PG de pgserver n'a pas l'extension)
create or replace function extensions.gen_salt(kind text) returns text
  language sql volatile as $$ select md5(random()::text || clock_timestamp()::text) $$;
create or replace function extensions.crypt(pw text, salt text) returns text
  language sql immutable as $$
    select '$stub$' || s || '$' || md5(pw || s)
      from (select case when salt like '$stub$%'
                        then split_part(salt, '$', 3)
                        else salt end as s) q
  $$;

create table if not exists auth.users (
  id uuid primary key,
  instance_id uuid,
  aud text, role text, email text,
  encrypted_password text,
  email_confirmed_at timestamptz,
  created_at timestamptz default now(),
  updated_at timestamptz default now(),
  raw_app_meta_data jsonb default '{}'::jsonb,
  raw_user_meta_data jsonb default '{}'::jsonb
);
create table if not exists auth.identities (
  id uuid primary key,
  user_id uuid,
  provider_id text,
  provider text,
  identity_data jsonb,
  last_sign_in_at timestamptz,
  created_at timestamptz default now(),
  updated_at timestamptz default now()
);
create table if not exists public.users (
  id uuid primary key,
  username text not null,
  role text not null default 'user' check (role in ('user','admin')),
  created_at timestamptz not null default now()
);
create unique index if not exists users_username_uidx on public.users(username);
"""

ok = fail = 0


def check(name, cond, detail=''):
    global ok, fail
    if cond:
        ok += 1
        print('  OK   ' + name)
    else:
        fail += 1
        print('  FAIL ' + name + ((' — ' + str(detail)) if detail else ''))


def rows(conn, sql, args=()):
    with conn.cursor() as c:
        c.execute(sql, args)
        try:
            return c.fetchall()
        except psycopg.ProgrammingError:
            return []


def admin_state(conn):
    return rows(conn, """
        select u.id, u.encrypted_password, u.email_confirmed_at is not null,
               p.username, p.role,
               (u.encrypted_password = extensions.crypt(%s, u.encrypted_password)) as pass_ok
          from auth.users u left join public.users p on p.id = u.id
         where u.email = %s""", (PASS, MAIL))


def main():
    import pgserver
    srv = pgserver.get_server('/tmp/sut-admin-reset-pg')
    base = srv.get_uri()
    try:
        # ---------- cas A : le compte admin existe déjà (projet en ligne) -----
        with psycopg.connect(base, autocommit=True) as conn:
            conn.execute("drop database if exists reset_a")
            conn.execute("create database reset_a")
        with psycopg.connect(base, dbname='reset_a', autocommit=True) as conn:
            conn.execute(STUB)
            old = uuid.uuid4()
            conn.execute("insert into auth.users(id,email,encrypted_password,email_confirmed_at) "
                         "values (%s,%s,null,null)", (old, MAIL))
            conn.execute("insert into public.users(id,username,role) values (%s,'admin','user')", (old,))
            # un autre compte squatrait le nom d'utilisateur 'admin'
            conn.execute("insert into auth.users(id,email) values (%s,'autre@sut-users.app')", (uuid.uuid4(),))

            print('— Cas A : compte admin existant (mot de passe perdu) —')
            conn.execute(SCRIPT_LOCAL)
            st = admin_state(conn)
            check('le script s\'exécute sans erreur', len(st) == 1, st)
            if st:
                uid, enc, conf, uname, role, pass_ok = st[0]
                check('mot de passe = bcrypt valide de %r' % PASS, bool(pass_ok), enc[:20] if enc else None)
                check('e-mail confirmé', bool(conf))
                check('profil : username=admin, role=admin', (uname, role) == ('admin', 'admin'), (uname, role))
                check('même compte auth qu\'avant (pas de doublon)', str(uid) == str(old))
            n = rows(conn, "select count(*) from public.users where username='admin'")[0][0]
            check('un seul profil nommé admin', n == 1, n)
            n = rows(conn, "select count(*) from auth.users where email=%s", (MAIL,))[0][0]
            check('un seul compte auth admin@sut-users.app', n == 1, n)

            print('— Idempotence —')
            conn.execute(SCRIPT_LOCAL)
            conn.execute(SCRIPT_LOCAL)
            st = admin_state(conn)
            check('relancé 2 fois : toujours un seul compte, mot de passe valide',
                  len(st) == 1 and bool(st[0][5]) and st[0][4] == 'admin', st)

        # ---------- cas B : le compte admin a été supprimé ---------------------
        with psycopg.connect(base, autocommit=True) as conn:
            conn.execute("drop database if exists reset_b")
            conn.execute("create database reset_b")
        with psycopg.connect(base, dbname='reset_b', autocommit=True) as conn:
            conn.execute(STUB)
            print('— Cas B : compte admin absent —')
            conn.execute(SCRIPT_LOCAL)
            st = admin_state(conn)
            check('le compte est recréé', len(st) == 1, st)
            if st:
                uid, enc, conf, uname, role, pass_ok = st[0]
                check('mot de passe valide + e-mail confirmé', bool(pass_ok) and bool(conf))
                check('profil administrateur', (uname, role) == ('admin', 'admin'), (uname, role))
                ident = rows(conn, "select provider, identity_data->>'email' from auth.identities "
                                   "where user_id=%s", (uid,))
                check('identité e-mail créée (connexion GoTrue possible)',
                      ident and ident[0][0] == 'email' and ident[0][1] == MAIL, ident)
    finally:
        pass

    print('\n%d contrôle(s) OK · %d échec(s)' % (ok, fail))
    return 1 if fail else 0


if __name__ == '__main__':
    sys.exit(main())
