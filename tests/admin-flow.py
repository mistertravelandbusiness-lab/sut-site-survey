#!/usr/bin/env python3
"""
Réinitialisation du compte admin + nettoyage des comptes de test + parcours admin
(hard delete) sur le projet Supabase en ligne.

Tout passe par HTTPS avec la clé service_role — AUCUN SQL, AUCUN accès direct à la base.

  export SERVICE_KEY='…service_role…'      (Supabase → Project Settings → API)
  python3 tests/admin-flow.py [--new-password 'SUTadmin2026!'] [--dry-run]

Étapes :
  1. liste les comptes auth et repère admin@sut-users.app
  2. réinitialise son mot de passe (Admin API) + s'assure que public.users.role = 'admin'
  3. supprime les comptes de test  verif…@sut-users.app  (cascade users/rapports)
  4. purge les dossiers photos orphelins du bucket `rapports`
  5. rejoue le parcours admin réel :
       connexion admin → is_admin() → un utilisateur dépose un rapport →
       l'admin le supprime définitivement (hard_delete_rapport) → vérification
  6. supprime le compte temporaire créé pour 5.
"""
import argparse, base64, json, os, re, sys, time, urllib.error, urllib.request

REF = os.environ.get("SUPABASE_REF", "cyvmkvhnympziikfiqca")
API = f"https://{REF}.supabase.co"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def anon_key():
    src = open(os.path.join(ROOT, "user-app", "supabase-config.js"), encoding="utf-8").read()
    return re.search(r'__SUPABASE_ANON\s*=\s*"([^"]+)"', src).group(1)


ANON = anon_key()
SVC = os.environ.get("SERVICE_KEY", "").strip()
DRY = False
RESULTS = []


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond), detail))
    print(("  OK   " if cond else "  FAIL ") + name + (f"  [{detail}]" if detail else ""), flush=True)
    return bool(cond)


def call(method, path, body=None, token=None, key=None, raw=None, ctype="application/json", retries=6):
    """Appel HTTP avec réessais (l'egress peut être capricieux)."""
    key = key or SVC
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(API + path, data=data, method=method)
            req.add_header("apikey", key)
            req.add_header("Authorization", f"Bearer {token or key}")
            if data is not None:
                req.add_header("Content-Type", ctype)
            req.add_header("Prefer", "return=representation")
            with urllib.request.urlopen(req, timeout=30) as r:
                txt = r.read().decode()
                return r.status, (json.loads(txt) if txt.strip().startswith(("[", "{")) else txt)
        except urllib.error.HTTPError as e:
            txt = e.read().decode()
            try:
                return e.code, json.loads(txt)
            except Exception:
                return e.code, txt
        except Exception as e:            # réseau
            last = e
            time.sleep(1.5 * (attempt + 1))
    return 0, str(last)


def jwt_payload(key):
    parts = key.split('.')
    if len(parts) != 3:
        return None
    try:
        p = parts[1] + '=' * (-len(parts[1]) % 4)
        return json.loads(base64.urlsafe_b64decode(p))
    except Exception:
        return None


def preflight_key():
    """Refuse une clé qui n'est pas celle du projet actif, avec un message clair."""
    payload = jwt_payload(SVC)
    if payload is None:
        if SVC.startswith('sb_secret_'):
            return True                      # nouvelle génération de clés secrètes
        print("SERVICE_KEY n'est ni un JWT (eyJ…eyJ…signature) ni une clé « sb_secret_… ».")
        return False
    if payload.get('role') != 'service_role':
        print(f"SERVICE_KEY : rôle « {payload.get('role')} » au lieu de « service_role ».")
        return False
    ref = payload.get('ref')
    if ref and ref != REF:
        print(f"⚠ Clé du projet « {ref} », alors que le projet ACTIF est « {REF} ».")
        print("  → Supabase Studio → projet « SUT Survey » (" + REF + ") → Project Settings →")
        print("    API Keys → « service_role » (ou « Secret keys » → sb_secret_…).")
        print("  → Cette clé-là est refusée par le projet actif (401 Invalid API key).")
        return False
    return True


def main():
    global DRY
    ap = argparse.ArgumentParser()
    ap.add_argument("--new-password", default="SUTadmin2026!")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    DRY = args.dry_run

    if not SVC:
        print("SERVICE_KEY manquante (export SERVICE_KEY=… ou --dry-run impossible)."); sys.exit(2)
    if not preflight_key():
        sys.exit(2)
    print(f"Projet : {REF}\nMode   : {'DRY-RUN (aucune écriture)' if DRY else 'RÉEL'}\n")

    # ---- 1. comptes ----------------------------------------------------------
    st, users = call("GET", "/auth/v1/admin/users?per_page=200")
    if not check("liste des comptes (Admin API)", st == 200 and isinstance(users, dict),
                 f"HTTP {st}" + ("" if st == 200 else f" {str(users)[:120]}")):
        sys.exit(1)
    us = users.get("users", [])
    print(f"        {len(us)} compte(s) : " + ", ".join(u["email"] for u in us))

    adm = next((u for u in us if u["email"] == "admin@sut-users.app"), None)
    test_accs = [u for u in us if re.fullmatch(r"verif[a-z0-9]*@sut-users\.app", u["email"])]

    # ---- 2. mot de passe admin ----------------------------------------------
    if adm:
        if not DRY:
            st, body = call("PUT", f"/auth/v1/admin/users/{adm['id']}",
                            {"password": args.new_password, "email_confirm": True})
            check("mot de passe admin réinitialisé", st == 200, f"HTTP {st}")
            st, _ = call("PATCH", "/rest/v1/users?username=eq.admin", {"role": "admin"}, token=SVC)
            check("public.users.role = admin garanti", st in (200, 204), f"HTTP {st}")
        else:
            check("(dry-run) mot de passe admin à réinitialiser", True)
    else:
        check("compte admin présent", False, "admin@sut-users.app introuvable")

    # ---- 3. suppression des comptes de test ----------------------------------
    if test_accs:
        for u in test_accs:
            if DRY:
                print(f"        (dry-run) supprimerait {u['email']}")
                continue
            st, _ = call("DELETE", f"/auth/v1/admin/users/{u['id']}")
            check(f"compte de test supprimé : {u['email']}", st in (200, 204), f"HTTP {st}")
    else:
        check("aucun compte de test restant", True)

    # ---- 4. dossiers photos orphelins ---------------------------------------
    if not DRY:
        st, live = call("GET", "/auth/v1/admin/users?per_page=1000")
        live_ids = {u["id"] for u in live.get("users", [])}
        st, folders = call("POST", "/storage/v1/object/list/rapports", {"prefix": "", "limit": 200})
        orphan_folders = [f["name"] for f in folders] if isinstance(folders, list) else []
        orphans = [f for f in orphan_folders if f not in live_ids]
        print(f"        dossiers photos : {len(orphan_folders)} — orphelins : {len(orphans)}")
        for f in orphans:
            st, objs = call("POST", "/storage/v1/object/list/rapports", {"prefix": f, "limit": 500})
            names = [o["name"] for o in objs] if isinstance(objs, list) else []
            sub = [f"{f}/{n}" for n in names]
            # les sous-dossiers contiennent les fichiers : on aplatit
            for s in list(sub):
                st2, objs2 = call("POST", "/storage/v1/object/list/rapports", {"prefix": s, "limit": 500})
                if isinstance(objs2, list):
                    sub += [f"{s}/{o['name']}" for o in objs2]
            files = [p for p in sub if re.search(r"\.(jpg|jpeg|png)$", p, re.I)]
            if not files:
                continue
            st, _ = call("DELETE", "/storage/v1/object/rapports",
                         {"prefixes": files})
            check(f"photos orphelines purgées ({f[:8]}…)", st in (200, 204), f"{len(files)} fichier(s)")
    else:
        print("        (dry-run) purge des photos orphelines ignorée")

    # ---- 5. parcours admin réel : hard delete --------------------------------
    if not DRY:
        st, tok = call("POST", "/auth/v1/token?grant_type=password",
                       {"email": "admin@sut-users.app", "password": args.new_password}, key=ANON)
        ok = check("connexion admin", st == 200 and isinstance(tok, dict) and "access_token" in tok,
                   f"HTTP {st}")
        if ok:
            adm_tok = tok["access_token"]
            st, isadm = call("POST", "/rest/v1/rpc/is_admin", {}, token=adm_tok, key=ANON)
            check("is_admin() = true", isadm is True, str(isadm))

            # un utilisateur temporaire dépose un rapport réel (avec photo)
            tmp_email = f"tmp{int(time.time()) % 100000}@sut-users.app"
            st, ntu = call("POST", "/auth/v1/signup",
                           {"email": tmp_email, "password": "SutTest2026!x"}, key=ANON)
            utf = ntu.get("access_token") if isinstance(ntu, dict) else None
            tmp_id = (ntu.get("user") or {}).get("id") if isinstance(ntu, dict) else None
            check("compte temporaire créé", bool(utf and tmp_id), f"HTTP {st}")

            rid = None
            if utf and tmp_id:
                st, r = call("POST", "/rest/v1/rapports",
                             {"user_id": tmp_id, "locality_name": "ADMIN FLOW TEST",
                              "locality_id": "SITE-ADM", "site_type": "macro"},
                             token=utf, key=ANON)
                rid = r[0]["id"] if st == 201 and isinstance(r, list) else None
                check("rapport réel déposé par l'utilisateur", rid is not None, f"HTTP {st}")

                st, img = call("POST",
                               f"/storage/v1/object/rapports/{tmp_id}/SITE-ADM/antenne.jpg",
                               raw=open(os.path.join(ROOT, "admin-app/img/examples/antenne.jpg"), "rb").read(),
                               token=utf, key=ANON, ctype="image/jpeg")
                photo_ok = st == 200
                check("photo réelle déposée dans le bucket", photo_ok, f"HTTP {st}")

            if rid:
                # un non-admin ne doit pas pouvoir supprimer définitivement
                st, _ = call("POST", "/rest/v1/rpc/hard_delete_rapport", {"p_id": rid},
                             token=utf, key=ANON)
                check("hard_delete refusé à un non-admin", st == 400, f"HTTP {st}")

                st, hd = call("POST", "/rest/v1/rpc/hard_delete_rapport", {"p_id": rid},
                              token=adm_tok, key=ANON)
                check("hard_delete_rapport par l'admin", st == 200 and hd is True, f"HTTP {st} {hd}")

                st, left = call("GET", f"/rest/v1/rapports?select=id&id=eq.{rid}",
                                token=adm_tok, key=ANON)
                check("rapport réellement supprimé de la base",
                      isinstance(left, list) and len(left) == 0, f"{left}")

                # la photo doit aussi disparaître (purge bucket côté app admin)
                if tmp_id:
                    st, _ = call("DELETE", "/storage/v1/object/rapports",
                                 {"prefixes": [f"{tmp_id}/SITE-ADM/antenne.jpg"]})
                    st2, objs = call("POST", "/storage/v1/object/list/rapports",
                                     {"prefix": f"{tmp_id}/SITE-ADM", "limit": 50})
                    check("photo purgée du bucket",
                          isinstance(objs, list) and len(objs) == 0, f"{objs}")

            if tmp_id:
                st, _ = call("DELETE", f"/auth/v1/admin/users/{tmp_id}")
                check("compte temporaire supprimé", st in (200, 204), f"HTTP {st}")

    # ---- résumé --------------------------------------------------------------
    bad = [r for r in RESULTS if not r[1]]
    print("\n================ RÉSUMÉ ================")
    print(f"{len(RESULTS) - len(bad)}/{len(RESULTS)} contrôles OK")
    for n, _, d in bad:
        print("  ÉCHEC :", n, d)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
