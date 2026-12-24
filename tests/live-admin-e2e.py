#!/usr/bin/env python3
"""tests/live-admin-e2e.py — parcours RÉEL en ligne, clé anon uniquement (aucun secret).

Rejoue, contre le projet Supabase actif, exactement ce que font les deux applications :

  1. l'administrateur se connecte (admin@sut-users.app) et `is_admin()` répond true ;
     s'il ne se connecte pas, le script s'arrête en le disant clairement ;
  2. un utilisateur temporaire s'inscrit, crée son profil, dépose une photo dans le
     bucket `rapports` puis un rapport qui la référence ;
  3. **soft delete côté utilisateur** : `soft_delete_rapport` → le rapport reste en base
     (`is_deleted = true`), sa photo reste dans le bucket, et l'admin le voit toujours ;
  4. l'utilisateur ne peut PAS faire de suppression définitive (`hard_delete_rapport`
     refusé : « Administrateur requis ») ;
  5. **effaçage complet côté admin** : `hard_delete_rapport` (ligne supprimée) puis
     retrait de la photo du bucket (ce que fait l'app admin) → plus de ligne en base,
     URL publique de la photo en 404, dossier vidé ;
  6. nettoyage : l'admin supprime le compte temporaire (`delete_user`), et la connexion
     de ce compte est refusée ensuite.

Usage : python3 tests/live-admin-e2e.py
        ADMIN_USER=admin ADMIN_PASS='SUTadmin2026!' python3 tests/live-admin-e2e.py
"""
import http.client, json, os, pathlib, re, secrets, ssl, string, sys, time, urllib.request, urllib.error

REF = os.environ.get("SUPABASE_REF", "cyvmkvhnympziikfiqca")
API = f"https://{REF}.supabase.co"
ROOT = pathlib.Path(__file__).resolve().parent.parent
ADMIN_USER = os.environ.get("ADMIN_USER", "admin")
ADMIN_PASS = os.environ.get("ADMIN_PASS", "SUTadmin2026!")

ANON = re.search(r'__SUPABASE_ANON\s*=\s*"([^"]+)"',
                 (ROOT / "user-app" / "supabase-config.js").read_text(encoding="utf-8")).group(1)

RESULTS = []


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond)))
    print(("  OK   " if cond else "  FAIL ") + name + (f"  [{detail}]" if detail else ""), flush=True)
    return bool(cond)


def call(method, path, body=None, token=None, raw=None, ctype="application/json",
         apikey=None, headers=None, retries=4, timeout=40):
    """Requête HTTPS vers le projet. Renvoie (status, corps décodé si JSON)."""
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(API + path, data=data, method=method)
            req.add_header("apikey", apikey or ANON)
            req.add_header("Authorization", f"Bearer {token or apikey or ANON}")
            if data is not None:
                req.add_header("Content-Type", ctype)
            for k, v in (headers or {}).items():
                req.add_header(k, v)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                txt = r.read().decode(errors="replace")
                try:
                    return r.status, (json.loads(txt) if txt.strip()[:1] in "[{\"" else txt)
                except Exception:
                    return r.status, txt
        except urllib.error.HTTPError as e:
            txt = e.read().decode(errors="replace")
            try:
                return e.code, json.loads(txt)
            except Exception:
                return e.code, txt
        except Exception as e:                    # réseau capricieux
            last = e
            time.sleep(1.5 * (attempt + 1))
    return 0, f"réseau: {last}"


def login(email, password):
    st, body = call("POST", "/auth/v1/token?grant_type=password",
                    {"email": email, "password": password})
    if st == 200 and isinstance(body, dict):
        return body.get("access_token"), body.get("user") or {}
    return None, body


def rand(n=6):
    return "".join(secrets.choice(string.ascii_lowercase + string.digits) for _ in range(n))


# un petit JPEG valide (1x1 px) — suffisant pour le bucket
JPEG = bytes.fromhex(
    "ffd8ffe000104a46494600010100000100010000ffdb004300ffffffffffffffffffffffffffffffff"
    "ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff"
    "ffffffffffffffffffffffffffffffffffffffc2000b080001000101011100ffc400140001000000"
    "00000000000000000000000009ffc40014100100000000000000000000000000000000ffda000801"
    "0100003f00d2cf20ffd9")


def main():
    print(f"Projet : {REF}\n")

    # ---- 0. schéma en ligne (get_profile sans session) ------------------------
    print("— 0. Schéma en ligne —")
    st, body = call("POST", "/rest/v1/rpc/get_profile", {})
    code = body.get("code") if isinstance(body, dict) else None
    check("get_profile() sans session : pas d'erreur 23502 (schéma à jour)",
          not (st == 400 and code == "23502"), f"HTTP {st} {str(body)[:90]}")

    # ---- 1. connexion administrateur -----------------------------------------
    print("\n— 1. Connexion administrateur —")
    admin_tok, admin_user = login(f"{ADMIN_USER}@sut-users.app", ADMIN_PASS)
    if not check(f"connexion {ADMIN_USER} / {ADMIN_PASS}", admin_tok is not None,
                 str(admin_user)[:160]):
        print("\n⛔ L'APK Admin ne peut pas se connecter tant que ce point échoue.")
        print("   → coller supabase-admin-reset.sql dans le SQL Editor du projet " + REF)
        return 1
    admin_id = admin_user.get("id")
    st, body = call("POST", "/rest/v1/rpc/is_admin", {}, token=admin_tok)
    check("is_admin() = true pour ce compte", body is True, f"HTTP {st} {body}")

    st, prof = call("GET", "/rest/v1/users?select=id,username,role&username=eq.admin",
                    token=admin_tok)
    check("profil public.users : username=admin, role=admin",
          isinstance(prof, list) and prof and prof[0]["role"] == "admin", str(prof)[:120])

    # ---- 2. utilisateur temporaire : inscription + rapport + photo -----------
    print("\n— 2. Utilisateur temporaire : inscription, photo, rapport —")
    tag = "e2e" + rand(6)
    mail = f"{tag}@sut-users.app"
    passwd = "Test" + rand(8) + "!"
    st, body = call("POST", "/auth/v1/signup", {"email": mail, "password": passwd})
    if not (st == 200 and isinstance(body, dict) and body.get("access_token")):
        check("inscription " + mail, False, f"HTTP {st} {str(body)[:160]}")
        return 1
    tok_u, user = body["access_token"], body["user"]
    uid = user["id"]
    check(f"inscription {mail}", True, uid[:8] + "…")

    st, body = call("POST", "/rest/v1/rpc/create_profile",
                    {"p_username": tag, "p_role": "user"}, token=tok_u)
    check("create_profile(username, 'user')", st in (200, 201), f"HTTP {st} {str(body)[:100]}")

    loc = "E2E-" + tag.upper()
    photo_path = f"{uid}/{loc}/pano-{int(time.time())}.jpg"
    st, body = call("POST", f"/storage/v1/object/rapports/{photo_path}", raw=JPEG,
                    token=tok_u, ctype="image/jpeg")
    check("photo déposée dans le bucket (dossier <uid>/…)", st in (200, 201),
          f"HTTP {st} {str(body)[:120]}")

    st, body = call("POST", "/rest/v1/rapports?select=*", {
        "user_id": uid, "locality_id": loc, "locality_name": "Essai effaçage complet",
        "region": "Nord", "photo_slots": [f"pano|{photo_path}"],
    }, token=tok_u, headers={"Prefer": "return=representation"})
    rid = body[0]["id"] if isinstance(body, list) and body else None
    if not check("rapport créé en base", st in (200, 201) and rid, f"HTTP {st} {str(body)[:160]}"):
        return 1

    pub = f"{API}/storage/v1/object/public/rapports/{photo_path}"
    with urllib.request.urlopen(pub, timeout=30) as r:
        check("photo publique servie avant suppression", r.status == 200, f"HTTP {r.status}")

    # ---- 3. soft delete côté utilisateur -------------------------------------
    print("\n— 3. Suppression côté UTILISATEUR (soft delete) —")
    st, body = call("POST", "/rest/v1/rpc/soft_delete_rapport", {"p_id": rid}, token=tok_u)
    check("soft_delete_rapport() → true", st == 200 and body is True, f"HTTP {st} {body}")

    st, row = call("GET", f"/rest/v1/rapports?id=eq.{rid}&select=id,is_deleted", token=tok_u)
    check("le rapport reste en base avec is_deleted = true",
          isinstance(row, list) and len(row) == 1 and row[0]["is_deleted"] is True, str(row)[:120])

    st, row = call("GET", f"/rest/v1/rapports?id=eq.{rid}&select=id,is_deleted", token=admin_tok)
    check("l'ADMIN voit toujours le rapport supprimé par l'utilisateur",
          isinstance(row, list) and len(row) == 1, str(row)[:120])

    with urllib.request.urlopen(pub, timeout=30) as r:
        check("la photo est conservée après le soft delete", r.status == 200, f"HTTP {r.status}")

    # ---- 4. l'utilisateur n'a pas le droit d'effacer définitivement ----------
    print("\n— 4. Refus du hard delete pour un non-admin —")
    st, body = call("POST", "/rest/v1/rpc/hard_delete_rapport", {"p_id": rid}, token=tok_u)
    msg = json.dumps(body) if not isinstance(body, str) else body
    check("hard_delete_rapport() refusé à l'utilisateur (« Administrateur requis »)",
          st >= 400 and "Administrateur requis" in msg, f"HTTP {st} {msg[:120]}")
    st, row = call("GET", f"/rest/v1/rapports?id=eq.{rid}&select=id", token=admin_tok)
    check("le rapport est toujours en base après la tentative", isinstance(row, list) and len(row) == 1)

    # ---- 5. effaçage complet côté admin --------------------------------------
    print("\n— 5. Effaçage COMPLET côté ADMIN (ligne + photo du bucket) —")
    st, body = call("POST", "/rest/v1/rpc/hard_delete_rapport", {"p_id": rid}, token=admin_tok)
    check("hard_delete_rapport() → true", st == 200 and body is True, f"HTTP {st} {body}")

    st, row = call("GET", f"/rest/v1/rapports?id=eq.{rid}&select=id", token=admin_tok)
    check("la ligne du rapport a disparu de la base", st == 200 and row == [], str(row)[:120])
    st, row = call("GET", f"/rest/v1/rapports?id=eq.{rid}&select=id", token=tok_u)
    check("… et elle a disparu aussi pour l'utilisateur", st == 200 and row == [], str(row)[:120])

    # retrait de la photo du bucket, comme le fait l'app admin après le hard delete
    st, body = call("DELETE", "/storage/v1/object/rapports", {"prefixes": [photo_path]},
                    token=admin_tok)
    check("photo retirée du bucket par l'admin", st in (200, 204), f"HTTP {st} {str(body)[:120]}")

    st, listing = call("POST", "/storage/v1/object/list/rapports",
                       {"prefix": f"{uid}/{loc}", "limit": 100}, token=admin_tok)
    check("dossier photo vide dans le bucket", st == 200 and listing == [], str(listing)[:120])

    try:
        with urllib.request.urlopen(pub, timeout=30) as r:
            gone = r.status == 404
    except urllib.error.HTTPError as e:
        gone = e.code == 404
    check("URL publique de la photo → 404", gone)

    # ---- 6. nettoyage : suppression du compte temporaire par l'admin ---------
    print("\n— 6. Nettoyage —")
    st, body = call("POST", "/rest/v1/rpc/delete_user", {"p_id": uid}, token=admin_tok)
    check("delete_user() par l'admin → true", st == 200 and body is True, f"HTTP {st} {body}")
    tok_u2, err = login(mail, passwd)
    check("le compte temporaire ne peut plus se connecter", tok_u2 is None, str(err)[:100])
    st, prof = call("GET", f"/rest/v1/users?id=eq.{uid}&select=id", token=admin_tok)
    check("profil public.users supprimé en cascade", st == 200 and prof == [], str(prof)[:100])

    bad = [n for n, c in RESULTS if not c]
    print(f"\n{len(RESULTS) - len(bad)}/{len(RESULTS)} contrôle(s) OK"
          + (f" — ÉCHECS : {', '.join(bad)}" if bad else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
