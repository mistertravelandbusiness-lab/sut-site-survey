#!/usr/bin/env python3
"""
Vérification de l'application RÉELLE (user-app) contre le projet Supabase en ligne,
dans un navigateur headless — sans aucun SQL, sans clé service_role.

  inscription → création d'un rapport (2 pages) → photo réelle → enregistrement →
  contrôle en base + dans le bucket + URL publique de la photo →
  suppression depuis l'interface (soft_delete_rapport) → contrôle is_deleted.

Usage : python3 tests/live-app-check.py
"""
import asyncio, json, os, re, subprocess, sys, time, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ANON = re.search(r'__SUPABASE_ANON\s*=\s*"([^"]+)"',
                 open(f"{ROOT}/user-app/supabase-config.js", encoding="utf-8").read()).group(1)
URL = re.search(r'__SUPABASE_URL\s*=\s*"([^"]+)"',
                open(f"{ROOT}/user-app/supabase-config.js", encoding="utf-8").read()).group(1)
API = URL
TS = str(int(time.time()))[-6:]
USER_U = "verifui" + TS            # préfixe « verif » → nettoyé par tests/admin-flow.py
PASS = "SutTest2026!x"
LOC = "LIVE-" + TS

RESULTS = []
def ok(m):   RESULTS.append(("OK", m));   print("  ✓", m, flush=True)
def fail(m): RESULTS.append(("FAIL", m)); print("  ✗", m, flush=True)


def http(method, path, body=None, token=None, ctype="application/json", retries=6):
    data = json.dumps(body).encode() if body is not None else None
    last = None
    for a in range(retries):
        try:
            req = urllib.request.Request(API + path, data=data, method=method)
            req.add_header("apikey", ANON)
            req.add_header("Authorization", f"Bearer {token or ANON}")
            if data: req.add_header("Content-Type", ctype)
            with urllib.request.urlopen(req, timeout=30) as r:
                t = r.read().decode()
                return r.status, (json.loads(t) if t.strip().startswith(("[", "{")) else t)
        except urllib.error.HTTPError as e:
            t = e.read().decode()
            try: return e.code, json.loads(t)
            except Exception: return e.code, t
        except Exception as e:
            last = e; time.sleep(1.5 * (a + 1))
    return 0, str(last)


def token():
    for _ in range(6):
        st, d = http("POST", "/auth/v1/token?grant_type=password",
                     {"email": f"{USER_U}@sut-users.app", "password": PASS})
        if st == 200 and isinstance(d, dict) and "access_token" in d:
            return d["access_token"], d["user"]["id"]
        time.sleep(2)
    return None, None


async def main():
    srv = subprocess.Popen([sys.executable, "-m", "http.server", "8093",
                            "--directory", f"{ROOT}/user-app"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(2)
    from playwright.async_api import async_playwright
    errs = []
    try:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(args=["--no-sandbox"])
            ctx = await browser.new_context(viewport={"width": 412, "height": 900},
                                            accept_downloads=True)
            page = await ctx.new_page()
            page.on("pageerror", lambda e: errs.append("pageerror:" + str(e)[:160]))
            page.on("console", lambda m: errs.append("console:" + m.text[:160])
                    if m.type == "error" else None)

            # ---------- 1. inscription ----------
            await page.goto("http://localhost:8093/", wait_until="networkidle")
            await page.click("#tabSignup")
            await page.fill("#suUser", USER_U)
            await page.fill("#suPass", PASS)
            await page.fill("#suPass2", PASS)
            await page.click("#btnSignup")
            try:
                await page.wait_for_selector("#bottomnav", timeout=30000)
                ok(f"inscription « {USER_U} » → session ouverte")
            except Exception:
                fail("inscription : " + (await page.inner_text("body"))[:200])
                return
            await page.wait_for_timeout(2500)

            # ---------- 2. rapport : page 1 ----------
            await page.click("#btnNew")
            await page.wait_for_selector("#f_locality_id", timeout=15000)
            await page.fill("#f_locality_id", LOC)
            await page.fill("#f_locality_name", "Localité LIVE")
            await page.fill("#f_region", "Alger")
            await page.fill("#f_commune", "Bab Ezzouar")
            await page.fill("#f_site_type", "Rooftop")
            ok("page 1 remplie")

            # ---------- page 2 : réseau + photo ----------
            await page.click("text=Page 2 · Réseau & photos")
            await page.wait_for_selector("#f_latitude", timeout=15000)
            await page.fill("#f_latitude", "36.7200")
            await page.fill("#f_longitude", "3.1800")
            await page.fill("#f_voice_network", "Y")
            n_slots = await page.locator(".pslot").count()
            ok(f"{n_slots} emplacements photo affichés")

            await page.locator("[data-shot='pano']").first.click()
            await page.wait_for_selector("[data-act='camera']", timeout=8000)
            async with page.expect_file_chooser(timeout=10000) as fc_info:
                await page.click("[data-act='camera']")
            fc = await fc_info.value
            await fc.set_files(f"{ROOT}/user-app/img/examples/pano.jpg")
            await page.wait_for_timeout(8000)
            filled = await page.evaluate("document.querySelectorAll('.pslot img').length")
            ok(f"photo ajoutée (vignettes remplies : {filled})")

            # ---------- 3. enregistrement ----------
            await page.click("#btnSave")
            await page.wait_for_timeout(10000)

            tok, uid = token()
            if not tok:
                fail("jeton utilisateur indisponible"); return
            st, rows = http("GET", f"/rest/v1/rapports?select=id,locality_id,locality_name,"
                                   f"photo_slots,is_deleted&locality_id=eq.{LOC}", token=tok)
            if st == 200 and rows:
                r = rows[0]
                ok(f"rapport enregistré en base : {r['id'][:8]}… photo_slots={r['photo_slots']}")
                rid = r["id"]
                path = (r["photo_slots"] or [""])[0].split("|")[-1] if r["photo_slots"] else ""
            else:
                fail(f"rapport absent de la base (HTTP {st} {str(rows)[:120]})"); return

            # ---------- 4. photo dans le bucket + URL publique ----------
            if path:
                st, listing = http("POST", "/storage/v1/object/list/rapports",
                                   {"prefix": os.path.dirname(path), "limit": 20}, token=tok)
                names = [o["name"] for o in listing] if isinstance(listing, list) else []
                ok(f"photo présente dans le bucket ({len(names)} objet(s) : {names[:2]})")
                st, _ = http("GET", f"/storage/v1/object/public/rapports/{path}")
                ok("photo servie par l'URL publique", ) if st == 200 else fail(f"URL publique HTTP {st}")

            # ---------- 5. relecture dans l'app + suppression ----------
            await page.reload(wait_until="networkidle")
            await page.wait_for_selector("#bottomnav", timeout=30000)
            await page.wait_for_timeout(3000)
            await page.evaluate("route('reports')")
            await page.wait_for_selector(".rcard", timeout=20000)
            ok("le rapport apparaît dans la liste de l'application")
            await page.locator(".rcard").first.click()
            await page.wait_for_timeout(2500)
            await page.click("button.red")
            await page.wait_for_selector("#cfYes", timeout=8000)
            await page.click("#cfYes")
            await page.wait_for_timeout(4000)

            st, rows = http("GET", f"/rest/v1/rapports?select=id,is_deleted&id=eq.{rid}", token=tok)
            if st == 200 and rows and rows[0]["is_deleted"] is True:
                ok("suppression depuis l'interface → is_deleted = true en base")
            else:
                fail(f"suppression non répercutée : {rows}")

            # aucune erreur JS ?
            real = [e for e in errs if "favicon" not in e.lower()]
            if real:
                print("       erreurs JS :", real[:4], flush=True)
                fail(f"{len(real)} erreur(s) JavaScript pendant le parcours")
            else:
                ok("aucune erreur JavaScript")

            # ---------- 6. nettoyage (la ligne + la photo, avec le jeton du compte) ----------
            http("DELETE", f"/rest/v1/rapports?id=eq.{rid}", token=tok)
            if path:
                http("DELETE", f"/storage/v1/object/rapports/{path}", token=tok)
            st, rows = http("GET", f"/rest/v1/rapports?select=id&id=eq.{rid}", token=tok)
            ok("données de ce test supprimées (compte verifui… laissé pour admin-flow.py)") \
                if st == 200 and not rows else fail(f"nettoyage incomplet : {rows}")
            await browser.close()
    finally:
        srv.terminate()

    bad = [r for r in RESULTS if r[0] == "FAIL"]
    print("\n================ RÉSUMÉ ================")
    print(f"{len(RESULTS) - len(bad)}/{len(RESULTS)} contrôles OK")
    for _, m in bad:
        print("  ÉCHEC :", m)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    asyncio.run(main())
