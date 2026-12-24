/* ============================================================================
 * tests/export-layout.cjs — banc d'essai de la MISE EN PAGE de l'export Excel
 *
 * Reproduit exactement le placement des photos fait par user-app/js/export.js
 * (mêmes PHOTO_ZONES, même REPORT_CELLS, même algorithme placeFittedImage) en
 * utilisant les photos d'exemple du modèle client comme s'il s'agissait des
 * photos de l'utilisateur, puis écrit /tmp/export-layout.xlsx.
 *
 * Le fichier produit est contrôlé par tests/export-layout-check.py :
 *   - 29 photos présentes, chacune DANS sa zone ;
 *   - aucune photo ne recouvre une cellule qui contient du texte
 *     (« la photo monte sur les écritures » = le défaut signalé par le client).
 *
 * Usage : node tests/export-layout.cjs
 * ========================================================================== */
'use strict';
const fs = require('fs');
const path = require('path');
const ROOT = path.join(__dirname, '..');
const OUT = process.env.OUT || '/tmp/export-layout.xlsx';

const ExcelJS = require(path.join(ROOT, 'user-app/vendor/exceljs.min.js'));
const SRC = fs.readFileSync(path.join(ROOT, 'user-app/js/export.js'), 'utf8');

/* ---- constantes de l'application, lues dans le vrai fichier source -------- */
function constObject(name) {
  const start = SRC.indexOf('const ' + name + '=');
  if (start < 0) throw new Error('constante introuvable dans export.js : ' + name);
  let i = SRC.indexOf('{', start), depth = 0, end = -1;
  for (let j = i; j < SRC.length; j++) {
    if (SRC[j] === '{') depth++;
    else if (SRC[j] === '}') { depth--; if (depth === 0) { end = j + 1; break; } }
  }
  return new Function('return (' + SRC.slice(i, end) + ')')();
}
const PHOTO_ZONES = constObject('PHOTO_ZONES');
const REPORT_CELLS = constObject('REPORT_CELLS');

/* ---- dimensions d'une image (JPEG / PNG), sans dépendance externe -------- */
function imageSize(buf) {
  if (buf[0] === 0x89 && buf[1] === 0x50) {                     // PNG
    return { width: buf.readUInt32BE(16), height: buf.readUInt32BE(20) };
  }
  if (buf[0] === 0xff && buf[1] === 0xd8) {                     // JPEG
    let o = 2;
    while (o < buf.length) {
      if (buf[o] !== 0xff) { o++; continue; }
      const m = buf[o + 1];
      if (m >= 0xc0 && m <= 0xcf && m !== 0xc4 && m !== 0xc8 && m !== 0xcc) {
        return { width: buf.readUInt16BE(o + 7), height: buf.readUInt16BE(o + 5) };
      }
      o += 1 + buf.readUInt16BE(o + 2);
    }
  }
  throw new Error('format d\'image non reconnu');
}

/* ---- placeFittedImage() : code RÉEL de l'application, extrait d'export.js ----
 * On n'en garde pas de copie : la source est relue dans user-app/js/export.js,
 * donc toute modification de l'algorithme est immédiatement testée ici.
 * Seule toBase64() (le reste du fichier) est fournie localement. */
function extractFunction(src, name) {
  const start = src.indexOf('function ' + name + '(');
  if (start < 0) throw new Error('fonction introuvable dans export.js : ' + name);
  let i = src.indexOf('{', start), depth = 0, end = -1;
  for (let j = i; j < src.length; j++) {
    if (src[j] === '{') depth++;
    else if (src[j] === '}') { depth--; if (depth === 0) { end = j + 1; break; } }
  }
  return src.slice(start, end);
}
const toBase64 = bytes => {
  let text = '';
  for (let i = 0; i < bytes.length; i += 0x6000) text += String.fromCharCode(...bytes.subarray(i, i + 0x6000));
  return Buffer.from(text, 'latin1').toString('base64');
};
const placeFittedImage = new Function('toBase64',
  extractFunction(SRC, 'placeFittedImage') + '\nreturn placeFittedImage;')(toBase64);

/* la copie locale de placeFittedImage() a été retirée : voir ci-dessus. */

/* ---- exemple de rapport, tous les champs remplis -------------------------- */
const SAMPLE = {};
for (const f of Object.keys(REPORT_CELLS)) SAMPLE[f] = 'VAL ' + f.slice(0, 10);
SAMPLE.locality_id = 'ORA-BEJ-0142';
SAMPLE.locality_name = 'Ouled Ben Abdallah';

(async () => {
  const wb = new ExcelJS.Workbook();
  await wb.xlsx.load(fs.readFileSync(path.join(ROOT, 'user-app/assets/report-template.xlsx')));
  const cover = wb.getWorksheet('FACE PAGE'), sh = wb.getWorksheet('Report');
  if (!cover || !sh) throw new Error('modèle incomplet');

  cover.getCell('B3').value = SAMPLE.locality_id;
  cover.getCell('B5').value = SAMPLE.locality_name;
  cover.getCell('B9').value = '2026-12-24';
  sh.getCell('A1').value = 'Report (' + SAMPLE.locality_id + ')';
  for (const [field, cell] of Object.entries(REPORT_CELLS)) sh.getCell(cell).value = SAMPLE[field];

  let placed = 0, missing = [];
  for (const [key, zone] of Object.entries(PHOTO_ZONES)) {
    const p = path.join(ROOT, 'user-app/img/examples', key + '.jpg');
    if (!fs.existsSync(p)) { missing.push(key); continue; }
    const data = fs.readFileSync(p);
    placeFittedImage(wb, sh, data, imageSize(data), zone);
    placed++;
  }
  if (missing.length) throw new Error('photos d\'exemple manquantes : ' + missing.join(', '));

  fs.writeFileSync(OUT, Buffer.from(await wb.xlsx.writeBuffer()));
  console.log('OK  ' + placed + ' photos placées (zones du modèle) → ' + OUT);
  console.log('    zones : ' + Object.keys(PHOTO_ZONES).length + ' · champs remplis : ' + Object.keys(REPORT_CELLS).length);
})().catch(e => { console.error('ÉCHEC  ' + (e && e.stack || e)); process.exit(1); });
