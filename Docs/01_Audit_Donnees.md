# Audit des données — `.data/`

**Projet :** TikTok AI Intelligence (TikTok AI SaaS — Data Science & IA)
**Phase :** Phase 1 — Cadrage · Étape 1 « Identifier les données »
**Date :** 28/12/2026
**Objet :** vérifier ce que contiennent réellement les données déposées dans `.data/`, ce qu'elles permettent de faire, et ce qui manque pour réaliser les objectifs du carnet de projet.

> Audit reproductible : `python scripts/audit_data.py` (voir annexe en fin de document).
> Dictionnaire de données exhaustif : `Docs/data_dictionary.csv` et `Docs/02_Data_Dictionary.md`.

---

## 1. Résumé exécutif

- `.data/` contient **15 fichiers (~18,4 Mo)** : 2 jeux de données vidéo TikTok, 1 module TikTok Shop (produits + avis), 1 mapping créateurs, 1 classement de créateurs (benchmark non daté), et 4 fichiers à écarter (corrompu, hors périmètre, doublon, verrous Word).
- **Jeu « tendances 2026 »** (`tiktok_trending_videos_2026.parquet`) : **2 500 vidéos × 234 colonnes**. C'est un **échantillon de vidéos déjà virales** (minimum 15,4 M de vues, médiane 72,1 M), observées **une seule fois chacune** entre le 22/11 et le 13/12/2026. Ce n'est pas une série temporelle.
- **Jeu historique 2020** (`.4-years-ago/`) : **50 124 vidéos uniques × 13 colonnes** pour **1 794 créateurs**, après dédoublonnage de 54 261 lignes. Vidéos publiées du 01/12/2015 au 08/11/2020 (98,6 % en 2020), avec des métriques **cumulées** à la date de scrape (~08/11/2020). Créateurs majoritairement très suivis (abonnés médians : 3,1 M).
- **Module Shop 2026** : **230 produits × 23 colonnes** et **2 180 avis × 18 colonnes** (US, USD, collectés le 16/12/2026). Utile pour un futur module e-commerce / analyse d'avis, **sans lien direct** avec la prédiction vidéo.
- **Classement `top_1000_tiktokers.csv`** (nouveau) : **1 000 lignes × 9 colonnes** (997 créateurs uniques, 3 doublons exacts), sans date ni source. Il donne abonnés et moyennes par vidéo (arrondies, format K/M) pour de gros créateurs ; recoupements → millésime estimé **~2022**. **Ce ne sont pas des abonnés actuels** : utilisable uniquement comme table de repères exploratoire, après validation de la provenance.
- **Constat bloquant n° 1 — aucune donnée longitudinale.** Chaque vidéo n'a qu'une seule observation « finale ». Il est donc **impossible** de calculer `views_1h`, `views_growth_6h`, `engagement_velocity`, ni d'entraîner `views_7d` ou un modèle de tendance.
- **Constat bloquant n° 2 — biais de sélection.** Le jeu 2026 ne contient que des vidéos mega-virales ; le jeu 2020 ne contient que des créateurs « suggested/top ». Aucun des deux ne contient de vidéos à faible performance permettant d'apprendre ce qui distingue un contenu viral d'un contenu ordinaire.
- **Constat bloquant n° 3 — données créateur trouées dans le fichier 2026.** Le fichier fusionne 13 routes de collecte : `author_followers` est manquant (= 0) sur **85,8 %** des lignes et `age_hours` sur **63,7 %**. **Seules 6 lignes sur 2 500** ont à la fois un âge et un nombre d'abonnés valides.
- **Fuite de données intégrée** : `rank` et `country_rank` sont de simples classements par nombre de vues → à exclure de toute feature.
- **Conclusion** : ces données permettent la **Phase 2 (ingestion, nettoyage, features statiques, PostgreSQL)** et une **EDA solide**. Elles ne permettent pas encore la **Phase 3** sur les cibles temporelles (`views_7d`, tendances). `top_1000_tiktokers.csv` ne change pas ce diagnostic : il ajoute un repère créateur non daté, ni série temporelle ni échantillon représentatif. La priorité critique est de : (1) vérifier la **provenance et la licence** des jeux actuels, (2) **démarrer une collecte longitudinale** (snapshots répétés H+1, H+6, H+24, J+7).

---

## 2. Inventaire de `.data/`

| Fichier | Format | Taille | Lignes × Col. | Contenu | Période | Verdict |
|---|---|---:|---:|---|---|---|
| `.2026/tiktok_trending_videos_2026.parquet` | Parquet | 4,43 Mo | 2 500 × 234 | Vidéos tendances, 1 snapshot / vidéo | Publiées 17/11/2018 → 11/12/2026 · capturées 22/11 → 13/12/2026 | ✅ Analyse descriptive · ⚠️ pas de série temporelle |
| `.2026/tiktok_shop_products_2026.parquet` | Parquet | 54 Ko | 230 × 23 | Produits TikTok Shop (US, USD) | Collecte 16/12/2026 | ✅ Module Shop uniquement |
| `.2026/tiktok_shop_reviews_2026.parquet` | Parquet | 334 Ko | 2 180 × 18 | Avis produits | Publiés 05/12/2022 → 17/12/2026 | ✅ Module Shop (NLP) |
| `.2026/schema.json` | JSON | 3,9 Ko | — | Schéma + SHA256 des 2 tables Shop | — | ✅ Doc partielle (ne couvre pas `tiktok_trending_videos_2026`) |
| `.2026/sample_1k.csv` | CSV | 258 Ko | 230 × 23 | Copie de `tiktok_shop_products_2026` | — | 🔁 Doublon (et pas 1 000 lignes) → ignorer |
| `.2026/Search_17397957926211a.csv` | CSV | 5,3 Ko | 10 × 19 | 10 tweets X (Twitter) du 17/02/2025 | — | ❌ Hors périmètre |
| `.4-years-ago/sug_users_vids1.csv` | CSV | 1,59 Mo | 11 921 × 13 | Vidéos créateurs (historique) | 01/12/2015 → 08/11/2020 | ✅ Après fusion / dédoublonnage |
| `.4-years-ago/sug_users_vids2.csv` | CSV | 1,65 Mo | 11 903 × 13 | idem | 05/01/2016 → 08/11/2020 | ✅ |
| `.4-years-ago/sug_users_vids3.csv` | CSV | 1,79 Mo | 12 677 × 13 | idem | 23/03/2016 → 08/11/2020 | ✅ |
| `.4-years-ago/sug_users_vids4.csv` | CSV | 764 Ko | 5 201 × 13 | idem | 15/01/2020 → 08/11/2020 | ✅ |
| `.4-years-ago/top_users_vids.csv` | CSV | 1,67 Mo | 12 559 × 13 | Vidéos des top créateurs | 24/05/2016 → 07/11/2020 | ✅ |
| `.4-years-ago/sug_users_vids_all.csv` | CSV `;` | 5,46 Mo | 41 702 × 13 | Concaténation **corrompue** (IDs `6,89243E+18`) | — | ❌ À exclure |
| `.4-years-ago/sug_users_and_id.csv` | CSV | 55 Ko | 1 729 × 2 | Mapping `username → id` créateur | — | ✅ Couvre 95,0 % des créateurs 2020 |
| `top_1000_tiktokers.csv` | CSV | 92 Ko | 1 000 × 9 | Top 1000 créateurs : abonnés + moyennes par vidéo (arrondies) | **Non daté** (estimé ~2022) | ⚠️ Benchmark seul · ❌ pas des abonnés actuels |
| `.data/~$rnet du projet.docx` | Verrou | 162 o | — | Fichier temporaire Word | — | 🗑️ À supprimer |

Hors `.data/` : `Docs/Carnet du projet.docx` est **vide** (0 caractère utile dans `word/document.xml`) et `Docs/~$rnet du projet.docx` est un verrou Word. Le contenu du carnet existe heureusement dans le brief.

---

## 3. Analyse détaillée

### 3.1 `tiktok_trending_videos_2026.parquet`

**Structure.** 2 500 lignes, 234 colonnes, aucune valeur nulle SQL — mais de nombreux champs sont des chaînes vides, des listes vides ou des `0` servant de **valeur manquante**. `video_id` est unique (2 500) et strictement égal à `aweme_id`. On compte 2 016 créateurs identifiés (`author_id`) ; 34 lignes n'ont pas d'identifiant créateur.

**Temporalité.**
- Publications : du 17/11/2018 au 11/12/2026 (`created_unix`).
- Captures (`snapshot_at`) : du 22/11/2026 20:54 UTC au 13/12/2026 16:53 UTC, réparties sur **17 jours** (trou du 5 au 9/12) et **1 274 horodatages** distincts.
- **Une seule observation par vidéo** : le fichier empile des captures de vidéos différentes, ce n'est pas un suivi temporel.

**Deux populations de collecte fusionnées (`_route`).** C'est le point le plus important pour l'exploitation du fichier :

| Bloc | Routes (`_route`) | Lignes | `age_hours` valide | `author_followers` > 0 | Format de `created_at` |
|---|---|---:|---:|---:|---|
| **Listes « fresh »** | `hashtag.posts_fresh` (493), `music.posts_fresh` (291), `video.batch` (74), `feed.cold_start` (49), `user.posts` (1) | **908** | 908 (100 %) | 6 (0,7 %) | `+00:00` |
| **Détail / batch** | `/v1/music` (427), `/v1/video/batch` (387), `/v1/hashtag` (350), `/v1/feed` (186), `/v1/user/posts` (180), `/v1/user` (41), `/v1/search` (13), `/v1/ads/advertiser` (8) | **1 592** | 0 (0 %) | 349 (21,9 %) | `Z` |
| **Total** | 13 routes | **2 500** | **908 (36,3 %)** | **355 (14,2 %)** | 2 formats |

- `age_hours` n'est calculé que dans le bloc « fresh » ; il est exact : `(snapshot_at − created_unix)` en heures, écart < 0,01 h. `views_per_hour = view_count / age_hours` sur ces mêmes 908 lignes (arrondi 2 décimales), `0` ailleurs.
- `author_followers` (et les autres compteurs créateur) sont à `0` dans presque tout le bloc « fresh » : **la valeur 0 signifie « non collecté »**, pas « 0 abonné ».
- **Seules 6 lignes** cumulent un âge valide ET des abonnés valides. En pratique, on ne peut donc pas croiser « âge de la vidéo » et « taille du créateur » sur ce fichier.
- Les 355 lignes avec abonnés valides (197 auteurs) concernent des comptes déjà très gros : 2 lignes entre 1 k et 10 k abonnés, 29 entre 10 k et 100 k, 65 entre 100 k et 1 M, 101 entre 1 M et 10 M, 158 > 10 M. Les routes `/v1/user/posts` (172), `/v1/music` (57), `/v1/user` (41) en fournissent l'essentiel.

**Âge des vidéos (908 lignes valides).** 0 vidéo de moins de 24 h, 8 entre 1 et 7 jours, 12 entre 7 et 30 jours (toutes issues de `feed.cold_start`), 888 de plus de 30 jours, dont 740 de plus d'un an. Même sur les lignes valides, l'âge ne permet pas d'observer la phase de lancement.

**Performance (biais majeur).** Toutes les vidéos sont déjà virales :
- vues : min **15 373 786**, médiane **72 149 530**, max **2 147 483 597** ;
- 3 lignes sont exactement à `2 147 483 597` (= `INT32_MAX − 50`, compte `tiktoktips`) : **plafond numérique**, valeurs tronquées ;
- 1 551 vidéos (62,0 %) sont de créateurs vérifiés.

**Colonnes dérivées fournies — formules vérifiées :**
- `engagement_rate_pct = (like_count + comment_count + share_count + save_count) / view_count × 100` (écart max 0,0000). ⚠️ **inclut les favoris**, contrairement à la formule du carnet `(likes + commentaires + partages) / vues` ; moyenne 8,83 %, médiane 7,86 %.
- `saves_per_1k_views = save_count / view_count × 1000` ; `shares_per_1k_views = share_count / view_count × 1000` (vérifiés).
- `views_to_followers_ratio = view_count / author_followers` (0 quand abonnés manquants ; valide sur 355 lignes).
- `views_per_hour = view_count / age_hours` (valide sur 908 lignes, 0 ailleurs).
- `age_hours = (snapshot_at − created_unix) / 3600` (valide sur 908 lignes, 0 ailleurs).

**Fuite de données (leakage).**
- `rank` est le rang global par vues décroissantes : égal au rang des vues pour 99,8 % des lignes, Spearman −1,000 avec `view_count`. **Ne jamais utiliser comme feature.**
- `country_rank` est le rang des vues à l'intérieur de la région (Spearman −1,0 dans chaque région). Même conclusion : **fuite**.
- De façon générale, `like_count`, `comment_count`, `share_count`, `save_count` sont mesurés au même instant que `view_count` : ils sont contemporains de la cible et ne doivent pas servir à « prédire » les vues.

**Qualité des autres champs :**
- `created_at` existe en 2 formats ISO (`…+00:00` pour 1 592 lignes, `…Z` pour 908). Un parsing en mode mixte donne 0 échec ; en cas de doute, utiliser `created_unix` (toujours renseigné).
- `duration_ms` : 36 zéros (manquants) ; sinon médiane 23,9 s (p25 14,3 s ; p75 59,9 s ; p99 277,1 s ; max 512,3 s).
- Métriques à zéro : `comment_count` 4, `share_count` 1, `save_count` 5, `download_count` 231 (9,2 %), `whatsapp_share_count` 233, `repost_count` 2 498 (99,9 % → inexploitable).
- `watch_completion_prob` : **112 valeurs > 1** (max 1,2514) et 483 zéros ; `expected_watch_time_ms` = 0 pour 19,3 % → sémantique non documentée, **quarantaine**.
- Contenu : 135 captions vides (5,4 %), longueur médiane 75 caractères ; `opening_hook_text` est identique à `caption` dans 99,8 % des cas (doublon). Langue : `en` 50,8 %, `un`/vide 29,2 %, `es` 5,8 %.
- Hashtags : 455 vidéos sans hashtag (18,2 %), moyenne 5,11, médiane 4, max 154 (spam) ; **6 891 hashtags uniques** ; top : `fyp` 573, `foryou` 225, `viral` 219, `foryoupage` 140, `fypシ` 122, `funny` 89, `asmr` 82, `trending` 55.
- Contexte : 110 régions (`US` 37,3 %, `GB` 6,2 %, `ID` 4,8 %, `BR` 4,2 %, `DE` 3,1 %, `FR` 3,0 %) ; `region == crawl_region` dans 68,3 % des cas ; `author_region` vide dans 52,8 %.
- Colonnes quasi constantes ou techniques : sur 234 colonnes, **146 sont classées `drop`** dans le dictionnaire (URLs, POI vides à 96,4 %, options d'interaction, codes internes, drapeaux publicitaires/AIGC quasi toujours faux…).

**Ce que dit l'EDA exploratoire (indicatif, non causal) :** sur les 2 500 lignes, Spearman avec `log(vues)` : `like_count` 0,341, `comment_count` 0,299, `save_count` 0,243, `share_count` 0,210, `age_hours` −0,074, `author_followers` 0,036 (0 sur 86 % des lignes), `duration_ms` −0,029, nombre de hashtags −0,033. Sur les 355 lignes avec abonnés valides : Spearman `log(vues)` vs `log(abonnés)` = 0,225.

---

### 3.2 Historique 2020 (`.4-years-ago/`)

**Structure.** 5 fichiers propres (même schéma de 13 colonnes) : `sug_users_vids1..4.csv` + `top_users_vids.csv`.
- 54 261 lignes brutes → **50 124 vidéos uniques** (50 124 `id` distincts) et **1 794 créateurs** (`user_name`).
- 1 417 lignes sont des doublons exacts. **4 137 ids apparaissent dans 2 fichiers** : 1 573 avec des métriques d'engagement identiques, **2 564 avec des métriques différentes** (re-scrapes : écarts généralement faibles — ≤ 0,5 % pour 90 % des cas — mais > 10 % pour 80 vidéos). `top_users_vids.csv` contient le plus souvent les compteurs les plus anciens (inférieurs). On ne peut pas considérer ces doublons comme un vrai second snapshot daté.
- Après dédoublonnage (`keep first`) : **50 124 vidéos**, **1 794 créateurs**. Le mapping `sug_users_and_id.csv` (1 729 pseudos → ids) couvre **1 705 créateurs (95,0 %)**.

**Temporalité.** Publications du 01/12/2015 au 08/11/2020 : 98,6 % en 2020, 32,3 % en octobre 2020, 17,3 % sur les 8 premiers jours de novembre 2020, 1,4 % avant 2020. Le scrape a eu lieu juste après le 08/11/2020 01:54 UTC (dernière publication). **Une seule observation par vidéo**, avec des compteurs **cumulés** à cette date → pas de série temporelle, pas de dynamique.

**Qualité.**
- 4 vidéos avec `n_plays = 0` (dont **3 incohérentes** : commentaires > 0 pour 0 vue, créateur `marioaguilar`) → à exclure.
- Zéros : `n_comments` 1 013, `n_shares` 1 475, `n_followers` 70, `video_length` 4 ; `song` manquant 42. Aucune métrique NaN dans les 5 fichiers propres.
- Hashtags au format texte `"['fyp', 'viral']"` : 19 982 lignes vides/`[]` (**39,9 %**), max 21, **17 989 hashtags uniques** ; top : `fyp` 7 723, `foryou` 7 348, `foryoupage` 4 306, `viral` 1 799, `tiktok` 1 655, `trending` 1 607, `duet` 1 416, `comedy` 1 044, `funny` 905, `tiktokindia` 888.
- `song` : 60,6 % de variantes de « original sound » (`original sound`, `sonido original`, `оригинальный звук`, `som original`, `Originalton`, `الصوت الأصلي`…) → à normaliser avant toute analyse.
- Compteurs souvent arrondis (ex. `1 200 000`, `2 400 000`) : précision limitée, cohérente avec l'affichage TikTok.
- Profil des créateurs : abonnés médians **3,1 M** (p10 : 95 100 ; max 97,4 M) ; 224 créateurs seulement ont < 100 k abonnés. Le jeu est donc composé de **gros créateurs**, pas de comptes ordinaires.

**Indicateurs dérivés recalculés (50 120 vidéos avec vues > 0) :**

| Indicateur | Médiane | p90 | p99 |
|---|---:|---:|---:|
| `like_rate` = likes / vues | 14,91 % | 24,40 % | 32,17 % |
| `comment_rate` = commentaires / vues | 0,10 % | 0,42 % | 1,78 % |
| `share_rate` = partages / vues | 0,05 % | 0,28 % | 1,29 % |
| `engagement_rate` = (likes + commentaires + partages) / vues | 15,25 % | 24,90 % | 33,02 % |
| `reach_ratio` = vues / abonnés | 0,159 | 1,022 | 5,716 |

`reach_ratio > 1` pour 10,1 % des vidéos. Corrélations de Spearman avec `log1p(n_plays)` : `n_likes` 0,975 (mécanique, même instant), `n_comments` 0,875, `n_shares` 0,883, `n_followers` **0,743**, `video_length` 0,016, `like_rate` 0,038, `comment_rate` −0,243, `reach_ratio` 0,594.
→ Sur ce panel, la performance brute est d'abord portée par la **taille de l'audience** ; la durée n'a aucune relation linéaire/monotone visible ; les ratios sont surtout des indicateurs de *profil* d'engagement, pas de volume.

**Fichier corrompu `sug_users_vids_all.csv`.** 41 702 lignes, séparateur `;`, IDs au format scientifique Excel (`6,89243E+18`) pour 100 % des lignes (7 767 valeurs d'id uniques factices) et **0 chevauchement** avec les ids propres → inexploitable, à exclure définitivement.

---

### 3.3 TikTok Shop 2026

**Produits** (`tiktok_shop_products_2026.parquet`, 230 × 23) : collectés le 16/12/2026 (14:28 → 16:24 UTC), marché US, devise USD, 24 requêtes `query_source` (~10 produits chacune, ex. `skincare serum`, `wireless earbuds`, `portable blender`, `led strip lights`, `hair curler`…), 209 boutiques, 65 marques (155 NaN). `price_value` : médiane 19,63, max 9 878,70 ; `sold_count` : médiane 164, max 737 471 ; `rating` manquant 59 fois ; `review_count` déclaré totalise 319 715 avis… mais seuls 2 180 avis sont collectés.

**Avis** (`tiktok_shop_reviews_2026.parquet`, 2 180 × 18) : 170 produits couverts sur 230, **max 20 avis par produit** (échantillonnage), publiés du 05/12/2022 au 17/12/2026. Notes : 5★ 1 643 (75,4 %), 4★ 194, 3★ 83, 2★ 45, 1★ 215 (9,9 %). 92,3 % d'achats vérifiés, 18,8 % d'avis incités. Texte vide : 179. Pays : US 99,2 % (18 NaN). `id` unique (2 180) mais `review_id` : 2 114 valeurs uniques et 66 NaN → ne pas utiliser `review_id` comme clé primaire.

**Divers.** `schema.json` décrit ces 2 tables avec des SHA256 **vérifiés conformes**, mais **ne documente pas** `tiktok_trending_videos_2026.parquet`. `sample_1k.csv` est une copie stricte de la table produits (mêmes 230 ids, mêmes colonnes).

**Pertinence projet.** Ce module ne sert pas la prédiction vidéo. Il peut alimenter un module ultérieur « veille produits / voix du client » (NLP des avis) ou des analyses de tendances e-commerce, à condition de vérifier la licence et la représentativité (US uniquement, 24 catégories, 20 avis/produit max).

---

### 3.4 Fichiers à écarter

| Fichier | Raison | Action |
|---|---|---|
| `.4-years-ago/sug_users_vids_all.csv` | IDs corrompus, doublons massifs, aucun id exploitable | Exclure du pipeline (déplacer dans `_quarantine/`) |
| `.2026/Search_17397957926211a.csv` | 10 tweets X du 17/02/2025 — aucun rapport avec TikTok | Exclure |
| `.2026/sample_1k.csv` | Doublon exact des produits, nom trompeur (230 lignes) | Supprimer / ne pas versionner |
| `.data/~$rnet du projet.docx`, `Docs/~$rnet du projet.docx` | Verrous Word (162 octets) | Supprimer |
| `Docs/Carnet du projet.docx` | Document vide (0 caractère utile) | Restaurer le carnet (le brief texte sert de référence) |

### 3.5 Classement `top_1000_tiktokers.csv` (benchmark non daté)

**Structure.** 1 000 lignes × 9 colonnes (92 232 octets, SHA256 `4616dcbe83dfdabd…`), UTF-8 avec BOM, séparateur `,`. Colonnes : `Rank`, `Username`, `Tiktok Link`, `Name`, `Subscribers Count`, `Views. Avg`, `Likes. Avg`, `Comments. Avg`, `Shares. Avg`. **Aucune colonne de date de capture, de source ni d'URL de vidéo : le fichier n'est pas daté.** `Rank` couvre exactement 1..1000 (unique). Seules valeurs manquantes : `Name` (rangs 491 `carloandsarah`, 687 `iloveyourmomscatt`).

**Identité des créateurs.**
- 3 créateurs sont **dupliqués** avec des valeurs strictement identiques, dans des blocs consécutifs : `nolaymex` (rangs 98 et 101), `annajobling` (99 et 102), `kanebrown` (100 et 103) → **997 créateurs uniques** (dédoublonner sur `Username`).
- `Tiktok Link` est toujours `https://www.tiktok.com/@<handle>` et le handle est égal à `Username` (1000/1000) → colonne redondante.
- `Name` n'est pas une clé : 4 noms sont portés par 2 créateurs différents (`Fernanda` rangs 23 `iamferv` / 192 `ferchugimenez`, `Max Taylor` 93 / 196, `Mikaela Testa` 211 / 950, `Tommy` 289 / 786).

**Métriques.** Les 5 colonnes numériques sont des **chaînes abrégées arrondies** (`23.4M`, `46K`, `560`) : 100 % conformes au format `K/M/B` (1 décimale max ; 915/1000 valeurs décimales pour les abonnés). « Avg » = **moyenne par vidéo** (méthode et fenêtre de calcul inconnues ; ce n'est pas un cumul). Aucune incohérence : `Likes ≤ Views` et `likes + commentaires + partages ≤ vues` sur 1000/1000 lignes. Deux `Comments. Avg = 0` suspects (rangs 390 `zeinabharake`, 600 `sabquesada`).

| Métrique (convertie) | Min | p10 | Médiane | p90 | Max | Moyenne |
|---|---:|---:|---:|---:|---:|---:|
| Abonnés | 3,7 k (`violestt`, rang 543) | 320,0 k | 3,5 M | 15,8 M | 145,9 M (`khaby.lame`, rang 3) | 6,9 M |
| Vues moy. / vidéo | 667,9 k (`alfaanm`, rang 864) | 1,4 M | 2,6 M | 5,4 M | 63,1 M (`badbunny`, rang 1) | 3,33 M |
| Likes moy. / vidéo | 45,7 k | 157,8 k | 304,9 k | 685,2 k | 10,3 M | 399,5 k |
| Commentaires moy. / vidéo | 0 | 820 | 2 000 | 6 700 | 120,9 k | 3 464 |
| Partages moy. / vidéo | 95 | 483 | 1 900 | 8 710 | 108,6 k | 3 649 |

Seulement 413 valeurs d'abonnés distinctes (128 pour les vues moyennes) → beaucoup de quasi-égalités et une précision limitée par l'arrondi. Ratios dérivés (moyennes par vidéo, sans favoris) : `like_rate` médian **12,74 %** (p90 20,50 %, max 37,51 %), `comment_rate` **0,08 %**, `share_rate` **0,07 %**, ER `(L+C+S)/V` médian **13,06 %** (p90 20,73 %, max 38,54 %, 0 > 100 %). Profil plus proche de 2020 (ER 15,25 %) que de 2026 (7,86 % avec favoris).

**Le rang n'est pas explicable.** `Rank` n'est pas un classement par abonnés (Spearman −0,16) ; corrélations de Spearman avec `Rank` : log vues −0,664, log likes −0,703, log commentaires −0,544, log partages −0,441, ER −0,078. Le rang coïncide avec le classement d'une métrique unique dans ≤ 0,7 % des cas (niveau du hasard) → **score de popularité tiers opaque, non reproductible** ; à ne jamais utiliser comme feature ou cible.

**Datation par recoupement.**
- **Avec 2026** : 46 des 997 pseudos existent dans `trending_2026` (122 lignes, 46 auteurs). Pour les 13 auteurs dont `author_followers` est valide, le ratio abonnés 2026 / fichier va de **×1,13** (`dermdoctor`) à **×6,34** (`williesalim`), médian ×1,83 ; aucun n'est inférieur à 1 → le fichier est **antérieur à nov.–déc. 2026**.
- **Avec 2020** : 87 des 997 pseudos existent dans `videos_2020` (77 présents dans le mapping `sug_users_and_id`). Le ratio abonnés 2020 / fichier va de **×0,07** (`aydenmekus`) à **×0,95** (`thehypehouse`), médian ×0,57 ; aucun n'est supérieur à 1 → le fichier est **postérieur à nov. 2020**.
- **Estimation** : millésime compris entre nov. 2020 et déc. 2026, le plus cohérent avec **~mi-2022** (Khaby Lame 145,9 M devant Charli D'Amelio 143,3 M ; Cooper Noriega, rang 4, décédé en juin 2022, encore classé). Estimation non documentée, sans certitude.

**Verdict.** Provenance, licence et date inconnues (même exigence P0 que 2026 et 2020). **Ce ne sont pas des données actuelles d'abonnés** (valeurs figées ~2022, arrondies, top 1000 seulement ; recoupements partiels 4,6 % avec 2026, 8,7 % avec 2020). Le fichier **n'ajoute aucune vidéo, aucune dynamique, aucune feature ni label exploitable** et ne comble aucun des trois constats bloquants. Seul usage envisageable, après validation de la licence : **table de repères / benchmark créateur exploratoire** (isoler les 3 doublons, ne pas utiliser `Rank`), stockée à part dans `core.creator_benchmark`.

---

## 4. Synthèse des anomalies

| Sévérité | Fichier / champ | Constat | Traitement recommandé |
|---|---|---|---|
| 🔴 Critique | 2026 · `_route` × `age_hours`, `author_followers` | 2 blocs de collecte fusionnés ; `0` = manquant ; 908 âges valides, 355 followers valides, **6 lignes avec les deux** | Traiter `0` comme `NULL` ; filtrer/analyser par `_route` ; ne pas utiliser `author_followers` sur 86 % des lignes |
| 🔴 Critique | 2026 · `rank`, `country_rank` | Classements dérivés de `view_count` (Spearman −1,0) | **Exclure des features** (fuite de données) |
| 🔴 Critique | 2026 · `view_count` | 3 lignes plafonnées à `2 147 483 597` (INT32 max − 50) | Exclure ces 3 lignes de toute modélisation |
| 🔴 Critique | 2026 · échantillon | Uniquement des vidéos mega-virales (min 15,4 M vues, médiane 72,1 M), 62 % vérifiées | Ne pas présenter comme représentatif ; aucune classe « faible performance » |
| 🔴 Critique | 2020 · `sug_users_vids_all.csv` | IDs corrompus en notation scientifique | Exclure le fichier |
| 🟠 Élevée | 2026 · `watch_completion_prob` | 112 valeurs > 1 (max 1,2514), 483 zéros | Quarantaine : ne pas utiliser sans documentation |
| 🟠 Élevée | 2020 · doublons | 4 137 ids sur 2 fichiers, 2 564 avec métriques différentes (re-scrapes) | Dédupliquer avec une règle documentée (`keep first` ou `max`) ; ne pas traiter comme série |
| 🟠 Élevée | 2026 + 2020 | 1 seule observation par vidéo | Collecter des snapshots répétés (H+1, H+6, H+24, J+7) |
| 🟠 Élevée | Provenance / licence | Origine et droits inconnus pour les trois sources (2026, 2020, top_1000) | Vérifier avant tout usage commercial ou entraînement |
| 🟠 Élevée | `top_1000_tiktokers.csv` · datation / provenance | Aucune date ni source ; recoupements → ~2022 ; licence inconnue | Ne jamais charger comme abonnés actuels ; benchmark exploratoire uniquement après validation de la licence |
| 🟡 Moyenne | `top_1000_tiktokers.csv` · `Rank` | Score de popularité tiers opaque (Spearman −0,16 avec les abonnés, −0,66 avec log vues) | Quarantaine : ordre d'affichage uniquement, jamais une feature |
| 🟡 Moyenne | `top_1000_tiktokers.csv` · doublons | 3 créateurs dupliqués aux valeurs identiques (rangs 98/101, 99/102, 100/103) → 997 uniques | Dédupliquer sur `Username` ; 1 000 → 997 lignes dans `core.creator_benchmark` |
| 🟡 Moyenne | 2026 · zéros | `duration_ms` 36 zéros ; `comment_count` 4 ; `share_count` 1 ; `save_count` 5 | `0 → NULL` pour `duration_ms` ; zéros légitimes possibles pour les compteurs |
| 🟡 Moyenne | 2026 · `created_at` | 2 formats ISO (`+00:00` / `Z`) | Parser en mode mixte ou utiliser `created_unix` |
| 🟡 Moyenne | 2026 · `engagement_rate_pct` | Inclut les favoris, contrairement à la formule du carnet | Documenter la définition retenue ; recalculer `engagement_rate` hors favoris si besoin |
| 🟡 Moyenne | 2026 · `opening_hook_text` | Identique à `caption` dans 99,8 % des cas | Doublon → supprimer |
| 🟡 Moyenne | 2020 · 3 lignes | Commentaires > 0 pour 0 vue (`marioaguilar`) | Exclure (3 lignes) |
| 🟢 Faible | `top_1000_tiktokers.csv` · qualité | 2 `Name` manquants ; 2 `Comments. Avg = 0` ; valeurs arrondies (413 niveaux d'abonnés distincts) ; homonymes | Ne pas surinterpréter ; jamais clé ; `0 → NULL` pour `Comments. Avg` |
| 🟢 Faible | 2026 · 146 colonnes | URLs, POI (96,4 % vides), options d'interaction, drapeaux quasi constants, codes internes | Ne pas charger dans le feature store |
| 🟢 Faible | `.2026/sample_1k.csv` | Doublon des produits (230 lignes) | Supprimer |
| 🟢 Faible | `Carnet du projet.docx` + verrous | Document vide, verrous Word | Restaurer le carnet ; supprimer les verrous |

---

## 5. Ce que les données permettent (et ne permettent pas)

| Capacité | Statut | Justification |
|---|---|---|
| EDA des contenus viraux 2026 | ✅ Partiel | 2 500 vidéos, 234 variables ; mais seulement 355 lignes avec abonnés, 908 avec âge, 81,8 % avec hashtags |
| EDA historique 2020 | ✅ | 50 124 vidéos / 1 794 créateurs ; millésime 2020, gros créateurs uniquement |
| Benchmark créateur (`top_1000_tiktokers`) | ⚠️ | Repères abonnés / moyennes par vidéo pour 997 créateurs ; non daté (~2022), arrondi, top 1000 seulement ; après validation de la licence uniquement |
| Analyse descriptive des facteurs d'engagement | ⚠️ | Corrélations descriptives possibles ; données transversales, aucune causalité |
| Classification de viralité 0/1/2 | ❌ | Aucune vidéo « faible performance » dans 2026 ; 2020 = top créateurs ; pas de label de niche fiable |
| Régression `views_7d` | ❌ | Aucune observation à H+1/H+6/J+7 ni cible future observée |
| Trend classification / forecasting | ❌ | Pas de série temporelle par hashtag (1 obs / vidéo ; 17 jours de captures ≠ série) |
| Recommendation engine | ⚠️ | Heuristiques possibles à partir de l'EDA ; pas de modèle entraîné |
| NLP des contenus vidéo (caption, hooks) | ✅ 2026 | 2 365 captions non vides, multilingues (50,8 % anglais) |
| NLP des avis Shop | ✅ | 2 180 avis, 170 produits (module séparé) |
| Monitoring des prédictions | ❌ | Aucune donnée future observée pour confronter les prédictions |

---

## 6. Couverture des 15 features du MVP

Le carnet propose un MVP à 15 features avec la cible `views_7d`. Voici leur disponibilité réelle dans les données actuelles.

| # | Feature MVP (carnet) | Tendances 2026 | Historique 2020 | Commentaire |
|---:|---|---|---|---|
| 1 | `video_duration` | ✅ `duration_ms / 1000` (36 zéros → NULL) | ✅ `video_length` (secondes) | |
| 2 | `hashtag_count` | ✅ `len(hashtags)` | ✅ parsing de `hashtags` | |
| 3 | `description_length` | ✅ `len(caption)` | ❌ | Aucune description en 2020 |
| 4 | `hour_published` | ✅ `created_unix` → UTC | ✅ `create_time` → UTC | |
| 5 | `day_of_week` | ✅ `created_unix` → UTC | ✅ `create_time` → UTC | |
| 6 | `creator_followers` | ⚠️ 355 / 2 500 lignes (14,2 %), 197 auteurs | ✅ `n_followers` | 0 = manquant en 2026 |
| 7 | `views_1h` | ❌ | ❌ | Aucun snapshot H+1 |
| 8 | `likes_1h` | ❌ | ❌ | |
| 9 | `comments_1h` | ❌ | ❌ | |
| 10 | `shares_1h` | ❌ | ❌ | |
| 11 | `like_rate_1h` | ❌ | ❌ | Version cumulée ✅ (`like_count / view_count` ; `n_likes / n_plays`) |
| 12 | `comment_rate_1h` | ❌ | ❌ | Version cumulée ✅ |
| 13 | `share_rate_1h` | ❌ | ❌ | Version cumulée ✅ |
| 14 | `views_growth_6h` | ❌ | ❌ | |
| 15 | `engagement_velocity` | ❌ | ❌ | |
| — | **Cible `views_7d`** | ❌ | ❌ | Aucune observation future |

**Bilan : 5 features sur 15 entièrement disponibles en 2026 (+1 partielle) ; 5 sur 15 en 2020 ; 0 feature temporelle ; 0 cible `views_7d`.**

**L'ajout de `top_1000_tiktokers.csv` ne change pas ce bilan** : le fichier ne contient ni vidéo, ni date, ni dynamique ; il ne rend pas `creator_followers` disponible pour 2026 (repères ~2022, arrondis, non datés).

Features statiques de substitution calculables dès aujourd'hui (à documenter dans le dictionnaire) : `like_rate`, `comment_rate`, `share_rate`, `save_rate` (2026), `engagement_rate`, `reach_ratio` / `views_to_followers_ratio`, `views_per_hour` (2026, 908 lignes), `days_since_publish` (2026, 908 lignes), `has_captions`, `sound_is_original`, `author_verified`, `media_type`, nombre de hashtags, termes de hashtags (one-hot / TF-IDF), longueur de caption, heure/jour.

---

## 7. Risques & conformité

1. **Provenance et licence inconnues (risque n° 1).** Les routes `_route` du fichier 2026 (`/v1/feed`, `/v1/music`, `/v1/user/posts`, `/v1/hashtag`, `hashtag.posts_fresh`…) évoquent des endpoints d'API non publics / non officiels plutôt que l'API officielle TikTok (qui n'expose pas ce type de flux). Le jeu 2020 provient vraisemblablement d'un dataset public de type Kaggle, sans licence fournie. `top_1000_tiktokers.csv` ne porte ni source, ni date, ni licence (classement tiers probablement compilé vers 2022). **Avant tout usage commercial** : identifier la source exacte, la licence, les conditions d'utilisation, et la base légale (RGPD) pour les pseudos, identifiants créateurs, bios et contenus.
2. **Données personnelles.** Pseudos, identifiants créateurs, bios, textes d'avis (pseudos hachés pour `reviewer_hash`) → prévoir minimisation, durée de conservation, registre RGPD, et ne pas exposer les données brutes dans le SaaS.
3. **Biais de sélection.** 2026 = vidéos déjà mega-virales ; 2020 = créateurs « top/suggested » ; `top_1000_tiktokers` = top 1000 seulement (abonnés médians 3,5 M). Un modèle entraîné dessus ne généralise pas aux PME / créateurs moyens, cible commerciale naturelle du SaaS. Toute promesse de « prédiction de viralité » sur ces données serait trompeuse.
4. **Zéros ambigus.** De nombreux champs utilisent `0` pour « non collecté » (`age_hours`, `author_followers`, `duration_ms`, `watch_completion_prob`…). Les traiter comme de vrais zéros fausserait les statistiques et les modèles.
5. **Fuite de données.** `rank`, `country_rank`, et les métriques d'engagement contemporaines des vues ne doivent pas devenir des features pour une cible liée aux vues.
6. **Fichiers corrompus / doublons** : ne jamais ingérer `sug_users_vids_all.csv` ni `sample_1k.csv` dans le pipeline.
7. **Benchmark non daté** : `top_1000_tiktokers.csv` (~2022, arrondi) ne doit jamais alimenter `core.creator_snapshot` ni les features ; stockage isolé dans `core.creator_benchmark`, sans clé étrangère vers `core.dim_creator`.

---

## 8. Recommandations — prochaines actions

| Priorité | Action | Livrable |
|---|---|---|
| **P0 — bloquant** | Documenter la **provenance, la licence et les conditions d'utilisation** des 3 sources (2026, 2020, top 1000) ; ne rien entraîner pour le commercial avant validation | Fiche de provenance par fichier (source, date, méthode, licence, base légale) |
| **P0 — critique** | **Démarrer la collecte longitudinale** : suivre un échantillon de vidéos (comptes connectés avec autorisation via Login Kit / Display API, ou accès Research API) et enregistrer des snapshots programmés à **H+1, H+6, H+24, J+3, J+7** (vidéo, capturé_à, âge, vues, likes, commentaires, partages, favoris, source). Suivre aussi les **hashtags et sons** au niveau agrégé quotidien | Spec de collecte + scheduler + table `fact_video_snapshot` alimentée |
| **P0 — critique** | **Nettoyer / normaliser l'existant** : split 2026 par `_route`, `0 → NULL` documenté, exclusion des 3 lignes plafonnées, dédoublonnage 2020, parsing des hashtags et des dates, exclusion des fichiers corrompus ; isoler `top_1000_tiktokers.csv` (997 créateurs, benchmark non daté) | Tables `clean` en Parquet + chargement PostgreSQL (`Docs/schema_v0.sql`) |
| **P1** | **EDA ciblée** sur features statiques (2026 viral + 2020 historique) : distributions, segments, hashtags, heures, formats ; rapport avec mises en garde | Notebook / rapport EDA |
| **P1** | **Baseline ML « bac à sable »** sur 2020 uniquement, pour valider la méthode et la chaîne MLOps (cible : surperformance = vues / abonnés ou classe de reach ; split temporel) — étiqueté « prototype historique, non commercial » | Pipeline d'entraînement + évaluation |
| **P2** | Définir le **premier livrable SaaS** : « Content Performance Analyzer » (analyse de contenu + recommandations heuristiques) en attendant les données longitudinales ; décider du sort du module Shop dans le MVP | Périmètre MVP v0 validé |

**Ce qu'il faut arrêter de promettre tant que la collecte longitudinale n'existe pas :** prédiction de `views_7d`, détection de tendances émergentes, forecast de hashtags, classification de viralité par niche.

---

## 9. Décisions à prendre

1. **Provenance / licence** : peut-on utiliser les sources 2026, 2020 et top 1000 pour un produit commercial ? Sinon, faut-il les traiter comme de simples données d'exploration ?
2. **Cible prioritaire** : `views_7d` (nécessite la collecte longitudinale) ou, à court terme, un score statique de performance / d'engagement ?
3. **Stratégie de collecte** : API officielle avec comptes autorisés (Login Kit / Display API) ? Accès Research API ? Partenaires de données ? Quelle fréquence de snapshots ?
4. **Définition de la « viralité »** : par niche et taille de compte (seuils à fixer), ou par surperformance relative (vues / abonnés) ?
5. **Module Shop** : le garder dans le MVP (veille produits / avis) ou le reporter ?
6. **Nettoyage du dépôt** : confirmer la mise en quarantaine des fichiers listés en §3.4 et la suppression des verrous Word.
7. **`top_1000_tiktokers.csv`** : le conserver comme simple table de repères (benchmark exploratoire non daté, isolé dans `core.creator_benchmark`) après validation de la provenance, ou l'écarter ?

---

## Annexe — reproduire l'audit

```powershell
python scripts/audit_data.py
# export JSON optionnel :
python scripts/audit_data.py --json Docs/audit_report.json
```

Le script `scripts/audit_data.py` lit `.data/` sans le modifier et affiche : inventaire (tailles, SHA256, dimensions), contrôles de cohérence du fichier 2026 (blocs `_route`, formules dérivées, fuites, plafond), statistiques 2020 (dédoublonnage, qualité, indicateurs), contrôles Shop (jointures, notes, doublons, SHA256 du schéma), audit du benchmark `top_1000_tiktokers.csv` (doublons, formats, sémantique du rang, recoupements 2026 / 2020).
