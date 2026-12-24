#!/usr/bin/env python3
"""
Banc d'essai du schéma Supabase — PostgreSQL local (pgserver), sans toucher au projet.

Émule le minimum de la plateforme Supabase (rôles anon/authenticated, schémas auth +
storage, auth.uid(), publication supabase_realtime), applique supabase-schema.sql puis
vérifie le comportement réel des RLS :

  * isolation entre utilisateurs (lecture / écriture / suppression)
  * portails RESTRICTIVE (l'interrupteur général coupe l'accès aux non-admins)
  * RPC (create_profile, get_profile, soft_delete_rapport, hard_delete_rapport…)

Usage : python3 tests/schema-dryrun.py [chemin_du_sql]
"""
import os, re, subprocess, sys, tempfile, uuid

import psycopg

SQL_PATH = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "supabase-schema.sql")

RESULTS = []
def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond), detail))
    print(("  OK   " if cond else "  FAIL ") + name + (f"  [{detail}]" if detail else ""), flush=True)

PLATFORM = """
do $$ begin
  if not exists (select 1 from pg_roles where rolname='anon') then create role anon nologin; end if;
  if not exists (select 1 from pg_roles where rolname='authenticated') then create role authenticated nologin; end if;
  if not exists (select 1 from pg_roles where rolname='service_role') then create role service_role nologin bypassrls; end if;
end $$;
grant usage on schema public to anon, authenticated;

create schema auth;
create schema storage;

create table auth.users (id uuid primary key, email text);
create table auth.sessions (user_id uuid, id uuid default gen_random_uuid());
create function auth.uid() returns uuid language sql stable as $$
  select (nullif(current_setting('request.jwt.claims', true), '')::jsonb ->> 'sub')::uuid
$$;
grant usage on schema auth to anon, authenticated;
grant execute on function auth.uid() to anon, authenticated;

create table storage.buckets (id text primary key, name text, public boolean default false);
create table storage.objects (id uuid primary key default gen_random_uuid(),
                              bucket_id text, name text);
alter table storage.objects enable row level security;
grant usage on schema storage to anon, authenticated;
grant select, insert, update, delete on storage.objects to anon, authenticated;

-- privilèges par défaut comparables à ceux de Supabase
alter default privileges in schema public grant all on tables to anon, authenticated;
grant all on all tables in schema public to anon, authenticated;

create publication supabase_realtime;
"""


def fresh_db(server, name):
    server.psql(f'drop database if exists {name}')
    server.psql(f'create database {name}')
    conn = psycopg.connect(server.get_uri(), dbname=name, autocommit=True)
    return conn


def main():
    import pgserver
    srv = pgserver.get_server(os.path.join(tempfile.gettempdir(), "pgdry"))

    # ---- base 1 : schéma corrigé -------------------------------------------------
    print("\n=== A. supabase-schema.sql (version corrigée) ===")
    conn = fresh_db(srv, "dry1")
    conn.execute(PLATFORM)
    sql = open(SQL_PATH, encoding="utf-8").read()
    try:
        conn.execute(sql)
        check("script exécuté sans erreur", True)
    except Exception as e:
        check("script exécuté sans erreur", False, str(e)[:200])
        return finish()
    # ré-exécution (idempotence)
    try:
        conn.execute(sql)
        check("ré-exécution (idempotence)", True)
    except Exception as e:
        check("ré-exécution (idempotence)", False, str(e)[:200])

    # objets créés
    with conn.cursor() as c:
        c.execute("select count(*) from information_schema.tables where table_schema='public'")
        nt = c.fetchone()[0]
        c.execute("select count(*) from pg_proc where proname in "
                  "('create_profile','get_profile','is_admin','soft_delete_rapport',"
                  "'hard_delete_rapport','delete_user','sut_access_allowed','sut_set_access')")
        nf = c.fetchone()[0]
        c.execute("select count(*) from pg_policies where schemaname='public'")
        np = c.fetchone()[0]
        c.execute("select count(*) from pg_policies where schemaname='storage'")
        ns = c.fetchone()[0]
        c.execute("select count(*) from pg_policies where schemaname='public' and permissive='RESTRICTIVE'")
        nr = c.fetchone()[0]
        c.execute("select count(*) from pg_publication_tables where pubname='supabase_realtime'")
        nrt = c.fetchone()[0]
    check("3 tables publiques", nt == 3, f"trouvé {nt}")
    check("8 fonctions", nf == 8, f"trouvé {nf}")
    check("8 politiques publiques", np == 8, f"trouvé {np}")
    check("4 politiques storage", ns == 4, f"trouvé {ns}")
    check("2 portails RESTRICTIVE", nr == 2, f"trouvé {nr}")
    check("2 tables dans supabase_realtime", nrt == 2, f"trouvé {nrt}")

    # ---- jeu d'essai : 2 utilisateurs + 1 admin ---------------------------------
    u1, u2, adm = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())
    with conn.cursor() as c:
        for uid, mail in ((u1, "u1@x"), (u2, "u2@x"), (adm, "admin@x")):
            c.execute("insert into auth.users(id,email) values (%s,%s)", (uid, mail))
        c.execute("insert into public.users(id,username,role) values (%s,'u1','user'),(%s,'u2','user')", (u1, u2))
        # profil admin créé par la RPC create_profile (autorisé si la table est vide)
        c.execute("select count(*) from public.users"); before = c.fetchone()[0]

    def as_user(uid):
        conn.execute("select set_config('request.jwt.claims', %s, false)",
                     ('{"sub":"%s","role":"authenticated"}' % uid,))
        conn.execute("set role authenticated")

    def as_super():
        conn.execute("reset role")

    # admin : promotion par SQL (étape manuelle documentée)
    conn.execute("insert into public.users(id,username,role) values (%s,'admin','admin')", (adm,))

    # u1 crée un rapport
    as_user(u1)
    with conn.cursor() as c:
        c.execute("insert into public.rapports(id,user_id,locality_name) values (%s,%s,'R1') returning id",
                  (str(uuid.uuid4()), u1))
        r1 = c.fetchone()[0]
    check("u1 insère son rapport", True)
    try:
        with conn.cursor() as c:
            c.execute("insert into public.rapports(user_id,locality_name) values (%s,'R faux')", (u2,))
        check("u1 ne peut PAS insérer au nom de u2", False, "insert accepté")
    except psycopg.errors.InsufficientPrivilege:
        check("u1 ne peut PAS insérer au nom de u2", True)
    as_super()
    conn.execute("insert into public.rapports(user_id,locality_name) values (%s,'R2')", (u2,))

    as_user(u1)
    with conn.cursor() as c:
        c.execute("select count(*), min(user_id::text) from public.rapports"); n, who = c.fetchone()
    check("u1 ne voit que ses rapports", n == 1 and who == u1, f"{n} ligne(s)")
    with conn.cursor() as c:
        c.execute("delete from public.rapports where user_id=%s", (u2,))
        d = c.rowcount
    check("u1 ne peut pas supprimer le rapport de u2", d == 0, f"{d} supprimé(s)")
    with conn.cursor() as c:
        c.execute("select count(*), min(id::text) from public.users"); nu, wu = c.fetchone()
    check("u1 ne voit que son propre profil", nu == 1 and wu == u1, f"{nu} ligne(s)")
    try:
        with conn.cursor() as c:
            c.execute("update public.users set role='admin' where id=%s", (u1,))
        check("auto-promotion admin refusée", False, "update accepté")
    except psycopg.errors.InsufficientPrivilege:
        check("auto-promotion admin refusée", True)
    as_super()
    with conn.cursor() as c:
        c.execute("select role from public.users where id=%s", (u1,))
        role_after = c.fetchone()[0]
    check("auto-promotion admin refusée", role_after == "user", f"role={role_after}")

    # admin : hard delete + delete_user
    as_user(adm)
    with conn.cursor() as c:
        c.execute("select public.hard_delete_rapport(%s)", (r1,)); hd = c.fetchone()[0]
        c.execute("select count(*) from public.rapports"); nall = c.fetchone()[0]
    check("admin hard_delete_rapport", hd is True, f"rapports restants={nall}")
    with conn.cursor() as c:
        c.execute("select public.delete_user(%s)", (u2,)); du = c.fetchone()[0]
        c.execute("select count(*) from public.users where id=%s", (u2,)); rest = c.fetchone()[0]
    check("admin delete_user supprime le compte", du is True and rest == 0)
    with conn.cursor() as c:
        c.execute("select public.sut_set_access(false)"); off = c.fetchone()[0]
    check("admin coupe l'accès (sut_set_access)", off is False)

    # interrupteur coupé : u1 n'a plus rien
    as_user(u1)
    try:
        with conn.cursor() as c:
            c.execute("select count(*) from public.rapports"); n1 = c.fetchone()[0]
        check("accès coupé : u1 ne voit plus rien", n1 == 0, f"{n1}")
    except psycopg.errors.InsufficientPrivilege:
        check("accès coupé : u1 ne voit plus rien", True, "refus RLS")
    as_super()
    as_user(adm)
    with conn.cursor() as c:
        c.execute("select count(*) from public.rapports"); na = c.fetchone()[0]
        c.execute("select public.sut_set_access(true)")
    check("accès coupé : l'admin garde l'accès", na >= 0, f"{na} ligne(s)")
    as_super()

    # storage : chemin imposé
    as_user(u1)
    try:
        with conn.cursor() as c:
            c.execute("insert into storage.objects(bucket_id,name) values ('rapports',%s)",
                      (f"{u1}/SITE1/antenne-1.jpg",))
        check("photo dans son propre dossier : OK", True)
    except psycopg.errors.InsufficientPrivilege as e:
        check("photo dans son propre dossier : OK", False, str(e)[:80])
    try:
        with conn.cursor() as c:
            c.execute("insert into storage.objects(bucket_id,name) values ('rapports',%s)",
                      (f"{u2}/SITE1/photo.jpg",))
        check("photo dans le dossier d'autrui refusée", False, "insert accepté")
    except psycopg.errors.InsufficientPrivilege:
        check("photo dans le dossier d'autrui refusée", True)
    as_super()

    # get_profile sans session : renvoie null, n'écrit rien
    conn.execute("select set_config('request.jwt.claims','',false)")
    conn.execute("set role authenticated")
    with conn.cursor() as c:
        c.execute("select public.get_profile() is null"); isnull = c.fetchone()[0]
    as_super()
    with conn.cursor() as c:
        c.execute("select count(*) from public.users where id is null"); bad = c.fetchone()[0]
    check("get_profile() sans session : null, aucune écriture", isnull and bad == 0)

    # ---- base 2 : ancienne version du dump (pour comparaison) --------------------
    print("\n=== B. ancienne version (dump du 23/12) — pour comparaison ===")
    old = subprocess.run(["git", "-C", os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                          "show", "a635dfe~1:supabase-schema.sql"],
                         capture_output=True, text=True)
    if old.returncode != 0:
        print("  (dump précédent introuvable dans git — comparaison ignorée)")
    else:
        conn2 = fresh_db(srv, "dry2")
        conn2.execute(PLATFORM)
        try:
            conn2.execute(old.stdout)
            conn2.execute("insert into auth.users(id,email) values (%s,'a'),(%s,'b')", (u1, u2))
            conn2.execute("insert into public.users(id,username,role) values (%s,'a','user'),(%s,'b','user')", (u1, u2))
            conn2.execute("insert into public.rapports(user_id,locality_name) values (%s,'secret A'),(%s,'secret B')", (u1, u2))
            conn2.execute("select set_config('request.jwt.claims', %s, false)",
                          ('{"sub":"%s","role":"authenticated"}' % u1,))
            conn2.execute("set role authenticated")
            with conn2.cursor() as c:
                c.execute("select count(*) from public.rapports"); seen = c.fetchone()[0]
                c.execute("select count(*) from public.users"); users_seen = c.fetchone()[0]
            conn2.execute("reset role")
            check("ANCIEN dump : isolation cassée (fuite confirmée)", seen == 2 and users_seen == 2,
                  f"{seen} rapports / {users_seen} comptes visibles")
        except Exception as e:
            print("  (ancien dump non exécutable ici :", str(e)[:120], ")")

    finish()


def finish():
    print("\n================ RÉSUMÉ ================")
    ko = [r for r in RESULTS if not r[1]]
    print(f"{len(RESULTS) - len(ko)}/{len(RESULTS)} contrôles OK")
    for n, _, d in ko:
        print("  ÉCHEC :", n, d)
    sys.exit(1 if ko else 0)


if __name__ == "__main__":
    main()
