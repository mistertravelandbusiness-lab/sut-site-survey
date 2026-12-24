/* Test jsdom : écran « Mon compte » de l'APK Admin — changement du mot de passe administrateur.
 * Vérifie : l'écran s'ouvre, l'ancien mot de passe est contrôlé, le nouveau est enregistré
 * via sb.auth.updateUser(), et un ancien mot de passe faux est refusé sans rien modifier. */
const { JSDOM, VirtualConsole } = require('jsdom');
const fs = require('fs'), path = require('path');
const delay = ms => new Promise(r => setTimeout(r, ms));

let CURRENT = 'SUTadmin2026!';
let updated = [];

function createClient() {
  return {
    auth: {
      getSession: async () => ({ data: { session: { user: { id: 'admin-id', email: 'admin@sut-users.app' } } } }),
      signInWithPassword: async ({ email, password }) => {
        if (password !== CURRENT) return { data: {}, error: { message: 'Invalid login credentials' } };
        return { data: { user: { id: 'admin-id', email } }, error: null };
      },
      updateUser: async (attrs) => { updated.push(attrs); CURRENT = attrs.password; return { data: {}, error: null }; },
      signOut: async () => ({ error: null }),
      signUp: async () => ({ data: {}, error: { message: 'x' } })
    },
    from() {
      const q = { select() { return q; }, eq() { return q; }, order() { return q; }, not() { return q; },
        update() { return q; }, upsert() { return q; }, insert() { return q; },
        single() { return Promise.resolve({ data: null, error: null }); },
        then(res, rej) { return Promise.resolve({ data: [], error: null, count: 0 }).then(res, rej); } };
      return q;
    },
    rpc: async (name) => name === 'get_profile'
      ? { data: { id: 'admin-id', username: 'admin', role: 'admin' }, error: null }
      : { data: true, error: null },
    channel() { return { on() { return this; }, subscribe() { return this; } }; }, removeChannel() {},
    storage: { from() { return {
      getPublicUrl: p => ({ data: { publicUrl: 'https://x/' + p } }),
      remove: async () => ({ data: [], error: null }), list: async () => ({ data: [], error: null })
    }; } }
  };
}

(async () => {
  const errors = [], vc = new VirtualConsole();
  vc.on('jsdomError', e => errors.push(e.message));
  const dom = new JSDOM('<!doctype html><html><body><div id="splash"></div><main id="app"></main><div id="toast"></div></body></html>',
    { url: 'https://appassets.androidplatform.net/assets/www/index.html', runScripts: 'dangerously', pretendToBeVisual: true, virtualConsole: vc });
  const w = dom.window; w.scrollTo = () => {};
  w.__SUPABASE_URL = 'https://t.invalid'; w.__SUPABASE_ANON = 'anon'; w.__APP_ROLE = 'admin';
  w.supabase = { createClient: () => createClient() };
  const names = ['fields.js', 'ui.js', 'photos.js', 'app.js', 'report.js', 'export.js', 'admin.js', 'access-control.js'];
  const code = names.map(n => fs.readFileSync(path.join('admin-app', 'js', n), 'utf8')).join('\n;\n') + '\n;boot();';
  const sc = w.document.createElement('script'); sc.textContent = code; w.document.body.appendChild(sc);
  await delay(400);

  const fail = [];
  const check = (name, cond, detail = '') => { if (cond) console.log('  OK   ' + name); else { fail.push(name); console.log('  FAIL ' + name + (detail ? ' — ' + detail : '')); } };

  // 1) l'écran s'ouvre depuis le tableau de bord
  w.route('account');
  check('écran « Mon compte » affiché', !!w.document.getElementById('pwOld') && !!w.document.getElementById('pwNew'));
  const home = w.viewAdminHome();
  check('bouton « Mon mot de passe » sur le tableau de bord', home.includes("route('account')"));

  // 2) ancien mot de passe faux → refusé, rien n'est modifié
  w.document.getElementById('pwOld').value = 'mauvais';
  w.document.getElementById('pwNew').value = 'Nouveau2027!';
  w.document.getElementById('pwNew2').value = 'Nouveau2027!';
  await w.doChangePassword();
  check('ancien mot de passe faux : refusé', updated.length === 0, JSON.stringify(updated));
  check('message d\'erreur affiché', /incorrect/i.test(w.document.getElementById('pwMsg').textContent || ''),
        w.document.getElementById('pwMsg').textContent);

  // 3) nouveau mot de passe trop court / non confirmé
  w.document.getElementById('pwOld').value = CURRENT;
  w.document.getElementById('pwNew').value = '123';
  w.document.getElementById('pwNew2').value = '123';
  await w.doChangePassword();
  check('mot de passe trop court : refusé', updated.length === 0);
  w.document.getElementById('pwNew').value = 'Nouveau2027!';
  w.document.getElementById('pwNew2').value = 'Autre2027!';
  await w.doChangePassword();
  check('confirmation différente : refusé', updated.length === 0);

  // 4) cas nominal
  w.document.getElementById('pwNew').value = 'Nouveau2027!';
  w.document.getElementById('pwNew2').value = 'Nouveau2027!';
  await w.doChangePassword();
  check('updateUser appelé une fois avec le nouveau mot de passe',
        updated.length === 1 && updated[0].password === 'Nouveau2027!', JSON.stringify(updated));
  check('champs vidés après succès', w.document.getElementById('pwOld').value === '' && w.document.getElementById('pwNew').value === '');
  check('confirmation affichée', /modifié/i.test(w.document.getElementById('pwMsg').textContent || ''));

  // 5) l'ancien mot de passe ne fonctionne plus, le nouveau oui
  w.document.getElementById('pwOld').value = 'SUTadmin2026!';
  w.document.getElementById('pwNew').value = 'Encore2028!';
  w.document.getElementById('pwNew2').value = 'Encore2028!';
  await w.doChangePassword();
  check('l\'ancien mot de passe n\'est plus accepté', updated.length === 1);

  // 6) aucune erreur JavaScript
  check('aucune erreur JavaScript', errors.length === 0, errors.join(' | '));

  console.log(fail.length ? `\nÉCHEC : ${fail.length} contrôle(s)` : '\nTest mot de passe admin OK.');
  process.exit(fail.length ? 1 : 0);
})();
