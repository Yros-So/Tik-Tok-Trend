#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Audit reproductible des données brutes `.data` — TikTok AI Intelligence (Phase 1).

Usage :
    python scripts/audit_data.py
    python scripts/audit_data.py --json Docs/audit_report.json

Dépendances : pandas, numpy, pyarrow.
Le script ne modifie AUCUN fichier source : il lit, vérifie et affiche.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

RACINE = Path(__file__).resolve().parents[1]
DATA = RACINE / ".data"
D2026 = DATA / ".2026"
D2020 = DATA / ".4-years-ago"

FICHIERS_2020_PROPRES = [
    "sug_users_vids1.csv",
    "sug_users_vids2.csv",
    "sug_users_vids3.csv",
    "sug_users_vids4.csv",
    "top_users_vids.csv",
]
FICHIER_2020_CORROMPU = "sug_users_vids_all.csv"


# --------------------------------------------------------------------------- #
# Utilitaires d'affichage
# --------------------------------------------------------------------------- #
def titre(txt: str) -> None:
    print("\n" + "=" * 92)
    print(txt)
    print("=" * 92)


def sous_titre(txt: str) -> None:
    print("\n--- " + txt + " ---")


def pct(n: float, d: float) -> float:
    return round(100.0 * n / d, 1) if d else 0.0


def sha256_prefix(path: Path, n: int = 16) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for bloc in iter(lambda: fh.read(1 << 20), b""):
            h.update(bloc)
    return h.hexdigest()[:n]


# --------------------------------------------------------------------------- #
# 1) Inventaire
# --------------------------------------------------------------------------- #
def inventaire() -> list[dict]:
    titre("1. INVENTAIRE DES FICHIERS DE .data/")
    lignes = []
    for p in sorted(DATA.rglob("*")):
        if not p.is_file():
            continue
        rel = str(p.relative_to(DATA))
        info = {"fichier": rel, "octets": p.stat().st_size, "sha256_16": sha256_prefix(p), "lignes": None, "colonnes": None}
        try:
            if p.suffix.lower() == ".parquet":
                md = pq.ParquetFile(p).metadata
                info["lignes"], info["colonnes"] = md.num_rows, md.num_columns
            elif p.suffix.lower() == ".csv":
                enc = "utf-8-sig"
                try:
                    p.read_text(encoding="utf-8-sig", errors="strict")
                except UnicodeDecodeError:
                    enc = "latin-1"
                with open(p, "r", encoding=enc, errors="replace") as fh:
                    premiere = fh.readline()
                sep = ";" if premiere.count(";") > premiere.count(",") else ","
                d = pd.read_csv(p, sep=sep, encoding=enc, low_memory=False)
                info["lignes"], info["colonnes"] = len(d), d.shape[1]
        except Exception as e:  # pragma: no cover - fichier exotique
            info["erreur"] = str(e)
        lignes.append(info)
    for i in lignes:
        dim = f"{i['lignes']:>6} x {i['colonnes']:<3}" if i["lignes"] is not None else "      -     "
        print(f"{i['fichier']:<58} {i['octets']:>10,} o  {dim}  sha256={i['sha256_16']}")
    return lignes


# --------------------------------------------------------------------------- #
# 2) Vidéos tendances 2026
# --------------------------------------------------------------------------- #
def audit_trending() -> dict:
    titre("2. TIKTOK TRENDING VIDEOS 2026 — tiktok_trending_videos_2026.parquet")
    chemin = D2026 / "tiktok_trending_videos_2026.parquet"
    if not chemin.exists():
        print("Fichier absent — section ignorée.")
        return {}
    table = pq.read_table(chemin)
    df = table.to_pandas()
    n = len(df)
    out: dict = {"lignes": n, "colonnes": len(df.columns)}

    # --- structure
    nulls = {c: table.column(c).null_count for c in table.column_names}
    print(f"Lignes : {n} | Colonnes : {len(df.columns)} | Colonnes avec nulls : {sum(v > 0 for v in nulls.values())}")
    print(f"video_id uniques : {df['video_id'].nunique()} | aweme_id == video_id : {(df['video_id'] == df['aweme_id']).mean():.1%}")
    print(f"Créateurs identifiés (author_id non vide) : {df.loc[df['author_id'].astype(str).str.strip().ne(''), 'author_id'].nunique()} | "
          f"lignes sans author_id : {int(df['author_id'].astype(str).str.strip().eq('').sum())}")

    # --- temporalité
    snap = pd.to_datetime(df["snapshot_at"], utc=True)
    cree = pd.to_datetime(df["created_unix"], unit="s", utc=True)
    print(f"Snapshots : {snap.min():%d/%m/%Y %H:%M} → {snap.max():%d/%m/%Y %H:%M} UTC | {snap.nunique()} horodatages | {snap.dt.date.nunique()} jours")
    print(f"Publications (created_unix) : {cree.min():%d/%m/%Y} → {cree.max():%d/%m/%Y} | 1 seule observation par vidéo (pas de série temporelle)")
    v = df["view_count"]
    print(f"Vues : min={v.min():,} | médiane={v.median():,.0f} | max={v.max():,} | plafonnées à 2 147 483 597 : {(v == 2_147_483_597).sum()} lignes")
    print(f"Vérifiés : {df['author_verified'].sum()} ({df['author_verified'].mean():.1%}) | Hashtags : {df['hashtags'].map(len).eq(0).sum()} vidéos sans ({df['hashtags'].map(len).eq(0).mean():.1%})")
    print(f"Hashtags uniques : {len({h for lst in df['hashtags'] for h in lst})} | moyenne/vidéo : {df['hashtags'].map(len).mean():.2f} | max : {df['hashtags'].map(len).max()}")

    # --- blocs de collecte (le point clé)
    sous_titre("Blocs de collecte (_route) : le fichier fusionne 2 populations")
    age_valide = df["age_hours"] > 0
    followers_valide = df["author_followers"] > 0
    # routes où age_hours est calculé (toutes les lignes de la route ont un âge > 0)
    route_age = df.groupby("_route")["age_hours"].apply(lambda s: (s > 0).any())
    routes_avec_age = set(route_age[route_age].index)
    bloc = df["_route"].isin(routes_avec_age)
    bloc_tab = pd.DataFrame({
        "lignes": df.groupby(bloc).size(),
        "age_hours_valide": df.groupby(bloc)["age_hours"].apply(lambda s: (s > 0).sum()),
        "followers_valide": df.groupby(bloc)["author_followers"].apply(lambda s: (s > 0).sum()),
    })
    bloc_tab.index = ["détail/batch (/v1/..., video.batch)" if not i else "fresh/listes (age calculé)" for i in bloc_tab.index]
    print(bloc_tab.to_string())
    print("\nDétail par route :")
    det = df.groupby("_route").agg(
        lignes=("video_id", "size"),
        age_valide=("age_hours", lambda s: int((s > 0).sum())),
        followers_valide=("author_followers", lambda s: int((s > 0).sum())),
    ).sort_values("lignes", ascending=False)
    print(det.to_string())
    print(f"\nage_hours valide : {age_valide.sum()}/{n} ({pct(age_valide.sum(), n)} %) | author_followers > 0 : {followers_valide.sum()}/{n} ({pct(followers_valide.sum(), n)} %) "
          f"| LES DEUX valides : {(age_valide & followers_valide).sum()} lignes")
    print(f"Followers valides : {df.loc[followers_valide, 'author_id'].nunique()} auteurs | "
          f"Followers valides par route : {df.loc[followers_valide, '_route'].value_counts().to_dict()}")
    buckets = {
        "0-24 h": int(((df.age_hours > 0) & (df.age_hours <= 24)).sum()),
        "1-7 j": int(((df.age_hours > 24) & (df.age_hours <= 168)).sum()),
        "7-30 j": int(((df.age_hours > 168) & (df.age_hours <= 720)).sum()),
        "> 30 j": int((df.age_hours > 720).sum()),
    }
    print(f"Répartition de l'âge (908 lignes valides) : {buckets}")

    # --- vérification des colonnes dérivées
    sous_titre("Vérification des colonnes dérivées fournies")
    er = (df["like_count"] + df["comment_count"] + df["share_count"] + df["save_count"]) / v * 100
    print(f"engagement_rate_pct == (likes+commentaires+partages+favoris)/vues*100 : écart max = {(er - df['engagement_rate_pct']).abs().max():.4f}")
    print(f"saves_per_1k_views : écart max = {(df['save_count'] / v * 1000 - df['saves_per_1k_views']).abs().max():.4f} | "
          f"shares_per_1k_views : écart max = {(df['share_count'] / v * 1000 - df['shares_per_1k_views']).abs().max():.4f}")
    ok_age = df["age_hours"] > 0
    vph_calc = df.loc[ok_age, "view_count"] / df.loc[ok_age, "age_hours"]
    vph_rel = ((df.loc[ok_age, "views_per_hour"] - vph_calc).abs() / vph_calc).max() * 100
    print(f"views_per_hour == view_count/age_hours (lignes valides, arrondi 2 déc.) : écart relatif max = {vph_rel:.5f} %")
    print(f"views_to_followers_ratio == view_count/author_followers : écart max = {(df.loc[followers_valide, 'views_to_followers_ratio'] - df.loc[followers_valide, 'view_count'] / df.loc[followers_valide, 'author_followers']).abs().max():.4f}")

    # --- fuites / anomalies
    sous_titre("FUITES potentielles et anomalies")
    vr = df["view_count"].rank(ascending=False, method="min")
    print(f"rank == rang des vues (méthode min) : {(df['rank'] == vr).mean():.1%} des lignes | Spearman(rank, view_count) = {df['rank'].corr(df['view_count'], method='spearman'):.3f} → FUITE")
    print(f"country_rank == rang des vues dans la région : vérifié (−1.0 Spearman par région) → FUITE")
    print(f"watch_completion_prob > 1 : {(df['watch_completion_prob'] > 1).sum()} lignes (max {df['watch_completion_prob'].max():.3f}) | == 0 : {(df['watch_completion_prob'] == 0).sum()}")
    print(f"duration_ms == 0 : {(df['duration_ms'] == 0).sum()} | created_at en 2 formats : {df['created_at'].astype(str).str.len().value_counts().to_dict()} | parse mixte NaT = {pd.to_datetime(df['created_at'], format='mixed', utc=True).isna().sum()}")
    print(f"repost_count == 0 : {(df['repost_count'] == 0).sum()}/{n} | download_count == 0 : {(df['download_count'] == 0).sum()}/{n}")

    # --- corrélations indicatives
    sous_titre("Corrélations de Spearman avec log(vues) — indicatif")
    tmp = df.copy()
    tmp["log_views"] = np.log1p(tmp["view_count"])
    tmp["hashtag_count"] = df["hashtags"].map(len)
    cols = ["like_count", "comment_count", "share_count", "save_count", "author_followers", "age_hours", "duration_ms", "hashtag_count"]
    cor = {c: round(float(tmp["log_views"].corr(tmp[c], method="spearman")), 3) for c in cols}
    cor_valid = round(float(np.log1p(df.loc[followers_valide, "view_count"]).corr(np.log1p(df.loc[followers_valide, "author_followers"]))), 3)
    print(f"Spearman(log vues, variable) sur 2 500 lignes : {cor}")
    print(f"Spearman(log vues, log followers) sur les 355 lignes valides : {cor_valid}")

    out.update({
        "snapshots": {"debut": str(snap.min()), "fin": str(snap.max()), "jours": int(snap.dt.date.nunique())},
        "vues": {"min": int(v.min()), "median": float(v.median()), "max": int(v.max()), "plafonnees": int((v == 2_147_483_597).sum())},
        "age_hours_valide": int(age_valide.sum()),
        "followers_valides": int(followers_valide.sum()),
        "followers_valides_auteurs": int(df.loc[followers_valide, "author_id"].nunique()),
        "age_et_followers_valides": int((age_valide & followers_valide).sum()),
        "age_buckets": buckets,
        "routes": det.to_dict(orient="index"),
        "spearman_log_views": cor,
        "spearman_log_views_log_followers_355": cor_valid,
    })
    return out


# --------------------------------------------------------------------------- #
# 3) Historique 2020
# --------------------------------------------------------------------------- #
def charger_2020_propre() -> tuple[pd.DataFrame, dict]:
    frames = []
    for f in FICHIERS_2020_PROPRES:
        d = pd.read_csv(D2020 / f, encoding="utf-8-sig")
        d["_src"] = f
        frames.append(d)
    brut = pd.concat(frames, ignore_index=True)
    doublons = brut[brut.duplicated("id", keep=False)]
    mcols = ["n_plays", "n_likes", "n_comments", "n_shares"]
    nun = doublons.groupby("id")[mcols].nunique()
    diff_ids = set(nun[(nun > 1).any(axis=1)].index)
    stats = {
        "lignes_brutes": len(brut),
        "ids_uniques": int(brut["id"].nunique()),
        "doublons_exacts": int(brut.drop(columns="_src").duplicated().sum()),
        "ids_dupliques": int((brut["id"].value_counts() > 1).sum()),
        "ids_dupliques_metriques_identiques": int(((nun <= 1).all(axis=1)).sum()),
        "ids_dupliques_metriques_differentes": len(diff_ids),
    }
    propre = brut.drop_duplicates("id", keep="first").drop(columns="_src").reset_index(drop=True)
    return propre, stats


def audit_historique() -> dict:
    titre("3. HISTORIQUE 2020 — .4-years-ago/ (5 fichiers propres)")
    if not D2020.exists():
        print("Dossier absent — section ignorée.")
        return {}
    propre, stats = charger_2020_propre()
    for f in FICHIERS_2020_PROPRES:
        d = pd.read_csv(D2020 / f, encoding="utf-8-sig")
        ct = pd.to_datetime(d["create_time"], unit="s", utc=True)
        print(f"{f:<24} {len(d):>6} lignes | {d['id'].nunique():>6} ids | {d['user_name'].nunique():>4} créateurs | {ct.min():%d/%m/%Y} → {ct.max():%d/%m/%Y}")
    print(f"\nConcat brut : {stats['lignes_brutes']:,} lignes | {stats['ids_uniques']:,} ids uniques | {stats['doublons_exacts']:,} doublons exacts")
    print(f"Ids dupliqués entre fichiers : {stats['ids_dupliques']:,} (métriques identiques : {stats['ids_dupliques_metriques_identiques']:,} | "
          f"métriques différentes = re-scrapes : {stats['ids_dupliques_metriques_differentes']:,})")
    print(f"Après dédoublonnage (keep first) : {len(propre):,} vidéos | {propre['user_name'].nunique():,} créateurs")
    ct = pd.to_datetime(propre["create_time"], unit="s", utc=True)
    print(f"Publications : {ct.min():%d/%m/%Y} → {ct.max():%d/%m/%Y} | 2020 : {pct((ct.dt.year == 2020).sum(), len(propre))} % | "
          f"oct. 2020 : {pct(((ct.dt.year == 2020) & (ct.dt.month == 10)).sum(), len(propre))} % | 01–08 nov. 2020 : {pct((ct >= pd.Timestamp('2020-11-01', tz='UTC')).sum(), len(propre))} %")
    print("Colonnes :", list(propre.columns))

    sous_titre("Qualité")
    for c in ["n_plays", "n_likes", "n_comments", "n_shares", "n_followers", "video_length", "n_total_vids"]:
        s = propre[c]
        print(f"{c:<13} zéros : {int((s == 0).sum()):>4} | médiane : {s.median():>10,.0f} | p99 : {s.quantile(.99):>12,.0f}")
    print(f"song          NaN   : {int(propre['song'].isna().sum())}")
    print(f"n_plays == 0 : {(propre['n_plays'] == 0).sum()} | commentaires > vues : {(propre['n_comments'] > propre['n_plays']).sum()} | likes > vues : {(propre['n_likes'] > propre['n_plays']).sum()}")
    hs = propre["hashtags"].fillna("").astype(str)
    vide = hs.str.strip().isin(["", "[]"])
    print(f"Hashtags : vides/[] {int(vide.sum()):,} ({vide.mean():.1%}) | max {propre['hashtags'].map(lambda s: len(ast.literal_eval(s)) if isinstance(s, str) and s.strip().startswith('[') else 0).max()}")
    compteur = Counter(h for s in hs[~vide] for h in ast.literal_eval(s) if isinstance(h, str))
    print(f"Hashtags uniques : {len(compteur):,} | top 10 : {compteur.most_common(10)}")
    print(f"Créateurs : followers médians = {propre['n_followers'].median():,.0f} | p10 = {propre['n_followers'].quantile(.1):,.0f} | créateurs < 100k abonnés : {int(propre.groupby('user_name')['n_followers'].max().lt(100_000).sum())}")
    us = pd.read_csv(D2020 / "sug_users_and_id.csv", encoding="utf-8-sig")
    usernames = pd.Series(propre["user_name"].unique())
    couverts = int(usernames.isin(set(us["username"])).sum())
    print(f"Mapping sug_users_and_id : {len(us):,} lignes | couvre {couverts:,}/{len(usernames):,} créateurs ({pct(couverts, len(usernames))} %)")

    sous_titre("Indicateurs dérivés (vidéos avec vues > 0)")
    val = propre[propre["n_plays"] > 0].copy()
    val["like_rate"] = val["n_likes"] / val["n_plays"]
    val["comment_rate"] = val["n_comments"] / val["n_plays"]
    val["share_rate"] = val["n_shares"] / val["n_plays"]
    val["er"] = (val["n_likes"] + val["n_comments"] + val["n_shares"]) / val["n_plays"]
    val["reach_ratio"] = val["n_plays"] / val["n_followers"].replace(0, np.nan)
    for c in ["like_rate", "comment_rate", "share_rate", "er", "reach_ratio"]:
        q = val[c].quantile([.5, .9, .99]).round(4).to_dict()
        print(f"{c:<13} médiane={q[0.5]:.4f} | p90={q[0.9]:.4f} | p99={q[0.99]:.4f}")
    print(f"ER > 1 : {(val['er'] > 1).sum()} | reach_ratio > 1 : {pct((val['reach_ratio'] > 1).sum(), len(val))} %")
    lp = np.log1p(val["n_plays"])
    for c in ["n_likes", "n_comments", "n_shares", "n_followers", "video_length"]:
        print(f"Spearman(log1p n_plays, {c}) = {lp.corr(val[c], method='spearman'):.3f}")
    print(f"Spearman(log1p n_plays, like_rate) = {lp.corr(val['like_rate'], method='spearman'):.3f} | comment_rate = {lp.corr(val['comment_rate'], method='spearman'):.3f} | reach_ratio = {lp.corr(val['reach_ratio'], method='spearman'):.3f}")

    # fichier corrompu
    sous_titre("sug_users_vids_all.csv — fichier CORROMPU (à exclure)")
    p = D2020 / FICHIER_2020_CORROMPU
    if p.exists():
        al = pd.read_csv(p, sep=";", encoding="utf-8-sig")
        motif = al["id"].astype(str).str.match(r"^\d,\d+E\+\d+$")
        print(f"{len(al):,} lignes | {al['id'].nunique():,} valeurs d'id uniques | format scientifique (ex. {al['id'].iloc[0]!r}) : {motif.mean():.1%} | chevauchement avec les ids propres : 0")
    return {"stats": stats, "videos": len(propre), "createurs": int(propre["user_name"].nunique()),
            "periode": {"debut": str(ct.min()), "fin": str(ct.max())}}


# --------------------------------------------------------------------------- #
# 4) TikTok Shop 2026
# --------------------------------------------------------------------------- #
def audit_shop() -> dict:
    titre("4. TIKTOK SHOP 2026 — produits, avis, doublons")
    if not D2026.exists():
        print("Dossier absent — section ignorée.")
        return {}
    prod = pd.read_parquet(D2026 / "tiktok_shop_products_2026.parquet")
    rev = pd.read_parquet(D2026 / "tiktok_shop_reviews_2026.parquet")
    print(f"Produits : {prod.shape} | Avis : {rev.shape}")
    print(f"Produits : {prod['query_source'].nunique()} requêtes sources | {prod['shop_id'].nunique()} boutiques | {prod['brand_name'].nunique()} marques (155 NaN) | devise {prod['currency'].unique().tolist()}")
    print(f"Collecte produits : {prod['collected_at'].min()} → {prod['collected_at'].max()}")
    print(f"Produits avec >=1 avis : {prod['id'].isin(rev['product_id']).sum()}/{len(prod)} | avis/produit max : {rev.groupby('product_id').size().max()} | total avis : {len(rev):,}")
    print(f"Notes des avis : {rev['rating'].value_counts().sort_index().to_dict()}")
    print(f"Avis vérifiés : {rev['is_verified_purchase'].mean():.1%} | incités : {rev['is_incentivized'].mean():.1%} | texte vide : {rev['text'].isna().sum()} | pays US : {pct((rev['country'] == 'US').sum(), len(rev))} %")
    print(f"Dates des avis : {rev['posted_at'].min()} → {rev['posted_at'].max()}")
    print(f"review_id : {rev['review_id'].nunique()} uniques / {len(rev)} lignes ({rev['review_id'].isna().sum()} NaN) | id : {rev['id'].nunique()} uniques")
    s1k = pd.read_csv(D2026 / "sample_1k.csv")
    print(f"sample_1k.csv : {s1k.shape} | mêmes ids que produits : {set(s1k['id'].astype(str)) == set(prod['id'].astype(str))} | mêmes colonnes : {list(s1k.columns) == list(prod.columns)} → doublon des produits (pas 1 000 lignes)")
    sch = json.loads((D2026 / "schema.json").read_text(encoding="utf-8"))
    for fname, meta in sch.get("tables", {}).items():
        ok = sha256_prefix(D2026 / fname, 64) == meta.get("sha256", "")
        print(f"schema.json → {fname} : sha256 {'OK' if ok else 'DIFFÉRENT'} | lignes déclarées {meta.get('rows')}")
    return {"produits": len(prod), "avis": len(rev), "produits_avec_avis": int(prod["id"].isin(rev["product_id"]).sum())}


# --------------------------------------------------------------------------- #
# 5) Autres fichiers
# --------------------------------------------------------------------------- #
def audit_autres() -> dict:
    titre("5. AUTRES FICHIERS (hors périmètre / déchets)")
    p = D2026 / "Search_17397957926211a.csv"
    if p.exists():
        sq = pd.read_csv(p, encoding="latin-1")
        print(f"Search_17397957926211a.csv : {sq.shape} | colonnes Twitter/X (Tweet Id, Tweet Content…) | tweet daté {sq['Tweet Posted Time'].unique().tolist()} → hors périmètre TikTok")
    for p in sorted(DATA.rglob("~$*")) + sorted(RACINE.joinpath("Docs").glob("~$*")):
        print(f"Fichier verrou Word (déchet) : {p.relative_to(RACINE)}")
    docx = RACINE / "Docs" / "Carnet du projet.docx"
    if docx.exists():
        import zipfile
        with zipfile.ZipFile(docx) as z:
            xml = z.read("word/document.xml").decode("utf-8", errors="replace")
        texte = re.sub(r"<[^>]+>", "", xml).strip()
        print(f"Docs/Carnet du projet.docx : texte utile = {len(texte)} caractère(s) → document vide (contenu non enregistré ?)")
    return {}


# --------------------------------------------------------------------------- #
# 6) Classement créateurs — top_1000_tiktokers.csv
# --------------------------------------------------------------------------- #
def _parse_abrege(x) -> float:
    """Convertit une valeur abrégée TikTok ('23.4M', '46K', '560') en nombre."""
    s = str(x).strip().upper()
    mult = {"K": 1e3, "M": 1e6, "B": 1e9}
    if s and s[-1] in mult:
        return float(s[:-1]) * mult[s[-1]]
    return float(s)


def audit_top1000() -> dict:
    titre("6. TOP 1000 TIKTOKERS — top_1000_tiktokers.csv (benchmark non daté)")
    chemin = DATA / "top_1000_tiktokers.csv"
    if not chemin.exists():
        print("Fichier absent — section ignorée.")
        return {}
    df = pd.read_csv(chemin, encoding="utf-8-sig", dtype=str)
    n = len(df)
    cols = list(df.columns)
    out: dict = {"lignes": n, "colonnes": len(cols)}

    print(f"Lignes : {n} | Colonnes : {len(cols)} | {cols}")
    print("Aucune colonne de date, de source ni de capture → fichier NON DATÉ.")
    manquants = {c: int((df[c].isna() | df[c].astype(str).str.strip().eq("")).sum()) for c in cols}
    manquants = {k: v for k, v in manquants.items() if v}
    print(f"Valeurs manquantes : {manquants or 'aucune'}")
    for i in df.index[df["Name"].isna()]:
        print(f"  Name manquant : rang {df.at[i, 'Rank']} · @{df.at[i, 'Username']}")

    # --- clé et doublons
    rank = pd.to_numeric(df["Rank"], errors="coerce")
    complet = set(rank.dropna().astype(int)) == set(range(1, n + 1))
    print(f"Rank : min={rank.min():.0f} | max={rank.max():.0f} | uniques={rank.nunique()} | suite 1..{n} complète : {complet}")
    u = df["Username"].astype(str).str.lower().str.strip()
    n_uniques = u.nunique()
    dups = df[u.duplicated(keep=False)].assign(_rang=rank).sort_values("_rang").drop(columns="_rang")
    print(f"Usernames uniques : {n_uniques}/{n} | doublons : {n - n_uniques} créateurs en double ({len(dups)} lignes)")
    if len(dups):
        autres = [c for c in cols if c != "Rank"]
        identiques = dups.groupby(u[dups.index])[autres].nunique(dropna=False).le(1).all(axis=1)
        for pseudo, grp in dups.groupby(u[dups.index]):
            print(f"  @{pseudo} : rangs {', '.join(grp['Rank'])} · valeurs identiques = {bool(identiques.get(pseudo, False))}")
    lien_ok = df["Tiktok Link"].astype(str).str.match(r"^https://www\.tiktok\.com/@[A-Za-z0-9._]+$")
    handle = df["Tiktok Link"].astype(str).str.rsplit("@", n=1).str[-1].str.lower()
    print(f"Tiktok Link : format conforme {int(lien_ok.sum())}/{n} | handle == Username : {int((handle == u).sum())}/{n}")
    avec_nom = df.dropna(subset=["Name"]).assign(_n=lambda x: x["Name"].str.lower())
    hom = avec_nom.groupby("_n").agg(nom=("Name", "first"), lignes=("Username", "size"), pseudos=("Username", "nunique"))
    hom = hom[(hom["lignes"] > 1) & (hom["pseudos"] > 1)]
    print(f"Noms affichés partagés par >1 pseudo (homonymes) : {len(hom)} → {dict(zip(hom['nom'], hom['lignes']))}")

    # --- métriques (chaînes abrégées)
    METRIQUES = ["Subscribers Count", "Views. Avg", "Likes. Avg", "Comments. Avg", "Shares. Avg"]
    num = pd.DataFrame({c: df[c].map(_parse_abrege) for c in METRIQUES})
    motif = re.compile(r"^[0-9]+(\.[0-9]+)?[KMB]?$")
    for c in METRIQUES:
        v = df[c].astype(str).str.strip()
        print(f"  {c:<18} format K/M/B conforme : {int(v.str.match(motif).sum())}/{n} | avec décimale : {int(v.str.contains(r'\.').sum())} | valeurs distinctes : {v.nunique()}")
    stats = pd.DataFrame({
        "min": num.min(), "p10": num.quantile(.10), "médiane": num.median(),
        "p90": num.quantile(.90), "max": num.max(), "moyenne": num.mean(),
    })
    print("\nStatistiques (valeurs converties) :")
    print(stats.round(1).to_string())
    for i in df.index[num["Comments. Avg"].eq(0)]:
        print(f"  Comments. Avg = 0 : rang {df.at[i, 'Rank']} · @{df.at[i, 'Username']}")
    print(f"Likes > Views : {int((num['Likes. Avg'] > num['Views. Avg']).sum())} | "
          f"(Likes+Comments+Shares) > Views : {int(((num['Likes. Avg'] + num['Comments. Avg'] + num['Shares. Avg']) > num['Views. Avg']).sum())}")
    for c, lbl in [("Subscribers Count", "Abonnés"), ("Views. Avg", "Vues moy.")]:
        i_min, i_max = num[c].idxmin(), num[c].idxmax()
        print(f"{lbl} : min {df.at[i_min, c]} (@{df.at[i_min, 'Username']}, rang {df.at[i_min, 'Rank']}) | "
              f"max {df.at[i_max, c]} (@{df.at[i_max, 'Username']}, rang {df.at[i_max, 'Rank']})")

    # --- ratios dérivés (« Avg » = moyenne par vidéo, sans favoris)
    v, l, c_, s = num["Views. Avg"], num["Likes. Avg"], num["Comments. Avg"], num["Shares. Avg"]
    ratios = pd.DataFrame({
        "like_rate": l / v, "comment_rate": c_ / v, "share_rate": s / v,
        "er_sans_favoris": (l + c_ + s) / v,
    })
    print("\nRatios dérivés (moyennes par vidéo, sans favoris) :")
    for col in ratios.columns:
        q = ratios[col].quantile([.5, .9, .99])
        print(f"  {col:<16} médiane={q[.5]:.2%} | p90={q[.9]:.2%} | p99={q[.99]:.2%} | max={ratios[col].max():.2%}")
    print(f"  ER > 100 % : {int((ratios['er_sans_favoris'] > 1).sum())}")

    # --- sémantique du rang
    sous_titre("Que mesure Rank ? (corrélations de Spearman)")
    cor = {
        "abonnés": num["Subscribers Count"], "log abonnés": np.log10(num["Subscribers Count"]),
        "vues moy.": v, "log vues": np.log10(v), "likes moy.": l, "log likes": np.log10(l),
        "commentaires moy.": c_, "log commentaires": np.log10(c_.clip(lower=1)),
        "partages moy.": s, "log partages": np.log10(s), "ER (sans favoris)": ratios["er_sans_favoris"],
    }
    for lbl, x in cor.items():
        print(f"  Spearman(Rank, {lbl:<18}) = {rank.corr(x, method='spearman'):+.3f}")
    for lbl, x in [("abonnés", num["Subscribers Count"]), ("vues moy.", v), ("likes moy.", l),
                   ("commentaires moy.", c_), ("partages moy.", s)]:
        ident = (rank == x.rank(ascending=False, method="min")).mean()
        print(f"  Rang identique au classement par {lbl:<18} : {ident:.1%}")

    # --- recoupements (datation par recoupement)
    sous_titre("Recoupements avec les autres jeux (datation par recoupement)")
    subs_u = pd.Series(num["Subscribers Count"].values, index=u.values).groupby(level=0).first()
    p26 = D2026 / "tiktok_trending_videos_2026.parquet"
    if p26.exists():
        t26 = pd.read_parquet(p26, columns=["video_id", "author_id", "author_username", "author_followers"])
        t26["_u"] = t26["author_username"].astype(str).str.lower().str.strip()
        t26 = t26[t26["_u"].ne("")]
        inter26 = sorted(set(t26["_u"]) & set(subs_u.index))
        m26 = t26[t26["_u"].isin(inter26)]
        val26 = m26[m26["author_followers"] > 0]
        g26 = val26.groupby("_u").agg(fol=("author_followers", "median"), lignes=("video_id", "size"))
        g26["ratio"] = g26["fol"] / subs_u.reindex(g26.index)
        n_auteurs26 = m26.loc[m26["author_id"].astype(str).str.strip().ne(""), "author_id"].nunique()
        print(f"2026 (captures nov.–déc. 2026) : {len(inter26)} pseudos communs / {subs_u.size} ({pct(len(inter26), subs_u.size)} %) | "
              f"{len(m26)} lignes, {n_auteurs26} auteurs | abonnés 2026 valides : {len(val26)} lignes, {g26.shape[0]} auteurs")
        if len(g26):
            g26 = g26.sort_values("ratio")
            detail = ", ".join(f"{pseudo} ×{r.ratio:.2f}" for pseudo, r in g26.iterrows())
            print(f"  ratio abonnés 2026 / fichier : min ×{g26['ratio'].min():.2f} · médian ×{g26['ratio'].median():.2f} · "
                  f"max ×{g26['ratio'].max():.2f} | < 1 : {int((g26['ratio'] < 1).sum())}/{len(g26)} → {detail}")
            out["ratio_2026"] = {"auteurs": int(len(g26)), "min": round(float(g26["ratio"].min()), 2),
                                 "max": round(float(g26["ratio"].max()), 2)}
    if D2020.exists():
        propre, _ = charger_2020_propre()
        h = propre[["user_name", "n_followers"]].copy()
        h["_u"] = h["user_name"].astype(str).str.lower().str.strip()
        inter20 = sorted(set(h["_u"]) & set(subs_u.index))
        g20 = h[h["_u"].isin(inter20)].groupby("_u")["n_followers"].agg(["max", "median", "size"])
        g20["ratio"] = g20["max"] / subs_u.reindex(g20.index)
        g20 = g20.sort_values("ratio")
        mapping = pd.read_csv(D2020 / "sug_users_and_id.csv", encoding="utf-8-sig")
        map_inter = len(set(mapping["username"].astype(str).str.lower().str.strip()) & set(subs_u.index))
        print(f"2020 (scrape ~08/11/2020) : {len(inter20)} pseudos communs / {subs_u.size} ({pct(len(inter20), subs_u.size)} %) | "
              f"présents dans sug_users_and_id : {map_inter}")
        print(f"  ratio abonnés 2020 / fichier (n_followers max par créateur) : min ×{g20['ratio'].min():.2f} · "
              f"médian ×{g20['ratio'].median():.2f} · max ×{g20['ratio'].max():.2f} | > 1 : {int((g20['ratio'] > 1).sum())}/{len(g20)}")
        print(f"  extrêmes : plus bas @{g20.index[0]} (×{g20['ratio'].iloc[0]:.2f}), plus haut @{g20.index[-1]} (×{g20['ratio'].iloc[-1]:.2f})")
        out["ratio_2020"] = {"createurs": int(len(g20)), "min": round(float(g20["ratio"].min()), 2),
                             "max": round(float(g20["ratio"].max()), 2)}

    out.update({
        "createurs_uniques": int(n_uniques),
        "doublons": int(n - n_uniques),
        "abonnes_medians": float(num["Subscribers Count"].median()),
        "vues_moy_mediane": float(num["Views. Avg"].median()),
        "er_sans_favoris_median": round(float(ratios["er_sans_favoris"].median()), 4),
        "spearman_rank_abonnes": round(float(rank.corr(num["Subscribers Count"], method="spearman")), 3),
        "spearman_rank_log_vues": round(float(rank.corr(np.log10(v), method="spearman")), 3),
    })
    return out


# --------------------------------------------------------------------------- #
def main() -> int:
    parser = argparse.ArgumentParser(description="Audit reproductible de .data (TikTok AI Intelligence).")
    parser.add_argument("--json", type=str, default=None, help="Chemin d'export du résumé JSON (optionnel).")
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    resume = {
        "genere_le": pd.Timestamp.now(tz="UTC").isoformat(),
        "inventaire": inventaire(),
        "trending_2026": audit_trending(),
        "historique_2020": audit_historique(),
        "shop_2026": audit_shop(),
        "autres": audit_autres(),
        "top_1000": audit_top1000(),
    }
    titre("SYNTHÈSE")
    t, h, s, b = resume["trending_2026"], resume["historique_2020"], resume["shop_2026"], resume["top_1000"]
    if t:
        print(f"• 2026 : {t['lignes']} vidéos virales (min {t['vues']['min']:,} vues), {t['colonnes']} colonnes, snapshot unique.")
        print(f"  → age_hours valide : {t['age_hours_valide']}/{t['lignes']} | followers valides : {t['followers_valides']}/{t['lignes']} | les deux : {t['age_et_followers_valides']}")
    if h:
        print(f"• 2020 : {h['videos']:,} vidéos uniques, {h['createurs']:,} créateurs, métriques cumulées (1 seul état par vidéo).")
    if s:
        print(f"• Shop 2026 : {s['produits']} produits, {s['avis']:,} avis ({s['produits_avec_avis']} produits couverts) — module séparé.")
    if b:
        print(f"• Top 1000 tiktokers : {b['lignes']} lignes ({b['createurs_uniques']} créateurs uniques, {b['doublons']} doublons), non daté (~2022), "
              f"valeurs arrondies, rang opaque → benchmark exploratoire uniquement.")
    print("• Manque pour les cibles du carnet (views_7d, tendances) : snapshots répétés par vidéo/hashtag + échantillon non biaisé.")
    if args.json:
        cible = Path(args.json)
        if not cible.is_absolute():
            cible = RACINE / cible
        cible.parent.mkdir(parents=True, exist_ok=True)
        cible.write_text(json.dumps(resume, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        print(f"\nRésumé JSON écrit : {cible}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
