# SUT · Site Survey

Application de rapports terrain (2 pages) — photos géolocalisées, export Excel sur le modèle client, APK Android
(une app **utilisateur** + une app **administrateur**).

- **APK** : onglet *Releases* → `SUT-Survey-Rapports-v1.0.apk` et `SUT-Survey-Admin-v1.0.apk`
- **Base** : Supabase — projet *SUT Survey* (`cyvmkvhnympziikfiqca`) : tables `users`, `rapports`,
  `sut_app_control`, bucket Storage `rapports`
- **Schéma complet** : `supabase-schema.sql` — script d'installation **idempotent** à coller dans
  le SQL Editor : 3 tables, 8 RPC, RLS (dont 2 politiques `RESTRICTIVE`), publication Realtime,
  bucket `rapports` + 4 politiques Storage. Il reste **une étape manuelle** après exécution :
  promouvoir le premier administrateur (procédure en fin du fichier SQL).

## Fonctions

| Écran | Contenu |
|---|---|
| Connexion | nom d'utilisateur + mot de passe, inscription libre (1 compte par collègue) |
| Page 1 | A · Identification du site — B · Coordonnées & contacts |
| Page 2 | GPS auto — C · Terrain & environnement — D · Réseau — **34 emplacements photos** |
| Export | Excel `.xlsx` nommé d'après le **Locality ID**, rempli dans le modèle client (`assets/report-template.xlsx`), photos intégrées dans les zones prévues |
| Admin | tableau de bord, liste des comptes, suppression d'un utilisateur, tous les rapports, suppression **définitive** d'un rapport, suspension / rétablissement de l'accès à l'application, changement du mot de passe administrateur (« 🔑 Mon mot de passe ») |

Les champs sont **vides** : les valeurs proposées dessous sont des **suggestions** (un clic pour remplir).

## Photos

Chaque emplacement propose **📷 Appareil photo** et **🖼️ Galerie** (permission Android déclarée).
Les **photos d'exemple sont celles du modèle client** : les 30 images de la feuille `Report`
(`…Template_V2 -Zimou.xlsx`) sont relues par `tools/extract_examples.py`, rattachées à l'emplacement
correspondant par les ancres du dessin (`xdr:twoCellAnchor` → `PHOTO_ZONES`), puis écrites sous
`img/examples/<clé_emplacement>.jpg` (max 900 px, JPEG q78 — 2,9 Mo par app).

| Origine de l'exemple | Emplacements |
|---|---|
| Photo du modèle client (28) | `site_location`, `power_available_photo`, `power_distance_photo`, `power_access_1/2`, les 12 azimuts, `obstacle_photo`, `acces`, `road_extra`, `site_sketch`, `power_source_1/2`, `power_sketch`, `pano`, `overview_2`, `building_1/2` |
| Exemple générique conservé (4) | `antenne`, `local`, `sol`, `village` — aucune case correspondante dans le modèle client |
| Image neutre « Photo à venir » (2) | `plaque`, `equipe` |

Soit **34 exemples** sur 34 emplacements. Ils s'affichent estompés avec le badge **EXEMPLE** dans la
grille du rapport, ne sont jamais envoyés à la base, jamais exportés dans l'Excel, et disparaissent
dès que l'utilisateur prend sa photo. Pour les régénérer après un nouveau modèle client :
`python3 tools/extract_examples.py` (les 2 images neutres ne sont pas touchées).
Chaque cliché est compressé, daté et Géotagué (locality + date + GPS incrustés) avant l'envoi
vers le bucket `rapports` (`<user_id>/<locality_id>/<slot>-<timestamp>.jpg`).

### Pourquoi 34 emplacements ? (modèle client `Report`)

Le modèle client V2 (`…Template_V2 -Zimou.xlsx`) contient **30 images** sur la feuille `Report`,
mais seulement **28 cases photo distinctes** : deux cases portent 2 images superposées
(`A22` *Power Availability* et `A37:B37` *Sounding Obstacles*). La case
*SUT Site: Existing tower photo Overview* (`A46`/`A47`) est prévue par le modèle mais laissée « NA »
— elle est tout de même conservée comme zone. Soit **29 zones**, exactement celles de l'application :

| Zone (feuille `Report`) | Emplacement(s) appli |
|---|---|
| `B19:G19` Site Location photo | `site_location` |
| `A22` Power Availability · `B22` Nearest Power Source Position · `C22:D22` + `E22:F22` Power Access Photos | `power_available_photo`, `power_distance_photo`, `power_access_1`, `power_access_2` |
| lignes 25→35, colonnes A:C / D:F (0°, 30°, 60° … 330°) | `az_nord`, `az_030`, `az_060`, `az_090`, `az_120`, `az_150`, `az_sud` (180°), `az_210`, `az_240`, `az_270`, `az_300`, `az_330` |
| `A37:B37` Sounding Obstacles · `C37:D37` + `E37:F37` Road Access | `obstacle_photo`, `acces`, `road_extra` |
| `A39:E39` croquis du site | `site_sketch` |
| `A41:C41` + `D41:F41` Area Power Source Photos | `power_source_1`, `power_source_2` |
| `B43:E43` Layout Sketch For power access | `power_sketch` |
| `A45:C45` + `D45:F45` SUT Site: Overview Photos | `pano`, `overview_2` |
| `A47` Existing tower photo Overview | `antenne` |
| `A49:C76` + `E49:F75` Existing Building around location | `building_1`, `building_2` |

S'y ajoutent **5 emplacements terrain** issus de la première liste de la v1, sans case dans le modèle
client ; ils ne touchent pas au modèle et sont exportés dans une feuille séparée
**« Photos complémentaires »** : `local` (Local technique), `sol` (Sol / fondation),
`village` (Agglomération proche), `plaque` (Plaque / panneau site), `equipe` (Équipe sur site).

**29 zones du modèle + 5 champs terrain = 34 emplacements.** Aucune photo n'est inventée :
`30 − 2 doublons de case + 1 case « NA » (tour) + 5 hors modèle = 34`.

## Permissions des APK

| APK | Permissions |
|---|---|
| `SUT-Survey-Rapports` (utilisateur) | `INTERNET`, `ACCESS_NETWORK_STATE`, `VIBRATE`, `CAMERA`, `ACCESS_FINE_LOCATION`, `ACCESS_COARSE_LOCATION`, `POST_NOTIFICATIONS`, `READ_MEDIA_IMAGES`, `READ_EXTERNAL_STORAGE` (≤ API 32), `WRITE_EXTERNAL_STORAGE` (≤ API 28) + `uses-feature` caméra/GPS `required=false` |
| `SUT-Survey-Admin` (administrateur) | **manifest minimal** : `INTERNET`, `ACCESS_NETWORK_STATE`, `VIBRATE` uniquement — ni caméra, ni localisation, ni stockage, ni notification, aucune `uses-feature` |

L'export Excel de l'app admin passe par le sélecteur de documents Android (SAF, `ACTION_CREATE_DOCUMENT`) :
aucune permission de stockage n'est nécessaire.

## Rôles et accès

- `users.role` : `user` (terrain) ou `admin`.
- Les RLS n'autorisent chaque utilisateur qu'à ses propres rapports ; l'admin voit tout
  (`is_admin()` en `security definer`).
- **Contrôle d'accès** : table `sut_app_control` (ligne unique) + RPC `sut_set_access(p_enabled)`.
  Coupé → les utilisateurs non-admin sont déconnectés et ne peuvent plus ouvrir l'application.
- RPC disponibles : `create_profile`, `get_profile`, `soft_delete_rapport`, `hard_delete_rapport`,
  `delete_user`, `sut_set_access`, `sut_access_allowed`, `is_admin`.

## Build

- **GitHub Actions** : `.github/workflows/build-apk.yml` — à chaque push sur `main`
  → `android/prepare_assets.sh` copie `user-app/` et `admin-app/` dans les assets puis Gradle
  assemble les 2 APK (`:user`, `:admin`), vérifie les APK (aapt2/apksigner) et publie une release.
- **Local (sans Gradle)** : `bash android/build_manual.sh` — même résultat avec `aapt2` + ECJ + `d8`
  + `zipalign` + `apksigner` ; utilisé quand la distribution Gradle ne peut pas être téléchargée.
- **Local (avec Gradle)** : `bash android/prepare_assets.sh && gradle --project-dir android :user:assembleRelease :admin:assembleRelease`

## Tests

- `node tests/ui-smoke.cjs` — test jsdom des deux apps (connexion, inscription, navigation,
  formulaire, photo, pause/réactivation de l'accès). Prérequis : `npm i jsdom@22`.
- `python3 tests/live-admin-e2e.py` — parcours **en ligne**, clé anon seule : connexion admin,
  inscription d'un utilisateur temporaire, rapport + photo, **soft delete utilisateur**
  (le rapport reste, l'admin le voit, photo conservée), refus du hard delete à un non-admin,
  **effaçage complet admin** (ligne supprimée + photo retirée du bucket, URL publique en 404),
  puis `delete_user` du compte temporaire. 18 contrôles. Sort en erreur si le mot de passe
  admin n'est pas réinitialisé ou si le schéma n'est pas à jour.
- `NODE_PATH=… node tests/admin-apk-live.cjs` — charge le **code web réellement embarqué dans
  l'APK Admin** (index.html, vendor/supabase.js, js/*.js) dans jsdom, contre le projet en ligne :
  saisie `admin` / mot de passe dans l'écran de connexion, clic « Se connecter », vérifie la
  session, `get_profile().role = admin`, les compteurs du tableau de bord lus en base, la liste
  des comptes et l'écran « Mon mot de passe ».
- `python3 tests/e2e-live.py` — test réel de bout en bout contre le projet Supabase
  (inscription → rapport + photo → base + Storage → export Excel → console admin).
  Variables : `ADMIN_USER` / `ADMIN_PASS` pour la partie admin.
- `node tests/export-layout.cjs && python3 tests/export-layout-check.py` — banc d'essai de la **mise en page du rapport exporté** :
  le classeur est construit avec le vrai `placeFittedImage()` de `user-app/js/export.js` et les photos d'exemple
  à la place des photos de l'utilisateur, puis relu indépendamment (XML du `.xlsx`) : 29 photos dans leurs zones,
  **aucune photo ne recouvre une cellule de texte**, champs et FACE PAGE correctement remplis. 23 contrôles.
- `python3 tests/admin-reset-dryrun.py` — banc d'essai local de `supabase-admin-reset.sql`
  (compte admin existant → mot de passe réinitialisé + e-mail confirmé + `role='admin'` ;
  compte admin supprimé → recréé avec son identité e-mail ; idempotence). 12 contrôles.
- `python3 tests/schema-dryrun.py` — banc d'essai du schéma sur un PostgreSQL **local**
  (`pip install pgserver psycopg[binary]`, aucun accès au projet requis) : exécute
  `supabase-schema.sql`, vérifie son idempotence, puis contrôle les RLS sur des cas réels
  (isolation entre deux utilisateurs, refus d'auto-promotion admin, `hard_delete_rapport`,
  `delete_user`, coupure d'accès, chemin des photos). 24 contrôles.

## Diagnostic à distance

`supabase-diagnostic.sql` (SQL Editor, sans effet sur les données) crée `public.sut_diag()` :
elle renvoie en JSON la base réellement connectée, toutes les fonctions `get_profile()`
présentes (schéma, arguments, corrigée ou non), l'état des comptes `admin@sut-users.app`
(e-mail confirmé, empreinte de mot de passe, doublons, identités, dernier accès) et celui
des profils `public.users`. Elle permet de vérifier **que l'éditeur SQL et l'API parlent bien
du même projet**. À supprimer après usage : `drop function if exists public.sut_diag();`

## Compte administrateur

Le compte `admin@sut-users.app` (nom d'utilisateur `admin`) est le seul compte autorisé
dans l'APK *SUT-Survey-Admin*. Mot de passe perdu ou compte supprimé :

1. Supabase Studio → **SQL Editor** → coller **`supabase-admin-reset.sql`** → *Run* ;
2. se connecter dans l'APK Admin avec `admin` / `SUTadmin2026!`, puis changer le mot de passe.

Le script est idempotent et validé localement par `tests/admin-reset-dryrun.py`.
Pour remettre la base à niveau (realtime, `get_profile()`, `RESTRICTIVE`, `search_path`) :
coller **`supabase-schema.sql`** dans le même éditeur.

## Signature

Les APK de release sont signés avec une **clé privée de release** (keystore PKCS#12, alias
`sutsurvey`, `C=DZ, O=SUT, CN=SUT Site Survey`, RSA 2048, valide jusqu'en 2056) :

- keystore fourni à la CI via le secret **`SUT_KEYSTORE_B64`** + `KEYSTORE_PASSWORD`,
  `KEY_ALIAS`, `KEY_PASSWORD` (voir `android/keystore/README.txt`) ;
- `android/signing.gradle` **refuse** de construire si le keystore est absent — aucun repli sur
  la clé debug ; l'étape CI `Vérifie la signature release` rejette tout APK signé debug ;
- chaque release publie `SIGNING.txt` (DN + empreinte SHA-256 du certificat) ;
- sauvegarde de la clé : dépôt privé `sut-site-survey-android`, dossier `release-signing/`.

Même clé d'une version à l'autre → mise à jour par-dessus une installation existante.
