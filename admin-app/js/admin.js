/* =====================================================================
   SUT Survey — Administration (réservé au rôle admin)
   L'admin peut : voir tous les utilisateurs, voir tous les rapports,
   supprimer un utilisateur (et ses rapports).
   ===================================================================== */

let ALL_USERS = [];
let ALL_REPORTS = [];

function viewAdmin(){
  return `
    <div class="sectitle">Administration</div>
    <div class="card">
      <h2>🛡️ Utilisateurs</h2>
      <p class="small">Gestion des comptes et des rapports.</p>
      <div class="row tight" style="margin-top:9px">
        <button class="ghost sm" onclick="loadAdmin()">⟳ Actualiser</button>
        <button class="ghost sm" onclick="route('all')">🗂️ Tous les rapports</button>
      </div>
    </div>
    <div id="adminUsers"><div class="card"><div class="loader"></div></div></div>`;
}

async function loadAdmin(){
  const box = document.getElementById('adminUsers');
  if (!box) return;
  if (DEMO){
    box.innerHTML = `<div class="card"><div class="banner warn">Mode démo : gestion des utilisateurs désactivée.</div></div>`;
    return;
  }
  try {
    const [{ data:us, error:e1 }, { data:rs, error:e2 }] = await Promise.all([
      sb.from('users').select('id, username, role, created_at').order('created_at', { ascending:true }),
      sb.from('rapports').select('id, user_id, locality_id, locality_name, date, is_deleted, photo_slots').eq('is_deleted', false)
    ]);
    if (e1) throw e1;
    ALL_USERS = us || [];
    ALL_REPORTS = (rs || []).map(r => ({ ...r, photo_slots: parseSlots(r.photo_slots) }));
  } catch (e){
    box.innerHTML = `<div class="card"><div class="banner bad">Erreur : ${esc(e.message)}</div></div>`;
    return;
  }
  const counts = {};
  ALL_REPORTS.forEach(r => counts[r.user_id] = (counts[r.user_id] || 0) + 1);

  box.innerHTML = `
    <div class="grid" style="margin-bottom:10px">
      <div class="stat"><b>${ALL_USERS.length}</b><span>Utilisateurs</span></div>
      <div class="stat"><b>${ALL_REPORTS.length}</b><span>Rapports actifs</span></div>
      <div class="stat"><b>${ALL_REPORTS.reduce((n, r) => n + Object.keys(r.photo_slots || {}).length, 0)}</b><span>Photos</span></div>
    </div>
    <div class="card" style="padding:9px">
      <div class="tablewrap"><table>
        <tr><th>Utilisateur</th><th>Rôle</th><th>Rapports</th><th>Créé le</th><th></th></tr>
        ${ALL_USERS.map(u => `<tr>
          <td><b>${esc(u.username || '—')}</b><div class="small mono">${esc((u.id || '').slice(0, 8))}…</div></td>
          <td><span class="tag ${u.role === 'admin' ? 'vio' : 'mut'}">${esc(u.role || 'user')}</span></td>
          <td class="mono">${counts[u.id] || 0}</td>
          <td class="small">${fmtDate(u.created_at)}</td>
          <td>${u.id === (ST.user && ST.user.id)
            ? `<span class="pill">moi</span>`
            : `<button class="sm red" onclick="deleteUser('${u.id}','${esc(u.username || '')}')">Supprimer</button>`}</td>
        </tr>`).join('')}
      </table></div>
      <p class="small" style="margin-top:9px">⚠️ La suppression efface le compte et ses rapports. Les fichiers photo déjà stockés peuvent subsister.</p>
    </div>`;
}

async function deleteUser(id, username){
  const ok = await confirmDialog('Supprimer cet utilisateur ?',
    `Le compte <b>${esc(username)}</b> et tous ses rapports seront supprimés définitivement. Les fichiers photo déjà stockés peuvent subsister.`, 'Supprimer');
  if (!ok) return;
  try {
    const { data, error } = await sb.rpc('delete_user', { p_id: id });
    if (error) throw error;
    if (!data) throw new Error('Compte introuvable');
    toast('Utilisateur supprimé');
    loadAdmin();
  } catch (e){ toast(e.message, 'err'); }
}

/* ---------------- Tous les rapports (admin) ---------------- */
function viewAll(){
  return `
    <div class="sectitle">Tous les rapports</div>
    <div class="card" style="padding:11px">
      <input id="qAll" placeholder="🔍 Filtrer : locality, user, date…" style="margin:0">
      <button class="ghost sm" style="margin-top:9px" onclick="purgeOrphanPhotos()">🧹 Purger les photos orphelines du bucket</button>
    </div>
    <div id="allList"><div class="card"><div class="loader"></div></div></div>`;
}

async function loadAll(){
  const box = document.getElementById('allList');
  if (!box) return;
  if (DEMO){
    box.innerHTML = `<div class="card"><div class="banner warn">Mode démo.</div></div>`;
    return;
  }
  try {
    if (!ALL_REPORTS.length){
      const { data, error } = await sb.from('rapports')
        .select('id, user_id, locality_id, locality_name, date, is_deleted, photo_slots')
        .eq('is_deleted', false).order('updated_at', { ascending:false });
      if (error) throw error;
      ALL_REPORTS = (data || []).map(r => ({ ...r, photo_slots: parseSlots(r.photo_slots) }));
    }
  } catch (e){
    box.innerHTML = `<div class="card"><div class="banner bad">Erreur : ${esc(e.message)}</div></div>`;
    return;
  }
  const unameById = {};
  ALL_USERS.forEach(u => unameById[u.id] = u.username);

  const render = (filter) => {
    const v = (filter || '').toLowerCase();
    const rows = ALL_REPORTS.filter(r => !v ||
      [r.locality_id, r.locality_name, r.date, unameById[r.user_id]].join(' ').toLowerCase().includes(v));
    box.innerHTML = rows.length ? `<div class="card" style="padding:9px"><div class="tablewrap"><table>
      <tr><th>Locality ID</th><th>Nom</th><th>Utilisateur</th><th>Date</th><th>Photos</th><th></th></tr>
      ${rows.map(r => `<tr>
        <td><b>${esc(r.locality_id || '—')}</b></td>
        <td>${esc(r.locality_name || '—')}</td>
        <td class="small">${esc(unameById[r.user_id] || '—')}</td>
        <td class="small">${fmtDate(r.date)}</td>
        <td class="mono">${Object.keys(r.photo_slots || {}).length}</td>
        <td style="white-space:nowrap">
          <button class="sm ghost" onclick="exportSingle('${r.id}')" title="Exporter en Excel">⬇</button>
          <button class="sm red" onclick="hardDeleteReport('${r.id}','${esc(r.locality_id || r.locality_name || '')}')" title="Supprimer définitivement">🗑️</button>
        </td>
      </tr>`).join('')}</table></div></div>`
      : `<div class="card empty"><div class="big">🔍</div><b>Aucun rapport</b></div>`;
  };
  render('');
  const q = document.getElementById('qAll');
  if (q) q.oninput = () => render(q.value);
}


/* ---------------------------------------------------------------------
   Bucket : quels fichiers sont encore présents dans le Storage ?
   (helper commun à la suppression définitive et à la purge)
   --------------------------------------------------------------------- */
async function bucketPathsStillPresent(paths){
  const still = [];
  if (!sb.storage || typeof sb.storage.from !== 'function') return paths.slice();
  const byFolder = {};
  paths.forEach(p => {
    const s = String(p), i = s.lastIndexOf('/');
    const folder = i >= 0 ? s.slice(0, i) : '';
    (byFolder[folder] = byFolder[folder] || []).push(s.slice(i + 1));
  });
  for (const [folder, names] of Object.entries(byFolder)){
    try {
      const { data } = await sb.storage.from('rapports').list(folder, { limit: 1000 });
      const present = new Set((data || []).map(o => o.name));
      names.forEach(n => { if (present.has(n)) still.push(folder ? folder + '/' + n : n); });
    } catch (_){
      // impossible de lister : on considère les fichiers comme non vérifiés
      names.forEach(n => still.push(folder ? folder + '/' + n : n));
    }
  }
  return still;
}

/* ---------------------------------------------------------------------
   Suppression DÉFINITIVE d'un rapport (admin)
   1. la ligne est effacée en base (RPC hard_delete_rapport)
   2. les photos sont retirées du bucket
   3. on VÉRIFIE que les fichiers ont bien disparu et on le dit à l'écran
   --------------------------------------------------------------------- */
async function hardDeleteReport(id, label){
  const ok = await confirmDialog(
    'Supprimer définitivement ce rapport ?',
    (label ? label + ' — ' : '') + 'La ligne et ses photos seront effacées sans possibilité de récupération.',
    'Supprimer définitivement');
  if (!ok) return;
  if (DEMO){ ALL_REPORTS = ALL_REPORTS.filter(r => r.id !== id); route('all'); return; }
  try {
    // chemins de photos relus juste avant la suppression (l'aperçu peut être périmé)
    const rep = ALL_REPORTS.find(r => r.id === id);
    let slots = (rep && rep.photo_slots) || {};
    try {
      const { data: rows } = await sb.from('rapports').select('photo_slots').eq('id', id);
      if (rows && rows[0]) slots = parseSlots(rows[0].photo_slots);
    } catch (_){}
    const paths = Object.values(slots)
      .filter(p => p && !String(p).startsWith('local:') && !String(p).startsWith('img/examples/')
                && !/^https?:/i.test(String(p)))
      .map(String);

    const { error } = await sb.rpc('hard_delete_rapport', { p_id: id });
    if (error) throw error;
    ALL_REPORTS = ALL_REPORTS.filter(r => r.id !== id);

    // retrait des photos du bucket
    if (paths.length && sb.storage && typeof sb.storage.from('rapports').remove === 'function'){
      try { await sb.storage.from('rapports').remove(paths); } catch (_){}
      const still = await bucketPathsStillPresent(paths);
      if (still.length){
        // une seconde tentative (problème réseau passager)
        try { await sb.storage.from('rapports').remove(still); } catch (_){}
        const left = await bucketPathsStillPresent(still);
        if (left.length){
          toast(`Rapport supprimé, mais ${left.length} photo(s) restent dans le bucket — réessayez`, 'err');
          route('all');
          return;
        }
      }
      toast(`Rapport supprimé définitivement · ${paths.length} photo(s) effacée(s) du bucket`);
    } else {
      toast('Rapport supprimé définitivement');
    }
    route('all');
  } catch (e){ toast(e.message || 'Suppression impossible', 'err'); }
}

/* ---------------------------------------------------------------------
   Purge des photos orphelines : fichiers du bucket qui ne sont rattachés
   à AUCUN rapport (échec de nettoyage, ancien bug de suppression…).
   Parcours : <user_id>/<locality_id>/<fichier>
   --------------------------------------------------------------------- */
async function purgeOrphanPhotos(){
  const ok = await confirmDialog(
    'Purger les photos orphelines ?',
    'Supprime du bucket les fichiers qui ne sont rattachés à aucun rapport. Les photos des rapports existants ne sont pas touchées.',
    'Purger');
  if (!ok) return;
  if (DEMO) return toast('Mode démo : purge désactivée');
  try {
    const { data: rows, error } = await sb.from('rapports').select('photo_slots');
    if (error) throw error;
    const referenced = new Set();
    (rows || []).forEach(r => Object.values(parseSlots(r.photo_slots))
      .forEach(p => { if (p) referenced.add(String(p)); }));

    const all = [];
    const ls = (p) => sb.storage.from('rapports').list(p, { limit: 1000 });
    const { data: lvl1 } = await ls('');
    for (const u of (lvl1 || [])){
      if (u.id){ all.push(u.name); continue; }                       // fichier à la racine
      const { data: lvl2 } = await ls(u.name);
      for (const loc of (lvl2 || [])){
        if (loc.id){ all.push(u.name + '/' + loc.name); continue; }  // fichier dans <user>/
        const { data: lvl3 } = await ls(u.name + '/' + loc.name);
        (lvl3 || []).forEach(f => { if (f.id) all.push(u.name + '/' + loc.name + '/' + f.name); });
      }
    }

    const orphans = all.filter(p => !referenced.has(p));
    if (!orphans.length) return toast('Aucune photo orpheline dans le bucket');

    for (let i = 0; i < orphans.length; i += 100){
      try { await sb.storage.from('rapports').remove(orphans.slice(i, i + 100)); } catch (_){}
    }
    const left = await bucketPathsStillPresent(orphans);
    if (left.length) toast(`${orphans.length - left.length} photo(s) orpheline(s) supprimée(s) · ${left.length} restante(s) — réessayez`, 'err');
    else toast(`${orphans.length} photo(s) orpheline(s) supprimée(s) du bucket`);
  } catch (e){ toast(e.message || 'Purge impossible', 'err'); }
}
