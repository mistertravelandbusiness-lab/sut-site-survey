/* =====================================================================
   SUT Survey — Photos : appareil photo + galerie, compression, upload
   Les photos d'exemple embarquées servent de MODÈLE (badge EXEMPLE).
   Elles ne sont jamais envoyées à la base : elles disparaissent dès que
   l'utilisateur prend sa propre photo.
   ===================================================================== */

const PHOTO_MAX = 1600;      // px côté max
const PHOTO_QUALITY = 0.72;  // jpeg

/* ---------- Compression avant upload (data-saver terrain) ---------- */
/* Texte incrusté en bas de la photo : locality + date + GPS.
   Évite les contestations sur le lieu / la date du cliché. */
function stampLines(){
  const r = (typeof ST !== 'undefined' && ST.current) ? ST.current : {};
  const l1 = [r.locality_id, r.locality_name].filter(Boolean).join(' · ') || (typeof uname === 'function' ? uname() : 'SUT');
  const d = new Date();
  const l2 = d.toLocaleDateString('fr-FR') + ' ' + d.toLocaleTimeString('fr-FR', { hour:'2-digit', minute:'2-digit' });
  const gps = (r.latitude && r.longitude) ? `GPS ${r.latitude}, ${r.longitude}` : 'GPS non renseigné';
  return [l1, l2 + ' · ' + gps];
}

/* Décode un fichier image : blob: d'abord, puis FileReader (certains WebView
   Android échouent sur les blob: issus de l'appareil photo / de la galerie). */
function loadImageFromFile(file){
  return new Promise((resolve, reject) => {
    let url = null;
    try { url = URL.createObjectURL(file); } catch (e) {}
    const retryWithDataUrl = () => {
      if (url){ try { URL.revokeObjectURL(url); } catch (e) {} url = null; }
      try {
        const fr = new FileReader();
        fr.onload = () => {
          const im = new Image();
          im.onload = () => resolve({ img: im, url: null });
          im.onerror = () => reject(new Error('Image illisible'));
          im.src = fr.result;
        };
        fr.onerror = () => reject(new Error('Image illisible'));
        fr.readAsDataURL(file);
      } catch (e) { reject(new Error('Image illisible')); }
    };
    if (!url || typeof Image === 'undefined'){ retryWithDataUrl(); return; }
    const img = new Image();
    img.onload = () => resolve({ img, url });
    img.onerror = retryWithDataUrl;
    img.src = url;
  });
}

function canvasToJpegBlob(cv, quality){
  return new Promise((resolve, reject) => {
    const done = blob => blob ? resolve(blob) : reject(new Error('Compression impossible'));
    if (typeof cv.toBlob === 'function'){
      try { cv.toBlob(done, 'image/jpeg', quality); return; } catch (e) {}
    }
    try {
      const b64 = cv.toDataURL('image/jpeg', quality).split(',')[1];
      const bin = atob(b64), arr = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
      resolve(new Blob([arr], { type: 'image/jpeg' }));
    } catch (e) { reject(new Error('Compression impossible')); }
  });
}

async function compressImage(file, maxSide = PHOTO_MAX, quality = PHOTO_QUALITY, stamp = false){
  const { img, url } = await loadImageFromFile(file);
  try {
    let w = img.naturalWidth || img.width, h = img.naturalHeight || img.height;
    if (!w || !h) throw new Error('Image illisible');
    const scale = Math.min(1, maxSide / Math.max(w, h));
    w = Math.max(1, Math.round(w * scale)); h = Math.max(1, Math.round(h * scale));
    const cv = document.createElement('canvas');
    cv.width = w; cv.height = h;
    const cx = cv.getContext('2d');
    if (!cx) throw new Error('Canvas indisponible');
    cx.fillStyle = '#000'; cx.fillRect(0, 0, w, h);
    cx.drawImage(img, 0, 0, w, h);
    if (stamp){
      const lines = stampLines();
      const pad = Math.round(w * 0.012) + 4;
      const fs = Math.max(11, Math.round(w * 0.019));
      const barH = Math.round(fs * (lines.length * 1.5) + pad * 1.4);
      cx.fillStyle = 'rgba(4,7,16,.62)';
      cx.fillRect(0, h - barH, w, barH);
      cx.fillStyle = '#fde68a';
      cx.font = `bold ${fs}px system-ui,Roboto,sans-serif`;
      cx.textBaseline = 'top';
      lines.forEach((t, i) => cx.fillText(t.slice(0, 90), pad, h - barH + pad * 0.6 + i * fs * 1.5));
    }
    return await canvasToJpegBlob(cv, quality);
  } finally {
    if (url){ try { URL.revokeObjectURL(url); } catch (e) {} }
  }
}

/* ---------- Sélecteur : appareil photo OU galerie ---------- */
/* Renvoie un File (ou null si annulé).
   Android : l'activité appareil photo / galerie met l'app en arrière-plan ; au retour,
   le WebView livre le fichier de façon asynchrone. On écoute `change`, `cancel` (WebView
   récent) et, en secours, le retour de focus avec un délai suffisant pour ne jamais
   perdre une photo prise sur le terrain. */
function pickPhoto(mode){ // mode = 'camera' | 'gallery'
  return new Promise(resolve => {
    const inp = document.createElement('input');
    inp.type = 'file';
    inp.accept = 'image/*';
    if (mode === 'camera') inp.setAttribute('capture', 'environment');
    inp.style.cssText = 'position:fixed;left:-9999px;top:0;opacity:0';
    document.body.appendChild(inp);
    let done = false, focusTimer = null;
    const finish = f => {
      if (done) return;
      done = true;
      clearTimeout(focusTimer);
      window.removeEventListener('focus', onFocus);
      setTimeout(() => inp.remove(), 800);
      resolve(f || null);
    };
    const onFocus = () => {
      clearTimeout(focusTimer);
      focusTimer = setTimeout(() => { if (!inp.files || !inp.files.length) finish(null); }, 6000);
    };
    inp.addEventListener('change', () => finish(inp.files && inp.files[0]));
    inp.addEventListener('cancel', () => finish(null));
    window.addEventListener('focus', onFocus);
    inp.click();
  });
}

/* ---------- Upload Storage ---------- */
/* Envoi avec 3 tentatives (réseau terrain instable) ; le fichier est présenté comme un
   vrai `File` JPEG, ce qui évite les rejets de certains WebView sur les Blob nus. */
async function uploadPhoto(blob, reportId, slotKey, userId, localityId){
  const folder = [userId || 'anon', (localityId || reportId || 'sans-id').toString().replace(/[^\w\-]/g, '_')].join('/');
  const path = `${folder}/${slotKey}-${Date.now()}.jpg`;
  let body = blob;
  try {
    if (typeof File === 'function' && !(blob instanceof File)) body = new File([blob], `${slotKey}.jpg`, { type: 'image/jpeg' });
  } catch (e) { body = blob; }
  let lastErr = null;
  for (let attempt = 0; attempt < 3; attempt++){
    try {
      const { error } = await sb.storage.from('rapports').upload(path, body, {
        contentType: 'image/jpeg', cacheControl: '31536000', upsert: false
      });
      if (error) throw error;
      return path;
    } catch (e){
      lastErr = e;
      if (typeof navigator !== 'undefined' && navigator.onLine === false) break;
      await new Promise(r => setTimeout(r, 600 * (attempt + 1)));
    }
  }
  throw lastErr || new Error('Envoi de la photo impossible');
}

/* Les photos pas encore envoyées (réf. « local:… ») sont affichées depuis le stockage
   local du téléphone, pas depuis une URL Supabase (qui serait cassée). */
const LOCAL_PHOTO_URLS = Object.create(null);
function localPhotoUrl(ref){
  if (LOCAL_PHOTO_URLS[ref]) return LOCAL_PHOTO_URLS[ref];
  if (typeof idbGet === 'function'){
    idbGet(String(ref).slice(6)).then(blob => {
      if (!blob) return;
      try {
        LOCAL_PHOTO_URLS[ref] = URL.createObjectURL(blob);
        if (typeof renderPhotosOnly === 'function' && typeof ST !== 'undefined' && (ST.route === 'edit' || ST.route === 'report')) renderPhotosOnly();
      } catch (e) {}
    }).catch(() => {});
  }
  return 'data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7';
}

function photoUrl(path){
  if (!path) return null;
  const s = String(path);
  if (/^(https?:|blob:|data:)/.test(s)) return s;
  if (s.startsWith('local:')) return localPhotoUrl(s);
  if (s.startsWith('img/')) return s;
  const { data } = sb.storage.from('rapports').getPublicUrl(s);
  return data.publicUrl;
}

/* ---------- Feuille d'actions (photo) ---------- */
function photoActionSheet(slot, opts){
  const hasPhoto = !!opts.currentPath;
  const hasExample = !!slot.example;
  openModal(`
    <div class="mhead"><b>${esc(slot.label)}</b><span class="spacer"></span>
      <button class="sm ghost" onclick="closeModal()">✕</button></div>
    <p class="small" style="margin:2px 0 10px">Choisis la source de l'image.</p>
    <div class="row" style="flex-direction:column">
      <button class="block" data-act="camera">📷 Appareil photo</button>
      <button class="block blue" data-act="gallery">🖼️ Galerie</button>
      ${hasPhoto ? `<button class="block red" data-act="delete">🗑️ Supprimer la photo</button>` : ''}
      ${hasExample ? `<button class="block ghost" data-act="example">👁️ Voir l'exemple (modèle)</button>` : ''}
      ${hasPhoto ? `<button class="block ghost" data-act="view">🔍 Voir la photo actuelle</button>` : ''}
    </div>
    <p class="small" style="margin-top:10px">💡 Cadre le sujet <b>horizontalement</b>, évite le contre-jour et
    les doigts devant l'objectif. Le GPS est enregistré avec le rapport.</p>
  `);
  const m = document.getElementById('modal');
  m.querySelectorAll('[data-act]').forEach(b => b.onclick = async () => {
    const act = b.dataset.act;
    if (act === 'example'){ closeModal(); openLightbox(slot.example); return; }
    if (act === 'view'){ closeModal(); openLightbox(photoUrl(opts.currentPath)); return; }
    if (act === 'delete'){ closeModal(); opts.onDelete(); return; }
    closeModal();
    const file = await pickPhoto(act);
    if (file) opts.onFile(file, act);
  });
}

/* ---------- Lightbox ---------- */
function openLightbox(src, caption){
  const d = document.createElement('div');
  d.id = 'lightbox';
  d.innerHTML = `<div style="text-align:center">
      <img src="${src}" alt="">
      ${caption ? `<div class="small" style="margin-top:8px">${esc(caption)}</div>` : ''}
      <button class="ghost sm" style="margin-top:10px">Fermer</button></div>`;
  d.onclick = e => { if (e.target === d || e.target.tagName === 'BUTTON') d.remove(); };
  document.body.appendChild(d);
}
