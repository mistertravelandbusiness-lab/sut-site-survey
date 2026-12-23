# Signature SUT Survey (APK)

Les APK publiés par la CI sont signés avec la clé privée de release du client :

- alias            : sutsurvey
- certificat       : C=DZ, O=SUT, CN=SUT Site Survey (RSA 2048, valide jusqu'au 01/01/2056)
- empreinte SHA-256: 17b51b6bea909e4df75b0ad57703244cdd91ed524b6621a74c6bf77275e2f4e9

Fichier keystore : android/keystore/sut-release.p12 (PKCS#12 — NON versionné, voir .gitignore)
Sauvegarde       : dépôt privé mistertravelandbusiness-lab/sut-site-survey-android/
                   dossier release-signing/ (sut-release.p12 + README avec les mots de passe)

Secrets GitHub utilisés par .github/workflows/build-apk.yml :

| Secret             | Contenu                                   |
|--------------------|-------------------------------------------|
| SUT_KEYSTORE_B64   | fichier .p12 encodé en base64             |
| KEYSTORE_PASSWORD  | mot de passe du keystore (storepass)      |
| KEY_ALIAS          | alias de la clé (sutsurvey)               |
| KEY_PASSWORD       | mot de passe de la clé (keypass)          |

Le workflow décode le keystore dans /tmp/sut-release.p12 et le passe à Gradle via
KEYSTORE_PATH. `android/signing.gradle` refuse de construire sans keystore de release :
aucun repli sur la clé debug n'est possible.

⚠️ Garder la même clé pour toutes les versions : sans elle, Android refuse d'installer une
mise à jour par-dessus une version déjà installée.
