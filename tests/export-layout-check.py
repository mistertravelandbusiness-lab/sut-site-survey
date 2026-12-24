#!/usr/bin/env python3
"""tests/export-layout-check.py — contrôle indépendant du classeur exporté.

Lit /tmp/export-layout.xlsx (produit par tests/export-layout.cjs avec les photos
d'exemple du modèle client à la place des photos de l'utilisateur) et vérifie,
sans rien supposer du code de l'application :

  1. les 29 zones photo du modèle receveuses d'une image ;
  2. chaque image reste DANS sa zone (aucne image ne déborde sur la ligne de
     libellé au-dessus, ni sur la colonne voisine) ;
  3. aucune image ne recouvre une cellule contenant du texte
     (« la photo monte sur les écritures » = défaut signalé par le client) ;
  4. les champs du rapport sont bien écrits dans les cellules du modèle.

Géométrie : mêmes unités que l'application (largeur de colonne × 7 + 5 px,
hauteur de ligne × 4/3 px, 9525 EMU/px). Tolérance 2 px.

Usage : python3 tests/export-layout-check.py [/tmp/export-layout.xlsx]
"""
import posixpath
import re
import sys
import zipfile
import xml.etree.ElementTree as ET

NS = {
    'm': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main',
    'r': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships',
    'xdr': 'http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing',
    'a': 'http://schemas.openxmlformats.org/drawingml/2006/main',
}
EMU_PER_PX = 9525
TOL = 2.0

# mêmes zones que user-app/js/export.js (PHOTO_ZONES) — recopiées ici pour que
# le contrôle soit indépendant du code de l'application.
ZONES = {
    'site_location': (1, 6, 19, 19), 'power_available_photo': (0, 1, 22, 22),
    'power_distance_photo': (1, 2, 22, 22), 'power_access_1': (2, 4, 22, 22),
    'power_access_2': (4, 6, 22, 22), 'az_nord': (0, 3, 25, 25), 'az_030': (3, 6, 25, 25),
    'az_060': (0, 3, 27, 27), 'az_090': (3, 6, 27, 27), 'az_120': (0, 3, 29, 29),
    'az_150': (3, 6, 29, 29), 'az_sud': (0, 3, 31, 31), 'az_210': (3, 6, 31, 31),
    'az_240': (0, 3, 33, 33), 'az_270': (3, 6, 33, 33), 'az_300': (0, 3, 35, 35),
    'az_330': (3, 6, 35, 35), 'obstacle_photo': (0, 2, 37, 37), 'acces': (2, 4, 37, 37),
    'road_extra': (4, 6, 37, 37), 'site_sketch': (0, 6, 39, 39), 'power_source_1': (0, 3, 41, 41),
    'power_source_2': (3, 6, 41, 41), 'power_sketch': (0, 6, 43, 43), 'pano': (0, 3, 45, 45),
    'overview_2': (3, 6, 45, 45), 'antenne': (0, 6, 47, 47), 'building_1': (0, 3, 49, 76),
    'building_2': (3, 6, 49, 76),
}
FIELDS = {'locality_id': 'D4', 'locality_name': 'B4', 'region': 'B5', 'commune': 'D5',
          'site_type': 'F4', 'longitude': 'B6', 'latitude': 'D6', 'altitude': 'F6',
          'voice_network': 'B16', 'voice_quality': 'D16', 'data_network': 'B17',
          'speed_test': 'D17'}
COVER = {'B3': 'ORA-BEJ-0142', 'B5': 'Ouled Ben Abdallah'}

ok = fail = 0


def check(cond, label, detail=''):
    global ok, fail
    if cond:
        ok += 1
        print('  OK   ' + label)
    else:
        fail += 1
        print('  FAIL ' + label + ((' — ' + detail) if detail else ''))


def resolve(base_part, target):
    """Chemin réel dans le zip pour une relation OOXML (Target relatif)."""
    if target.startswith('/'):
        return target.lstrip('/')
    return posixpath.normpath(posixpath.join(posixpath.dirname(base_part), target))


def rels_of(part):
    return posixpath.join(posixpath.dirname(part), '_rels', posixpath.basename(part) + '.rels')


def shared_strings(z):
    """Table des chaînes partagées (exceljs écrit t="s" + index)."""
    if 'xl/sharedStrings.xml' not in z.namelist():
        return []
    root = ET.fromstring(z.read('xl/sharedStrings.xml'))
    return [''.join(t.text or '' for t in si.iter('{%s}t' % NS['m']))
            for si in root.findall('m:si', NS)]


def cell_text(c, sst):
    """Texte d'une cellule, quel que soit son mode de stockage."""
    inline = ''.join(t.text or '' for t in c.iter('{%s}t' % NS['m']))
    if inline:
        return inline
    v = c.find('m:v', NS)
    if v is None or v.text is None:
        return ''
    if c.get('t') == 's':
        try:
            return sst[int(v.text)]
        except (ValueError, IndexError):
            return ''
    return v.text


def col_letter(idx0):
    return chr(ord('A') + idx0)


def col_index(ref):
    m = re.match(r'([A-Z]+)(\d+)', ref)
    c = 0
    for ch in m.group(1):
        c = c * 26 + (ord(ch) - 64)
    return c - 1, int(m.group(2)) - 1


def main(path):
    z = zipfile.ZipFile(path)
    names = z.namelist()

    # ---- feuille « Report » : largeurs de colonnes, hauteurs de lignes, textes
    wb = ET.fromstring(z.read('xl/workbook.xml'))
    sheets = {s.get('name'): s.get('{%s}id' % NS['r']) for s in wb.find('m:sheets', NS)}
    rels = ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))
    target = {r.get('Id'): resolve('xl/workbook.xml', r.get('Target')) for r in rels}
    report_part = target[sheets['Report']]
    sheet = ET.fromstring(z.read(report_part))

    sst = shared_strings(z)

    widths = {}
    for col in sheet.iter('{%s}col' % NS['m']):
        w = float(col.get('width') or 8.43)
        for i in range(int(col.get('min')), int(col.get('max')) + 1):
            widths[i - 1] = max(20.0, w * 7 + 5)
    for c in range(0, 8):
        widths.setdefault(c, max(20.0, 8.43 * 7 + 5))

    heights = {}
    texts = {}
    for row in sheet.iter('{%s}row' % NS['m']):
        r = int(row.get('r')) - 1
        heights[r] = float(row.get('ht') or 15) * 4 / 3
        for c in row.findall('m:c', NS):
            ci, _ = col_index(c.get('r'))
            body = cell_text(c, sst)
            if body.strip():
                texts[(r, ci)] = body.strip()
    for r in range(0, 90):
        heights.setdefault(r, 15 * 4 / 3)

    def px_x(col, off_px=0.0):
        return sum(widths.get(c, 43.0) for c in range(0, col)) + off_px

    def px_y(row, off_px=0.0):
        return sum(heights.get(r, 20.0) for r in range(0, row)) + off_px

    def cell_rect(r, c):
        return (px_x(c), px_y(r), px_x(c + 1), px_y(r + 1))

    # ---- dessin (images) ---------------------------------------------------
    sheet_rels = ET.fromstring(z.read(rels_of(report_part)))
    drawing = None
    for rel in sheet_rels:
        if 'drawing' in rel.get('Type'):
            drawing = resolve(report_part, rel.get('Target'))
    check(drawing is not None and drawing in names, 'le classeur exporté contient un dessin (images)')
    dtargets = {r.get('Id'): resolve(drawing, r.get('Target'))
                for r in ET.fromstring(z.read(rels_of(drawing)))}

    xml = ET.fromstring(z.read(drawing))
    images = []
    for anchor in list(xml):
        a = anchor.tag.split('}')[1]
        if a not in ('twoCellAnchor', 'oneCellAnchor', 'absoluteAnchor'):
            continue
        frm = anchor.find('xdr:from', NS)
        to = anchor.find('xdr:to', NS)
        if frm is None:
            continue
        fc = int(frm.find('xdr:col', NS).text)
        fr = int(frm.find('xdr:row', NS).text)
        fco = int(frm.find('xdr:colOff', NS).text) / EMU_PER_PX
        fro = int(frm.find('xdr:rowOff', NS).text) / EMU_PER_PX
        x0, y0 = px_x(fc, fco), px_y(fr, fro)
        if to is not None:
            tc = int(to.find('xdr:col', NS).text)
            tr = int(to.find('xdr:row', NS).text)
            tco = int(to.find('xdr:colOff', NS).text) / EMU_PER_PX
            tro = int(to.find('xdr:rowOff', NS).text) / EMU_PER_PX
            x1, y1 = px_x(tc, tco), px_y(tr, tro)
        else:
            ext = anchor.find('xdr:ext', NS)
            x1 = x0 + int(ext.get('cx')) / EMU_PER_PX
            y1 = y0 + int(ext.get('cy')) / EMU_PER_PX
        blip = anchor.find('.//a:blip', NS)
        embed = blip.get('{%s}embed' % NS['r']) if blip is not None else None
        media = dtargets.get(embed, '')
        images.append({'rect': (x0, y0, x1, y1), 'rows': (fr, tr if to is not None else fr),
                       'cols': (fc, tc if to is not None else fc), 'media': media,
                       'size': len(z.read(media)) if media in names else 0, 'kind': a})

    print('— Images —')
    check(len(images) == len(ZONES), 'nombre d\'images = %d (zones du modèle)' % len(ZONES),
          str(len(images)))
    check(all(i['size'] > 2000 for i in images), 'toutes les images sont non vides (JPEG réels)',
          str(sorted(set(i['size'] for i in images))[:5]))

    # chaque image dans une zone et une seule
    used = {}
    outside = []
    for img in images:
        x0, y0, x1, y1 = img['rect']
        hit = None
        for key, (c0, c1, r0, r1) in ZONES.items():
            zx0, zy0 = px_x(c0), px_y(r0 - 1)
            zx1, zy1 = px_x(c1), px_y(r1)
            if x0 >= zx0 - TOL and x1 <= zx1 + TOL and y0 >= zy0 - TOL and y1 <= zy1 + TOL:
                hit = key
                break
        if hit is None:
            outside.append((img['rows'], img['cols'], [round(v) for v in img['rect']]))
        else:
            used.setdefault(hit, 0)
            used[hit] += 1
    check(not outside, 'chaque image reste dans une zone photo du modèle', str(outside[:3]))
    missing = [k for k in ZONES if k not in used]
    dup = [k for k, n in used.items() if n > 1]
    check(not missing, 'les 29 zones reçoivent une photo', 'manquantes: %s' % missing)
    check(not dup, 'aucune zone ne reçoit deux photos', str(dup))

    print('— Photos vs écritures —')
    hits = []
    for img in images:
        ix0, iy0, ix1, iy1 = img['rect']
        for (r, c), txt in texts.items():
            cx0, cy0, cx1, cy1 = cell_rect(r, c)
            ox = min(ix1, cx1) - max(ix0, cx0)
            oy = min(iy1, cy1) - max(iy0, cy0)
            if ox > TOL and oy > TOL:
                hits.append('%s%d « %s » (recouvrement %dx%d px)' %
                            (col_letter(c), r + 1, txt[:38], round(ox), round(oy)))
    check(not hits, 'aucune photo ne recouvre une cellule de texte', '; '.join(hits[:4]))

    print('— Champs du rapport —')
    values = {}
    for row in sheet.iter('{%s}row' % NS['m']):
        for c in row.findall('m:c', NS):
            ci, ri = col_index(c.get('r'))
            values[(ri, ci)] = cell_text(c, sst)
    labelled = sum(1 for (r, c), t in texts.items() if r >= 3)
    check(labelled >= 50, 'libellés du modèle présents dans la feuille (%d cellules de texte)' % labelled)
    for field, ref in FIELDS.items():
        c, r = col_index(ref)
        val = values.get((r, c), '')
        check(bool(val.strip()) and val.strip() != ref,
              'champ %s écrit en %s (%r)' % (field, ref, val[:28]))
    a1 = values.get((0, 0), '')
    check(a1.startswith('Report (ORA-BEJ-0142'), 'titre A1 = Report (<Locality ID>)', repr(a1))

    print('— Feuille FACE PAGE —')
    cover_part = target[sheets['FACE PAGE']]
    cover = ET.fromstring(z.read(cover_part))
    cvals = {}
    for row in cover.iter('{%s}row' % NS['m']):
        for c in row.findall('m:c', NS):
            ci, ri = col_index(c.get('r'))
            cvals[c.get('r')] = cell_text(c, sst)
    for ref, expected in COVER.items():
        check(cvals.get(ref, '').strip() == expected, 'FACE PAGE %s = %r' % (ref, expected),
              repr(cvals.get(ref)))

    print('\n%d contrôle(s) OK · %d échec(s)' % (ok, fail))
    return 1 if fail else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else '/tmp/export-layout.xlsx'))
