# Application web — TikTok Login Kit + Display API

Application Flask de démonstration qui connecte un compte TikTok via **Login Kit
(OAuth 2.0 + PKCE, côté serveur)** et lit les données du compte via **Display API** :
profil, statistiques (abonnés, abonnements, likes, nombre de vidéos) et vidéos
publiques (vues, likes, commentaires, partages). Chaque ouverture du tableau de bord
enregistre un **snapshot horodaté** en SQLite (profil + vidéos), base du futur
pipeline de collecte longitudinale.

Elle sert aussi de support à la **review TikTok for Developers** (URLs `/terms` et
`/privacy`, flux OAuth complet, vidéo de démo).

## Routes

| Route | Méthode | Rôle |
|---|---|---|
| `/` | GET | Page d'accueil avec le bouton « Connect with TikTok » |
| `/connect` | GET | Génère `state` + PKCE (S256) et redirige vers TikTok |
| `/callback` | GET | Vérifie `state`, échange le code contre les tokens, crée la session |
| `/dashboard` | GET | Rafraîchit le token si besoin, lit profil + vidéos, enregistre un snapshot |
| `/snapshot` | POST | « Refresh snapshot » (vérifie un jeton CSRF) puis redirige vers `/dashboard` |
| `/logout` | GET/POST | Efface la session |
| `/terms`, `/privacy` | GET | Pages légales publiques (obligatoires pour la review) |
| `/healthz` | GET | Sonde de santé (`{"status": "ok"}`) |

## Prérequis

- Python 3.11+ (testé sur 3.13)
- Dépendances : `pip install -r requirements.txt` (Flask, requests, python-dotenv, gunicorn)

## Configuration

Copier `.env.example` vers `.env` puis renseigner :

| Variable | Obligatoire | Rôle |
|---|---|---|
| `TIKTOK_CLIENT_KEY` | oui | Client key de l'app TikTok |
| `TIKTOK_CLIENT_SECRET` | oui | Client secret (jamais commité) |
| `TIKTOK_REDIRECT_URI` | oui | URL de callback **identique** à celle du portail, ex. `https://ton-domaine/callback` |
| `FLASK_SECRET_KEY` | recommandé | Clé de signature des cookies de session (`python -c "import secrets; print(secrets.token_hex(32))"`) |
| `COOKIE_SECURE` | production | `1` en HTTPS, `0` en local |
| `DATABASE_PATH` | non | Chemin SQLite (défaut `instance/app.db`) |
| `PORT` | non | Port local (défaut `8000`) |
| `LEGAL_ENTITY` | review | Nom affiché dans `/terms` et `/privacy` |
| `LEGAL_CONTACT_EMAIL` | review | Email de contact affiché dans `/terms` et `/privacy` |

Dans le portail TikTok for Developers :

- **Products** : ajouter uniquement **Login Kit** et **Display API**.
- **Scopes** : `user.info.basic`, `user.info.profile`, `user.info.stats`, `video.list`.
- **Redirect URI** (URL properties / Login Kit) : exactement la valeur de
  `TIKTOK_REDIRECT_URI`, en HTTPS.
- **Platforms** : Web/Desktop uniquement.
- Compléter **Basic information** (icône 1024×1024, description, URLs `/terms` et `/privacy`).

## Lancer en local

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Renseigner .env (dont TIKTOK_REDIRECT_URI)
python wsgi.py
```

L'app écoute sur `http://localhost:8000`. Les pages publiques (`/`, `/terms`,
`/privacy`, `/healthz`) fonctionnent directement. Pour le flux OAuth, TikTok exige
une URL de redirection **HTTPS** enregistrée dans le portail :

1. Exposer le serveur local en HTTPS, par exemple avec cloudflared ou ngrok :
   `cloudflared tunnel --url http://localhost:8000` → `https://<xxx>.trycloudflare.com`
2. Mettre `TIKTOK_REDIRECT_URI=https://<xxx>.trycloudflare.com/callback` dans `.env`.
3. Ajouter la même URL dans le portail TikTok (environnement **Sandbox** pour les tests).
4. Redémarrer `python wsgi.py` puis ouvrir l'URL HTTPS et cliquer « Connect with TikTok ».

> Pour la review, utiliser une URL **stable** (pas un tunnel temporaire) : déployer
> l'app sur un domaine public HTTPS et reporter cette URL dans le portail.

## Déploiement

Le dépôt fournit un `Dockerfile`, un `Procfile` (gunicorn) et `wsgi.py`.

Variables d'environnement à définir sur l'hébergeur : `TIKTOK_CLIENT_KEY`,
`TIKTOK_CLIENT_SECRET`, `TIKTOK_REDIRECT_URI`, `FLASK_SECRET_KEY`,
`COOKIE_SECURE=1`, `LEGAL_ENTITY`, `LEGAL_CONTACT_EMAIL`, `DATABASE_PATH`.

Exemple avec Docker :

```powershell
docker build -t toktrends .
docker run -p 8000:8000 --env-file .env -v toktrends-data:/srv/instance toktrends
```

Points d'attention :

- Le stockage SQLite suppose un **disque persistant** (sinon les snapshots sont
  perdus à chaque redéploiement). Pour un usage réel, migrer vers PostgreSQL
  (schéma cible `Docs/schema_v0.sql`).
- `COOKIE_SECURE=1` derrière HTTPS ; le reverse proxy doit transmettre `X-Forwarded-Proto`.
- Configurer le domaine dans le portail (`Web/Desktop URL`) et utiliser les mêmes URLs
  `/terms` et `/privacy` dans la fiche de l'app.

## Parcours de review TikTok (Sandbox)

1. Déployer (ou tunnel HTTPS) et enregistrer l'URL + le redirect URI dans le portail.
2. Vérifier que `Web/Desktop URL` est accessible et correspond au domaine de la démo.
3. Se connecter avec un compte TikTok de test en **Sandbox** : `/` → « Connect with TikTok »
   → écran d'autorisation TikTok (les 4 scopes doivent apparaître) → retour
   `/callback` → `/dashboard`.
4. Le dashboard doit afficher le profil (nom, @username, bio, badge vérifié) et les
   statistiques (abonnés, abonnements, likes, vidéos), les vidéos avec vues/likes/
   commentaires/partages/taux d'engagement, l'historique des snapshots, et le bouton
   « Refresh snapshot ».

## Scénario de la vidéo de démo

1. Montrer la barre d'adresse avec le domaine exact fourni dans le portail (2–3 s).
2. Cliquer sur **Connect with TikTok**.
3. Montrer l'écran d'autorisation TikTok avec les scopes demandés, puis accepter.
4. Retour sur `/dashboard` : profil, statistiques, liste des vidéos et métriques.
5. Cliquer sur **Refresh snapshot** : le tableau « Snapshot history » montre les deux
   passages horodatés.
6. Cliquer sur **Log out** puis éventuellement montrer `/terms` et `/privacy`.
7. Durée conseillée : 1 à 3 minutes, MP4 ≤ 50 Mo, sans couper les étapes clés.

## Tests

```powershell
python -X utf8 -m pytest -q
```

Les tests (12) couvrent PKCE/URL d'autorisation, pages publiques, `/connect`,
validation du `state`, échange de code + dashboard avec API mockée, CSRF, refresh de
token expiré, déconnexion et isolation des snapshots par créateur. Aucun appel réseau
réel n'est fait pendant les tests.

## Sécurité et limites

- Les tokens OAuth et les snapshots sont stockés **côté serveur** (SQLite), jamais
  exposés au navigateur ; les cookies sont `HttpOnly` + `SameSite=Lax` et signés.
- En production : chiffrer les refresh tokens au repos, ajouter une purge sur demande
  de suppression (RGPD), journaliser les accès, et régénérer tout secret exposé.
- Display API ne renvoie que les données des comptes qui autorisent l'app : pour un
  panel représentatif, il faut recruter des créateurs (taille × niche × région) et
  planifier les snapshots H+1, H+6, H+24, J+3, J+7 (cron/tâche planifiée à ajouter).
- Les pages `/terms` et `/privacy` sont des modèles à faire relire avant mise en
  production (entité, droit applicable, durées de conservation).
