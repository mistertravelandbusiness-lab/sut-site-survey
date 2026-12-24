# SUT · Site Survey — guide d'utilisation

## 0. Deux applications séparées

| APK | Pour qui | Contenu |
|---|---|---|
| **SUT-Survey-Rapports-v1.0.apk** | les techniciens (collègues) | rapports terrain (2 pages), photos, export Excel — **inscription libre** |
| **SUT-Survey-Admin-v1.0.apk** | l'administrateur | tableau de bord, comptes, suppression d'un utilisateur, tous les rapports, suppression définitive d'un rapport, activation / désactivation de l'accès |

Chaque application a son propre identifiant (`org.karidz.sutsurvey.user` / `org.karidz.sutsurvey.admin`) :
les deux APK s'installent côte à côte sur le même téléphone. L'APK Admin refuse un compte
non-administrateur.

## 1. Téléchargement

| | |
|---|---|
| **Les deux APK** | https://github.com/mistertravelandbusiness-lab/sut-site-survey/releases/latest |
| **Code source** | https://github.com/mistertravelandbusiness-lab/sut-site-survey |
| **Base de données** | Supabase → projet **SUT Survey** (`cyvmkvhnympziikfiqca`) |
| **Site web** | aucun — tout se fait dans les applications |

Dans la page *Releases*, télécharger :

- `SUT-Survey-Rapports-v1.0.apk` → pour les collègues
- `SUT-Survey-Admin-v1.0.apk` → pour l'administrateur
- les fichiers `…-debug.apk` sont des variantes de test, à ignorer
- `CHECKSUMS.sha256` permet de vérifier l'intégrité des fichiers

## 2. Comptes

### Administrateur
- nom d'utilisateur : **admin**
- mot de passe : celui défini à la création du compte (le mot de passe d'origine était
  `SUTadmin2026!` ; s'il ne fonctionne plus, c'est qu'il a été changé)

> Mot de passe perdu : dans le tableau de bord Supabase → **Authentication → Users** →
> compte `admin` → *Reset password*.
>
> *Note (projet `cyvmkvhnympziikfiqca`, 24/12/2026)* : le mot de passe d'origine
> `SUTadmin2026!` n'est plus accepté et le compte `admin` existe bien (nom d'utilisateur
> réservé). Réinitialisation par SQL Editor, si besoin :
>
> Le plus simple : dans Supabase → **SQL Editor**, coller le fichier
> **`supabase-admin-reset.sql`** (à la racine du dépôt) et cliquer sur *Run*.
> Il remet le mot de passe à `SUTadmin2026!`, confirme l'e-mail, garantit
> `role = 'admin'` et recrée le compte s'il a été supprimé. Le script est
> idempotent (relançable) et son exécution est vérifiée par
> `tests/admin-reset-dryrun.py` (PostgreSQL local, 12 contrôles).

### Collègues — APK *SUT Survey Rapports*
Chaque collègue installe l'APK → **Créer mon compte** → choisit son nom d'utilisateur et son mot de passe.
L'inscription est **libre** et immédiate (aucune validation par e-mail, aucune action de l'administrateur).
Chaque compte ne voit **que ses propres rapports** : aucun mélange entre collègues.

Le nom d'utilisateur est transformé en interne en `<nom>@sut-users.app` — inutile de saisir un e-mail.

## 3. Les deux pages du rapport

### Page 1 — Fiche du site
- **A · Identification du site** : Locality ID, Locality Name, Site Type, Région, Commune,
  Nom de l'agglomération conforme, Date, RT possible
- **B · Coordonnées & contacts** : téléphone et e-mail d'acquisition, contact village, propriétaire du terrain

### Page 2 — Réseau & photos
- **GPS auto** : un bouton remplit latitude / longitude / altitude (plus d'erreur de saisie)
- **C · Terrain & environnement** : hauteur rurale, espace requis / disponible, accès, largeur et
  distance de la route, type de sol, surface, électricité, relief, saison des pluies, mode
  d'acquisition, livraison des matériaux, remarques
- **D · Réseau & présence** : réseaux voix / data, qualité, débit, représentants sous-traitant et Huawei
- **34 emplacements photos** (voir §4)

### Les cases sont vides
Tous les champs sont **vides** à la création. Sous chaque champ, les valeurs proposées apparaissent
en **pastilles de suggestion** : un clic remplit le champ, tu peux toujours corriger ou effacer.

### Contrôles avant enregistrement
- Locality ID et Locality Name obligatoires
- e-mail et coordonnées vérifiés (latitude entre −90 et 90, longitude entre −180 et 180)
- alerte si une des **7 photos obligatoires** manque (tu peux quand même enregistrer si le site ne le permet pas)

## 4. Photos — 34 emplacements

Chaque emplacement propose **📷 Appareil photo** et **🖼️ Galerie** (les deux autorisations sont
demandées par l'APK au premier lancement). **Un emplacement = une photo** : impossible de mettre la
même image dans deux emplacements.

**Photos obligatoires (7)** : Panorama du site, Antenne / pylône, Voie d'accès, Local technique,
Sol / fondation, Agglomération proche, Plaque / panneau site.

**Photos du modèle client (29 zones de la feuille `Report`)** : photo de localisation du site,
disponibilité / distance / accès de la source électrique, les 12 vues azimutées
(0°, 30°, 60° … 330°), obstacles, voie d'accès supplémentaire, croquis du site, croquis du
raccordement électrique, sources électriques 1 et 2, vues générales du site, tour existante,
bâtiments voisins 1 et 2.

**Photos complémentaires (5, hors modèle)** : Local technique, Sol / fondation,
Agglomération proche, Plaque / panneau site, Équipe sur site — exportées dans une feuille séparée
« Photos complémentaires ».

Traitement automatique de chaque cliché :
- compression (max 1600 px) avant l'envoi — rapide même en 3G
- **locality + date + GPS incrustés** sur l'image (anti-contestation)
- envoi vers le bucket `rapports` : `<user_id>/<locality_id>/<emplacement>-<horodatage>.jpg`

### Photos d'exemple
Les **34 emplacements** ont une image d'exemple, marquée **EXEMPLE** dans la grille du rapport
(extraites du modèle client, ou visuels neutres pour *Plaque / panneau site* et *Équipe sur site*).
Ce sont des **modèles de cadrage** : elles ne sont jamais envoyées à la base et disparaissent dès
que tu prends ta propre photo.

Fichiers : `user-app/img/examples/<emplacement>.jpg` — le nom est la clé de l'emplacement
(`pano.jpg`, `antenne.jpg`, `acces.jpg`, `az_nord.jpg`, `building_2.jpg`, …) ; les 34 fichiers sont
identiques dans `user-app/img/examples/` et `admin-app/img/examples/`.

Pour les remplacer par les tiennes : dépose tes images sous le même nom dans les deux dossiers,
puis commit + push sur `main` → la CI reconstruit et publie les APK automatiquement.

## 5. Export Excel

- Un rapport → **`<LOCALITY-ID>.xlsx`** (ex. `ORA-BEJ-0142.xlsx`)
- **Un seul rapport par fichier** : la mise en page et les photos du modèle client ne se partagent
  pas entre deux rapports. L'application le rappelle si plusieurs rapports sont cochés.
- Le fichier est construit **à partir du modèle client** `assets/report-template.xlsx` :
  - feuille **FACE PAGE** (Locality ID, Locality Name, représentants, date)
  - feuille **Report** : les cellules du modèle sont remplies et les photos sont insérées
    **dans les zones prévues** (cadrage automatique, proportions conservées)
  - feuille **Photos complémentaires** pour les 5 emplacements hors modèle
- Sur Android, l'application ouvre le **sélecteur de dossier** : tu choisis où enregistrer
  (Téléchargements, Drive, WhatsApp…). Dans un navigateur, le fichier part dans Téléchargements.
- Attends la fin de l'import des photos avant d'exporter (l'application le vérifie et prévient).

## 6. Hors ligne et synchronisation

Le rapport est d'abord gardé **sur le téléphone** (brouillon + file d'attente des photos), puis
envoyé dès le retour du réseau. En cas de coupure, rien n'est perdu : l'écran
**Synchronisation** montre ce qui reste à envoyer et permet de relancer.

## 7. Application administrateur — *SUT Admin*

Installer `SUT-Survey-Admin-v1.0.apk` et se connecter avec le compte `admin`
(un compte non-administrateur est refusé).

| Écran | Ce qu'il permet |
|---|---|
| Tableau de bord | nombre de comptes, de rapports, état de l'application |
| Comptes | liste (nom, rôle, date de création) et **suppression d'un utilisateur** (bouton rouge) |
| Tous les rapports | tous les rapports de tous les collègues, consultation et export Excel |
| Suppression définitive | efface un rapport de la base (**hard delete**) après confirmation |
| Accès SUT Survey | **Désactiver** → les utilisateurs connectés sont déconnectés et ne voient plus que le logo ; **Activer** → l'accès revient |
| Mon mot de passe | **🔑 Mon mot de passe** (tableau de bord) : saisir l'ancien puis le nouveau mot de passe pour le changer sans passer par Supabase. À faire dès la première connexion |

L'export Excel de l'app admin passe par le sélecteur de documents Android : aucune permission de
stockage n'est nécessaire.

## 8. Installation

1. Télécharger l'APK depuis la page *Releases*.
2. Sur le téléphone : **Paramètres → Sécurité → Installer des applications inconnues** →
   autoriser le navigateur / gestionnaire de fichiers.
3. Ouvrir le fichier APK → **Installer**.
4. Au premier lancement de l'app Rapports, accepter **Appareil photo**, **Photos/Médias** et **Localisation**.

Android 7 (API 24) minimum. Aucun Play Store nécessaire.

### Permissions demandées

| APK | Permissions |
|---|---|
| **SUT-Survey-Rapports** (utilisateur) | `INTERNET`, `ACCESS_NETWORK_STATE`, `VIBRATE`, `CAMERA`, `ACCESS_FINE_LOCATION`, `ACCESS_COARSE_LOCATION`, `POST_NOTIFICATIONS`, `READ_MEDIA_IMAGES`, `READ_EXTERNAL_STORAGE` (≤ API 32), `WRITE_EXTERNAL_STORAGE` (≤ API 28) |
| **SUT-Survey-Admin** (administrateur) | **manifest minimal** : `INTERNET`, `ACCESS_NETWORK_STATE`, `VIBRATE` uniquement — ni caméra, ni localisation, ni stockage, ni notification |

## 9. Signature et mises à jour

Les APK sont signés avec une **clé privée de release** (keystore PKCS#12, alias `sutsurvey`,
certificat `C=DZ, O=SUT, CN=SUT Site Survey`). L'empreinte SHA-256 du certificat est publiée
dans `SIGNING.txt` sur la page de chaque release.

- Même clé pour toutes les versions → une nouvelle version s'installe par-dessus l'ancienne
  **sans désinstaller**.
- ⚠️ La release qui a introduit cette clé (décembre 2026) **remplace** la clé des builds
  précédents : désinstaller une fois l'ancienne application avant de l'installer.
- Le keystore n'est jamais dans le dépôt public : il est fourni à la CI par les secrets GitHub
  et sauvegardé dans le dépôt privé `mistertravelandbusiness-lab/sut-site-survey-android`
  (`release-signing/`).

## 10. Maintenance technique

| Élément | Emplacement |
|---|---|
| App web utilisateur | `user-app/` (`index.html`, `js/`, `css/`, `vendor/`) |
| App web admin | `admin-app/` |
| Champs du rapport / suggestions | `user-app/js/fields.js` — `FR_FIELDS`, `PHOTO_SLOTS` |
| Emplacements photos dans le modèle Excel | `user-app/js/export.js` — `PHOTO_ZONES`, `REPORT_CELLS` |
| Thème, boutons, animations | `user-app/css/app.css` |
| Photos d'exemple | `user-app/img/examples/` et `admin-app/img/examples/` |
| App Android (WebView) | `android/user/` et `android/admin/` |
| Copie des assets web → APK | `android/prepare_assets.sh` |
| Build APK (CI) | `.github/workflows/build-apk.yml` |
| Build local sans Gradle | `bash android/build_manual.sh` |
| Tests UI | `node tests/ui-smoke.cjs` (jsdom) · `.github/workflows/ui-tests.yml` |
| Test réel de bout en bout | `python3 tests/e2e-live.py` (`ADMIN_USER` / `ADMIN_PASS`) |
| Schéma de la base | `supabase-schema.sql` (tables `users`, `rapports`, `sut_app_control`, RPC, RLS, bucket `rapports`) |
| Réinitialiser le compte admin | `supabase-admin-reset.sql` (SQL Editor) |
| Test de mise en page de l'export | `node tests/export-layout.cjs && python3 tests/export-layout-check.py` |

La clé `anon` publique est dans `user-app/supabase-config.js` (normal : elle est protégée par les
règles RLS). La clé `service_role` n'apparaît **jamais** dans le code du dépôt.
