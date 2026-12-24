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
