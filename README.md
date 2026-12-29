# TikTok AI Intelligence — Phase 1 (Cadrage)

**Étape 1 « Identifier les données »** : audit des données déposées dans `.data/`,
dictionnaire de données, schéma PostgreSQL cible (brouillon v0) et script d'audit reproductible.

## Livrables

| Fichier | Contenu |
|---|---|
| `Docs/01_Audit_Donnees.md` | Audit complet de `.data/` : inventaire, analyses, anomalies, couverture des 15 features du MVP, risques & conformité, recommandations. |
| `Docs/02_Data_Dictionary.md` | Dictionnaire de données commenté : conventions, 6 tables sources (299 colonnes, dont `top_1000_tiktokers` = benchmark non daté), features, cibles, règles anti-fuite, correspondances 2020 ↔ 2026 ↔ schéma cible. |
| `Docs/data_dictionary.csv` | Dictionnaire exhaustif au format tabulaire (UTF-8 avec BOM, 299 lignes × 9 colonnes) — source de vérité des tableaux du document précédent. |
| `Docs/schema_v0.sql` | DDL PostgreSQL cible **brouillon v0 à valider** : schémas `core` (vidéos, créateurs, snapshots, benchmark), `shop` (produits, avis), `ml` (prédictions). |
| `scripts/audit_data.py` | Audit reproductible de `.data/` (lecture seule) : inventaire, contrôles 2026, 2020, Shop, `top_1000_tiktokers`, synthèse. |

## Démarrage rapide

```powershell
# Audit complet dans la console
python scripts/audit_data.py

# Export JSON (optionnel)
python scripts/audit_data.py --json Docs/audit_report.json
```

Prérequis : Python 3.11+ (testé sur 3.13) avec `pandas`, `numpy`, `pyarrow`.
Le script lit `.data/` sans jamais le modifier.

## Application web (Phase 2 — collecte autorisée)

`app/` contient l'application Flask de démonstration **TikTok Login Kit + Display API** :
connexion OAuth 2.0 + PKCE côté serveur, tableau de bord profil + vidéos, snapshots
horodatés en SQLite, pages `/terms` et `/privacy` pour la review TikTok.

```powershell
pip install -r requirements.txt
copy .env.example .env   # renseigner les variables (dont le redirect URI)
python wsgi.py           # http://localhost:8000
python -X utf8 -m pytest -q
```

Guide complet (configuration portail, sandbox, déploiement, scénario de démo) :
`app/README.md`.

## À retenir

- **`trending_2026`** : 2 500 vidéos × 234 colonnes, **déjà mega-virales** (≥ 15,4 M de vues), observées **une seule fois** chacune (22/11 → 13/12/2026). Le fichier fusionne 2 blocs de collecte (`_route`) : âge valide sur 908 lignes, abonnés valides sur 355, les deux sur 6.
- **`videos_2020`** : 50 124 vidéos uniques (× 13 colonnes) de 1 794 gros créateurs, compteurs cumulés à un seul instant (~08/11/2020).
- **Module Shop 2026** : 230 produits × 23 colonnes, 2 180 avis × 18 colonnes — utile pour un futur module e-commerce, séparé de la prédiction vidéo.
- **`top_1000_tiktokers.csv`** : 1 000 lignes × 9 colonnes (997 créateurs uniques, 3 doublons exacts), **non daté** (estimé ~2022 par recoupement avec 2020 et 2026), valeurs arrondies, rang opaque. **Benchmark exploratoire uniquement** (après validation de la licence) : jamais des abonnés actuels, ni une feature ou un label ; isolé dans `core.creator_benchmark`.
- **4 fichiers à écarter** : `sug_users_vids_all.csv` (corrompu), `Search_17397957926211a.csv` (tweets X), `sample_1k.csv` (doublon), verrous Word.
- **Bloquant** : aucune série temporelle (impossible de calculer `views_1h`, `views_growth_6h`, ni d'entraîner `views_7d`) ; biais de sélection (aucune vidéo faible performance) ; fuite intégrée (`rank`, `country_rank`) ; provenance / licence inconnues pour les trois sources.

## Prochaines étapes prioritaires

1. **P0** — Vérifier la provenance, la licence et la base légale des sources 2026, 2020 et `top_1000_tiktokers` avant tout usage commercial.
2. **P0** — Démarrer la **collecte longitudinale** (snapshots programmés H+1, H+6, H+24, J+3, J+7 + profils créateurs + agrégats hashtags/sons).
3. **P0** — Nettoyer / normaliser l'existant (`0 → NULL`, séparation par `_route`, dédoublonnage 2020, exclusion des lignes plafonnées) et charger le schéma cible.
4. **P1** — EDA ciblée et baseline ML « bac à sable » sur 2020 uniquement (prototype historique, non commercial).

Détail complet : `Docs/01_Audit_Donnees.md` §8 et `Docs/02_Data_Dictionary.md` §11.
