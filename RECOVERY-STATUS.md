# État de la récupération — 23/12/2026

L'espace de travail a été **entièrement vidé** (projet Supabase ET code source local).
Récupération effectuée :

| Élément | État |
|---|---|
| Projet Supabase | **intact** — `cyvmkvhnympziikfiqca` (org `vqbqyxlceccyimhjzeuw`, eu-west-2) |
| Schéma SQL | tables `users`, `rapports`, `sut_app_control`, 8 RPC, 8 policies RLS, bucket `rapports` → dump dans `supabase-schema.sql` |
| Code source | **récupéré depuis GitHub** `mistertravelandbusiness-lab/sut-site-survey` (118 fichiers) |
| Web apps | restaurées + `hard_delete_rapport` ajouté à la console admin |
| Config | `user-app/supabase-config.js` pointe sur le nouveau projet (clé anon publique) |
| Tests | `tests/ui-smoke.cjs` OK · `tests/e2e-live.py` OK (bout en bout réel) |
| APK release | reconstruits : `dist/SUT-Survey-Rapports-v1.0.apk`, `dist/SUT-Survey-Admin-v1.0.apk` |
| Clés / jetons | `supabase-config.env` (chmod 600, non versionné) |

## Points d'attention

- Les APK locaux sont signés avec `android/keystore/sut-release.jks` (alias `sutsurvey`).
  Les APK publiés par la CI GitHub utilisent la clé stockée dans les secrets du dépôt :
  pour remplacer une app déjà installée sans la désinstaller, il faut la version **CI**.
- Le dossier `phase3-rebuild/` contient une reconstruction « from scratch » des apps web
  (non retenue : la version récupérée du dépôt est plus complète).
