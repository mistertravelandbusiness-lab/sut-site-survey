/* ============================================================================
 * tests/admin-apk-live.cjs — l'APK Admin SE CONNECTE-T-IL VRAIMENT ?
 *
 * Charge les fichiers web qui sont EMBARQUÉS dans l'APK Admin (admin-app/ :
 * index.html + vendor/supabase.js + js/*.js — les mêmes octets que dans
 * assets/www de l'APK) dans un DOM jsdom, avec le VRAI client Supabase pointé
 * sur le projet en ligne (clé anon publique, aucun secret), puis :
 *
 *   1. saisit le nom d'utilisateur et le mot de passe dans l'écran de connexion
 *      et clique « Se connecter » (doLogin(), le code de l'app) ;
 *   2. vérifie que la session s'ouvre, que get_profile() renvoie role=admin ;
 *   3. vérifie que le tableau de bord s'affiche ET que les compteurs de la base
 *      se chargent (requêtes authentifiées `from('users')`, `from('rapports')`) ;
 *   4. ouvre l'écran « Utilisateurs » et vérifie que la liste des comptes arrive ;
 *   5. rouvre l'écran « Mon mot de passe » (nouveau) ;
 *   6. vérifie qu'aucune erreur JavaScript n'est survenue.
 *
 * Usage : ADMIN_USER=admin ADMIN_PASS='SUTadmin2026!' \
 *           NODE_PATH=… node tests/admin-apk-live.cjs
 * ========================================================================== */
const { JSDOM, VirtualConsole } = require('jsdom');
const fs = require('fs'), path = require('path');

const ROOT = path.join(__dirname, '..');
const APP = path.join(ROOT, 'admin-app');
const ADMIN_USER = process.env.ADMIN_USER || 'admin';
const ADMIN_PASS = process.env.ADMIN_PASS || 'SUTadmin2026!';
const delay = ms => new Promise(r => setTimeout(r, ms));

const cfg = fs.readFileSync(path.join(APP, 'supabase-config.js'), 'utf8');
const URL_ = (cfg.match(/__SUPABASE_URL\s*=\s*"([^"]+)"/) || [])[1];
const ANON = (cfg.match(/__SUPABASE_ANON\s*=\s*"([^"]+)"/) || [])[1];

const results = [];
function check(name, cond, detail = '') {
  results.push([name, !!cond]);
  console.log((cond ? '  OK   ' : '  FAIL ') + name + (detail ? '  [' + detail + ']' : ''));
  return !!cond;
}

(async () => {
  console.log('Projet : ' + URL_ + '\n');
  const errors = [], vc = new VirtualConsole();
  vc.on('jsdomError', e => errors.push(e.message));
  vc.on('error', (...a) => errors.push(a.join(' ')));

  const html = fs.readFileSync(path.join(APP, 'index.html'), 'utf8')
    .replace(/<script[\s\S]*?<\/script>/g, '');           // scripts injectés à la main
  const dom = new JSDOM(html, {
    url: 'https://appassets.androidplatform.net/assets/www/index.html',
    runScripts: 'dangerously', pretendToBeVisual: true, virtualConsole: vc,
  });
  const w = dom.window;

  // le DOM jsdom ne fournit pas le réseau : on prête celui de Node (comme la WebView)
  w.fetch = (u, o) => globalThis.fetch(u, o);
  w.Headers = globalThis.Headers; w.Request = globalThis.Request; w.Response = globalThis.Response;
  w.WebSocket = globalThis.WebSocket; w.AbortController = globalThis.AbortController;
  w.crypto = globalThis.crypto; w.console = console;
  w.scrollTo = () => {}; w.matchMedia = w.matchMedia || (() => ({ matches: false, addListener() {}, removeListener() {} }));
  w.__SUPABASE_URL = URL_; w.__SUPABASE_ANON = ANON; w.__APP_ROLE = 'admin';

  const run = (code, label) => {
    const sc = w.document.createElement('script');
    sc.textContent = code;
    if (label) sc.dataset.label = label;
    w.document.body.appendChild(sc);
  };

  // Le bundle UMD vendor/supabase.js (celui embarqué dans l'APK) est chargé via
  // require() : dans jsdom, son runtime webpack ne sait pas déduire son publicPath
  // depuis un <script> inline. C'est bien la même bibliothèque, mêmes octets.
  // Le bundle UMD (webpack) déduit son publicPath de document.currentScript.src :
  // on le lui fournit le temps du require(), puis on rend le terrain propre.
  globalThis.self = globalThis;
  const hadDoc = 'document' in globalThis, prevDoc = globalThis.document;
  globalThis.document = {
    currentScript: { tagName: 'script', src: 'https://appassets.androidplatform.net/assets/www/vendor/supabase.js' },
    getElementsByTagName: () => [],
  };
  try { w.supabase = require(path.join(APP, 'vendor/supabase.js')); }
  finally {
    if (hadDoc) globalThis.document = prevDoc; else delete globalThis.document;
    delete globalThis.self;
  }
  if (!w.supabase.createClient) throw new Error('vendor/supabase.js : createClient absent');
  for (const f of ['fields.js', 'ui.js', 'photos.js', 'app.js', 'report.js', 'export.js', 'admin.js', 'access-control.js'])
    run(fs.readFileSync(path.join(APP, 'js', f), 'utf8'));
  run('boot();');

  await delay(800);
  const D = w.document;

  // ---- écran de connexion --------------------------------------------------
  check('écran de connexion affiché (#liUser / #liPass)',
        !!D.getElementById('liUser') && !!D.getElementById('liPass'));

  // ---- connexion réelle via le code de l'app -------------------------------
  D.getElementById('liUser').value = ADMIN_USER;
  D.getElementById('liPass').value = ADMIN_PASS;
  const btn = D.getElementById('btnLogin');
  if (btn) btn.click(); else await w.doLogin();

  let logged = false;
  for (let i = 0; i < 40 && !logged; i++) {
    await delay(500);
    logged = !!(w.ST && w.ST.user && D.querySelector('.navbtn, .tabbtn'));
  }
  if (!check('connexion ' + ADMIN_USER + ' / ' + ADMIN_PASS + ' → session ouverte', logged,
             logged ? '' : 'écran de connexion toujours affiché')) {
    const t = (D.getElementById('toast') || {}).textContent || '';
    console.log('        message affiché par l\'app : ' + JSON.stringify(t.trim()));
    console.log('\n⛔ L\'APK Admin ne se connecte pas avec ce mot de passe.');
    process.exit(1);
  }

  const prof = (w.ST && w.ST.profile) || {};
  check('profil chargé par get_profile() : role = admin', prof.role === 'admin',
        'username=' + prof.username + ' role=' + prof.role);
  check('écran d\'administration affiché', /Administration/.test(D.body.textContent || ''));

  // ---- tableau de bord : compteurs lus dans la base ------------------------
  let dash = '';
  for (let i = 0; i < 30; i++) {
    await delay(500);
    dash = (D.getElementById('adminDash') || {}).textContent || '';
    if (/\d/.test(dash) && /Comptes/.test(dash)) break;
  }
  check('tableau de bord : compteurs lus en base (users / rapports)', /Comptes/.test(dash),
        dash.replace(/\s+/g, ' ').trim().slice(0, 90));

  // ---- écran Utilisateurs --------------------------------------------------
  w.route('admin');
  let users = '';
  for (let i = 0; i < 30; i++) {
    await delay(500);
    users = (D.getElementById('app') || {}).textContent || '';
    if (/admin/.test(users)) break;
  }
  check('liste des comptes chargée (l\'admin voit au moins son compte)', /admin/.test(users),
        users.replace(/\s+/g, ' ').trim().slice(0, 90));

  // ---- nouvel écran « Mon mot de passe » -----------------------------------
  w.route('account');
  await delay(300);
  check('écran « Mon mot de passe » disponible dans l\'APK',
        !!D.getElementById('pwOld') && !!D.getElementById('pwNew'));

  check('aucune erreur JavaScript', errors.length === 0, errors.slice(0, 2).join(' | '));

  const bad = results.filter(r => !r[1]).map(r => r[0]);
  console.log('\n' + (results.length - bad.length) + '/' + results.length + ' contrôle(s) OK'
              + (bad.length ? ' — ÉCHECS : ' + bad.join(', ') : ''));
  process.exit(bad.length ? 1 : 0);
})().catch(e => { console.error('ÉCHEC  ' + (e && e.stack || e)); process.exit(1); });
