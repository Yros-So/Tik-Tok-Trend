# Dictionnaire de données — v0

**Projet :** TikTok AI Intelligence (TikTok AI SaaS — Data Science & IA)
**Phase :** Phase 1 — Cadrage · Étape 1 « Identifier les données »
**Version :** 0.1 — brouillon à valider · **Date :** 28/12/2026
**Périmètre :** `.data/` (6 tables sources, 299 colonnes — dont `top_1000_tiktokers`, benchmark non daté) + schéma cible PostgreSQL v0 + dictionnaire des features et des cibles.

> **Documents liés**
> - `Docs/01_Audit_Donnees.md` — audit de `.data/` : inventaire, anomalies, couverture du MVP, recommandations.
> - `Docs/data_dictionary.csv` — dictionnaire exhaustif au format tabulaire (299 lignes × 9 colonnes) ; **c'est la source de vérité des tableaux de ce document**.
> - `Docs/schema_v0.sql` — DDL PostgreSQL cible (brouillon v0 : `core`, `shop`, `ml`).
> - `scripts/audit_data.py` — audit reproductible de `.data/` (ne modifie jamais les fichiers sources).

---

## 1. Objet et conventions

Ce document décrit **chaque colonne** des tables sources exploitables, définit les **features** calculables ou à venir, les **cibles** envisageables et les **règles de préparation** (fuites, zéros ambigus, biais). Il reprend les champs attendus par le carnet : nom, définition, type, source, disponibilité, mode de calcul, usage modèle, statut.

### 1.1 Statut d'une colonne

| Statut | Signification | Règle de traitement |
|---|---|---|
| `id` | Clé, identifiant | Clé primaire / étrangère ou pseudonyme ; jamais une feature. |
| `meta` | Métadonnée de collecte, de contexte ou de traçabilité | Conservée pour le filtrage, les strates, le split et l'audit ; pas une feature (sauf contexte explicitement retenu). |
| `raw` | Variable brute issue de la source | Candidate feature après nettoyage et contrôle qualité. |
| `derived` | Variable calculée (fournie par la source ou recalculée) | Formule vérifiée (voir §7.3) ; recalculée dans le pipeline, jamais reprise sans contrôle. |
| `quarantaine` | Sémantique non documentée ou valeurs incohérentes | Non utilisée tant que la définition n'est pas confirmée. |
| `drop` | Colonne inutile (URL technique, constante, quasi vide, code interne, fuite) | Non chargée dans le feature store ; conservée dans le brut. |

### 1.2 Usage MVP

| Valeur | Signification |
|---|---|
| `oui` | Colonne retenue pour le MVP v0 (identification, contexte de collecte, feature, clé). 44 colonnes au total. |
| `plus_tard` | Utile pour des phases ultérieures (tendances hashtags / sons, module Shop, NLP, benchmark créateur, etc.). 29 colonnes. |
| `non` | Non retenue (technique, quasi vide, constante, fuite ou redondante). 226 colonnes. |

### 1.3 Taux de renseignement (`taux_renseigne_pct`)

Les fichiers Parquet et CSV ne contiennent **aucune valeur nulle SQL**. Le taux de renseignement mesure donc la **présence utile** :

- texte / liste : part des valeurs non vides (`""` ou liste vide = manquant) ;
- numérique : part des valeurs **différentes de 0** ;
- booléen : 100 % (la valeur `false` est une information) ;
- date : part des dates non nulles (100 %).

> ⚠️ **Conséquence :** pour de nombreux champs numériques, `0` signifie « non collecté » et non « zéro ». C'est notamment le cas de `age_hours`, `views_per_hour`, `author_followers`, `author_following_count`, `author_total_likes`, `author_post_count`, `duration_ms`, `watch_completion_prob` et `views_to_followers_ratio` (0 quand les abonnés manquent). Ces zéros doivent être convertis en `NULL`.

### 1.4 Légende de disponibilité (sections 7 et 8)

✅ disponible sur l'essentiel des lignes · ⚠️ partiel ou biaisé · ❌ absent · 🔒 interdit comme feature (fuite de données)

---

## 2. Vue d'ensemble des tables sources

| Table logique | Fichier(s) source | Grain | Clé primaire | Lignes | Colonnes | Période couverte | Usage |
|---|---|---|---|---:|---:|---|---|
| `trending_2026` | `.2026/tiktok_trending_videos_2026.parquet` | 1 vidéo × 1 capture (observation unique) | `video_id` (`= aweme_id`) | 2 500 | 234 | Publiées 17/11/2018 → 11/12/2026 · capturées 22/11 → 13/12/2026 | ✅ EDA / features statiques · ⚠️ pas de série temporelle |
| `videos_2020` | `.4-years-ago/sug_users_vids1..4.csv` + `top_users_vids.csv` | 1 vidéo unique après dédoublonnage | `id` | 50 124 (54 261 brutes) | 13 | Publiées 01/12/2015 → 08/11/2020 · scrape ~08/11/2020 | ✅ EDA historique · bac à sable ML non commercial |
| `creator_identity_2020` | `.4-years-ago/sug_users_and_id.csv` | 1 couple pseudo → id créateur | `username` | 1 729 | 2 | 2020 | ✅ Table de jointure (couvre 95,0 % des créateurs 2020) |
| `top_1000_tiktokers` | `.data/top_1000_tiktokers.csv` | 1 créateur classé (997 uniques après dédoublonnage) | `Username` (normalisé, après dédoublonnage) | 1 000 (997 uniques) | 9 | **Non daté** — recoupements : ~2022 (entre nov. 2020 et déc. 2026) | ⚠️ Benchmark exploratoire uniquement — ni abonnés actuels, ni feature, ni label |
| `shop_products_2026` | `.2026/tiktok_shop_products_2026.parquet` | 1 produit × 1 capture | `id` | 230 | 23 | Capture 16/12/2026 | ✅ Module Shop uniquement |
| `shop_reviews_2026` | `.2026/tiktok_shop_reviews_2026.parquet` | 1 avis | `id` (⚠️ pas `review_id`) | 2 180 | 18 | Publiés 05/12/2022 → 17/12/2026 | ✅ Module Shop (NLP) |

### 2.1 Répartition des 299 colonnes par statut et usage

| Table | Colonnes | `id` | `meta` | `raw` | `derived` | `quarantaine` | `drop` | MVP `oui` | MVP `plus_tard` |
|---|---|---|---|---|---|---|---|---|---|
| `trending_2026` | 234 | 5 | 7 | 66 | 8 | 2 | 146 | 18 | 15 |
| `videos_2020` | 13 | 2 | 0 | 11 | 0 | 0 | 0 | 7 | 1 |
| `creator_identity_2020` | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 2 | 0 |
| `top_1000_tiktokers` | 9 | 1 | 0 | 6 | 0 | 1 | 1 | 0 | 7 |
| `shop_products_2026` | 23 | 2 | 5 | 10 | 0 | 0 | 6 | 9 | 5 |
| `shop_reviews_2026` | 18 | 4 | 3 | 8 | 0 | 0 | 3 | 8 | 1 |
| **Total** | 299 | 16 | 15 | 101 | 8 | 3 | 156 | 44 | 29 |

**Fichiers exclus du périmètre** (détail dans `Docs/01_Audit_Donnees.md` §3.4) : `sug_users_vids_all.csv` (IDs corrompus en notation scientifique), `Search_17397957926211a.csv` (10 tweets X, hors périmètre), `sample_1k.csv` (copie exacte des produits, nom trompeur), `~$rnet du projet.docx` (verrous Word). `Docs/Carnet du projet.docx` est vide (0 caractère utile).

### 2.2 Points de vigilance structurants (à lire avant toute exploitation)

1. **`trending_2026` fusionne deux populations de collecte** (colonne `_route`, 13 valeurs) :
   - **bloc « fresh / listes »** = 908 lignes (`hashtag.posts_fresh` 493, `music.posts_fresh` 291, `video.batch` 74, `feed.cold_start` 49, `user.posts` 1) : `age_hours` valide sur 908/908, `author_followers > 0` sur 6 seulement ;
   - **bloc « détail / batch »** = 1 592 lignes (`/v1/music` 427, `/v1/video/batch` 387, `/v1/hashtag` 350, `/v1/feed` 186, `/v1/user/posts` 180, `/v1/user` 41, `/v1/search` 13, `/v1/ads/advertiser` 8) : `age_hours = 0` partout, `author_followers > 0` sur 349 lignes (197 auteurs) ;
   - **seules 6 lignes sur 2 500** cumulent un âge valide et des abonnés valides.
2. **`trending_2026` est un échantillon de vidéos déjà mega-virales** (min 15 373 786 vues, médiane 72 149 530) : aucune classe « faible performance », pas de représentativité.
3. **`videos_2020`** = 50 124 vidéos de **gros créateurs** (abonnés médians 3,1 M ; 224 créateurs < 100 k), compteurs cumulés à un seul instant (scrape ~08/11/2020), souvent arrondis.
4. **Fuite de données** : `rank` et `country_rank` sont des classements par vues (Spearman −1,0 avec `view_count`) → interdits comme features. Voir §9.
5. **`top_1000_tiktokers` est un benchmark NON DATÉ (~2022), pas une source de données actuelles** : 1 000 lignes mais 997 créateurs uniques (3 doublons exacts : rangs 98/101, 99/102, 100/103), aucune date ni source, 5 métriques en texte abrégé arrondi (K/M, 1 décimale). Recoupements : abonnés 2020 = ×0,07 à ×0,95 du fichier (87 créateurs communs) ; abonnés 2026 = ×1,13 à ×6,34 (13 auteurs communs) → millésime estimé ~2022. `Rank` est un score tiers opaque (Spearman −0,16 avec les abonnés, −0,66 avec log vues). Après validation de la provenance : simple table de repères, isolée dans `core.creator_benchmark`.
6. **Provenance et licence inconnues** pour les trois sources (2026, 2020, top 1000) : aucun usage commercial ni entraînement de production avant validation (risque n° 1 de l'audit).

---

## 3. Schéma cible PostgreSQL v0 (vue d'ensemble)

Le DDL complet (brouillon v0 à valider) est dans **`Docs/schema_v0.sql`**. Trois schémas : `core` (vidéos, créateurs, snapshots, benchmark), `shop` (produits, avis), `ml` (prédictions et suivi de modèle).

| Schéma.Table | Grain | Clé primaire | Rôle |
|---|---|---|---|
| `core.dim_video` | 1 ligne = 1 vidéo | `video_id` | Attributs stables de la vidéo : créateur, son, publication, durée, caption, langue, région, type de média, sous-titres, source. |
| `core.dim_creator` | 1 ligne = 1 créateur | `creator_id` | Identité du créateur (`username`, `sec_id`, `source`). |
| `core.creator_snapshot` | 1 ligne = 1 créateur × 1 capture | (`creator_id`, `captured_at`) | Compteurs créateur datés : abonnés, abonnements, total likes, nb de vidéos, vérifié. |
| `core.creator_benchmark` | 1 ligne = 1 créateur × 1 source de classement tiers | (`source`, `username`) | Classement tiers **non daté** (top 1000, estimé ~2022) : rang opaque (quarantaine), abonnés et moyennes par vidéo arrondis. Table isolée : jamais un snapshot d'abonnés, jamais une feature ni un label. |
| `core.dim_sound` | 1 ligne = 1 son | `sound_id` | Son / musique : titre, auteur, original, source. |
| `core.dim_hashtag` | 1 ligne = 1 hashtag normalisé | `hashtag_id` | Référentiel des hashtags (texte normalisé). |
| `core.bridge_video_hashtag` | 1 ligne = 1 vidéo × 1 hashtag | (`video_id`, `hashtag_id`) | Association vidéo ↔ hashtags. |
| `core.fact_video_snapshot` | **1 ligne = 1 vidéo × 1 capture** (fait central) | `snapshot_id` · UNIQUE (`video_id`, `captured_at`) | Vues, likes, commentaires, partages, favoris, téléchargements à l'instant `captured_at` ; `age_hours`, `collection_route`, `is_synthetic`. |
| `core.fact_hashtag_snapshot` | 1 ligne = 1 hashtag × 1 capture (agrégat quotidien) | (`hashtag_id`, `captured_at`) | Vues cumulées, nombre de vidéos, top vidéo — pour le suivi de tendances. |
| `shop.dim_product` | 1 ligne = 1 produit | `product_id` | Attributs produit : nom, boutique, marque, requête source. |
| `shop.fact_product_snapshot` | 1 ligne = 1 produit × 1 capture | (`product_id`, `captured_at`) | Prix, unités vendues, note, nombre d'avis. |
| `shop.fact_review` | 1 ligne = 1 avis | `review_sk` (technique) | Avis : note, texte, date, achat vérifié, incité, pays, hash auteur. |
| `ml.video_prediction` | 1 ligne = 1 prédiction | `prediction_id` | Sortie modèle (valeur, classe, version, horizon), `features_snapshot_id` pour la traçabilité, valeurs réalisées pour le monitoring. |

**Principes du schéma :**
- **Séparer le stable du daté** : dimensions (`dim_*`) vs faits (`fact_*_snapshot`) pour permettre la collecte longitudinale (H+1, H+6, H+24, J+3, J+7) sans refonte.
- **Un seul fait vidéo par couple (`video_id`, `captured_at`)** : la contrainte `UNIQUE` garantit l'idempotence des collectes et l'unicité de l'observation.
- **`is_synthetic`** distingue les lignes importées/patchées des vraies observations collectées.
- **`source`** : `tiktok_display_api`, `tiktok_research_api`, `import_2026`, `import_2020`, `synthetic` ; `import_top1000` est réservé à `core.creator_benchmark` (benchmark non daté).
- **`age_hours`** stocké sur le fait (calculé en SQL à partir de `published_at` ou fourni par la collecte) ; les lignes importées avec âge inconnu restent `NULL`.
- **Benchmark isolé** : `top_1000_tiktokers.csv` (~2022, arrondi) ne peut pas être daté précisément → pas de `captured_at` fiable, donc pas d'insertion dans `core.creator_snapshot` ; il vit dans `core.creator_benchmark`, sans clé étrangère vers `core.dim_creator` (jointure par pseudo normalisé, à la demande).

### 3.1 Correspondance sources → schéma cible

| Source | Clé / colonne source | Table cible | Colonne cible | Transformation |
|---|---|---|---|---|
| `trending_2026` | `video_id` (= `aweme_id`) | `core.dim_video` | `video_id` | Texte conservé. |
| `trending_2026` | `author_id`, `author_username`, `author_sec_id` | `core.dim_creator` | `creator_id`, `username`, `sec_id` | `creator_id` = `author_id` ; si absent (34 lignes) : `tt2026u:<username>` (31 cas) ou `NULL` sur `dim_video` (3 lignes sans identité créateur). |
| `trending_2026` | `author_followers`, `author_following_count`, `author_total_likes`, `author_post_count`, `author_verified` | `core.creator_snapshot` | `follower_count`, `following_count`, `total_like_count`, `video_count`, `is_verified` | `0 → NULL` pour les compteurs ; capture = `snapshot_at`. |
| `trending_2026` | `created_unix` | `core.dim_video` | `published_at` | `to_timestamp(created_unix)` (UTC). |
| `trending_2026` | `snapshot_at`, `age_hours`, `view_count`, `like_count`, `comment_count`, `share_count`, `save_count`, `download_count`, `_route` | `core.fact_video_snapshot` | `captured_at`, `age_hours`, `view_count`, `like_count`, `comment_count`, `share_count`, `save_count`, `download_count`, `collection_route` | `age_hours = 0 → NULL` ; `is_synthetic = false` ; `source = 'import_2026'`. |
| `trending_2026` | `hashtags` | `core.dim_hashtag` + `core.bridge_video_hashtag` | `hashtag`, (`video_id`, `hashtag_id`) | Minuscules, suppression de `#`, dédoublonnage. |
| `trending_2026` | `sound_id`, `sound_title`, `sound_author`, `sound_is_original` | `core.dim_sound` | `sound_id`, `title`, `author`, `is_original` | — |
| `videos_2020` | `id` | `core.dim_video` | `video_id` | Préfixe source recommandé : `tt2020:` (espace d'IDs distinct, à valider). |
| `videos_2020` | `user_name` + `sug_users_and_id.id` | `core.dim_creator` | `creator_id`, `username` | Jointure pseudo → id ; `creator_id` = id 2020, sinon `tt2020u:<username>`. |
| `videos_2020` | `create_time` | `core.dim_video` | `published_at` | `to_timestamp(create_time)` (UTC). |
| `videos_2020` | `n_plays`, `n_likes`, `n_comments`, `n_shares` | `core.fact_video_snapshot` | `view_count`, `like_count`, `comment_count`, `share_count` | `captured_at` = date de scrape (~08/11/2020, à confirmer) ; `save_count = NULL` ; source = `import_2020`. |
| `videos_2020` | `n_followers`, `n_total_likes`, `n_total_vids` | `core.creator_snapshot` | `follower_count`, `total_like_count`, `video_count` | Capture = date de scrape ; 1 snapshot par créateur. |
| `top_1000_tiktokers` | `Username` | `core.creator_benchmark` | `username` | Pseudo en minuscules ; 997 clés uniques après dédoublonnage (doublons exacts : rangs 98/101, 99/102, 100/103). |
| `top_1000_tiktokers` | `Rank`, `Subscribers Count`, `Views. Avg`, `Likes. Avg`, `Comments. Avg`, `Shares. Avg` | `core.creator_benchmark` | `rank`, `follower_count`, `avg_views`, `avg_likes`, `avg_comments`, `avg_shares` | Conversion K/M/B ; `source = 'import_top1000'` ; `period_estimate = '~2022 (non documenté)'` ; `is_rounded = true` ; aucun `captured_at` (table non datée). |
| `shop_products_2026` | `id`, `name`, `shop_id`, `shop_name`, `brand_name`, `query_source` | `shop.dim_product` | `product_id`, `name`, `shop_id`, `shop_name`, `brand_name`, `query_source` | — |
| `shop_products_2026` | `price_value`, `sold_count`, `rating`, `review_count`, `captured_at_utc` | `shop.fact_product_snapshot` | `price_value`, `sold_count`, `rating`, `review_count`, `captured_at` | — |
| `shop_reviews_2026` | `id`, `review_id`, `product_id`, `rating`, `text`, `posted_at`, … | `shop.fact_review` | `review_sk` (auto), `review_id`, `product_id`, `rating`, `review_text`, `posted_at`, … | `review_id` non unique → simple attribut. |

---

## 4. Table `trending_2026` — 2 500 lignes × 234 colonnes

- **Grain :** 1 ligne = 1 vidéo × 1 capture (`snapshot_at`). `video_id` est unique (2 500) et strictement égal à `aweme_id`.
- **Période :** publications du 17/11/2018 au 11/12/2026 ; captures du 22/11/2026 20:54 UTC au 13/12/2026 16:53 UTC (1 274 horodatages, 17 jours, trou du 5 au 9/12).
- **Sources :** 13 routes `_route` (voir §2.2) ; 2 016 auteurs identifiés (`author_id`), 34 lignes sans identifiant créateur (dont 31 avec un pseudo unique et 3 sans aucune identité créateur) ; 2 041 pseudos uniques.
- **Qualité :** 0 valeur nulle SQL ; 0 = manquant sur de nombreux champs numériques ; 2 formats de date ISO dans `created_at` ; 3 lignes plafonnées à `view_count = 2 147 483 597` (`tiktoktips`).

### 4.1 Synthèse par famille

| Famille | Libellé | Colonnes | dont `drop` | dont MVP `oui` | Contenu |
|---|---|---|---|---|---|
| `identification` | Identification | 5 | 0 | 1 | Clés et rangs dérivés (⚠️ `rank` et `country_rank` = fuites). |
| `temporel` | Temporel | 5 | 0 | 3 | Publication, capture, âge de la vidéo et vitesse. |
| `collecte` | Collecte & contexte | 8 | 0 | 3 | Traçabilité de la collecte, région, langue. |
| `auteur` | Auteur / créateur | 20 | 0 | 4 | Profil du créateur ; de nombreux compteurs sont à `0` = manquant. |
| `contenu_texte` | Contenu texte | 11 | 1 | 1 | Légende, accroche, mentions, stickers. |
| `hashtags` | Hashtags | 2 | 0 | 1 | Liste et identifiants des hashtags. |
| `type_contenu` | Type de contenu | 19 | 14 | 1 | Nature éditoriale et codes internes de distribution. |
| `format_video` | Format vidéo | 15 | 8 | 1 | Durée, résolution, ratio, codecs. |
| `audio_son` | Audio / son | 21 | 15 | 1 | Musique ou son original utilisé. |
| `audio_technique` | Audio technique | 5 | 5 | 0 | Mesures de loudness / volumes (techniques). |
| `engagement` | Engagement & performance | 14 | 1 | 1 | Compteurs cumulés, ratios dérivés, 2 colonnes en quarantaine. |
| `publicite_ecommerce` | Publicité / e-commerce | 12 | 10 | 0 | Signaux publicitaires et produits liés. |
| `ia_creation` | IA / création / sous-titres | 26 | 22 | 1 | Signaux AIGC, outils de montage, sous-titres. |
| `medias_urls` | Médias & URLs | 38 | 37 | 0 | URLs et identifiants techniques des médias. |
| `poi` | POI (lieux) | 14 | 14 | 0 | Lieu géographique rattaché (vide à 96,4 %). |
| `options_interaction` | Options d'interaction & modération | 19 | 19 | 0 | Autorisations d'interaction et drapeaux de risque (quasi constants). |

Chiffres clés : 2 500 vidéos ; 1 551 vérifiées (62,0 %) ; 455 vidéos sans hashtag (18,2 %), 6 891 hashtags uniques ; 135 captions vides (5,4 %) ; langue `en` 50,8 %, `un` 20,4 %, vide 8,8 % ; région `US` 37,3 % (110 régions) ; 36 `duration_ms` à 0 ; `comment_count = 0` 4 lignes, `share_count = 0` 1, `save_count = 0` 5, `download_count = 0` 231, `repost_count = 0` 2 498 (inexploitable).

### 4.2 Colonnes clés (MVP et pièges)

| Colonne | Type | Statut | MVP | % renseigné | Définition | Note qualité |
|---|---|---|---|---|---|---|
| `video_id` | `string` | `id` | `oui` | 100,0 % | Identifiant unique de la vidéo (égal à aweme_id sur 2 500/2 500 lignes) | Clé primaire |
| `aweme_id` | `string` | `id` | `non` | 100,0 % | Identifiant vidéo interne TikTok (doublon exact de video_id) | Alias |
| `snapshot_at` | `string` | `meta` | `oui` | 100,0 % | Horodatage UTC de la capture (ISO 8601) | Traçabilité ; 1 274 horodatages, 17 jours (22/11→13/12/2026) |
| `created_unix` | `int64` | `raw` | `oui` | 100,0 % | Date/heure de publication de la vidéo (epoch Unix, secondes, UTC) | Toujours renseigné ; à préférer à created_at |
| `created_at` | `string` | `raw` | `non` | 100,0 % | Date/heure de publication (ISO 8601) | 2 formats coexistent ('Z' pour 908 lignes, '+00:00' pour 1 592) ; parser en format mixte |
| `age_hours` | `float64` | `derived` | `oui` | 36,3 % | Âge de la vidéo au moment du snapshot, en heures = (snapshot_at − created_unix)/3600 | 0 = non calculé : 908/2 500 lignes valides (36,3 %) ; recalcul exact |
| `_route` | `string` | `meta` | `oui` | 100,0 % | Route/endpoint de collecte ayant produit la ligne (13 valeurs) | CRUCIAL qualité : explique les zéros (age_hours, author_followers) ; à conserver pour le filtrage |
| `region` | `string` | `meta` | `oui` | 100,0 % | Pays/région du flux dans lequel la vidéo a été vue (110 valeurs ; US 37,3 %) | Variable de contexte / strate |
| `language` | `string` | `raw` | `oui` | 91,2 % | Langue détectée de la vidéo (code ISO ; 'un' = inconnu, '' = vide) | en 50,8 %, un 20,4 %, vide 8,8 % |
| `author_id` | `string` | `id` | `oui` | 98,6 % | Identifiant numérique du créateur | Vide pour 34 lignes ; 2 016 auteurs identifiés |
| `author_username` | `string` | `raw` | `oui` | 99,9 % | Pseudonyme TikTok du créateur | Clé lisible ; 2 041 valeurs uniques |
| `author_followers` | `int64` | `raw` | `oui` | 14,2 % | Nombre d'abonnés du créateur au moment du snapshot | 0 = MANQUANT : 355/2 500 lignes valides (14,2 %), 197 auteurs ; ne jamais traiter 0 comme un vrai zéro |
| `author_verified` | `bool` | `raw` | `oui` | 100,0 % | Compte vérifié (badge) | 62,0 % de vrai ; disponible même quand les compteurs sont à 0 |
| `caption` | `string` | `raw` | `oui` | 94,6 % | Légende/description de la vidéo | Vide 5,4 % ; longueur médiane 75 caractères (toutes lignes), 80 hors vides ; multilingue |
| `opening_hook_text` | `string` | `raw` | `non` | 94,6 % | Texte d'accroche | Identique à caption dans 99,8 % des cas → doublon |
| `hashtags` | `list<string>` | `raw` | `oui` | 81,8 % | Liste des hashtags de la vidéo | Vide 18,2 % ; moyenne 5,1 ; médiane 4 ; max 154 (spam) ; 6 891 uniques |
| `media_type` | `string` | `raw` | `oui` | 100,0 % | Type de média : video (97,4 %), duet_or_stitch, photo_carousel | Feature catégorielle |
| `duration_ms` | `int64` | `raw` | `oui` | 98,6 % | Durée de la vidéo en millisecondes | 0 = manquant (36 lignes, 1,4 %) ; médiane 23,9 s (hors zéros) ; p99 277,1 s |
| `sound_id` | `string` | `raw` | `plus_tard` | 99,8 % | Identifiant du son/musique utilisé | 1 988 valeurs uniques ; clé pour l'analyse des tendances musicales |
| `sound_is_original` | `bool` | `raw` | `oui` | 100,0 % | Son original (créé par le créateur) | 31,5 % vrai ; feature binaire simple |
| `has_captions` | `bool` | `raw` | `oui` | 100,0 % | Sous-titres présents sur la vidéo | 18,0 % vrai ; feature binaire simple |
| `view_count` | `int64` | `raw` | `oui` | 100,0 % | Nombre de vues cumulées au moment du snapshot | Cible/descriptif ; min 15,4 M ; médiane 72,1 M ; 3 lignes plafonnées à 2 147 483 597 |
| `like_count` | `int64` | `raw` | `non` | 100,0 % | Nombre de likes cumulés | Contemporain des vues → FUITE si utilisé pour prédire les vues |
| `engagement_rate_pct` | `float64` | `derived` | `plus_tard` | 100,0 % | Taux d'engagement en % = (likes + commentaires + partages + favoris) / vues × 100 | Vérifié : écart max 0,0 ; INCLUT les favoris (différent de la formule du carnet) ; moyenne 8,83 % |
| `views_to_followers_ratio` | `float64` | `derived` | `plus_tard` | 14,2 % | Vues / abonnés = view_count / author_followers | Vérifié ; 0 quand abonnés manquants ; valide sur 355 lignes |
| `views_per_hour` | `float64` | `derived` | `plus_tard` | 36,3 % | Vues par heure = view_count / age_hours | 0 quand age_hours = 0 ; valide sur 908 lignes |
| `rank` | `int64` | `derived` | `non` | 100,0 % | Rang global de la vidéo (1 = plus de vues), dérivé du tri par vues décroissantes | FUITE : dérivé de view_count ; ne jamais utiliser comme feature |
| `country_rank` | `int64` | `derived` | `non` | 100,0 % | Rang de la vidéo par vues au sein de sa région (region) | FUITE : dérivé de view_count ; ne jamais utiliser comme feature |
| `watch_completion_prob` | `float64` | `quarantaine` | `non` | 80,7 % | Probabilité de visionnage complet fournie par la source | 112 valeurs > 1 (max 1,25) et 483 zéros → sémantique non documentée ; ne pas utiliser |
| `expected_watch_time_ms` | `float64` | `quarantaine` | `non` | 80,7 % | Temps de visionnage attendu (ms) fourni par la source | 0 pour 19,3 % ; toujours ≤ durée ; sémantique à confirmer |

### 4.3 Dictionnaire exhaustif par famille (234 colonnes)


#### Identification (`identification`) — 5 colonnes

Clés et rangs dérivés (⚠️ `rank` et `country_rank` = fuites).

| Colonne | Type | Statut | MVP | % renseigné | Définition | Note qualité |
|---|---|---|---|---|---|---|
| `rank` | `int64` | `derived` | `non` | 100,0 % | Rang global de la vidéo (1 = plus de vues), dérivé du tri par vues décroissantes | FUITE : dérivé de view_count ; ne jamais utiliser comme feature |
| `country_rank` | `int64` | `derived` | `non` | 100,0 % | Rang de la vidéo par vues au sein de sa région (region) | FUITE : dérivé de view_count ; ne jamais utiliser comme feature |
| `video_id` | `string` | `id` | `oui` | 100,0 % | Identifiant unique de la vidéo (égal à aweme_id sur 2 500/2 500 lignes) | Clé primaire |
| `aweme_id` | `string` | `id` | `non` | 100,0 % | Identifiant vidéo interne TikTok (doublon exact de video_id) | Alias |
| `group_id` | `string` | `id` | `non` | 59,0 % | Identifiant de groupe de vidéos liées | Vide pour 41 % des lignes |

#### Temporel (`temporel`) — 5 colonnes

Publication, capture, âge de la vidéo et vitesse.

| Colonne | Type | Statut | MVP | % renseigné | Définition | Note qualité |
|---|---|---|---|---|---|---|
| `snapshot_at` | `string` | `meta` | `oui` | 100,0 % | Horodatage UTC de la capture (ISO 8601) | Traçabilité ; 1 274 horodatages, 17 jours (22/11→13/12/2026) |
| `created_unix` | `int64` | `raw` | `oui` | 100,0 % | Date/heure de publication de la vidéo (epoch Unix, secondes, UTC) | Toujours renseigné ; à préférer à created_at |
| `created_at` | `string` | `raw` | `non` | 100,0 % | Date/heure de publication (ISO 8601) | 2 formats coexistent ('Z' pour 908 lignes, '+00:00' pour 1 592) ; parser en format mixte |
| `age_hours` | `float64` | `derived` | `oui` | 36,3 % | Âge de la vidéo au moment du snapshot, en heures = (snapshot_at − created_unix)/3600 | 0 = non calculé : 908/2 500 lignes valides (36,3 %) ; recalcul exact |
| `views_per_hour` | `float64` | `derived` | `plus_tard` | 36,3 % | Vues par heure = view_count / age_hours | 0 quand age_hours = 0 ; valide sur 908 lignes |

#### Collecte & contexte (`collecte`) — 8 colonnes

Traçabilité de la collecte, région, langue.

| Colonne | Type | Statut | MVP | % renseigné | Définition | Note qualité |
|---|---|---|---|---|---|---|
| `region` | `string` | `meta` | `oui` | 100,0 % | Pays/région du flux dans lequel la vidéo a été vue (110 valeurs ; US 37,3 %) | Variable de contexte / strate |
| `crawl_region` | `string` | `meta` | `non` | 100,0 % | Région depuis laquelle la collecte a été effectuée | Égale à region dans 68,3 % des cas |
| `language` | `string` | `raw` | `oui` | 91,2 % | Langue détectée de la vidéo (code ISO ; 'un' = inconnu, '' = vide) | en 50,8 %, un 20,4 %, vide 8,8 % |
| `title_language` | `string` | `meta` | `non` | 88,9 % | Langue du titre | Quasi constant ('un' à 88,6 %) |
| `sticker_language` | `string` | `meta` | `non` | 90,8 % | Langue des stickers | 'un' à 72,8 % |
| `is_caption_translatable` | `bool` | `raw` | `non` | 100,0 % | La légende est-elle traduisible (booléen) | 69,2 % vrai |
| `_route` | `string` | `meta` | `oui` | 100,0 % | Route/endpoint de collecte ayant produit la ligne (13 valeurs) | CRUCIAL qualité : explique les zéros (age_hours, author_followers) ; à conserver pour le filtrage |
| `raw_field_count` | `int64` | `meta` | `plus_tard` | 98,8 % | Nombre de champs bruts reçus pour la vidéo (0–163) | Proxy de complétude de la réponse source |

#### Auteur / créateur (`auteur`) — 20 colonnes

Profil du créateur ; de nombreux compteurs sont à `0` = manquant.

| Colonne | Type | Statut | MVP | % renseigné | Définition | Note qualité |
|---|---|---|---|---|---|---|
| `author_id` | `string` | `id` | `oui` | 98,6 % | Identifiant numérique du créateur | Vide pour 34 lignes ; 2 016 auteurs identifiés |
| `author_sec_id` | `string` | `id` | `non` | 98,6 % | Identifiant secondaire (sec_uid) du créateur | Vide pour 34 lignes ; même cardinalité que author_id |
| `author_username` | `string` | `raw` | `oui` | 99,9 % | Pseudonyme TikTok du créateur | Clé lisible ; 2 041 valeurs uniques |
| `author_display_name` | `string` | `raw` | `non` | 98,6 % | Nom affiché du créateur | Complément descriptif |
| `author_bio` | `string` | `raw` | `non` | 48,2 % | Biographie du créateur | Vide 51,8 % |
| `author_region` | `string` | `raw` | `plus_tard` | 47,2 % | Pays déclaré du créateur | Vide 52,8 % |
| `author_language` | `string` | `raw` | `non` | 54,4 % | Langue du créateur | Vide 45,6 % |
| `author_followers` | `int64` | `raw` | `oui` | 14,2 % | Nombre d'abonnés du créateur au moment du snapshot | 0 = MANQUANT : 355/2 500 lignes valides (14,2 %), 197 auteurs ; ne jamais traiter 0 comme un vrai zéro |
| `author_following_count` | `int64` | `raw` | `non` | 12,0 % | Nombre de comptes suivis par le créateur | 0 = manquant (88,0 %) |
| `author_total_likes` | `int64` | `raw` | `plus_tard` | 8,6 % | Total des likes reçus par le créateur | 0 = manquant (91,4 %) |
| `author_post_count` | `int64` | `raw` | `plus_tard` | 8,6 % | Nombre total de publications du créateur | 0 = manquant (91,4 %) |
| `author_verified` | `bool` | `raw` | `oui` | 100,0 % | Compte vérifié (badge) | 62,0 % de vrai ; disponible même quand les compteurs sont à 0 |
| `author_custom_verify` | `string` | `raw` | `non` | 15,4 % | Libellé de vérification personnalisée | Vide 84,6 % |
| `author_enterprise_verify` | `string` | `raw` | `non` | 2,2 % | Vérification entreprise | Vide 97,8 % |
| `author_instagram_id` | `string` | `raw` | `non` | 15,4 % | Identifiant Instagram lié | Vide 84,6 % |
| `author_youtube_channel_id` | `string` | `raw` | `non` | 13,8 % | Identifiant YouTube lié | Vide 86,2 % |
| `author_twitter_name` | `string` | `raw` | `non` | 0,6 % | Compte Twitter/X lié | Vide 99,4 % |
| `author_handle_modified_unix` | `int64` | `raw` | `non` | 40,7 % | Date de dernière modification du pseudo (epoch) | 0 = manquant (59,3 %) |
| `author_can_reply_with_video` | `bool` | `raw` | `non` | 100,0 % | Le créateur autorise les réponses en vidéo | 41 % vrai |
| `author_live_room_id` | `string` | `raw` | `non` | 0,1 % | Identifiant du live en cours | Vide 99,9 % |

#### Contenu texte (`contenu_texte`) — 11 colonnes

Légende, accroche, mentions, stickers.

| Colonne | Type | Statut | MVP | % renseigné | Définition | Note qualité |
|---|---|---|---|---|---|---|
| `caption` | `string` | `raw` | `oui` | 94,6 % | Légende/description de la vidéo | Vide 5,4 % ; longueur médiane 75 caractères (toutes lignes), 80 hors vides ; multilingue |
| `opening_hook_text` | `string` | `raw` | `non` | 94,6 % | Texte d'accroche | Identique à caption dans 99,8 % des cas → doublon |
| `search_caption` | `string` | `raw` | `non` | 0,5 % | Légende utilisée pour la recherche | Vide 99,5 % |
| `suggest_search_words` | `list<string>` | `raw` | `non` | 32,4 % | Mots-clés de recherche suggérés (liste) | Liste |
| `quick_reply_emojis` | `list<string>` | `raw` | `non` | 54,6 % | Emojis de réponse rapide (liste) | Liste |
| `mentions` | `list<string>` | `raw` | `plus_tard` | 16,6 % | Pseudos mentionnés dans la vidéo (liste) | À explorer (réseau de mentions) |
| `mentioned_user_ids` | `list<string>` | `raw` | `non` | 14,4 % | IDs des utilisateurs mentionnés (liste) | Liste |
| `tagged_user_ids` | `list<string>` | `raw` | `non` | 0,7 % | IDs des utilisateurs tagués (liste) | Liste |
| `sticker_count` | `int64` | `raw` | `non` | 21,4 % | Nombre de stickers | 78,6 % = 0 |
| `sticker_texts` | `list<string>` | `raw` | `non` | 19,6 % | Textes des stickers (liste) | Liste |
| `has_tako_ai_prompt` | `bool` | `drop` | `non` | 100,0 % | Prompt IA Tako présent | 98 % faux |

#### Hashtags (`hashtags`) — 2 colonnes

Liste et identifiants des hashtags.

| Colonne | Type | Statut | MVP | % renseigné | Définition | Note qualité |
|---|---|---|---|---|---|---|
| `hashtags` | `list<string>` | `raw` | `oui` | 81,8 % | Liste des hashtags de la vidéo | Vide 18,2 % ; moyenne 5,1 ; médiane 4 ; max 154 (spam) ; 6 891 uniques |
| `hashtag_ids` | `list<string>` | `raw` | `non` | 75,2 % | IDs internes des hashtags (liste) | Vide 24,8 % ; à réserver à une future table de dimension |

#### Type de contenu (`type_contenu`) — 19 colonnes

Nature éditoriale et codes internes de distribution.

| Colonne | Type | Statut | MVP | % renseigné | Définition | Note qualité |
|---|---|---|---|---|---|---|
| `media_type` | `string` | `raw` | `oui` | 100,0 % | Type de média : video (97,4 %), duet_or_stitch, photo_carousel | Feature catégorielle |
| `aweme_type` | `int64` | `raw` | `non` | 2,8 % | Code interne du type de contenu (0 = vidéo standard) | 0 pour 97,2 % ; redondant avec media_type |
| `content_type` | `string` | `raw` | `plus_tard` | 64,9 % | Type de contenu éditorial (video, multi_photo, autocut, sound_sync, live) | Vide 35,1 % ; 6 valeurs |
| `shoot_tab_name` | `string` | `raw` | `plus_tard` | 64,6 % | Onglet de création utilisé (photo, video_15, video_60, video_600, upload…) | Vide 35,4 % |
| `item_distribute_source` | `string` | `drop` | `non` | 1,5 % | Source de distribution | 98,5 % vide |
| `content_level` | `int64` | `drop` | `non` | 91,1 % | Niveau de contenu interne (code) | Codes internes non documentés |
| `content_original_type` | `int64` | `drop` | `non` | 100,0 % | Type d'originalité du contenu (code) | Codes internes non documentés |
| `distribute_type` | `int64` | `drop` | `non` | 100,0 % | Type de distribution (code) | Codes internes non documentés |
| `is_nff_or_nr` | `bool` | `drop` | `non` | 100,0 % | Flag interne 'non recommandable' | 95,6 % faux |
| `is_top_pinned` | `bool` | `raw` | `non` | 100,0 % | Vidéo épinglée en tête de profil | 3,4 % vrai |
| `has_hq_boost_info` | `bool` | `drop` | `non` | 100,0 % | Boost haute qualité actif | 54,6 % vrai ; sans intérêt métier |
| `playlist_mix_id` | `string` | `drop` | `non` | 15,3 % | Identifiant de playlist/mix | Vide 84,7 % |
| `playlist_name` | `string` | `drop` | `non` | 15,3 % | Nom de la playlist/mix | Vide 84,7 % |
| `playlist_index` | `int64` | `drop` | `non` | 11,2 % | Position dans la playlist | 88,8 % = 0 |
| `playlist_total` | `int64` | `drop` | `non` | 14,6 % | Taille totale de la playlist | 85,4 % = 0 |
| `follow_up_publish_from_id` | `string` | `drop` | `non` | 15,8 % | Publication précédente d'une série | Vide 84,2 % |
| `follow_up_first_item_id` | `string` | `drop` | `non` | 1,4 % | Premier épisode de la série | Vide 98,6 % |
| `video_reply_comment_id` | `string` | `drop` | `non` | 0,8 % | Commentaire auquel la vidéo répond | Vide 99,2 % |
| `video_reply_aweme_id` | `string` | `drop` | `non` | 0,8 % | Vidéo à laquelle la vidéo répond | Vide 99,2 % |

#### Format vidéo (`format_video`) — 15 colonnes

Durée, résolution, ratio, codecs.

| Colonne | Type | Statut | MVP | % renseigné | Définition | Note qualité |
|---|---|---|---|---|---|---|
| `duration_ms` | `int64` | `raw` | `oui` | 98,6 % | Durée de la vidéo en millisecondes | 0 = manquant (36 lignes, 1,4 %) ; médiane 23,9 s (hors zéros) ; p99 277,1 s |
| `width` | `int64` | `raw` | `non` | 97,3 % | Largeur de la vidéo en pixels | 1080 px dans 48,3 % |
| `height` | `int64` | `raw` | `non` | 97,3 % | Hauteur de la vidéo en pixels | 1920 px dans 46,6 % |
| `aspect_ratio` | `float64` | `raw` | `plus_tard` | 97,3 % | Ratio largeur/hauteur | 0,5625 (9:16) dans 86,7 % |
| `resolution_tier` | `string` | `drop` | `non` | 97,5 % | Palier de résolution | 540p 85,9 % |
| `is_bytevc1_hevc` | `bool` | `drop` | `non` | 100,0 % | Codec HEVC utilisé | Technique |
| `is_long_video` | `bool` | `raw` | `plus_tard` | 100,0 % | Vidéo longue (> 60 s) | 10,2 % vrai |
| `bitrate_variants` | `int64` | `drop` | `non` | 53,8 % | Nombre de variantes de débit | Technique |
| `max_bitrate_bps` | `int64` | `drop` | `non` | 89,8 % | Débit maximal (bps) | Technique |
| `min_bitrate_bps` | `int64` | `drop` | `non` | 53,8 % | Débit minimal (bps) | Technique |
| `audio_bitrate_bps` | `int64` | `drop` | `non` | 53,3 % | Débit audio (bps) | Technique |
| `max_fps` | `int64` | `drop` | `non` | 53,8 % | Images par seconde maximum | 46,2 % = 0 ; technique |
| `codecs` | `list<string>` | `drop` | `non` | 88,0 % | Liste des codecs | Technique |
| `is_slideshow` | `bool` | `raw` | `non` | 100,0 % | Diaporama/carrousel photo | 1,1 % vrai |
| `carousel_slide_count` | `int64` | `raw` | `non` | 1,1 % | Nombre de diapositives du carrousel | 98,9 % = 0 |

#### Audio / son (`audio_son`) — 21 colonnes

Musique ou son original utilisé.

| Colonne | Type | Statut | MVP | % renseigné | Définition | Note qualité |
|---|---|---|---|---|---|---|
| `sound_id` | `string` | `raw` | `plus_tard` | 99,8 % | Identifiant du son/musique utilisé | 1 988 valeurs uniques ; clé pour l'analyse des tendances musicales |
| `sound_mid` | `string` | `drop` | `non` | 54,6 % | Identifiant musical alternatif | Vide 45,4 % |
| `sound_ugid` | `string` | `drop` | `non` | 48,6 % | Identifiant interne du son | Vide 51,4 % |
| `sound_title` | `string` | `raw` | `plus_tard` | 97,9 % | Titre du son | 1 802 valeurs uniques |
| `sound_author` | `string` | `raw` | `plus_tard` | 97,5 % | Auteur du son | 1 719 valeurs uniques |
| `sound_album` | `string` | `drop` | `non` | 19,6 % | Album du son | Vide 80,4 % |
| `sound_owner_user_id` | `string` | `drop` | `non` | 30,9 % | ID du propriétaire du son | Vide 69,1 % |
| `sound_owner_username` | `string` | `drop` | `non` | 31,0 % | Pseudo du propriétaire du son | Vide 69,0 % |
| `sound_duration_sec` | `int64` | `raw` | `non` | 96,8 % | Durée du son en secondes | 22,3 % = 0 |
| `sound_audition_duration_sec` | `int64` | `drop` | `non` | 52,4 % | Durée d'audition du son | 47,6 % = 0 |
| `sound_shoot_duration_sec` | `int64` | `drop` | `non` | 52,4 % | Durée de tournage du son | 47,6 % = 0 |
| `sound_is_original` | `bool` | `raw` | `oui` | 100,0 % | Son original (créé par le créateur) | 31,5 % vrai ; feature binaire simple |
| `sound_is_pgc` | `bool` | `drop` | `non` | 100,0 % | Son professionnel (PGC) | 23,2 % vrai |
| `sound_is_commerce` | `bool` | `drop` | `non` | 100,0 % | Son commercial | 55,6 % vrai |
| `sound_has_commerce_right` | `bool` | `drop` | `non` | 100,0 % | Droits commerciaux sur le son | 63,6 % vrai |
| `sound_commercial_right_type` | `int64` | `drop` | `non` | 54,6 % | Type de droit commercial du son | Code interne |
| `sound_apple_music_id` | `string` | `drop` | `non` | 4,2 % | Identifiant Apple Music | Vide 95,8 % |
| `music_selected_from` | `string` | `raw` | `non` | 87,6 % | Origine de la sélection musicale (original, favorites, discover…) | 44 valeurs |
| `used_full_song` | `bool` | `drop` | `non` | 100,0 % | Chanson utilisée en entier | 100 % faux |
| `music_begin_ms` | `int64` | `drop` | `non` | 7,8 % | Début de l'extrait musical (ms) | 92,2 % = 0 |
| `music_end_ms` | `int64` | `drop` | `non` | 78,3 % | Fin de l'extrait musical (ms) | 21,7 % = 0 |

#### Audio technique (`audio_technique`) — 5 colonnes

Mesures de loudness / volumes (techniques).

| Colonne | Type | Statut | MVP | % renseigné | Définition | Note qualité |
|---|---|---|---|---|---|---|
| `loudness_lufs` | `float64` | `drop` | `non` | 88,2 % | Loudness audio en LUFS | 0 = manquant (11,8 %) ; technique |
| `peak_amplitude` | `float64` | `drop` | `non` | 53,4 % | Amplitude de crête | 46,6 % = 0 ; technique |
| `mean_volume_db` | `float64` | `drop` | `non` | 1,5 % | Volume moyen en dB | 98,5 % = 0 ; technique |
| `origin_volume` | `float64` | `drop` | `non` | 47,9 % | Volume de la piste originale | 52,1 % = 0 ; technique |
| `music_volume` | `float64` | `drop` | `non` | 49,6 % | Volume de la musique | 50,4 % = 0 ; technique |

#### Engagement & performance (`engagement`) — 14 colonnes

Compteurs cumulés, ratios dérivés, 2 colonnes en quarantaine.

| Colonne | Type | Statut | MVP | % renseigné | Définition | Note qualité |
|---|---|---|---|---|---|---|
| `view_count` | `int64` | `raw` | `oui` | 100,0 % | Nombre de vues cumulées au moment du snapshot | Cible/descriptif ; min 15,4 M ; médiane 72,1 M ; 3 lignes plafonnées à 2 147 483 597 |
| `like_count` | `int64` | `raw` | `non` | 100,0 % | Nombre de likes cumulés | Contemporain des vues → FUITE si utilisé pour prédire les vues |
| `comment_count` | `int64` | `raw` | `non` | 99,8 % | Nombre de commentaires cumulés | 0 pour 4 lignes |
| `share_count` | `int64` | `raw` | `non` | 100,0 % | Nombre de partages cumulés | 0 pour 1 ligne |
| `save_count` | `int64` | `raw` | `non` | 99,8 % | Nombre de favoris/enregistrements | 0 pour 5 lignes |
| `download_count` | `int64` | `raw` | `non` | 90,8 % | Nombre de téléchargements | 0 pour 9,2 % des lignes |
| `repost_count` | `int64` | `drop` | `non` | 0,1 % | Nombre de reposts | 0 pour 99,9 % des lignes → inexploitable |
| `whatsapp_share_count` | `int64` | `raw` | `non` | 90,7 % | Partages WhatsApp | 0 pour 9,3 % |
| `engagement_rate_pct` | `float64` | `derived` | `plus_tard` | 100,0 % | Taux d'engagement en % = (likes + commentaires + partages + favoris) / vues × 100 | Vérifié : écart max 0,0 ; INCLUT les favoris (différent de la formule du carnet) ; moyenne 8,83 % |
| `saves_per_1k_views` | `float64` | `derived` | `non` | 99,7 % | Favoris pour 1 000 vues = save_count / view_count × 1000 | Vérifié ; descriptif |
| `shares_per_1k_views` | `float64` | `derived` | `non` | 100,0 % | Partages pour 1 000 vues = share_count / view_count × 1000 | Vérifié ; descriptif |
| `views_to_followers_ratio` | `float64` | `derived` | `plus_tard` | 14,2 % | Vues / abonnés = view_count / author_followers | Vérifié ; 0 quand abonnés manquants ; valide sur 355 lignes |
| `watch_completion_prob` | `float64` | `quarantaine` | `non` | 80,7 % | Probabilité de visionnage complet fournie par la source | 112 valeurs > 1 (max 1,25) et 483 zéros → sémantique non documentée ; ne pas utiliser |
| `expected_watch_time_ms` | `float64` | `quarantaine` | `non` | 80,7 % | Temps de visionnage attendu (ms) fourni par la source | 0 pour 19,3 % ; toujours ≤ durée ; sémantique à confirmer |

#### Publicité / e-commerce (`publicite_ecommerce`) — 12 colonnes

Signaux publicitaires et produits liés.

| Colonne | Type | Statut | MVP | % renseigné | Définition | Note qualité |
|---|---|---|---|---|---|---|
| `is_ad` | `bool` | `raw` | `non` | 100,0 % | Vidéo publicitaire | 2 lignes vraies |
| `has_ever_advertised` | `bool` | `drop` | `non` | 100,0 % | A déjà été diffusée en publicité | 0 vrai |
| `branded_content_type` | `int64` | `drop` | `non` | 3,8 % | Type de contenu de marque (code) | 96,2 % = 0 |
| `is_spark_ads_promotable` | `bool` | `drop` | `non` | 100,0 % | Éligible aux Spark Ads | 89,7 % faux |
| `with_promotional_music` | `bool` | `drop` | `non` | 100,0 % | Musique promotionnelle | 3 vrais |
| `is_shop_video` | `bool` | `raw` | `non` | 100,0 % | Vidéo shoppable (produit lié) | 5 vrais |
| `ec_product_count` | `int64` | `drop` | `non` | 0,1 % | Nombre de produits liés | 0 sauf 5 lignes |
| `ec_seller_ids` | `list<string>` | `drop` | `non` | 0,0 % | IDs vendeurs liés (liste) | Liste quasi vide |
| `first_product_id` | `string` | `drop` | `non` | 0,1 % | Premier produit lié | Quasi vide |
| `shop_product_ids` | `list<string>` | `drop` | `non` | 0,1 % | IDs produits liés (liste) | Liste quasi vide |
| `anchored_product_titles` | `list<string>` | `drop` | `non` | 0,1 % | Titres des produits ancrés (liste) | Liste quasi vide |
| `anchor_types` | `list<string>` | `drop` | `non` | 8,3 % | Types d'ancrage (liste) | Liste quasi vide |

#### IA / création / sous-titres (`ia_creation`) — 26 colonnes

Signaux AIGC, outils de montage, sous-titres.

| Colonne | Type | Statut | MVP | % renseigné | Définition | Note qualité |
|---|---|---|---|---|---|---|
| `aigc_disclosure` | `string` | `raw` | `non` | 100,0 % | Mention de contenu généré par IA (none/…) | 97,9 % 'none' |
| `created_by_ai_flag` | `bool` | `raw` | `non` | 100,0 % | Contenu créé par IA | 43 vrais (1,7 %) |
| `aigc_self_label_type` | `int64` | `drop` | `non` | 1,3 % | Type d'auto-label AIGC | 98,7 % = 0 |
| `moderation_aigc_label_type` | `int64` | `drop` | `non` | 0,6 % | Label AIGC de modération | 99,4 % = 0 |
| `c2pa_manifest_present` | `bool` | `drop` | `non` | 100,0 % | Manifeste C2PA présent | 1 % vrai |
| `c2pa_aigc_source` | `string` | `drop` | `non` | 1,0 % | Source AIGC C2PA | 99 % vide |
| `c2pa_first_tool_source` | `string` | `drop` | `non` | 0,2 % | Premier outil C2PA | 99,8 % vide |
| `c2pa_is_tiktok_capture` | `bool` | `drop` | `non` | 100,0 % | Capture TikTok C2PA | 0 vrai |
| `c2pa_total_sources` | `int64` | `drop` | `non` | 0,1 % | Nombre de sources C2PA | 0 dans 99,9 % |
| `allow_ai_remix` | `bool` | `drop` | `non` | 100,0 % | Autorise le remix IA | 88,9 % vrai |
| `is_capcut` | `bool` | `raw` | `non` | 100,0 % | Monté avec CapCut | 2,9 % vrai |
| `capcut_template_id` | `string` | `drop` | `non` | 2,9 % | Identifiant du template CapCut | 97,1 % vide |
| `capcut_template_clips` | `int64` | `drop` | `non` | 2,9 % | Nombre de clips du template CapCut | 97,1 % = 0 |
| `capcut_template_duration_ms` | `int64` | `drop` | `non` | 2,9 % | Durée du template CapCut (ms) | 97,1 % = 0 |
| `template_used_functions` | `string` | `drop` | `non` | 2,3 % | Fonctions du template utilisées | 97,7 % vide |
| `creation_used_functions` | `list<string>` | `drop` | `non` | 59,8 % | Fonctions de création utilisées (liste) | Liste |
| `effect_ids` | `list<string>` | `drop` | `non` | 2,2 % | IDs des effets utilisés (liste) | Liste |
| `effect_names` | `list<string>` | `drop` | `non` | 2,2 % | Noms des effets utilisés (liste) | Liste |
| `uses_green_screen` | `bool` | `drop` | `non` | 100,0 % | Fond vert utilisé | 0,5 % vrai |
| `tts_voice_ids` | `list<string>` | `drop` | `non` | 0,7 % | IDs des voix de synthèse (liste) | Liste |
| `voice_filter_ids` | `list<string>` | `drop` | `non` | 0,1 % | IDs des filtres de voix (liste) | Liste |
| `voice_filter_count` | `int64` | `drop` | `non` | 0,1 % | Nombre de filtres de voix | 99,9 % = 0 |
| `has_captions` | `bool` | `raw` | `oui` | 100,0 % | Sous-titres présents sur la vidéo | 18,0 % vrai ; feature binaire simple |
| `caption_track_count` | `int64` | `drop` | `non` | 18,0 % | Nombre de pistes de sous-titres | 82 % = 0 |
| `caption_languages` | `list<string>` | `drop` | `non` | 18,0 % | Langues des sous-titres (liste) | Liste |
| `has_original_audio_asr` | `bool` | `drop` | `non` | 100,0 % | Transcription audio originale disponible | 9,3 % vrai |

#### Médias & URLs (`medias_urls`) — 38 colonnes

URLs et identifiants techniques des médias.

| Colonne | Type | Statut | MVP | % renseigné | Définition | Note qualité |
|---|---|---|---|---|---|---|
| `video_url` | `string` | `raw` | `non` | 100,0 % | URL publique de la vidéo (à conserver pour référence) | Utile pour retrouver la vidéo, pas pour le modèle |
| `share_url` | `string` | `drop` | `non` | 54,6 % | URL de partage | Vide 45,4 % ; URL sans valeur modèle |
| `share_title` | `string` | `drop` | `non` | 52,7 % | Titre de partage | Vide 47,3 % |
| `share_description` | `string` | `drop` | `non` | 54,6 % | Description de partage | Vide 45,4 % |
| `cover_url` | `string` | `drop` | `non` | 98,5 % | URL de la couverture | URL technique |
| `origin_cover_url` | `string` | `drop` | `non` | 61,1 % | URL de la couverture d'origine | URL technique |
| `dynamic_cover_url` | `string` | `drop` | `non` | 60,2 % | URL de la couverture animée | URL technique |
| `animated_cover_url` | `string` | `drop` | `non` | 53,5 % | URL de la couverture animée | URL technique |
| `ai_dynamic_cover_url` | `string` | `drop` | `non` | 54,5 % | URL de la couverture animée IA | URL technique |
| `cover_uri` | `string` | `drop` | `non` | 97,4 % | URI interne de la couverture | Technique |
| `cover_rgb` | `string` | `drop` | `non` | 10,4 % | Couleur dominante de la couverture | 89,6 % même valeur ; technique |
| `has_custom_cover` | `bool` | `drop` | `non` | 100,0 % | Couverture personnalisée (booléen) | 56,4 % vrai |
| `tns_thumbnail_label` | `string` | `drop` | `non` | 0,4 % | Libellé interne de miniature | 99,6 % vide |
| `stream_url` | `string` | `drop` | `non` | 98,6 % | URL du flux vidéo | URL technique |
| `play_h264_url` | `string` | `drop` | `non` | 87,2 % | URL du flux H.264 | URL technique |
| `download_url` | `string` | `drop` | `non` | 43,4 % | URL de téléchargement | URL technique |
| `no_watermark_url` | `string` | `drop` | `non` | 79,7 % | URL sans filigrane | URL technique |
| `video_uri` | `string` | `drop` | `non` | 97,5 % | URI interne de la vidéo | Technique |
| `video_file_hash` | `string` | `drop` | `non` | 89,8 % | Hash du fichier vidéo | Technique |
| `video_data_size` | `int64` | `drop` | `non` | 89,8 % | Taille du fichier vidéo (octets) | 0 = manquant (10,2 %) ; technique |
| `has_watermark` | `bool` | `drop` | `non` | 100,0 % | La vidéo porte-t-elle un filigrane | 67,5 % vrai |
| `author_avatar_url` | `string` | `drop` | `non` | 61,2 % | URL de l'avatar du créateur | URL technique |
| `author_avatar_larger_url` | `string` | `drop` | `non` | 61,2 % | URL du grand avatar du créateur | URL technique |
| `author_avatar_300_url` | `string` | `drop` | `non` | 53,7 % | URL avatar 300 px | URL technique |
| `author_avatar_168_url` | `string` | `drop` | `non` | 53,7 % | URL avatar 168 px | URL technique |
| `author_avatar_medium_url` | `string` | `drop` | `non` | 54,6 % | URL avatar moyen | URL technique |
| `author_avatar_thumb_url` | `string` | `drop` | `non` | 61,2 % | URL vignette avatar | URL technique |
| `author_avatar_uri` | `string` | `drop` | `non` | 61,2 % | URI interne de l'avatar | Technique |
| `author_avatar_storage_idc` | `string` | `drop` | `non` | 60,7 % | Datacenter de stockage de l'avatar | Technique |
| `author_video_icon_url` | `string` | `drop` | `non` | 0,5 % | URL de l'icône vidéo du créateur | Technique |
| `slideshow_urls` | `list<string>` | `drop` | `non` | 0,8 % | URLs des images du carrousel | URL technique |
| `slideshow_image_uris` | `list<string>` | `drop` | `non` | 1,1 % | URIs des images du carrousel | Technique |
| `caption_urls` | `list<string>` | `drop` | `non` | 10,5 % | URLs des fichiers de sous-titres | URL technique |
| `sound_play_url` | `string` | `drop` | `non` | 50,7 % | URL d'écoute du son | URL technique |
| `sound_cover_large_url` | `string` | `drop` | `non` | 59,8 % | URL de la pochette du son (grande) | URL technique |
| `sound_cover_medium_url` | `string` | `drop` | `non` | 59,8 % | URL de la pochette du son (moyenne) | URL technique |
| `sound_cover_thumb_url` | `string` | `drop` | `non` | 60,7 % | URL de la pochette du son (vignette) | URL technique |
| `sound_beat_map_url` | `string` | `drop` | `non` | 51,0 % | URL de la beat map du son | URL technique |

#### POI (lieux) (`poi`) — 14 colonnes

Lieu géographique rattaché (vide à 96,4 %).

| Colonne | Type | Statut | MVP | % renseigné | Définition | Note qualité |
|---|---|---|---|---|---|---|
| `poi_id` | `string` | `drop` | `non` | 3,6 % | Identifiant du lieu (POI) | Vide 96,4 % ; hors périmètre MVP |
| `poi_name` | `string` | `drop` | `non` | 3,6 % | Nom du lieu (POI) | Vide 96,4 % |
| `poi_category` | `string` | `drop` | `non` | 3,6 % | Catégorie du lieu (POI) | Vide 96,4 % |
| `poi_type_level` | `string` | `drop` | `non` | 3,6 % | Type/niveau du lieu (POI) | Vide 96,4 % |
| `poi_city` | `string` | `drop` | `non` | 1,6 % | Ville du lieu (POI) | Vide 96,4 % |
| `poi_city_code` | `string` | `drop` | `non` | 3,6 % | Code ville du lieu (POI) | Vide 96,4 % |
| `poi_country_code` | `string` | `drop` | `non` | 3,6 % | Code pays du lieu (POI) | Vide 96,4 % |
| `poi_address` | `string` | `drop` | `non` | 3,6 % | Adresse du lieu (POI) | Vide 96,4 % |
| `poi_geohash` | `string` | `drop` | `non` | 3,4 % | Geohash du lieu (POI) | Vide 96,4 % |
| `poi_geoname_id` | `string` | `drop` | `non` | 3,6 % | Identifiant GeoNames du lieu (POI) | Vide 96,4 % |
| `poi_lat` | `float64` | `drop` | `non` | 3,6 % | Latitude du lieu (POI) | Vide 96,4 % ; 0 = manquant |
| `poi_lng` | `float64` | `drop` | `non` | 3,6 % | Longitude du lieu (POI) | Vide 96,4 % ; 0 = manquant |
| `poi_saved_count` | `int64` | `drop` | `non` | 0,8 % | Nombre d'enregistrements du lieu (POI) | 99,2 % = 0 |
| `poi_total_video_count` | `int64` | `drop` | `non` | 3,6 % | Nombre total de vidéos du lieu (POI) | Vide 96,4 % |

#### Options d'interaction & modération (`options_interaction`) — 19 colonnes

Autorisations d'interaction et drapeaux de risque (quasi constants).

| Colonne | Type | Statut | MVP | % renseigné | Définition | Note qualité |
|---|---|---|---|---|---|---|
| `allow_comment` | `bool` | `drop` | `non` | 100,0 % | Commentaires autorisés | 90,9 % vrai ; quasi constant |
| `allow_share` | `bool` | `drop` | `non` | 100,0 % | Partage autorisé | 90,4 % vrai |
| `allow_download` | `bool` | `drop` | `non` | 100,0 % | Téléchargement autorisé | 56,6 % faux |
| `prevent_download` | `bool` | `drop` | `non` | 100,0 % | Téléchargement bloqué | 99,5 % faux |
| `allow_duet` | `bool` | `drop` | `non` | 100,0 % | Duet autorisé | 92,9 % vrai |
| `allow_stitch` | `bool` | `drop` | `non` | 100,0 % | Stitch autorisé | 92,3 % vrai |
| `allow_react` | `bool` | `drop` | `non` | 100,0 % | Réaction autorisée | 54,6 % vrai |
| `allow_add_to_story` | `bool` | `drop` | `non` | 100,0 % | Ajout en story autorisé | 51,2 % faux |
| `allow_repost` | `bool` | `drop` | `non` | 100,0 % | Repost autorisé | 54,5 % vrai |
| `allow_create_sticker` | `bool` | `drop` | `non` | 100,0 % | Création de sticker autorisée | 62,4 % faux |
| `allow_dynamic_wallpaper` | `bool` | `drop` | `non` | 100,0 % | Fond d'écran dynamique autorisé | 54,6 % vrai |
| `allow_music_reuse` | `bool` | `drop` | `non` | 100,0 % | Réutilisation de la musique autorisée | 54,6 % vrai |
| `show_progress_bar` | `bool` | `drop` | `non` | 100,0 % | Barre de progression affichée | 52,4 % vrai |
| `support_danmaku` | `bool` | `drop` | `non` | 100,0 % | Commentaires défilants (danmaku) supportés | 98,5 % faux |
| `has_danmaku` | `bool` | `drop` | `non` | 100,0 % | Commentaires défilants (danmaku) présents | 98,7 % faux |
| `risk_type` | `int64` | `drop` | `non` | 0,1 % | Type de risque modération (code) | 99,9 % = 0 |
| `risk_warn` | `bool` | `drop` | `non` | 100,0 % | Avertissement de risque modération | 99,9 % faux |
| `risk_sink` | `bool` | `drop` | `non` | 100,0 % | Signalement de risque modération | 100 % faux |
| `risk_content` | `string` | `drop` | `non` | 0,0 % | Contenu du risque modération | 100 % vide |

---

## 5. Table `videos_2020` — 50 124 lignes × 13 colonnes (après dédoublonnage)

- **Fichiers :** `sug_users_vids1.csv` (11 921 lignes), `sug_users_vids2.csv` (11 903), `sug_users_vids3.csv` (12 677), `sug_users_vids4.csv` (5 201), `top_users_vids.csv` (12 559) — même schéma de 13 colonnes.
- **Dédoublonnage :** 54 261 lignes brutes → 1 417 doublons exacts ; 4 137 `id` présents dans 2 fichiers, dont 1 573 avec des métriques identiques et 2 564 avec des métriques différentes (re-scrapes : écart ≤ 0,5 % pour 90 % des cas, > 10 % pour 80 vidéos). Règle retenue : **`drop_duplicates('id', keep='first')`** dans l'ordre 1 → 4 → top_users. ⚠️ Ces doublons ne sont **pas** un second snapshot daté exploitable.
- **Périmètre propre :** 50 124 vidéos uniques, 1 794 créateurs ; publications du 01/12/2015 au 08/11/2020 (98,6 % en 2020 ; octobre 2020 = 32,3 % ; 1–8 nov. 2020 = 17,3 %). Scrape unique peu après le 08/11/2020 01:54 UTC.
- **Lignes à exclure :** 4 vidéos avec `n_plays = 0`, dont 3 incohérentes (commentaires > 0 pour 0 vue, créateur `marioaguilar`) → **50 120 vidéos** pour le calcul des ratios.
- **Mapping créateurs :** `creator_identity_2020` (`sug_users_and_id.csv`) : 1 729 pseudos → ids ; couvre 1 705 des 1 794 créateurs (95,0 %).

| Colonne | Type | Statut | MVP | % renseigné | Définition | Note qualité |
|---|---|---|---|---|---|---|
| `id` | `int64` | `id` | `oui` | 100,0 % | Identifiant de la vidéo | Clé primaire (50 124 ids uniques après dédoublonnage) |
| `create_time` | `int64` | `raw` | `oui` | 100,0 % | Date de publication (epoch Unix, secondes, UTC) | 01/12/2015 → 08/11/2020 ; 98,6 % en 2020 |
| `user_name` | `string` | `id` | `oui` | 100,0 % | Pseudonyme du créateur | 1 794 créateurs ; jointure avec sug_users_and_id (95 %) |
| `hashtags` | `string` | `raw` | `oui` | 60,1 % | Liste de hashtags stockée en texte (ex. "['fyp', 'viral']") | Vide/[] 39,9 % ; à parser avec ast.literal_eval ; max 21 |
| `song` | `string` | `raw` | `plus_tard` | 99,9 % | Titre du son | 42 vides ; 60,6 % de variantes de 'original sound' à normaliser |
| `video_length` | `int64` | `raw` | `oui` | 100,0 % | Durée de la vidéo en secondes | 4 zéros ; médiane 15 s ; max 180 s |
| `n_likes` | `int64` | `raw` | `non` | 100,0 % | Likes cumulés au moment du scrape (~08/11/2020) | Médiane 73 200 ; contemporain des vues → fuite si prédit vues |
| `n_shares` | `int64` | `raw` | `non` | 97,1 % | Partages cumulés | 1 475 zéros |
| `n_comments` | `int64` | `raw` | `non` | 98,0 % | Commentaires cumulés | 1 013 zéros |
| `n_plays` | `int64` | `raw` | `oui` | 100,0 % | Vues cumulées au moment du scrape | Cible principale potentielle ; 4 zéros ; médiane 507 900 ; arrondis fréquents |
| `n_followers` | `int64` | `raw` | `oui` | 99,9 % | Abonnés du créateur au moment du scrape | Médiane 3,1 M ; 70 zéros ; constant par créateur (2 exceptions) |
| `n_total_likes` | `int64` | `raw` | `non` | 100,0 % | Total des likes cumulés du créateur | Snapshot unique |
| `n_total_vids` | `int64` | `raw` | `non` | 100,0 % | Nombre total de vidéos du créateur | Médiane 328 |

### 5.1 Table `creator_identity_2020` (mapping) — 1 729 lignes × 2 colonnes

| Colonne | Type | Statut | MVP | % renseigné | Définition | Note qualité |
|---|---|---|---|---|---|---|
| `username` | `string` | `id` | `oui` | 100,0 % | Pseudonyme du créateur | 1 729 pseudos uniques ; couvre 1 705 des 1 794 créateurs (95,0 %) |
| `id` | `int64` | `id` | `oui` | 100,0 % | Identifiant numérique du créateur | 1 729 ids uniques |

---

## 6. Module Shop 2026, benchmark créateurs et tables associées

### 6.1 Table `shop_products_2026` — 230 produits × 23 colonnes

- **Grain :** 1 ligne = 1 produit × 1 capture (16/12/2026, 14:28 → 16:24 UTC) ; 24 valeurs `query_source` (~10 produits chacune), 209 boutiques, 65 marques (155 `NaN`), devise USD pour 230/230.
- **Repères :** `price_value` médiane 19,63 USD, max 9 878,70 ; `sold_count` médiane 164, max 737 471 ; `rating` manquant 59 fois ; `review_count` déclaré somme = 319 715 (contre 2 180 avis collectés).

| Colonne | Type | Statut | MVP | % renseigné | Définition | Note qualité |
|---|---|---|---|---|---|---|
| `id` | `string` | `id` | `oui` | 100,0 % | Identifiant du produit | Clé primaire ; 230 produits |
| `url` | `string` | `drop` | `non` | 100,0 % | URL de la fiche produit | URL technique |
| `name` | `string` | `raw` | `oui` | 100,0 % | Nom du produit | Texte multilingue potentiel ; NLP |
| `price` | `string` | `drop` | `non` | 100,0 % | Prix affiché en texte (ex. '$10.99') | Doublon texte de price_value |
| `price_value` | `float64` | `raw` | `oui` | 100,0 % | Prix numérique | Médiane 19,63 USD ; max 9 878,70 |
| `currency` | `string` | `meta` | `non` | 100,0 % | Devise | USD pour 230/230 |
| `sold_count` | `int64` | `raw` | `oui` | 91,7 % | Unités vendues déclarées | Médiane 164 ; max 737 471 |
| `rating` | `float64` | `raw` | `oui` | 74,3 % | Note moyenne du produit | 59 NaN ; échelle 5 |
| `review_count` | `int64` | `raw` | `oui` | 74,3 % | Nombre d'avis déclaré | Somme 319 715 (seuls 2 180 avis collectés) |
| `shop_name` | `string` | `raw` | `plus_tard` | 100,0 % | Nom de la boutique | 209 boutiques |
| `shop_id` | `string` | `id` | `plus_tard` | 100,0 % | Identifiant de la boutique | Clé étrangère boutique |
| `image_url` | `string` | `drop` | `non` | 100,0 % | URL de l'image principale | URL technique |
| `platform` | `string` | `meta` | `non` | 100,0 % | Plateforme | tiktok pour 230/230 |
| `image_urls` | `list<string>` | `drop` | `non` | 100,0 % | URLs des images (liste) | URL technique |
| `brand_name` | `string` | `raw` | `plus_tard` | 32,6 % | Marque du produit | 155 NaN (67,4 %) |
| `collected_at` | `timestamptz` | `meta` | `oui` | 100,0 % | Horodatage de collecte (UTC) | 16/12/2026 14:28 → 16:24 |
| `promotion_labels` | `list<string>` | `raw` | `plus_tard` | 83,5 % | Labels promotionnels (liste, ex. 'Free shipping') | 38 NaN |
| `shop_logo_url` | `string` | `drop` | `non` | 100,0 % | URL du logo de la boutique | URL technique |
| `rating_scale` | `int64` | `meta` | `non` | 74,3 % | Échelle de notation | 5 (NaN si pas de note) |
| `query_source` | `string` | `raw` | `oui` | 100,0 % | Requête de recherche ayant servi à collecter le produit (24 valeurs) | Sert de catégorie de fait (ex. 'skincare serum', 'wireless earbuds') |
| `captured_at_utc` | `timestamptz` | `meta` | `oui` | 100,0 % | Horodatage de capture (UTC) | 16/12/2026 14:27 → 16:21 |
| `original_price` | `string` | `drop` | `non` | 63,9 % | Prix barré en texte | 83 NaN ; doublon texte |
| `original_price_value` | `float64` | `raw` | `plus_tard` | 63,9 % | Prix barré numérique | 83 NaN |

### 6.2 Table `shop_reviews_2026` — 2 180 avis × 18 colonnes

- **Grain :** 1 ligne = 1 avis ; clé primaire = `id` (2 180 valeurs uniques). ⚠️ `review_id` n'est pas unique (2 114 valeurs uniques, 66 `NaN`) → jamais clé primaire.
- **Couverture :** 170 produits sur 230, **max 20 avis par produit** (échantillonnage) ; publications du 05/12/2022 au 17/12/2026 ; US 99,2 % (18 `NaN`).
- **Notes :** 5★ 1 643 (75,4 %), 4★ 194, 3★ 83, 2★ 45, 1★ 215 (9,9 %) ; achats vérifiés 92,3 % ; avis incités 18,8 % ; texte vide 179.

| Colonne | Type | Statut | MVP | % renseigné | Définition | Note qualité |
|---|---|---|---|---|---|---|
| `id` | `string` | `id` | `oui` | 100,0 % | Identifiant de la ligne d'avis | Clé primaire (2 180 lignes) |
| `rating` | `int64` | `raw` | `oui` | 100,0 % | Note de l'avis (1 à 5) | 5★ 75,4 % ; 1★ 9,9 % |
| `text` | `string` | `raw` | `oui` | 91,8 % | Texte de l'avis | 179 vides ; longueur moyenne 121 car. ; NLP/sentiment |
| `posted_at` | `timestamptz` | `raw` | `oui` | 100,0 % | Date de publication de l'avis (UTC) | 05/12/2022 → 17/12/2026 |
| `is_verified_purchase` | `bool` | `raw` | `oui` | 100,0 % | Achat vérifié | 92,3 % vrai |
| `is_incentivized` | `bool` | `raw` | `oui` | 100,0 % | Avis incité (contrepartie) | 18,8 % vrai → à filtrer ou pondérer |
| `image_urls` | `list<string>` | `drop` | `non` | 58,8 % | URLs des images de l'avis (liste) | 899 vides ; URL technique |
| `country` | `string` | `raw` | `plus_tard` | 99,2 % | Pays de l'avis | US 99,2 % ; 18 NaN |
| `product_id` | `string` | `id` | `oui` | 100,0 % | Produit évalué | FK vers shop_products ; 170 produits couverts (sur 230) |
| `platform` | `string` | `meta` | `non` | 100,0 % | Plateforme | tiktok pour 2 180/2 180 |
| `rating_scale` | `int64` | `meta` | `non` | 100,0 % | Échelle de notation | 5 |
| `reviewer_hash` | `string` | `raw` | `non` | 100,0 % | Hash du pseudonyme de l'auteur de l'avis | Pseudonymisé ; pas d'identité en clair |
| `captured_at_utc` | `timestamptz` | `meta` | `oui` | 100,0 % | Horodatage de capture (UTC) | 16-17/12/2026 |
| `variant` | `string` | `raw` | `non` | 96,1 % | Variante achetée | 85 NaN |
| `author_avatar_url` | `string` | `drop` | `non` | 55,2 % | URL de l'avatar de l'auteur | 977 vides ; URL technique |
| `sku_id` | `string` | `id` | `non` | 69,9 % | Identifiant du SKU | 656 NaN |
| `sku_image_url` | `string` | `drop` | `non` | 69,9 % | URL de l'image du SKU | 656 vides ; URL technique |
| `review_id` | `string` | `id` | `non` | 97,0 % | Identifiant d'avis côté TikTok | 66 NaN ; 2 114 valeurs uniques pour 2 180 lignes → non unique |

### 6.3 Table `top_1000_tiktokers` (benchmark créateurs, hors module Shop) — 1 000 lignes × 9 colonnes

- **Grain :** 1 ligne = 1 créateur classé. 1 000 lignes mais **997 créateurs uniques** : 3 doublons exacts (valeurs identiques au caractère près) — `nolaymex` rangs 98/101, `annajobling` 99/102, `kanebrown` 100/103 → dédoublonner sur `Username`.
- **Non daté :** aucune colonne de date, de source ni de capture. Recoupements : **46 pseudos communs avec `trending_2026`** (122 lignes, 46 auteurs ; 13 auteurs avec abonnés valides → ratio abonnés 2026 / fichier = ×1,13 à ×6,34) et **87 avec `videos_2020`** (77 dans `sug_users_and_id` ; ratio abonnés 2020 / fichier = ×0,07 à ×0,95). Le fichier est donc **postérieur à nov. 2020 et antérieur à déc. 2026**, le plus vraisemblablement **~2022** (non documenté, sans certitude).
- **Qualité :** `Rank` complet 1..1000 unique ; `Username` = handle de `Tiktok Link` dans 1000/1000 cas ; `Name` manquant 2 fois (rangs 491 `carloandsarah`, 687 `iloveyourmomscatt`) et homonymes entre créateurs distincts (`Fernanda`, `Max Taylor`, `Mikaela Testa`, `Tommy` → jamais clé) ; 5 métriques en texte abrégé (K/M/B, 1 décimale max ; 100 % conformes au format ; 413 valeurs d'abonnés distinctes seulement) ; `Comments. Avg = 0` pour 2 créateurs (rangs 390 `zeinabharake`, 600 `sabquesada` → zéro suspect).
- **Repères (valeurs converties) :** abonnés médians 3,5 M (p10 320 k ; p90 15,8 M ; min 3,7 k `violestt` rang 543 ; max 145,9 M `khaby.lame` rang 3) ; vues moy. médianes 2,6 M (min 667,9 k ; max 63,1 M `badbunny` rang 1) ; likes moy. médians 304,9 k ; commentaires 2 000 ; partages 1 900. `Avg` = moyenne par vidéo (méthode et fenêtre inconnues, **pas un cumul**) ; aucun favori. Ratios dérivés : `like_rate` médian 12,74 % (p90 20,50 %), `comment_rate` 0,08 %, `share_rate` 0,07 %, ER sans favoris médian 13,06 % (p90 20,73 %, max 38,54 %, 0 > 100 %) — plus proche de 2020 (15,25 %) que de 2026 (7,86 % avec favoris).
- **`Rank` :** score de popularité tiers **opaque et non reproductible**. Spearman avec `log vues` −0,664, `log likes` −0,703, `log commentaires` −0,544, `log partages` −0,441, abonnés −0,160, ER −0,078 ; ≤ 0,7 % de rangs identiques aux classements par une seule métrique → `quarantaine`, jamais une feature.
- **Verdict :** **benchmark exploratoire uniquement** (après validation de la provenance / licence) ; jamais des abonnés actuels, jamais une feature ni un label ; ne comble aucun manque temporel ni le biais de sélection (top 1000 seulement).

| Colonne | Type | Statut | MVP | % renseigné | Définition | Note qualité |
|---|---|---|---|---|---|---|
| `Rank` | `int64` | `quarantaine` | `non` | 100,0 % | Rang du créateur dans la liste « top 1000 » (1 à 1000), attribution tierce inconnue | Score de popularité opaque et non reproductible (Spearman −0,16 avec les abonnés, −0,66 avec log vues) ; ne pas utiliser comme feature |
| `Username` | `string` | `id` | `plus_tard` | 100,0 % | Pseudonyme TikTok du créateur (= handle du lien de profil) | Clé de jointure après dédoublonnage : 997 pseudos uniques (3 doublons exacts : rangs 98/101, 99/102, 100/103) ; 46 pseudos communs avec 2026, 87 avec 2020 |
| `Tiktok Link` | `string` | `drop` | `non` | 100,0 % | URL du profil TikTok (https://www.tiktok.com/@<handle>) | Redondant : handle = Username dans 1000/1000 cas ; URL de profil uniquement |
| `Name` | `string` | `raw` | `plus_tard` | 99,8 % | Nom affiché du créateur dans la liste | 2 NaN (rangs 491 carloandsarah, 687 iloveyourmomscatt) ; homonymes entre créateurs distincts (Fernanda, Max Taylor, Mikaela Testa, Tommy) → jamais clé |
| `Subscribers Count` | `string` | `raw` | `plus_tard` | 100,0 % | Abonnés du créateur, au format abrégé arrondi (ex. 23.4M) — non daté | Chaîne abrégée (K/M) à convertir ; arrondi 1 décimale (413 valeurs distinctes) ; non daté (~2022) → jamais des abonnés actuels |
| `Views. Avg` | `string` | `raw` | `plus_tard` | 100,0 % | Vues moyennes par vidéo, au format abrégé arrondi (ex. 63.1M) — fenêtre inconnue | Chaîne abrégée (K/M) à convertir ; moyenne par vidéo (pas un cumul), méthode et fenêtre inconnues ; min 667.9K, médiane 2.6M, max 63.1M |
| `Likes. Avg` | `string` | `raw` | `plus_tard` | 100,0 % | Likes moyens par vidéo, au format abrégé arrondi — non daté | Chaîne abrégée (K/M) à convertir ; toujours ≤ Views. Avg ; médiane 304.9K ; contemporain des vues |
| `Comments. Avg` | `string` | `raw` | `plus_tard` | 99,8 % | Commentaires moyens par vidéo, au format abrégé arrondi — non daté | Chaîne abrégée (K/M) à convertir ; 0 pour 2 créateurs (rangs 390 zeinabharake, 600 sabquesada) → zéro suspect ; médiane 2 000 |
| `Shares. Avg` | `string` | `raw` | `plus_tard` | 100,0 % | Partages moyens par vidéo, au format abrégé arrondi — non daté | Chaîne abrégée (K/M) à convertir ; médiane 1 900 ; aucun favori dans le fichier |

---

## 7. Feature Dictionary

### 7.1 Features statiques calculables dès aujourd'hui

Toutes les features ci-dessous sont **contemporaines du snapshot** (pas de dynamique). Elles servent à l'EDA, au module « Content Performance Analyzer » heuristique et au bac à sable 2020 — **pas** à une prédiction de `views_7d`.

| Feature | Définition / formule | 2026 | 2020 | Repères observés | Statut / remarque |
|---|---|---|---|---|---|
| `duration_sec` | Durée en secondes = `duration_ms / 1000` (2026, 0 → NULL) ; `video_length` (2020) | ✅ 2 464/2 500 | ✅ 50 120/50 124 | 2026 : méd. 23,9 s (p25 14,3 ; p75 59,9 ; p99 277,1) · 2020 : méd. 15 s (max 180) | MVP (feature n° 1) — brute |
| `hashtag_count` | Nombre de hashtags = `len(hashtags)` (2026) ; parsing `ast.literal_eval` (2020) | ✅ 81,8 % ≥ 1 | ✅ 60,1 % ≥ 1 | 2026 : moy. 5,11, méd. 4, max 154 (spam) · 2020 : moy. 2,33, max 21 | MVP (n° 2) — dérivée |
| `caption_length` | Longueur de la légende en caractères = `len(caption)` | ✅ 94,6 % | ❌ pas de description | 2026 : méd. 75 (toutes lignes ; 80 hors vides) | MVP (n° 3) — dérivée |
| `hour_published` | Heure UTC de publication (0–23) = `created_unix` / `create_time` → UTC | ✅ | ✅ | 2026 : pic 20 h (169), 15–18 h fréquents | MVP (n° 4) — dérivée |
| `day_of_week` | Jour de la semaine UTC (0 = lundi) = idem | ✅ | ✅ | 2026 : mer. 387 → dim. 306 | MVP (n° 5) — dérivée |
| `creator_followers` | Abonnés du créateur au snapshot (0 → NULL en 2026) ; `n_followers` (2020) | ⚠️ 355/2 500 (14,2 %), 197 auteurs | ✅ 50 124 (70 zéros → NULL) | 2020 : méd. 3,1 M, p10 95 100, max 97,4 M | MVP (n° 6) — brute, 2026 très partielle |
| `like_rate` | Likes / vues × 100 (cumulés) | ✅ | ✅ | 2026 : méd. 7,06 %, p90 15,55 % · 2020 : méd. 14,91 %, p90 24,40 % | Dérivée cumulée — ⚠️ non comparable 2020 ↔ 2026 |
| `comment_rate` | Commentaires / vues × 100 | ✅ | ✅ | 2026 : méd. 0,03 %, p90 0,11 % · 2020 : méd. 0,10 %, p90 0,42 % | Dérivée cumulée |
| `share_rate` | Partages / vues × 100 | ✅ | ✅ | 2026 : méd. 0,21 %, p90 1,86 % · 2020 : méd. 0,05 %, p90 0,28 % | Dérivée cumulée |
| `save_rate` | Favoris / vues × 100 = `save_count / view_count × 100` | ✅ | ❌ pas de favoris en 2020 | 2026 : méd. 0,35 %, p90 1,16 % | Dérivée cumulée — 2026 uniquement |
| `engagement_rate` | 2026 : (likes + commentaires + partages + favoris) / vues × 100 = `engagement_rate_pct` ; 2020 : (likes + commentaires + partages) / vues × 100 | ✅ | ✅ | 2026 : méd. 7,86 % avec favoris (7,52 % sans), p90 18,28 % · 2020 : méd. 15,25 %, p90 24,90 % | ⚠️ Définitions différentes (favoris inclus en 2026, absents en 2020) → recalculer une variante commune « hors favoris » avant toute comparaison |
| `views_to_followers_ratio` / `reach_ratio` | Vues / abonnés = `view_count / author_followers` (2026) ; `n_plays / n_followers` (2020) | ⚠️ 355 lignes valides | ✅ 50 050 lignes (70 abonnés = 0 → NULL) | 2020 : méd. 0,159, p90 1,022, > 1 pour 10,1 % · 2026 : méd. 11,86, max 19 053,64 (gros comptes) | Cible « surperformance » du bac à sable 2020 (voir §8) |
| `views_per_hour` | Vues par heure = `view_count / age_hours` | ⚠️ 908 lignes | ❌ pas d'âge | 2026 : méd. 3 721, p90 24 378 | Phase ultérieure — valide sur le bloc « fresh » uniquement |
| `days_since_publish` | Âge en jours = `age_hours / 24` | ⚠️ 908 lignes | ❌ (date de scrape unique approximative) | 2026 : méd. ≈ 861 j, p90 ≈ 1 827 j | Phase ultérieure — même limite que `age_hours` |
| `author_verified` | Compte vérifié (badge), booléen | ✅ | ❌ | 2026 : 62,0 % vrai | Candidate MVP — disponible même quand les compteurs sont à 0 |
| `sound_is_original` | Son original créé par le créateur (booléen) | ✅ | ⚠️ via normalisation de `song` | 2026 : 31,5 % vrai · 2020 : 60,6 % de titres « original sound » (variantes multilingues à normaliser) | Candidate MVP |
| `has_captions` | Sous-titres présents sur la vidéo (booléen) | ✅ | ❌ | 2026 : 18,0 % vrai | Candidate MVP |
| `media_type` | Type de média : `video`, `duet_or_stitch`, `photo_carousel` | ✅ | ❌ | 2026 : video 97,4 %, duet_or_stitch 1,5 %, photo_carousel 1,1 % | Candidate MVP — catégorielle |
| `language`, `region` | Langue détectée de la vidéo ; région du flux de collecte | ✅ | ❌ | 2026 : `en` 50,8 % ; `US` 37,3 % | Contexte / strate (pas feature principale) |
| `hashtag_tokens` | Présence / TF-IDF / embeddings par hashtag | ✅ 6 891 uniques | ✅ 17 989 uniques | Top 2026 : fyp 573, foryou 225, viral 219 · Top 2020 : fyp 7 723, foryou 7 348, foryoupage 4 306 | Phase ultérieure (NLP) |
| `caption_text` | TF-IDF / embeddings / détection de langue sur `caption` | ✅ 2 365 captions | ❌ | Multilingue : en 50,8 % | Phase ultérieure (NLP) |
| `log_views` / `log1p_plays` | Transformation log de la cible : `log1p(vues)` | ✅ | ✅ | Réduit l'asymétrie forte des vues | Transformation de cible (jamais feature d'elle-même) |
| `log_followers` | Transformation log : `log1p(abonnés)` | ⚠️ 355 lignes | ✅ | Spearman log(vues) vs log(abonnés) 2026 = 0,225 ; vs `n_followers` 2020 = 0,743 | Transformation — corrélation indicative, non causale |

### 7.2 Features temporelles manquantes (cœur du MVP à 15 features)

Aucune des features temporelles du carnet n'est disponible : les deux jeux n'ont **qu'une observation par vidéo**. Formules proposées (v0, à valider avec la spec de collecte) :

| # | Feature MVP (carnet) | Définition proposée | 2026 | 2020 | Prérequis de collecte |
|---|---|---|---|---|---|
| 1 | `video_duration` | `duration_sec` (voir §7.1) | ✅ | ✅ | — |
| 2 | `hashtag_count` | `len(hashtags)` | ✅ | ✅ | — |
| 3 | `description_length` | `len(caption)` | ✅ | ❌ | — |
| 4 | `hour_published` | Heure UTC de publication | ✅ | ✅ | — |
| 5 | `day_of_week` | Jour de la semaine UTC (0 = lundi) | ✅ | ✅ | — |
| 6 | `creator_followers` | Abonnés à la date de prédiction | ⚠️ 14,2 % | ✅ | Collecter le profil créateur à chaque snapshot |
| 7 | `views_1h` | `view_count` au snapshot le plus proche de `published_at + 1 h` (± tolérance à fixer, ex. ± 10 min) | ❌ | ❌ | Snapshot H+1 |
| 8 | `likes_1h` | `like_count` au snapshot H+1 | ❌ | ❌ | Snapshot H+1 |
| 9 | `comments_1h` | `comment_count` au snapshot H+1 | ❌ | ❌ | Snapshot H+1 |
| 10 | `shares_1h` | `share_count` au snapshot H+1 | ❌ | ❌ | Snapshot H+1 |
| 11 | `like_rate_1h` | `likes_1h / views_1h` | ❌ | ❌ | Snapshot H+1 |
| 12 | `comment_rate_1h` | `comments_1h / views_1h` | ❌ | ❌ | Snapshot H+1 |
| 13 | `share_rate_1h` | `shares_1h / views_1h` | ❌ | ❌ | Snapshot H+1 |
| 14 | `views_growth_6h` | (views_6h − views_1h) / views_1h | ❌ | ❌ | Snapshots H+1 et H+6 |
| 15 | `engagement_velocity` | [(likes + commentaires + partages)_6h − (likes + commentaires + partages)_1h] / 5 h | ❌ | ❌ | Snapshots H+1 et H+6 |
| — | **Cible `views_7d`** | `view_count` au snapshot le plus proche de `published_at + 7 j` (168 h ± tolérance) | ❌ | ❌ | Snapshots J+1 → J+7 (min. H+24 et J+7) |

> **Règle de collecte :** snapshots programmés à **H+1, H+6, H+24, J+3, J+7** (au minimum H+1, H+6, J+7), avec le profil créateur capturé au même instant. Une feature à H+1 ne peut utiliser que des informations disponibles à H+1.

### 7.3 Colonnes dérivées fournies par la source 2026 (formules vérifiées)

| Colonne | Formule vérifiée | Validité | Statut | Remarque |
|---|---|---|---|---|
| `age_hours` | (snapshot_at − created_unix) / 3600 | 908/2 500 (36,3 %) | `derived` | Exact (écart < 0,01 h) ; 0 = non calculé (bloc détail). |
| `views_per_hour` | `view_count / age_hours` | 908/2 500 | `derived` | Arrondi 2 décimales ; 0 quand `age_hours = 0`. |
| `engagement_rate_pct` | (like + commentaire + partage + **favori**) / vues × 100 | 2 500/2 500 | `derived` | Écart max 0,0000 ; **inclut les favoris**, contrairement à la formule du carnet ; moyenne 8,83 %, médiane 7,86 %. |
| `saves_per_1k_views` | `save_count / view_count × 1000` | 2 500/2 500 | `derived` | Vérifié ; descriptif. |
| `shares_per_1k_views` | `share_count / view_count × 1000` | 2 500/2 500 | `derived` | Vérifié ; descriptif. |
| `views_to_followers_ratio` | `view_count / author_followers` | 355/2 500 | `derived` | Vérifié ; 0 quand les abonnés manquent ; médiane 11,86. |
| `rank` | Rang global par `view_count` décroissant (1 = plus de vues) | 2 500/2 500 (99,8 % égal au rang `min`) | `derived` 🔒 | Spearman −1,0 avec `view_count` → **fuite, interdit comme feature**. |
| `country_rank` | Rang par `view_count` décroissant à l'intérieur de `region` | 2 500/2 500 | `derived` 🔒 | Spearman −1,0 dans chaque région → **fuite, interdit comme feature**. |

---

## 8. Target Dictionary

### 8.1 Cibles du module vidéo

| Cible | Définition visée | Horizon | Disponible aujourd'hui ? | Substitut actuel | Remarque / blocage |
|---|---|---|---|---|---|
| **`views_7d`** (cible principale MVP) | Nombre de vues cumulées 7 jours après publication | J+7 (168 h) | ❌ 0 observation | `view_count` (2026, cumul à âge variable) ; `n_plays` (2020, cumul ~08/11/2020) | **Bloquant Phase 3.** Nécessite la collecte longitudinale. Prévoir `log1p(views_7d)` pour la régression. |
| `views_1h`, `views_6h`, `views_24h` | Vues cumulées à H+1, H+6, H+24 | H+1 / H+6 / H+24 | ❌ 0 observation | — | Nécessaires aux features temporelles et aux courbes de croissance. |
| `views_growth_6h`, `engagement_velocity` | Croissance relative et vitesse d'engagement entre H+1 et H+6 | H+6 | ❌ 0 observation | — | Cibles intermédiaires / features de suivi. |
| `viral_class` (0/1/2) | Classe de viralité par niche et taille de compte | J+7 | ❌ | — | Aucune vidéo « faible performance » dans 2026 ; 2020 = top créateurs uniquement ; pas de label de niche. Définition à co-construire avec la collecte. |
| `hashtag_views_growth_7d` | Croissance des vues agrégées d'un hashtag sur 7 jours (forecasting / tendances) | J+7 | ❌ | — | Nécessite un suivi quotidien par hashtag (`core.fact_hashtag_snapshot`) ; 2026 n'a qu'une observation par vidéo. |
| `engagement_rate` (cible secondaire statique) | (likes + commentaires + partages [+ favoris 2026]) / vues × 100 | Instantané | ✅ recalculable | 2026 : 2 500 lignes (méd. 7,86 %) ; 2020 : 50 120 lignes (méd. 15,25 %) | Cible secondaire descriptive. ⚠️ Contemporain des vues → **jamais feature** pour une cible de vues au même instant. |
| `reach_ratio` (surperformance) | Vues / abonnés = `n_plays / n_followers` (2020) ; `views_to_followers_ratio` (2026) | Instantané | ✅ 2020 (50 050 avec vues > 0 et abonnés > 0) ; ⚠️ 2026 (355) | 2020 : méd. 0,159, > 1 pour 10,1 % | **Cible du bac à sable 2020** (prototype historique non commercial). Sur 2026, médiane 11,86 (gros comptes). |
| `log1p(n_plays)` / `log1p(view_count)` | Transformation log de la cible de régression | Instantané | ✅ 2020 ; ✅ 2026 | — | Réduit l'asymétrie ; cible du bac à sable 2020. |

### 8.2 Cibles du module Shop (séparé)

| Cible | Définition | Disponible ? | Volume | Remarque |
|---|---|---|---|---|
| `rating` (avis) | Note de l'avis, 1 à 5 | ✅ | 2 180 avis (170 produits) | Distribution très polarisée : 5★ 75,4 %, 1★ 9,9 %. |
| `review_sentiment` | Polarité du texte de l'avis (NLP) | ✅ à dériver | 2 001 avis avec texte (179 vides) | À valider par annotation manuelle ; langue principalement anglaise (US 99,2 %). |
| `rating` (produit) | Note moyenne du produit | ✅ | 171 produits renseignés (59 NaN) | Agrégat déclaré par la source ; pas de dynamique. |
| `sold_count` | Unités vendues déclarées | ✅ | 230 produits | Snapshot unique (16/12/2026) ; descriptif, pas de série temporelle. |

---

## 9. Règles d'or : fuites, biais et pièges

### 9.1 Colonnes interdites comme features (fuites de données)

| Colonne(s) | Pourquoi | Règle |
|---|---|---|
| `rank`, `country_rank` (2026) | Classements dérivés de `view_count` (Spearman −1,0) | **Interdits** en feature, dans tout modèle. |
| `view_count` (2026), `n_plays` (2020) | C'est la cible / le résultat observé | Jamais feature ; uniquement cible ou variable descriptive. |
| `like_count`, `comment_count`, `share_count`, `save_count`, `download_count`, `whatsapp_share_count`, `repost_count` (2026) ; `n_likes`, `n_comments`, `n_shares` (2020) | Compteurs mesurés au **même instant** que les vues | Interdits pour prédire les vues au même instant. Autorisés uniquement s'ils proviennent d'un snapshot **antérieur** (ex. H+1) pour prédire une cible **future** (ex. J+7). |
| `engagement_rate_pct`, `saves_per_1k_views`, `shares_per_1k_views`, `views_to_followers_ratio`, `views_per_hour` (2026) ; `like_rate`, `comment_rate`, `share_rate`, `engagement_rate`, `reach_ratio` (2020, recalculés) | Ratios dérivés des compteurs contemporains | Même règle : candidats features **uniquement** s'ils sont calculés sur un snapshot antérieur à la cible. |
| `watch_completion_prob`, `expected_watch_time_ms` (2026) | Sémantique non documentée, valeurs incohérentes (112 > 1 ; 483 zéros ; 19,3 % à 0) | **Quarantaine** : non utilisés. |
| `opening_hook_text` (2026) | Doublon de `caption` dans 99,8 % des cas | Supprimer (garder `caption`). |
| `Rank`, `Subscribers Count`, `Views. Avg`, `Likes. Avg`, `Comments. Avg`, `Shares. Avg` (`top_1000_tiktokers`) | Benchmark **non daté (~2022)**, arrondi, top 1000 uniquement | Jamais utilisés comme abonnés actuels, features ou labels ; repère descriptif uniquement (après validation provenance). |

> **Principe point-in-time :** une feature doit être **observable au moment de la prédiction**. La même colonne (`like_count` H+1, `creator_followers` H+1, etc.) devient légitime dès lors qu'elle est figée à une date antérieure à l'horizon de la cible. La temporalité décide, pas le nom de la colonne.

### 9.2 Règles de préparation et de nettoyage

| Règle | Champs / cas concernés | Traitement |
|---|---|---|
| `0` = manquant → `NULL` | 2026 : `age_hours`, `views_per_hour`, `author_followers`, `author_following_count`, `author_total_likes`, `author_post_count`, `author_handle_modified_unix`, `duration_ms`, `video_data_size`, `loudness_lufs`, `poi_lat`, `poi_lng`, `watch_completion_prob`, `views_to_followers_ratio` (si abonnés manquants) | Convertir `0 → NULL` avant tout calcul ou agrégation. |
| Séparer les 2 blocs `_route` | 2026 : bloc « fresh / listes » (908 lignes, âge valide) vs bloc « détail / batch » (1 592 lignes, abonnés valides surtout) | Toujours conserver `_route` et le bloc ; ne jamais agréger `age_hours` ou `author_followers` sans filtrer. |
| Exclure les lignes plafonnées | 2026 : 3 lignes à `view_count = 2 147 483 597` (`INT32_MAX − 50`, compte `tiktoktips`) | Exclure de toute modélisation et signaler dans l'EDA. |
| Unifier les dates | 2026 : `created_at` en 2 formats (`Z` 908 lignes ; `+00:00` 1 592 lignes) ; `snapshot_at` ISO | Utiliser `created_unix` (toujours renseigné) ou parser en mode mixte (`format='mixed', utc=True`). |
| Dédoublonner 2020 | 54 261 lignes → 50 124 `id` uniques ; 4 137 ids sur 2 fichiers dont 2 564 divergents (re-scrapes) | `drop_duplicates('id', keep='first')` dans l'ordre 1→4→top_users ; documenter ; ne pas traiter comme 2 snapshots. |
| Exclure les lignes incohérentes 2020 | 4 lignes `n_plays = 0` dont 3 avec commentaires > 0 (`marioaguilar`) | Exclure → 50 120 vidéos pour les ratios. |
| Parser les hashtags | 2020 : texte `"['fyp', 'viral']"` ; 2026 : liste native | `ast.literal_eval` côté 2020 ; normaliser (minuscules, sans `#`) ; 39,9 % de listes vides en 2020. |
| Normaliser les sons | 2020 : 60,6 % de variantes multilingues de « original sound » | Normaliser avant `sound_is_original` / analyse des sons. |
| Split temporel | 2020 : publications de déc. 2015 à nov. 2020 → split chronologique (ex. entraînement avant oct. 2020, test oct.–nov. 2020, à figer) ; 2026 : 1 obs/vidéo → **aucun split temporel possible** | Split aléatoire réservé à l'EDA descriptive, jamais à une évaluation prédictive. |
| Biais de sélection | 2026 : vidéos ≥ 15,4 M de vues ; 2020 : gros créateurs (médiane 3,1 M abonnés) | Ne jamais présenter les résultats comme représentatifs des PME / créateurs moyens ; aucune promesse commerciale de prédiction de viralité sur ces données. |
| Comparabilité 2020 ↔ 2026 | Définitions ER (favoris), pas de captions/sous-titres en 2020, compteurs arrondis en 2020, populations différentes | Recalculer une définition commune (ER hors favoris) ; ne pas mutualiser les modèles sans validation. |
| Isoler le benchmark top 1000 | `top_1000_tiktokers` : 1 000 lignes → 997 créateurs uniques (3 doublons exacts) ; aucune date (~2022) ; 5 métriques arrondies | Dédoublonner sur `Username`, convertir K/M/B, charger dans `core.creator_benchmark` (jamais `core.creator_snapshot`) ; ne jamais joindre aux features sans date fiable. |
| Fichiers exclus | `sug_users_vids_all.csv`, `Search_17397957926211a.csv`, `sample_1k.csv`, verrous Word | Ne jamais ingérer ; mettre en quarantaine (sans supprimer les sources). |
| Provenance / licence | Sources 2026, 2020 et top 1000 | Aucun usage commercial ni entraînement de production avant validation écrite (licence, base légale RGPD). |

### 9.3 Règles de gouvernance des features

- Toute feature du feature store référence **une ligne de ce dictionnaire** + une **version de calcul** (`feature_version`).
- Une feature est calculée **à la date de prédiction** (`as_of`) ; les tables de faits sont requêtées avec `captured_at <= as_of`.
- Pas de feature dérivée de la cible, ni postérieure à `as_of`, ni de variable de fuite (§9.1).
- Toute nouvelle colonne ou feature doit être ajoutée ici **et** dans `Docs/data_dictionary.csv` **et** dans `Docs/schema_v0.sql`.

---

## 10. Correspondance des variables 2020 ↔ 2026 ↔ schéma cible

| Concept | `videos_2020` | `trending_2026` | Table cible v0 | Transformation / remarque |
|---|---|---|---|---|
| Identifiant vidéo | `id` | `video_id` (= `aweme_id`, `group_id`) | `core.dim_video.video_id` | Préfixe source recommandé (`tt2020:` / `tt2026:`) pour éviter toute collision d'espace d'IDs. |
| Créateur | `user_name` (+ mapping `sug_users_and_id`) | `author_id`, `author_sec_id`, `author_username` | `core.dim_creator` | 2020 : id numérique via mapping (95,0 %) ; sinon `tt2020u:<username>`. 2026 : `author_id` ; sinon `tt2026u:<username>` (31 lignes) ; sinon `NULL` (3 lignes). |
| Date de publication | `create_time` (epoch s) | `created_unix` (epoch s) ; `created_at` (ISO) | `core.dim_video.published_at` | `to_timestamp(epoch)` en UTC ; préférer l'epoch à l'ISO. |
| Date de capture | Scrape unique ~08/11/2020 (non présent dans les fichiers) | `snapshot_at` (ISO UTC) | `core.fact_video_snapshot.captured_at` | 2020 : date à confirmer auprès de la source. |
| Vues | `n_plays` | `view_count` | `core.fact_video_snapshot.view_count` | Cible / descriptif ; 2020 arrondis fréquents ; 2026 3 lignes plafonnées. |
| Likes | `n_likes` | `like_count` | `core.fact_video_snapshot.like_count` | Contemporain des vues. |
| Commentaires | `n_comments` | `comment_count` | `core.fact_video_snapshot.comment_count` | — |
| Partages | `n_shares` | `share_count` | `core.fact_video_snapshot.share_count` | — |
| Favoris | — | `save_count` | `core.fact_video_snapshot.save_count` | Absent en 2020 → `NULL`. |
| Téléchargements | — | `download_count` | `core.fact_video_snapshot.download_count` | 0 pour 9,2 % en 2026. |
| Abonnés du créateur | `n_followers` | `author_followers` (0 = manquant) | `core.creator_snapshot.follower_count` | 2026 : valide sur 355 lignes / 197 auteurs ; 2020 : 70 zéros, quasi constant par créateur (2 exceptions). ⚠️ `top_1000_tiktokers.Subscribers Count` (~2022, arrondi) → `core.creator_benchmark.follower_count`, jamais `creator_snapshot`. |
| Benchmark créateur (hors série) | — | — | `core.creator_benchmark` | `top_1000_tiktokers` : 997 créateurs uniques, `Rank` en quarantaine, abonnés et moyennes par vidéo arrondis, millésime ~2022 estimé ; jamais utilisé pour l'entraînement. |
| Total likes créateur | `n_total_likes` | `author_total_likes` (0 = manquant) | `core.creator_snapshot.total_like_count` | Métadonnée créateur. |
| Nb de vidéos du créateur | `n_total_vids` | `author_post_count` (0 = manquant) | `core.creator_snapshot.video_count` | Métadonnée créateur. |
| Compte vérifié | — | `author_verified` | `core.creator_snapshot.is_verified` | 2026 : 62,0 % vrai. |
| Durée | `video_length` (secondes) | `duration_ms` (ms ; 0 = manquant) | `core.dim_video.duration_sec` | 2026 : `/ 1000`, 36 zéros → `NULL` ; 2020 : 4 zéros → `NULL`. |
| Hashtags | `hashtags` (texte de liste) | `hashtags` (liste), `hashtag_ids` | `core.dim_hashtag` + `core.bridge_video_hashtag` | Parser 2020 (`ast.literal_eval`) ; normaliser ; `hashtag_ids` 2026 à réserver pour une future dimension. |
| Son / musique | `song` (titre seul) | `sound_id`, `sound_title`, `sound_author`, `sound_is_original`, … | `core.dim_sound` | 2020 : normaliser « original sound » (60,6 %) ; pas d'identifiant de son en 2020. |
| Légende | — | `caption` (`opening_hook_text` = doublon) | `core.dim_video.caption` | 2026 : 135 vides ; médiane 75 caractères ; multilingue. |
| Langue / région | — | `language`, `region`, `crawl_region` | `core.dim_video.language`, `region` | Contexte / strate (110 régions ; US 37,3 %). |
| Type de média | — | `media_type`, `aweme_type` | `core.dim_video.media_type` | video 97,4 %, duet_or_stitch 1,5 %, photo_carousel 1,1 %. |
| Sous-titres | — | `has_captions` | `core.dim_video.has_captions` | 18,0 % vrai. |
| Route de collecte | — | `_route` (13 valeurs) | `core.fact_video_snapshot.collection_route` | Indispensable pour distinguer les 2 blocs ; `source = 'import_2026'`. |
| Âge / vitesse | — | `age_hours`, `views_per_hour` (908 lignes valides) | `core.fact_video_snapshot.age_hours` | `age_hours = 0 → NULL` ; `views_per_hour` recalculé à la volée ou stocké. |

---

## 11. Gouvernance et évolutions du dictionnaire

- **Version :** 0.1 — brouillon de Phase 1, à valider par le porteur produit / data owner.
- **Source de vérité tabulaire :** `Docs/data_dictionary.csv` (UTF-8 avec BOM, séparateur `,`, 299 lignes × 9 colonnes : `table, column, type, family, definition, status, usage_mvp, taux_renseigne_pct, quality_note`). Ce document en est la lecture commentée ; le CSV est généré à partir des fichiers de `.data/` et des métadonnées de ce dictionnaire.
- **Traçabilité :** chaque chiffre est reproductible via `python scripts/audit_data.py` (voir `Docs/01_Audit_Donnees.md`, annexe).

**Prochaines étapes :**
1. Valider la **provenance et la licence** des sources 2026, 2020 et `top_1000_tiktokers` (préalable à tout usage commercial).
2. Rédiger la **spec de collecte longitudinale** (snapshots H+1, H+6, H+24, J+3, J+7 ; profils créateurs ; agrégats hashtags/sons) → compléter §7.2 et §8 avec les features et cibles confirmées.
3. Implémenter le pipeline de nettoyage (§9.2) et charger `Docs/schema_v0.sql` (PostgreSQL).
4. Figer la **définition de la viralité** (par niche et taille de compte, ou surperformance relative `reach_ratio`) et le split temporel de référence pour le bac à sable 2020.
5. Ajouter des **tests de qualité** automatisés (unicité `video_id`, plages de valeurs, taux de remplissage attendus, fraîcheur des snapshots, non-régression du dictionnaire).

---

## Annexe — repères chiffrés utilisés dans ce document

| Indicateur | Valeur | Source |
|---|---|---|
| `trending_2026` : vidéos × colonnes | 2 500 × 234 | Parquet |
| `trending_2026` : captures | 22/11/2026 20:54 → 13/12/2026 16:53 UTC · 1 274 horodatages · 17 jours | `snapshot_at` |
| `trending_2026` : publications | 17/11/2018 → 11/12/2026 | `created_unix` |
| `trending_2026` : vues | min 15 373 786 · médiane 72 149 530 · max 2 147 483 597 (3 lignes plafonnées) | `view_count` |
| `trending_2026` : âge valide / abonnés valides / les deux | 908 (36,3 %) / 355 (14,2 %, 197 auteurs) / 6 | `age_hours`, `author_followers` |
| `trending_2026` : âge (908 lignes valides) | ≤ 24 h : 0 · 1–7 j : 8 · 7–30 j : 12 · > 30 j : 888 (dont > 1 an : 740) | `age_hours` |
| `trending_2026` : abonnés valides (355 lignes) | 1k–10k : 2 · 10k–100k : 29 · 100k–1M : 65 · 1M–10M : 101 · > 10M : 158 | `author_followers` |
| `trending_2026` : engagement | `engagement_rate_pct` moyenne 8,83 %, médiane 7,86 % | recalcul |
| `trending_2026` : watch completion | 112 valeurs > 1 (max 1,2514) ; 483 zéros ; `expected_watch_time_ms` = 0 pour 19,3 % | quarantaine |
| `videos_2020` : lignes brutes → uniques | 54 261 → 50 124 (`id`) ; 1 794 créateurs | 5 CSV |
| `videos_2020` : lignes exclues | 4 lignes `n_plays = 0` (dont 3 incohérentes) → 50 120 | audit |
| `videos_2020` : période | 01/12/2015 → 08/11/2020 ; 98,6 % en 2020 ; oct. 2020 = 32,3 % | `create_time` |
| `videos_2020` : créateurs | abonnés médians 3,1 M ; p10 95 100 ; 224 créateurs < 100 k | `n_followers` |
| `videos_2020` : vues | médiane 507 900 ; max 508,8 M ; 4 zéros | `n_plays` |
| `shop_products_2026` | 230 × 23 ; 24 `query_source` ; 209 boutiques ; 65 marques ; USD | Parquet + `schema.json` |
| `shop_reviews_2026` | 2 180 × 18 ; 170/230 produits ; max 20 avis/produit ; US 99,2 % | Parquet + `schema.json` |
| Mapping créateurs 2020 | 1 729 pseudos ; 95,0 % des créateurs couverts | `sug_users_and_id.csv` |
| `top_1000_tiktokers` | 1 000 × 9 ; 997 créateurs uniques (3 doublons : rangs 98/101, 99/102, 100/103) ; non daté (~2022) | CSV + recoupements |
| `top_1000_tiktokers` : abonnés / vues moy. médianes | 3,5 M / 2,6 M ; min 3,7 k / 667,9 k ; max 145,9 M / 63,1 M | `Subscribers Count`, `Views. Avg` |
| `top_1000_tiktokers` : recoupements | 46 pseudos / 2026 (abonnés 2026 = ×1,13 à ×6,34) ; 87 pseudos / 2020 (abonnés 2020 = ×0,07 à ×0,95) | audit |
| `top_1000_tiktokers` : ratios médians | like_rate 12,74 % · comment_rate 0,08 % · share_rate 0,07 % · ER sans favoris 13,06 % | recalcul |

*Généré le 28/12/2026 à partir de `Docs/data_dictionary.csv` (lui-même issu de `.data/` et de `scripts/audit_data.py`).*
