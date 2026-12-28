-- ============================================================================
--  TikTok AI Intelligence — Schéma PostgreSQL cible v0
--  ---------------------------------------------------------------------------
--  Phase      : Phase 1 — Cadrage (Étape 1 « Identifier les données »)
--  Version    : 0.1 — BROUILLON À VALIDER (28/12/2026)
--  Cible      : PostgreSQL >= 14 ; base vierge (les CREATE ne sont pas idempotents)
--  Compagnon   : Docs/02_Data_Dictionary.md (§3) et Docs/data_dictionary.csv
--
--  Principes
--    * Séparer le STABLE (dim_*) du DATÉ (fact_*_snapshot) pour permettre la
--      collecte longitudinale (H+1, H+6, H+24, J+3, J+7) sans refonte.
--    * Un seul fait vidéo par couple (video_id, captured_at) : UNIQUE garantit
--      l'idempotence des collectes et l'unicité de l'observation.
--    * Tous les horodatages sont en TIMESTAMPTZ (UTC).
--    * Les identifiants TikTok (vidéo, créateur, son, produit) sont des TEXT :
--      ils dépassent la précision d'un BIGINT JavaScript et ne doivent pas
--      être manipulés comme des nombres. Préfixe de source recommandé pour
--      éviter toute collision d'espaces d'IDs : « tt2026: », « tt2020: »,
--      « tt2020u: » (créateur sans id numérique).
--    * Les « 0 = manquant » des fichiers sources sont convertis en NULL à
--      l'ingestion (age_hours, author_followers, duration_ms, etc.).
--    * is_synthetic distingue les lignes importées / patchées / simulées des
--      observations réellement collectées.
--    * source ∈ {tiktok_display_api, tiktok_research_api, import_2026,
--                import_2020, synthetic} ; 'import_top1000' est réservé à
--                core.creator_benchmark (benchmark non daté, ~2022).
--    * top_1000_tiktokers.csv (classement tiers non daté, arrondi) est isolé
--      dans core.creator_benchmark : jamais dans core.creator_snapshot
--      (pas de captured_at fiable), jamais une feature ni un label.
--    * rank et country_rank (fuites dérivées de view_count) ne sont PAS
--      chargés dans le schéma cible.
--    * Les colonnes « drop » du dictionnaire (146 colonnes 2026 : URLs,
--      options d'interaction, POI, codes internes…) ne sont pas chargées.
--
--  Schémas : core (vidéos, créateurs, snapshots, benchmark) · shop (produits,
--            avis) · ml (prédictions et suivi de modèle)
-- ============================================================================

BEGIN;

CREATE SCHEMA IF NOT EXISTS core;
CREATE SCHEMA IF NOT EXISTS shop;
CREATE SCHEMA IF NOT EXISTS ml;

COMMENT ON SCHEMA core IS 'Données vidéo et créateurs : dimensions + snapshots datés (collecte longitudinale).';
COMMENT ON SCHEMA shop IS 'Module TikTok Shop 2026 : produits et avis (séparé du module vidéo).';
COMMENT ON SCHEMA ml IS 'Prédictions des modèles et suivi des valeurs réalisées.';

-- ============================================================================
--  1) SCHÉMA core
-- ============================================================================

-- ----------------------------------------------------------------------------
--  core.dim_creator — 1 ligne = 1 créateur
-- ----------------------------------------------------------------------------
CREATE TABLE core.dim_creator (
    creator_id    TEXT PRIMARY KEY,                -- author_id (2026) / id via mapping (2020)
    username      TEXT,                            -- pseudonyme (author_username / user_name)
    sec_id        TEXT,                            -- author_sec_id (2026 uniquement)
    display_name  TEXT,                            -- author_display_name (2026 uniquement)
    source        TEXT NOT NULL
                  CHECK (source IN ('tiktok_display_api', 'tiktok_research_api',
                                    'import_2026', 'import_2020', 'synthetic')),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

COMMENT ON TABLE  core.dim_creator IS 'Référentiel des créateurs (identité). Attributs datés → core.creator_snapshot.';
COMMENT ON COLUMN core.dim_creator.creator_id IS 'Identifiant stable du créateur (TEXT). 2026 : author_id, sinon « tt2026u:<username> » (31 lignes ; 3 lignes sans identité créateur → creator_id NULL sur dim_video). 2020 : id numérique (mapping sug_users_and_id, 95,0 %), sinon « tt2020u:<username> ».';
COMMENT ON COLUMN core.dim_creator.username   IS 'Pseudonyme TikTok (peut changer dans le temps ; non unique).';

CREATE INDEX ix_dim_creator_username ON core.dim_creator (username);

-- ----------------------------------------------------------------------------
--  core.creator_snapshot — 1 ligne = 1 créateur × 1 capture
-- ----------------------------------------------------------------------------
CREATE TABLE core.creator_snapshot (
    creator_id        TEXT NOT NULL REFERENCES core.dim_creator (creator_id),
    captured_at       TIMESTAMPTZ NOT NULL,        -- snapshot_at (2026) / date de scrape 2020 (à confirmer)
    follower_count    BIGINT CHECK (follower_count >= 0),     -- author_followers / n_followers (0 → NULL)
    following_count   BIGINT CHECK (following_count >= 0),    -- author_following_count (0 → NULL)
    total_like_count  BIGINT CHECK (total_like_count >= 0),   -- author_total_likes / n_total_likes (0 → NULL)
    video_count       BIGINT CHECK (video_count >= 0),        -- author_post_count / n_total_vids (0 → NULL)
    is_verified       BOOLEAN,                                -- author_verified (2026 uniquement)
    source            TEXT NOT NULL
                      CHECK (source IN ('tiktok_display_api', 'tiktok_research_api',
                                        'import_2026', 'import_2020', 'synthetic')),
    is_synthetic      BOOLEAN NOT NULL DEFAULT FALSE,
    loaded_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (creator_id, captured_at)
);

COMMENT ON TABLE  core.creator_snapshot IS 'Compteurs créateur datés : 1 ligne = 1 créateur × 1 capture. En 2026, author_followers n''est valide que sur 355 lignes / 197 auteurs (bloc détail).';
COMMENT ON COLUMN core.creator_snapshot.follower_count IS 'Abonnés au moment de la capture. 0 dans la source = non collecté → NULL.';
COMMENT ON COLUMN core.creator_snapshot.is_verified IS 'Badge de vérification (disponible même quand les compteurs sont à 0).';

CREATE INDEX ix_creator_snapshot_captured ON core.creator_snapshot (captured_at);

-- ----------------------------------------------------------------------------
--  core.creator_benchmark — 1 ligne = 1 créateur × 1 source de classement tiers
--  Benchmark NON DATÉ (top_1000_tiktokers.csv, estimé ~2022), valeurs arrondies.
--  ⚠️ Table isolée : jamais chargée dans core.creator_snapshot (pas de
--  captured_at fiable), jamais utilisée comme feature ni comme label.
-- ----------------------------------------------------------------------------
CREATE TABLE core.creator_benchmark (
    source           TEXT NOT NULL
                     CHECK (source IN ('import_top1000')),
    username         TEXT NOT NULL,                -- pseudonyme normalisé (minuscules), après dédoublonnage
    rank             INTEGER CHECK (rank > 0),     -- rang tiers OPAQUE (quarantaine : affichage uniquement)
    display_name     TEXT,                         -- Name (2 NaN)
    follower_count   BIGINT CHECK (follower_count >= 0),   -- Subscribers Count (arrondi, non daté)
    avg_views        BIGINT CHECK (avg_views >= 0),        -- Views. Avg (moyenne par vidéo, arrondie)
    avg_likes        BIGINT CHECK (avg_likes >= 0),        -- Likes. Avg
    avg_comments     BIGINT CHECK (avg_comments >= 0),     -- Comments. Avg (0 suspect sur 2 créateurs)
    avg_shares       BIGINT CHECK (avg_shares >= 0),       -- Shares. Avg
    period_estimate  TEXT,                         -- ex. '~2022 (estimé par recoupement, non documenté)'
    is_rounded       BOOLEAN NOT NULL DEFAULT TRUE,        -- valeurs d'origine arrondies (K/M, 1 décimale)
    loaded_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (source, username),
    CONSTRAINT uq_creator_benchmark_rank UNIQUE (source, rank)
);

COMMENT ON TABLE  core.creator_benchmark IS 'Benchmark créateur NON DATÉ (top_1000_tiktokers.csv) : 1 000 lignes brutes → 997 créateurs uniques (3 doublons exacts écartés). Millésime estimé ~2022 par recoupement (abonnés 2020 = ×0,07–×0,95 ; abonnés 2026 = ×1,13–×6,34). Repère exploratoire uniquement, après validation de la provenance.';
COMMENT ON COLUMN core.creator_benchmark.rank IS 'Rang fourni par la source (1 à 1000) : score de popularité opaque, non reproductible (Spearman −0,16 avec les abonnés, −0,66 avec log vues). Quarantaine : jamais une feature.';
COMMENT ON COLUMN core.creator_benchmark.follower_count IS 'Subscribers Count converti (K/M/B). Arrondi, non daté, top 1000 seulement → jamais des abonnés actuels.';
COMMENT ON COLUMN core.creator_benchmark.avg_views IS 'Views. Avg converti : moyenne par vidéo (méthode et fenêtre inconnues, pas un cumul).';
COMMENT ON COLUMN core.creator_benchmark.period_estimate IS 'Estimation documentaire (~2022) : aucune date dans le fichier source ; NULL si inconnue.';
COMMENT ON COLUMN core.creator_benchmark.is_rounded IS 'TRUE : valeurs sources au format abrégé (1 décimale max, ex. 23.4M) → précision limitée.';

CREATE INDEX ix_creator_benchmark_username ON core.creator_benchmark (username);

-- ----------------------------------------------------------------------------
--  core.dim_sound — 1 ligne = 1 son / musique
-- ----------------------------------------------------------------------------
CREATE TABLE core.dim_sound (
    sound_id      TEXT PRIMARY KEY,                -- sound_id (2026) ; pas d'identifiant de son en 2020
    title         TEXT,                            -- sound_title / song
    author        TEXT,                            -- sound_author
    is_original   BOOLEAN,                         -- sound_is_original (2026) ; à normaliser pour 2020 (« original sound » 60,6 %)
    source        TEXT NOT NULL
                  CHECK (source IN ('tiktok_display_api', 'tiktok_research_api',
                                    'import_2026', 'import_2020', 'synthetic')),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

COMMENT ON TABLE core.dim_sound IS 'Référentiel des sons. 2026 : 1 988 sound_id uniques. 2020 : titre seul, pas d''identifiant de son (non chargé dans dim_sound en v0).';

-- ----------------------------------------------------------------------------
--  core.dim_video — 1 ligne = 1 vidéo (attributs stables)
-- ----------------------------------------------------------------------------
CREATE TABLE core.dim_video (
    video_id        TEXT PRIMARY KEY,              -- video_id (= aweme_id) ; 2020 : « tt2020: » || id
    creator_id      TEXT REFERENCES core.dim_creator (creator_id),
    sound_id        TEXT REFERENCES core.dim_sound (sound_id),
    published_at    TIMESTAMPTZ NOT NULL,          -- created_unix / create_time (epoch secondes, UTC)
    duration_sec    INTEGER CHECK (duration_sec >= 0),  -- duration_ms / 1000 (0 → NULL) ; video_length (2020)
    caption         TEXT,                          -- caption (2026) ; absent en 2020
    language        TEXT,                          -- language (2026) : en 50,8 %, 'un' 20,4 %, vide 8,8 %
    region          TEXT,                          -- region du flux (2026) : 110 régions, US 37,3 %
    media_type      TEXT                           -- media_type (2026) ; 'video' pour 2020
                    CHECK (media_type IS NULL OR media_type IN ('video', 'duet_or_stitch', 'photo_carousel')),
    content_type    TEXT,                          -- content_type (2026, 35,1 % vide)
    is_slideshow    BOOLEAN,                       -- is_slideshow (2026)
    has_captions    BOOLEAN,                       -- has_captions (2026) : 18,0 % vrai
    is_ai_generated BOOLEAN,                       -- created_by_ai_flag (2026) : 43 vrais
    source          TEXT NOT NULL                  -- source de la PREMIÈRE observation de la vidéo
                    CHECK (source IN ('tiktok_display_api', 'tiktok_research_api',
                                      'import_2026', 'import_2020', 'synthetic')),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

COMMENT ON TABLE  core.dim_video IS 'Dimensions vidéo : attributs stables (contenu, format, auteur, son). Les compteurs datés sont dans core.fact_video_snapshot.';
COMMENT ON COLUMN core.dim_video.video_id IS 'Identifiant TikTok de la vidéo (TEXT). 2026 : video_id (= aweme_id, 2 500 uniques). 2020 : préfixe « tt2020: » recommandé.';
COMMENT ON COLUMN core.dim_video.creator_id IS 'Créateur (FK). NULL autorisé : 34 lignes 2026 sans author_id (31 rattachées via tt2026u:<username>, 3 sans identité créateur).';
COMMENT ON COLUMN core.dim_video.duration_sec IS 'Durée en secondes. 2026 : duration_ms / 1000 (36 zéros → NULL ; médiane 23,9 s). 2020 : video_length (4 zéros → NULL ; médiane 15 s).';
COMMENT ON COLUMN core.dim_video.caption IS 'Légende (2026). opening_hook_text (doublon à 99,8 %) n''est pas chargé.';
COMMENT ON COLUMN core.dim_video.is_ai_generated IS 'Contenu créé par IA (created_by_ai_flag, 1,7 % vrai).';
COMMENT ON COLUMN core.dim_video.region IS 'Région du flux dans lequel la vidéo a été observée (2026).';

CREATE INDEX ix_dim_video_creator    ON core.dim_video (creator_id);
CREATE INDEX ix_dim_video_sound      ON core.dim_video (sound_id);
CREATE INDEX ix_dim_video_published  ON core.dim_video (published_at);

-- ----------------------------------------------------------------------------
--  core.dim_hashtag — 1 ligne = 1 hashtag normalisé
-- ----------------------------------------------------------------------------
CREATE TABLE core.dim_hashtag (
    hashtag_id   BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    hashtag      TEXT NOT NULL UNIQUE,             -- minuscules, sans '#', normalisé à l'ingestion
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

COMMENT ON TABLE  core.dim_hashtag IS 'Référentiel des hashtags normalisés (minuscules, sans #). 2026 : 6 891 uniques ; 2020 : 17 989 uniques.';
COMMENT ON COLUMN core.dim_hashtag.hashtag IS 'Forme normalisée du hashtag (clé naturelle).';

-- ----------------------------------------------------------------------------
--  core.bridge_video_hashtag — 1 ligne = 1 vidéo × 1 hashtag
-- ----------------------------------------------------------------------------
CREATE TABLE core.bridge_video_hashtag (
    video_id    TEXT   NOT NULL REFERENCES core.dim_video (video_id),
    hashtag_id  BIGINT NOT NULL REFERENCES core.dim_hashtag (hashtag_id),
    position    SMALLINT CHECK (position >= 0),    -- ordre d'apparition dans la légende (optionnel)
    PRIMARY KEY (video_id, hashtag_id)
);

COMMENT ON TABLE core.bridge_video_hashtag IS 'Association vidéo ↔ hashtags (0..n par vidéo). 2026 : 455 vidéos sans hashtag (18,2 %) ; 2020 : 39,9 %.';

CREATE INDEX ix_bridge_video_hashtag_hashtag ON core.bridge_video_hashtag (hashtag_id);

-- ----------------------------------------------------------------------------
--  core.fact_video_snapshot — FAIT CENTRAL : 1 ligne = 1 vidéo × 1 capture
-- ----------------------------------------------------------------------------
CREATE TABLE core.fact_video_snapshot (
    snapshot_id       BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,  -- équivalent moderne de BIGSERIAL
    video_id          TEXT NOT NULL REFERENCES core.dim_video (video_id),
    captured_at       TIMESTAMPTZ NOT NULL,        -- snapshot_at (2026) / date de scrape ~08/11/2020 (à confirmer)
    age_hours         NUMERIC(12,4) CHECK (age_hours >= 0),  -- (captured_at − published_at) en heures ; 0 → NULL
    view_count        BIGINT CHECK (view_count >= 0),        -- view_count (2026) / n_plays (2020)
    like_count        BIGINT CHECK (like_count >= 0),        -- like_count / n_likes
    comment_count     BIGINT CHECK (comment_count >= 0),     -- comment_count / n_comments
    share_count       BIGINT CHECK (share_count >= 0),       -- share_count / n_shares
    save_count        BIGINT CHECK (save_count >= 0),        -- save_count (2026 seulement ; NULL en 2020)
    download_count    BIGINT CHECK (download_count >= 0),    -- download_count (2026 seulement)
    source            TEXT NOT NULL
                      CHECK (source IN ('tiktok_display_api', 'tiktok_research_api',
                                        'import_2026', 'import_2020', 'synthetic')),
    collection_route  TEXT,                        -- _route (2026) : 13 valeurs ; distingue bloc fresh (908) / détail (1 592)
    is_synthetic      BOOLEAN NOT NULL DEFAULT FALSE,
    loaded_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- Unicité de l'observation : 1 seule ligne par vidéo et par instant de capture
    CONSTRAINT uq_fact_video_snapshot UNIQUE (video_id, captured_at),
    -- Cohérence temporelle de base : âge non négatif déjà couvert ; au moins une métrique présente
    CONSTRAINT ck_fact_video_snapshot_metrics
        CHECK (view_count IS NOT NULL OR like_count IS NOT NULL OR comment_count IS NOT NULL
               OR share_count IS NOT NULL OR save_count IS NOT NULL)
);

COMMENT ON TABLE  core.fact_video_snapshot IS 'Fait central : compteurs vidéo observés à captured_at. Permet la collecte longitudinale (H+1, H+6, H+24, J+3, J+7) et le calcul des features/cibles temporelles.';
COMMENT ON COLUMN core.fact_video_snapshot.captured_at IS 'Horodatage UTC de la capture. 2026 (import) : snapshot_at, 22/11/2026 20:54 → 13/12/2026 16:53 UTC.';
COMMENT ON COLUMN core.fact_video_snapshot.age_hours IS 'Âge de la vidéo à la capture, en heures = (captured_at − published_at) / 3600. 2026 : valide sur 908/2 500 lignes (bloc fresh uniquement) ; 0 dans la source → NULL.';
COMMENT ON COLUMN core.fact_video_snapshot.view_count IS 'Vues cumulées à captured_at. 2026 : 3 lignes plafonnées à 2 147 483 597 (exclues de la modélisation). Cible / descriptif, jamais feature au même instant.';
COMMENT ON COLUMN core.fact_video_snapshot.collection_route IS 'Route de collecte d''origine (2026 : _route). À conserver : explique les zéros (age_hours, author_followers).';
COMMENT ON COLUMN core.fact_video_snapshot.save_count IS 'Favoris / enregistrements. Disponible en 2026 uniquement (NULL pour 2020).';

-- Index de travail : série temporelle par vidéo (âge) et balayage par date de capture
CREATE INDEX ix_fact_video_snapshot_video_age ON core.fact_video_snapshot (video_id, age_hours);
CREATE INDEX ix_fact_video_snapshot_captured  ON core.fact_video_snapshot (captured_at);

-- ----------------------------------------------------------------------------
--  core.fact_hashtag_snapshot — 1 ligne = 1 hashtag × 1 capture (agrégat quotidien)
-- ----------------------------------------------------------------------------
CREATE TABLE core.fact_hashtag_snapshot (
    hashtag_id     BIGINT NOT NULL REFERENCES core.dim_hashtag (hashtag_id),
    captured_at    TIMESTAMPTZ NOT NULL,           -- capture quotidienne (UTC)
    video_count    INTEGER CHECK (video_count >= 0),   -- nb de vidéos suivies portant le hashtag
    total_views    BIGINT CHECK (total_views >= 0),    -- somme des vues cumulées des vidéos suivies
    top_video_id   TEXT REFERENCES core.dim_video (video_id),  -- vidéo la plus vue du hashtag
    source         TEXT NOT NULL
                   CHECK (source IN ('tiktok_display_api', 'tiktok_research_api',
                                     'import_2026', 'import_2020', 'synthetic')),
    is_synthetic   BOOLEAN NOT NULL DEFAULT FALSE,
    loaded_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (hashtag_id, captured_at)
);

COMMENT ON TABLE  core.fact_hashtag_snapshot IS 'Agrégat quotidien par hashtag pour le suivi de tendances (hashtag_views_growth_7d, forecasting). Non alimenté par les données actuelles (1 seule observation par vidéo).';
COMMENT ON COLUMN core.fact_hashtag_snapshot.total_views IS 'Somme des vues cumulées des vidéos suivies portant le hashtag à captured_at.';

CREATE INDEX ix_fact_hashtag_snapshot_captured ON core.fact_hashtag_snapshot (captured_at);

-- ============================================================================
--  2) SCHÉMA shop
-- ============================================================================

-- ----------------------------------------------------------------------------
--  shop.dim_product — 1 ligne = 1 produit
-- ----------------------------------------------------------------------------
CREATE TABLE shop.dim_product (
    product_id    TEXT PRIMARY KEY,                -- id (source 2026) : 230 produits
    name          TEXT,                            -- name
    shop_id       TEXT,                            -- shop_id (209 boutiques)
    shop_name     TEXT,                            -- shop_name
    brand_name    TEXT,                            -- brand_name (65 marques ; 155 NaN)
    query_source  TEXT,                            -- requête de recherche (24 valeurs, ~10 produits chacune)
    source        TEXT NOT NULL DEFAULT 'import_2026'
                  CHECK (source IN ('tiktok_display_api', 'tiktok_research_api',
                                    'import_2026', 'import_2020', 'synthetic')),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

COMMENT ON TABLE  shop.dim_product IS 'Produits TikTok Shop 2026 (US, USD). 230 produits, 24 requêtes query_source.';
COMMENT ON COLUMN shop.dim_product.query_source IS 'Requête de recherche ayant servi à collecter le produit ; sert de catégorie de fait approchée.';

CREATE INDEX ix_dim_product_shop ON shop.dim_product (shop_id);

-- ----------------------------------------------------------------------------
--  shop.fact_product_snapshot — 1 ligne = 1 produit × 1 capture
-- ----------------------------------------------------------------------------
CREATE TABLE shop.fact_product_snapshot (
    product_id            TEXT NOT NULL REFERENCES shop.dim_product (product_id),
    captured_at           TIMESTAMPTZ NOT NULL,    -- captured_at_utc (16/12/2026)
    price_value           NUMERIC(12,2) CHECK (price_value >= 0),            -- USD
    original_price_value  NUMERIC(12,2) CHECK (original_price_value >= 0),   -- prix barré (83 NaN)
    currency              CHAR(3),                 -- USD pour 230/230
    sold_count            BIGINT CHECK (sold_count >= 0),      -- unités vendues déclarées
    rating                NUMERIC(3,2) CHECK (rating BETWEEN 0 AND 5),      -- 59 NaN
    review_count          INTEGER CHECK (review_count >= 0),   -- avis déclarés (somme 319 715)
    promotion_labels      TEXT[],                  -- ex. 'Free shipping' (38 NaN)
    source                TEXT NOT NULL
                          CHECK (source IN ('tiktok_display_api', 'tiktok_research_api',
                                            'import_2026', 'import_2020', 'synthetic')),
    is_synthetic          BOOLEAN NOT NULL DEFAULT FALSE,
    loaded_at             TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (product_id, captured_at)
);

COMMENT ON TABLE  shop.fact_product_snapshot IS 'Snapshot produit : prix, ventes, note et nb d''avis déclarés à captured_at. Un seul snapshot par produit aujourd''hui.';
COMMENT ON COLUMN shop.fact_product_snapshot.review_count IS 'Nombre d''avis déclaré par la source (ne pas confondre avec le nombre d''avis effectivement collectés dans shop.fact_review).';

-- ----------------------------------------------------------------------------
--  shop.fact_review — 1 ligne = 1 avis
-- ----------------------------------------------------------------------------
CREATE TABLE shop.fact_review (
    review_sk             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_row_id         TEXT NOT NULL,           -- colonne « id » de la source (2 180 uniques) → clé d'idempotence d'import
    review_id             TEXT,                    -- review_id TikTok : NON unique (2 114 uniques, 66 NULL) → attribut, pas une clé
    product_id            TEXT NOT NULL REFERENCES shop.dim_product (product_id),
    posted_at             TIMESTAMPTZ,             -- posted_at (05/12/2022 → 17/12/2026)
    rating                SMALLINT NOT NULL CHECK (rating BETWEEN 1 AND 5),
    review_text           TEXT,                    -- text (179 vides)
    country               TEXT,                    -- country (US 99,2 % ; 18 NaN)
    is_verified_purchase  BOOLEAN,                 -- is_verified_purchase (92,3 % vrai)
    is_incentivized       BOOLEAN,                 -- is_incentivized (18,8 % vrai → à filtrer / pondérer)
    reviewer_hash         TEXT,                    -- hash du pseudonyme (pseudonymisé)
    variant               TEXT,                    -- variante achetée (85 NaN)
    sku_id                TEXT,                    -- sku_id (656 NaN)
    captured_at           TIMESTAMPTZ NOT NULL,    -- captured_at_utc (16–17/12/2026)
    source                TEXT NOT NULL
                          CHECK (source IN ('tiktok_display_api', 'tiktok_research_api',
                                            'import_2026', 'import_2020', 'synthetic')),
    loaded_at             TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_shop_fact_review_source UNIQUE (source, source_row_id)
);

COMMENT ON TABLE  shop.fact_review IS 'Avis produits TikTok Shop 2026 : 2 180 avis, 170 produits (max 20 avis/produit), US 99,2 %. Avis incités 18,8 % à filtrer ou pondérer.';
COMMENT ON COLUMN shop.fact_review.source_row_id IS 'Identifiant de ligne de la source (colonne id), unique par source ; clé d''idempotence des imports.';
COMMENT ON COLUMN shop.fact_review.review_id IS 'review_id fourni par la source : non unique et troué (66 NULL) → simple attribut.';
COMMENT ON COLUMN shop.fact_review.reviewer_hash IS 'Pseudonyme haché (pseudonymisation) ; donnée personnelle à minimiser.';

CREATE INDEX ix_fact_review_product ON shop.fact_review (product_id, posted_at);
CREATE INDEX ix_fact_review_posted  ON shop.fact_review (posted_at);

-- ============================================================================
--  3) SCHÉMA ml
-- ============================================================================

-- ----------------------------------------------------------------------------
--  ml.video_prediction — 1 ligne = 1 prédiction (modèle × vidéo × cible × horizon × date)
-- ----------------------------------------------------------------------------
CREATE TABLE ml.video_prediction (
    prediction_id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    video_id              TEXT NOT NULL REFERENCES core.dim_video (video_id),
    model_name            TEXT NOT NULL,           -- ex. 'baseline_2020', 'views_7d_gbdt'
    model_version         TEXT NOT NULL,           -- ex. '0.1.0', hash de run MLflow
    predicted_at          TIMESTAMPTZ NOT NULL,    -- date/heure de la prédiction (UTC)
    horizon_hours         INTEGER NOT NULL CHECK (horizon_hours > 0),  -- ex. 1, 6, 24, 168
    target_name           TEXT NOT NULL,           -- ex. 'views_7d', 'views_1h', 'reach_ratio', 'viral_class'
    prediction            DOUBLE PRECISION,        -- valeur prédite (régression) le cas échéant
    prediction_class      TEXT,                    -- classe prédite (classification) le cas échéant
    features_snapshot_id  BIGINT REFERENCES core.fact_video_snapshot (snapshot_id),
                                                   -- snapshot de features utilisé (captured_at <= predicted_at)
    realized_value        DOUBLE PRECISION,        -- valeur réellement observée (remplie a posteriori)
    realized_at           TIMESTAMPTZ,             -- date d'observation de la valeur réalisée (monitoring)
    loaded_at             TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- Unicité : une seule prédiction par vidéo, modèle, version, cible, horizon et instant
    CONSTRAINT uq_ml_video_prediction
        UNIQUE (video_id, model_name, model_version, target_name, horizon_hours, predicted_at),
    -- Au moins une valeur prédite (numérique ou classe)
    CONSTRAINT ck_ml_video_prediction_value
        CHECK (prediction IS NOT NULL OR prediction_class IS NOT NULL)
);

COMMENT ON TABLE  ml.video_prediction IS 'Journal des prédictions : sortie, version de modèle, horizon, snapshot de features ayant servi, puis valeur réalisée pour le monitoring.';
COMMENT ON COLUMN ml.video_prediction.features_snapshot_id IS 'Snapshot de features utilisé ; doit satisfaire captured_at <= predicted_at (règle point-in-time, contrôlée par le pipeline).';
COMMENT ON COLUMN ml.video_prediction.horizon_hours IS 'Horizon de la prédiction en heures (ex. 168 pour views_7d).';
COMMENT ON COLUMN ml.video_prediction.realized_value IS 'Valeur réalisée observée a posteriori (ex. views_7d effectif) ; NULL tant que la cible n''est pas observée.';

CREATE INDEX ix_ml_video_prediction_video    ON ml.video_prediction (video_id, target_name, predicted_at);
CREATE INDEX ix_ml_video_prediction_realized ON ml.video_prediction (realized_at) WHERE realized_value IS NOT NULL;

COMMIT;

-- ============================================================================
--  4) CONTRÔLES ATTENDUS APRÈS IMPORT (à exécuter manuellement, indicatif)
-- ============================================================================
--  a) Import 2026 (hors lignes plafonnées et hors colonnes « drop ») :
--       core.dim_video               ≈ 2 500 lignes (source = 'import_2026')
--       core.fact_video_snapshot     ≈ 2 500 lignes (source = 'import_2026',
--                                       age_hours non NULL sur 908, view_count plafonné exclu = 3 lignes)
--       core.creator_snapshot        ≈ 2 500 lignes (follower_count non NULL sur 355)
--  b) Import 2020 (dédoublonné keep-first, 4 lignes n_plays = 0 exclues) :
--       core.dim_video               ≈ 50 124 lignes (source = 'import_2020', préfixe « tt2020: »)
--       core.fact_video_snapshot     ≈ 50 120 lignes (view_count > 0)
--       core.dim_creator             ≈ 1 794 créateurs
--  c) Module Shop 2026 :
--       shop.dim_product             = 230
--       shop.fact_product_snapshot   = 230
--       shop.fact_review             = 2 180
--  d) Requêtes de contrôle utiles :
--       SELECT source, COUNT(*) FROM core.fact_video_snapshot GROUP BY source;
--       SELECT COUNT(*) FROM core.fact_video_snapshot
--        WHERE source = 'import_2026' AND age_hours IS NOT NULL;            -- attendu : 908
--       SELECT COUNT(*) FROM core.creator_snapshot
--        WHERE source = 'import_2026' AND follower_count IS NOT NULL;       -- attendu : 355
--       SELECT COUNT(*) FROM core.bridge_video_hashtag;                      -- attendu : 12 768 pour l'import 2026 (5,11 × 2 500)
--  e) Benchmark top 1000 (non daté, ~2022) :
--       core.creator_benchmark       = 997 lignes (1 000 brutes − 3 doublons,
--                                       source = 'import_top1000') ; 0 ligne
--                                       correspondante dans core.creator_snapshot
--  f) Aucune table ne doit contenir rank, country_rank, opening_hook_text,
--     watch_completion_prob ni expected_watch_time_ms (cf. dictionnaire §9.1).
--     Exception : core.creator_benchmark.rank (rang tiers opaque, quarantaine,
--     affichage uniquement, jamais une feature).
-- ============================================================================
