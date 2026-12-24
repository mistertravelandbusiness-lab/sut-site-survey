# Vérification de bout en bout — 24/12/2026

Contrôle complet après réinitialisation de l'espace de travail local (le dépôt GitHub
et le projet Supabase sont, eux, intacts).

## 1. Backend Supabase — projet `cyvmkvhnympziikfiqca`

| Contrôle | Résultat |
|---|---|
| Projet en ligne | `https://cyvmkvhnympziikfiqca.supabase.co` — GoTrue v2.200.0, HTTP 200 |
| Tables `users`, `rapports`, `sut_app_control` | présentes (REST 200) |
| 8 RPC | `is_admin`, `sut_access_allowed`, `create_profile`, `get_profile`, `soft_delete_rapport`, `hard_delete_rapport`, `delete_user`, `sut_set_access` → **toutes présentes et conformes** |
| Bucket Storage `rapports` | présent (dossiers `<uid>/…` existants) |
| RLS | active : insert anonyme refusé (`new row violates row-level security policy`), insert sans `user_id` refusé, RPC admin refusées à un non-admin (`Administrateur requis`) |

> Note : l'ancien projet `pujrrhhexmeezxfxafbk` a été supprimé côté Supabase
> (`Resource has been removed`). Le projet **actif et à jour est `cyvmkvhnympziikfiqca`**,
> c'est celui que pointent les APK publiés.

## 2. Parcours utilisateur réel (compte de test `verif9067`)

| Étape | Résultat |
|---|---|
| Inscription `verif9067@sut-users.app` | 200, e-mail auto-confirmé, JWT émis |
| `create_profile(p_username, p_role)` | 200 — profil créé (`role = user`) |
| Upload photo `rapports/<uid>/SITE-VERIF/antenne-*.jpg` | 200 |
| Insertion rapport (champs + `photo_slots`) | 201 |
| Relecture du rapport | 200, `photo_slots` = `antenne\|<uid>/SITE-VERIF/antenne-*.jpg` |
| `soft_delete_rapport(p_id)` | 200 → `true` |
| Relecture après suppression | `is_deleted = true` |
| Photo publique `/storage/v1/object/public/rapports/...` | 200, JPEG 114 077 octets (identique à la source) |

Seul le *hard delete* (console admin) n'a pas été rejoué ici : il exige un compte
administrateur, et la RPC a été validée sur son contrôle d'accès.

## 3. APK publiés — release `v1.0-apk-39`

| APK | Taille | SHA-256 | Signature |
|---|---|---|---|
| `SUT-Survey-Rapports-v1.0.apk` | 2 877 696 o | `f0d48a86…5d37` | `C=DZ, O=SUT, CN=SUT Site Survey` |
| `SUT-Survey-Admin-v1.0.apk` | 2 843 148 o | `9a950a1a…efa7` | idem |

- `sha256sum -c CHECKSUMS.sha256` → **OK** pour les deux APK release.
- Empreinte du certificat : `17b51b6bea909e4df75b0ad57703244cdd91ed524b6621a74c6bf77275e2f4e9`,
  identique à `SIGNING.txt` et à la clé de release (ce n'est pas un certificat de debug).
- `assets/www/supabase-config.js` embarqué dans **les deux APK** pointe sur
  `https://cyvmkvhnympziikfiqca.supabase.co` avec la clé anon publique.

## 4. Données de test laissées en base

- compte `verif9067@sut-users.app` (`role = user`)
- 1 rapport `VERIF E2E` (locality_id `SITE-VERIF`), **soft-deleted**
- 1 photo dans le bucket `rapports`

Ces éléments sont invisibles côté utilisateur (rapport supprimé) et peuvent être
purgés depuis la console admin (suppression définitive) si besoin.

---

# Deuxième passe — 24/12/2026 (soir)

## 5. Le fichier `supabase-schema.sql` n'était PAS exécutable tel quel

Le dump régénéré le 23/12 était fidèle aux tables et aux fonctions, mais **pas aux politiques**.
Trois défauts corrigés dans le fichier livré :

| # | Défaut du dump | Conséquence | Correction |
|---|---|---|---|
| 1 | Les portails `sut_reports_access_gate` et `sut_users_access_gate` étaient écrits **sans `AS RESTRICTIVE`** | Les politiques RLS permissives se combinent en **OU** : tout utilisateur connecté aurait lu **tous** les rapports et **tous** les comptes. Fuite de données. | `as restrictive` rétabli (conforme aux migrations d'origine) |
| 2 | `get_profile()` était la version **avant correctif** | Appel sans session → `insert ... values (NULL, …)` → erreur 23502 / HTTP 400 dans les journaux. C'est bien ce que renvoie le projet en ligne aujourd'hui. | Version corrigée (sortie immédiate si `auth.uid() is null`) |
| 3 | Ni `search_path` épinglé, ni `GRANT/REVOKE` sur les fonctions, ni `ALTER PUBLICATION supabase_realtime` | Durcissement absent sur une installation neuve ; et **aucun temps réel** (liste des rapports + coupure d'accès instantanée ne fonctionnent pas) | `SET search_path` sur les 8 fonctions, `revoke/grant` explicites, ajout de `rapports` et `sut_app_control` à la publication |

> ⚠️ **Ne pas exécuter l'ancien fichier** sur le projet en ligne : il aurait remplacé les
> portails `RESTRICTIVE` par des portails permissifs, cassant l'isolation.

## 6. Banc d'essai réel du fichier SQL (PostgreSQL 17 local)

`tests/schema-dryrun.py` (pgserver + psycopg, aucun accès au projet) : **24/24 contrôles OK**.

- script exécuté sans erreur, **puis ré-exécuté** (idempotence) ✔
- 3 tables · 8 fonctions · 8 politiques publiques · 4 politiques Storage · 2 portails `RESTRICTIVE`
  · 2 tables dans `supabase_realtime` ✔
- **isolation** : u1 ne voit que son rapport et son profil ; ne peut ni écrire ni supprimer chez u2 ✔
- **auto-promotion admin refusée** (RLS) ✔
- `hard_delete_rapport`, `delete_user`, `sut_set_access` fonctionnels pour un admin ✔
- accès coupé → l'utilisateur ne voit plus rien, l'admin garde l'accès ✔
- photo acceptée dans son propre dossier `<uid>/…`, refusée dans celui d'autrui ✔
- `get_profile()` sans session → `null`, aucune écriture ✔
- **comparaison** : l'ancien dump, exécuté dans les mêmes conditions, laisse u1 voir
  **2 rapports et 2 comptes** → la fuite est reproduite et corrigée.

## 7. Nettoyage des données de test

| Élément | État |
|---|---|
| Rapport `VERIF E2E` (`0b5080ab…`) | supprimé |
| Rapport `SECRET VERIF B` (`653f6ebc…`) | supprimé |
| Photo `4a78fd5f…/SITE-VERIF/antenne-*.jpg` | supprimée (dossier de test vide) |
| Comptes `verif9067@sut-users.app`, `verifb1432@sut-users.app` | **restants** — la suppression d'un compte `auth` exige un administrateur (`delete_user`) ou le SQL Editor |
| 2 dossiers photos anciens (`1b788c67…`, `76a8822e…`) | restants — photos orphelines d'essais précédents, purge admin |

## 8. Parcours administrateur — état

- Un compte `admin` **existe** (nom d'utilisateur réservé : la contrainte unique
  `users_username_uidx` refuse qu'on le réutilise).
- Le mot de passe documenté `SUTadmin2026!` est **refusé** (`invalid_credentials`) : il a été changé.
- En attente : le mot de passe admin (ou sa réinitialisation) pour rejouer en ligne la
  connexion admin → *hard delete* d'un rapport. La logique a déjà été validée en local (point 6).

## 9. Realtime : muet sur le projet en ligne (défaut confirmé)

Test WebSocket réel (`wss://cyvmkvhnympziikfiqca.supabase.co/realtime/v1/websocket`, join
`realtime:public:rapports` → `phx_reply ok`, puis insertion d'un rapport par son
propriétaire) : **aucun événement `postgres_changes` reçu en 15 s** (le rapport a bien été
inséré, HTTP 201, puis supprimé).

Conclusion : `rapports` n'est pas dans la publication `supabase_realtime` (et
`sut_app_control` probablement pas non plus). Conséquence côté application : la liste des
rapports ne se rafraîchit pas en direct et **la coupure d'accès instantanée
(`sut_set_access(false)`) ne se propage pas** — l'utilisateur ne serait bloqué qu'au
prochain démarrage.

L'exécution du `supabase-schema.sql` corrigé ajoute les deux tables à la publication
(bloc `do $$ … end $$` idempotent) et règle donc ce point en même temps que le correctif
`get_profile()`.

## 10. Récapitulatif : ce que l'exécution du script corrigé répare sur le projet en ligne

1. `get_profile()` sans session → renvoie `null` au lieu d'une erreur 23502/HTTP 400.
2. `rapports` + `sut_app_control` ajoutés à `supabase_realtime` (temps réel rétabli).
3. `search_path` épinglé sur les 8 fonctions `SECURITY DEFINER` (les 3 dernières manquaient).
4. `revoke/grant` explicites sur les fonctions et l'interrupteur général.
5. Portails RLS réécrits **en `RESTRICTIVE`** — c'est déjà leur état effectif en ligne
   (isolation vérifiée), mais le script garantit qu'ils le restent.

## 11. Blocage : pas d'accès privilégié au projet en ligne

Contrôles effectués le 24/12 :

| Crédentiel détenu | Résultat |
|---|---|
| PAT `sbp_fcb1…` | `/v1/organizations` → `[]`, `/v1/projects` → `[]`, `/v1/projects/cyvmkvhnympziikfiqca` → **403**. Compte sans organisation : ce n'est pas le compte propriétaire du projet. |
| Clé `anon` du projet en ligne | valide, mais `/auth/v1/admin/users` → **403 `not_admin`** |
| Clé `service_role` de l'ancien projet | `/auth/v1/admin/users` → **401 `Invalid API key`** (projet supprimé) |
| Historique git complet | seule la clé `anon` a jamais été versionnée ; aucun fichier `*.env` (l'ancien `supabase-config.env` a disparu avec l'espace de travail) |

Conséquence : la réinitialisation du mot de passe admin, la suppression des comptes
`auth` et la purge admin du bucket **ne peuvent pas être faites sans une clé `service_role`
(ou un PAT du compte propriétaire)**. Tout le reste est prêt.

### Script prêt à l'emploi : `tests/admin-flow.py`

Dès que `SERVICE_KEY` est fournie, ce script exécute **tout par HTTPS, sans SQL** :

1. liste les comptes via l'Admin API et repère `admin@sut-users.app` ;
2. `PUT /auth/v1/admin/users/{id}` → nouveau mot de passe + `public.users.role='admin'` ;
3. supprime les comptes `verif…@sut-users.app` ;
4. purge les dossiers photos orphelins du bucket `rapports` ;
5. **parcours admin réel** : connexion admin → `is_admin()` → un compte temporaire dépose
   un rapport + une photo → `hard_delete_rapport` refusé à ce non-admin → accepté à l'admin
   → rapport absent de la base → photo purgée du bucket ;
6. supprime le compte temporaire.

Options : `--new-password` (défaut `SUTadmin2026!`), `--dry-run`.

## 12. L'application fonctionne-t-elle AVEC le schéma actuellement en ligne ? — OUI

Test du **vrai** `user-app` dans un navigateur headless (Chromium/Playwright) contre le
projet en ligne, sans aucun SQL : `tests/live-app-check.py` → **10/11**, le seul échec
étant un hoquet réseau du sandbox (URL publique re-testée séparément : **HTTP 200**,
96 402 octets = taille de la source, à l'identique).

Parcours observé, sans aucune erreur JavaScript :

| Étape | Résultat |
|---|---|
| Inscription `verifui085683@sut-users.app` | session ouverte |
| Nouveau rapport, page 1 (Localité, Région, Commune, Type de site) | OK |
| Page 2 : 34 emplacements photo affichés, photo « Panorama » ajoutée | OK |
| Enregistrement | ligne créée en base, `photo_slots = ['pano\|<uid>/LIVE-…/pano-….jpg']` |
| Bucket Storage | fichier présent, URL publique servie (octets identiques) |
| Liste des rapports dans l'app | le rapport apparaît |
| Suppression depuis l'interface (🗑️ → confirmation) | `is_deleted = true` en base |
| Nettoyage (ligne + photo, avec le jeton du compte) | fait |

### Portée exacte des deux défauts (aucun n'empêche l'usage)

**1. `get_profile()` non corrigé** — ne se déclenche QUE sans session (`auth.uid()` NULL).
Dans les deux apps, l'appel se fait juste après la connexion, dans un `try/catch` avec
profil de repli : **aucun impact visible** pour l'utilisateur. Effet réel : des HTTP 400
(`23502`) dans les journaux de l'API, par exemple quand un jeton expiré traîne.
→ *Gêne cosmétique.*

**2. Realtime muet** —
* l'interrupteur d'accès **fonctionne quand même** : `startSurveyMonitor()` interroge la
  base **toutes les 5 s** (`setInterval … readSurveyAccess`), au retour d'onglet et au
  retour du réseau. Coupure appliquée en ≤ 5 s au lieu d'être instantanée ;
* la liste des rapports ne se rafraîchit pas en direct : elle se recharge à l'ouverture de
  l'app, à l'affichage de l'écran *Rapports* et via le bouton « ⟳ Actualiser ». Côté
  admin, un rapport déposé par un collègue n'apparaît qu'après rechargement.
* l'isolation RLS, elle, est appliquée côté serveur : **aucun effet**.

### Conclusion — pas d'urgence

Recoller `supabase-schema.sql` supprime le bruit `get_profile()` et rend le temps réel
(confort). Il n'y a **aucun blocage fonctionnel**. Ordre recommandé :

1. clé `service_role` → `tests/admin-flow.py` (réinit. admin, purge des comptes/photos de
   test, puis parcours admin réel avec `hard_delete_rapport`) ;
2. ensuite, tranquillement, coller le schéma corrigé dans le SQL Editor.
