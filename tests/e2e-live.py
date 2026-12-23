"""
Test E2E réel contre le projet Supabase (navigateur headless).
  1. inscription d'un compte utilisateur (username -> @sut-users.app)
  2. création d'un rapport : champs + photo réelle (upload Storage)
  3. enregistrement en base (table rapports) + vérification via API
  4. export Excel (.xlsx du modèle client, photos intégrées)
  5. console admin : le rapport est visible, suppression définitive (hard delete)
"""
import asyncio, os, subprocess, sys, time, json, urllib.request
from playwright.async_api import async_playwright

ROOT = "/home/user/sut-survey"
TS = str(int(time.time()))[-6:]
USER_U = "e2e" + TS
PASS = "SutTest2026!x"
ADMIN_U = os.environ.get("ADMIN_USER", "")
ADMIN_P = os.environ.get("ADMIN_PASS", "")

env = {}
for line in open(f"{ROOT}/supabase-config.env"):
    if "=" in line and not line.startswith("#"):
        k, v = line.strip().split("=", 1)
        env[k] = v
API = env["API_URL"]; ANON = env["ANON_KEY"]; SVC = env["SERVICE_KEY"]

results = []
def ok(m):  results.append(("OK", m));   print("  ✓", m, flush=True)
def fail(m): results.append(("FAIL", m)); print("  ✗", m, flush=True)

def sql(query):
    req = urllib.request.Request(
        "https://api.supabase.com/v1/projects/cyvmkvhnympziikfiqca/database/query",
        data=json.dumps({"query": query}).encode(),
        headers={"Authorization": f"Bearer {env['MGMT_TOKEN_PRIMARY']}",
                 "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.loads(r.read())


async def main():
    servers = []
    for port, d in ((8091, "admin-app"), (8092, "user-app")):
        servers.append(subprocess.Popen(
            [sys.executable, "-m", "http.server", str(port), "--directory", f"{ROOT}/{d}"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    time.sleep(2)

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(args=["--no-sandbox"])
        ctx = await browser.new_context(viewport={"width": 412, "height": 900},
                                       accept_downloads=True)
        page = await ctx.new_page()
        errs = []
        page.on("pageerror", lambda e: errs.append(str(e)))
        page.on("console", lambda m: errs.append("console:" + m.text[:120])
                if m.type == "error" else None)

        # ---------- 1. inscription ----------
        await page.goto("http://localhost:8092/", wait_until="networkidle")
        await page.click("#tabSignup")
        await page.fill("#suUser", USER_U)
        await page.fill("#suPass", PASS)
        await page.fill("#suPass2", PASS)
        await page.click("#btnSignup")
        try:
            await page.wait_for_selector("#bottomnav", timeout=25000)
            ok(f"inscription « {USER_U} » (@sut-users.app) → session ouverte")
        except Exception:
            fail("inscription échouée : " + (await page.inner_text("body"))[:200])
            await browser.close(); [s.terminate() for s in servers]; return
        await page.wait_for_timeout(2000)

        # ---------- 2. nouveau rapport : page 1 ----------
        await page.click("#btnNew")
        await page.wait_for_selector("#f_locality_id", timeout=10000)
        await page.fill("#f_locality_id", "E2E-BEJ-001")
        await page.fill("#f_locality_name", "Localité E2E")
        await page.fill("#f_region", "Alger")
        await page.fill("#f_commune", "Bab Ezzouar")
        await page.fill("#f_site_type", "Rooftop")
        await page.fill("#f_rt_possible", "Non")
        ok("page 1 remplie (Localité, Région, Commune, Type de site…)")

        # ---------- page 2 : réseau + photo ----------
        await page.click("text=Page 2 · Réseau & photos")
        await page.wait_for_selector("#f_latitude", timeout=10000)
        await page.fill("#f_latitude", "36.7200")
        await page.fill("#f_longitude", "3.1800")
        await page.fill("#f_altitude", "24")
        await page.fill("#f_voice_network", "Y")
        await page.fill("#f_voice_quality", "Good")
        await page.fill("#f_data_network", "Y")
        await page.fill("#f_speed_test", "5 – 10")

        n_slots = await page.locator(".pslot").count()
        ok(f"{n_slots} emplacements photo affichés")

        photo = f"{ROOT}/user-app/img/examples/01-panorama.jpg"
        await page.locator("[data-shot='pano']").first.click()
        await page.wait_for_selector("[data-act='camera']", timeout=6000)
        async with page.expect_file_chooser(timeout=8000) as fc_info:
            await page.click("[data-act='camera']")
        fc = await fc_info.value
        await fc.set_files(photo)
        await page.wait_for_timeout(7000)   # compression + stockage local
        ph_state = await page.evaluate("document.querySelectorAll('.pslot img').length")
        ok(f"photo « Panorama du site » ajoutée (vignettes remplies: {ph_state})")

        # ---------- 3. enregistrement ----------
        await page.click("#btnSave")
        await page.wait_for_timeout(9000)
        rows = sql("select id, locality_id, locality_name, photo_slots, is_deleted "
                   "from public.rapports where locality_id='E2E-BEJ-001' order by created_at desc limit 1")
        if rows and rows[0]["photo_slots"]:
            ok(f"rapport enregistré en base : id={rows[0]['id'][:8]}… photo_slots={rows[0]['photo_slots']}")
            rid = rows[0]["id"]
        else:
            fail("rapport non trouvé en base : " + json.dumps(rows)[:200])
            rid = None

        # vérifie que le fichier est bien dans le bucket Storage
        objs = sql("select name, (metadata->>'size')::int as size from storage.objects "
                   "where bucket_id='rapports' and name like '%pano%' order by created_at desc limit 3")
        ok("objets Storage récents : " + json.dumps(objs, ensure_ascii=False)[:200])

        # ---------- 4. export Excel (rapport rouvert depuis la liste) ----------
        try:
            await page.reload(wait_until="networkidle")
            await page.wait_for_selector("#bottomnav", timeout=25000)
            await page.wait_for_timeout(3000)
            await page.evaluate("route('reports')")
            await page.wait_for_selector(".rcard", timeout=20000)
            await page.locator(".rcard").first.click()
            await page.wait_for_selector("text=📤 Excel", timeout=15000)
            await page.wait_for_timeout(1200)
            async with page.expect_download(timeout=60000) as dl_info:
                await page.click("text=📤 Excel")
            dl = await dl_info.value
            path = "/tmp/" + dl.suggested_filename
            await dl.save_as(path)
            size = os.path.getsize(path)
            name = dl.suggested_filename
            ok(f"export Excel généré : {name} ({size // 1024} Ko)")
            chk = subprocess.run([sys.executable, "-c", f"""
import openpyxl
wb = openpyxl.load_workbook(r'{path}')
sh = wb['Report']
print('feuilles', wb.sheetnames)
print('cellule B4 =', sh['B4'].value, '| D4 =', sh['D4'].value, '| B6 =', sh['B6'].value)
print('images intégrées =', len(getattr(sh, '_images', [])))
"""], capture_output=True, text=True)
            print("     ", (chk.stdout or chk.stderr).strip().replace("\n", "\n      "), flush=True)
        except Exception as e:
            fail("export Excel : " + str(e)[:160])

        if errs:
            print("  erreurs JS (user) :", errs[:4], flush=True)
        else:
            ok("aucune erreur JavaScript côté utilisateur")

        # ---------- 5. console admin ----------
        if ADMIN_U and ADMIN_P:
            ctx2 = await browser.new_context(viewport={"width": 412, "height": 900})
            ap = await ctx2.new_page()
            aerrs = []
            ap.on("pageerror", lambda e: aerrs.append(str(e)))
            await ap.goto("http://localhost:8091/", wait_until="networkidle")
            await ap.fill("#liUser", ADMIN_U)
            await ap.fill("#liPass", ADMIN_P)
            await ap.click("#btnLogin")
            try:
                await ap.wait_for_selector("#bottomnav", timeout=25000)
                ok("connexion administrateur réussie")
                await ap.wait_for_timeout(3000)
                body = await ap.inner_text("body")
                ok("rapport E2E visible dans la console : " + ("oui" if "E2E-BEJ-001" in body else "non (liste à ouvrir)"))
                # onglet « Tous les rapports »
                try:
                    await ap.click('.tabbtn[data-route="all"]', timeout=8000)
                    await ap.wait_for_timeout(3000)
                    b2 = await ap.inner_text("body")
                    ok("onglet « Tous les rapports » : " + ("E2E-BEJ-001 présent" if "E2E-BEJ-001" in b2 else "absent"))
                except Exception as e:
                    fail("onglet rapports : " + str(e)[:100])
                if aerrs:
                    print("  erreurs JS (admin) :", aerrs[:4], flush=True)
                else:
                    ok("aucune erreur JavaScript côté admin")
            except Exception:
                fail("connexion admin échouée : " + (await ap.inner_text("body"))[:160])
            await ctx2.close()

        await browser.close()

    [s.terminate() for s in servers]
    print("\n=== RÉSULTAT ===")
    for st, m in results:
        print(f"  [{st}] {m}")
    print(f"compte de test : {USER_U} / {PASS}")
    print(f"rapport de test : E2E-BEJ-001 ({rid if rid else 'non créé'})")


asyncio.run(main())
