#!/usr/bin/env python3
"""
Extrait les photos d'exemple du modèle client (feuille « Report ») et les range
dans user-app/img/examples/<slot_key>.jpg + admin-app/img/examples/<slot_key>.jpg

Les ancres (xdr:twoCellAnchor) du dessin de la feuille « Report » sont associées
aux zones photo de l'application (PHOTO_ZONES dans js/export.js), ce qui garantit
que l'exemple affiché dans un emplacement est bien la photo que le client a
placée dans cette case du modèle.

Usage : python3 tools/extract_examples.py
"""
import io
import os
import re
import zipfile

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE = os.path.join(ROOT, "Lot n116_2033 OTA SUT  Site Survey Template_V2 -Zimou.xlsx")
APPS = ["user-app", "admin-app"]

# zone -> image du modèle (xl/media/imageN.*) : cf. tableau des ancres ci-dessous
SLOT_IMAGES = {
    "site_location":         "image1.jpeg",   # B19:G19  Site Location photo
    "power_available_photo": "image23.png",   # A22      Power Availability (image au-dessus)
    "power_distance_photo":  "image3.jpeg",   # B22      Nearest Power Source Position
    "power_access_1":        "image4.jpeg",   # C22:D22  Power Access photo 1
    "power_access_2":        "image5.jpeg",   # E22:F22  Power Access photo 2
    "az_nord":               "image22.jpeg",  # B25      0°
    "az_030":                "image21.jpeg",  # E25      30°
    "az_060":                "image20.jpeg",  # B27      60°
    "az_090":                "image19.jpeg",  # E27      90°
    "az_120":                "image18.jpeg",  # B29      120°
    "az_150":                "image17.jpeg",  # E29      150°
    "az_sud":                "image16.jpeg",  # B31      180°
    "az_210":                "image15.jpeg",  # E31      210°
    "az_240":                "image14.jpeg",  # B33      240°
    "az_270":                "image13.jpeg",  # E33      270°
    "az_300":                "image12.jpeg",  # B35      300°
    "az_330":                "image11.jpeg",  # E35      330°
    "obstacle_photo":        "image24.jpeg",  # A37:B37  Sounding Obstacles (image au-dessus)
    "acces":                 "image7.jpeg",   # C37:D37  Road Access
    "road_extra":            "image8.jpeg",   # E37:F37  Road Access (2)
    "site_sketch":           "image25.png",   # A39:E39  Croquis du site
    "power_source_1":        "image26.jpeg",  # A41:C41  Area Power Source 1
    "power_source_2":        "image27.jpeg",  # D41:F41  Area Power Source 2
    "power_sketch":          "image28.png",   # B43:E43  Layout Sketch power access
    "pano":                  "image9.jpeg",   # A45:C45  SUT Site Overview
    "overview_2":            "image10.jpeg",  # D45:F45  SUT Site Overview 2
    "building_1":            "image30.jpg",   # A49:C76  Existing Building
    "building_2":            "image29.jpg",   # E49:F75  Existing Building 2
}

# Emplacements sans case dans le modèle client : l'exemple générique déjà livré
# est conservé tel quel (même nom de fichier que la clé). Les 2 emplacements
# restants (plaque, equipe) portent une image neutre « Photo à venir » qui n'est
# pas régénérée ici et n'est donc jamais écrasée.
GENERIC = {
    "antenne": "antenne.jpg",
    "local": "local.jpg",
    "sol": "sol.jpg",
    "village": "village.jpg",
}

MAX_PX = 900
QUALITY = 78


def anchors(zf):
    """(from_row, from_col, to_row, to_col, media) pour chaque ancre du dessin."""
    dr = zf.read("xl/drawings/drawing1.xml").decode("utf-8", "ignore")
    rels = zf.read("xl/drawings/_rels/drawing1.xml.rels").decode("utf-8", "ignore")
    relmap = dict(re.findall(r'Id="(rId\d+)"[^>]*Target="([^"]+)"', rels))
    out = []
    for a in re.findall(r"<xdr:twoCellAnchor.*?</xdr:twoCellAnchor>", dr, re.S):
        frm = re.search(r"<xdr:from>(.*?)</xdr:from>", a, re.S).group(1)
        to = re.search(r"<xdr:to>(.*?)</xdr:to>", a, re.S).group(1)
        fc = int(re.search(r"<xdr:col>(\d+)", frm).group(1))
        fr = int(re.search(r"<xdr:row>(\d+)", frm).group(1)) + 1
        tc = int(re.search(r"<xdr:col>(\d+)", to).group(1))
        tr = int(re.search(r"<xdr:row>(\d+)", to).group(1)) + 1
        emb = re.search(r'r:embed="(rId\d+)"', a)
        out.append((fr, fc, tr, tc, relmap[emb.group(1)].split("/")[-1] if emb else None))
    return out


def photo_zones():
    """PHOTO_ZONES de js/export.js -> {slot: (c0, c1, r0, r1)} (cols 0-based, lignes 1-based)."""
    src = open(os.path.join(ROOT, "user-app/js/export.js"), encoding="utf-8").read()
    blob = re.search(r"const PHOTO_ZONES=\{(.*?)\};", src, re.S).group(1)
    return {k: (int(a), int(b), int(c), int(d))
            for k, a, b, c, d in re.findall(r"(\w+):\[(\d+),(\d+),(\d+),(\d+)\]", blob)}


def pick(zones, anch):
    """Associe chaque ancre à la zone qui contient sa cellule de départ
    (colonne 0-based, ligne 1-based). En cas de superposition dans une même case,
    la dernière ancre du fichier (dessinée au-dessus) gagne."""
    chosen = {}
    for fr, fc, tr, tc, media in anch:
        if not media:
            continue
        for slot, (c0, c1, r0, r1) in zones.items():
            if r0 <= fr <= r1 and c0 <= fc <= c1 - 1:
                chosen[slot] = media
    return chosen


def convert(raw):
    im = Image.open(io.BytesIO(raw))
    if im.mode in ("RGBA", "LA", "P"):
        bg = Image.new("RGB", im.size, "white")
        rgba = im.convert("RGBA")
        bg.paste(rgba, mask=rgba.split()[-1])
        im = bg
    else:
        im = im.convert("RGB")
    im.thumbnail((MAX_PX, MAX_PX), Image.LANCZOS)
    out = io.BytesIO()
    im.save(out, "JPEG", quality=QUALITY, optimize=True, progressive=True)
    return out.getvalue(), im.size


def main():
    zf = zipfile.ZipFile(TEMPLATE)
    zones = photo_zones()
    auto = pick(zones, anchors(zf))

    # contrôle : l'association automatique par ancres doit confirmer le tableau
    for slot, media in SLOT_IMAGES.items():
        got = auto.get(slot)
        if not got:
            print(f"  ! {slot}: aucune ancre trouvée (tableau conservé)")
        elif got != media:
            print(f"  ! {slot}: ancres -> {got}, tableau -> {media} (tableau conservé)")
    for slot in auto:
        if slot not in SLOT_IMAGES:
            print(f"  ! zone {slot} sans image dans le tableau")
    print(f"zones={len(zones)}  ancres résolues={len(auto)}  plan={len(SLOT_IMAGES)}")

    media_raw = {n.split("/")[-1]: zf.read(n)
                 for n in zf.namelist() if n.startswith("xl/media/") and not n.endswith("/")}

    generic = {}
    for slot in GENERIC:
        p = os.path.join(ROOT, "user-app/img/examples", f"{slot}.jpg")
        generic[slot] = open(p, "rb").read()

    total = 0
    report = []
    for app in APPS:
        d = os.path.join(ROOT, app, "img/examples")
        os.makedirs(d, exist_ok=True)
        for slot, media in SLOT_IMAGES.items():
            data, size = convert(media_raw[media])
            with open(os.path.join(d, f"{slot}.jpg"), "wb") as fh:
                fh.write(data)
            total += len(data)
            report.append((slot, media, size, len(data)))
        for slot in GENERIC:
            with open(os.path.join(d, f"{slot}.jpg"), "wb") as fh:
                fh.write(generic[slot])

    print(f"\n{len(report)} photos extraites du modèle — {total / 2 / 1024:.0f} Ko par app")
    for slot, media, size, n in report:
        print(f"  {slot:24} {media:14} {size[0]}x{size[1]:<5} {n // 1024} Ko")


if __name__ == "__main__":
    main()
