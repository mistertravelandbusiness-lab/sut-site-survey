# SUT · Site Survey

Application de rapports terrain (2 pages) — photos géolocalisées, export Excel sur le modèle client, APK Android
(une app **utilisateur** + une app **administrateur**).

- **APK** : onglet *Releases* → `SUT-Survey-Rapports-v1.0.apk` et `SUT-Survey-Admin-v1.0.apk`
- **Base** : Supabase — projet *SUT Survey* (`cyvmkvhnympziikfiqca`) : tables `users`, `rapports`,
  `sut_app_control`, bucket Storage `rapports`
- **Schéma complet** : `supabase-schema.sql` (tables, RPC, RLS, Storage)

## Fonctions

| Écran | Contenu |
|---|---|
| Connexion | nom d'utilisateur + mot de passe, inscription libre (1 compte par collègue) |
| Page 1 | A · Identification du site — B · Coordonnées & contacts |
| Page 2 | GPS auto — C · Terrain & environnement — D · Réseau — **34 emplacements photos** |
| Export | Excel `.xlsx` nommé d'après le **Locality ID**, rempli dans le modèle client (`assets/report-template.xlsx`), photos intégrées dans les zones prévues |
| Admin | tableau de bord, liste des comptes, suppression d'un utilisateur, tous les rapports, suppression **définitive** d'un rapport, suspension / rétablissement de l'accès à l'application |

Les champs sont **vides** : les valeurs proposées dessous sont des **suggestions** (un clic pour remplir).

## Photos

Chaque emplacement propose **📷 Appareil photo** et **🖼️ Galerie** (permission Android déclarée).
Les images d'exemple (`user-app/img/examples/`) servent de **modèle de cadrage** : elles ne sont
jamais envoyées à la base et disparaissent dès que l'utilisateur prend sa photo.
Chaque cliché est compressé, daté et Géotagué (locality + date + GPS incrustés) avant l'envoi
vers le bucket `rapports` (`<user_id>/<locality_id>/<slot>-<timestamp>.jpg`).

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
- `python3 tests/e2e-live.py` — test réel de bout en bout contre le projet Supabase
  (inscription → rapport + photo → base + Storage → export Excel → console admin).
  Variables : `ADMIN_USER` / `ADMIN_PASS` pour la partie admin.

## Signature

La clé de signature est stockée dans les **secrets GitHub** (voir `android/keystore/README.txt`) :
les APK publiés par la CI sont signés avec la même clé d'une version à l'autre, ce qui permet
la mise à jour par-dessus une installation existante. Un build local crée/utilise
`android/keystore/sut-release.jks` (alias `sutsurvey`, mot de passe `SutSurvey2026!`).
