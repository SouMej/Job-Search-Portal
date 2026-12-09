"""
Fusionne tous les CSV de data/raw/ en un seul fichier : data/interim/jobs_all.csv

  python -m scraper.merge

Ce que fait ce script (et rien de plus, volontairement) :
  1. lit chaque CSV de data/raw/ et note de quel fichier vient chaque ligne ;
  2. remet les colonnes dans le même ordre (schéma COLUMNS) ;
  3. normalise les URLs (sans ?source=, accents encodés) ;
  4. supprime uniquement les doublons EXACTS d'URL : la même offre collectée
     deux fois. On garde la version la plus récente (date_scraping max).

Les autres doublons (même offre sur deux sites, quasi-doublons) ne sont PAS
traités ici : ils font partie de l'audit qualité (dimension « unicité ») des
sprints 2 et 3, où l'on mesure le problème avant de le corriger.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from .base import COLUMNS, strip_query

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
OUT = ROOT / "data" / "interim" / "jobs_all.csv"


def merge_raw(raw_dir: Path = RAW_DIR, out: Path = OUT) -> pd.DataFrame:
    frames = []
    for f in sorted(raw_dir.glob("*.csv")):
        df = pd.read_csv(f, dtype=str)            # tout en texte : aucune conversion implicite
        if df.empty:
            continue
        df = df.reindex(columns=COLUMNS)           # colonnes manquantes -> vides
        df["fichier_source"] = f.name              # traçabilité de chaque ligne
        frames.append(df)
        print(f"  {f.name:<40} {len(df):>6} lignes")
    if not frames:
        raise SystemExit("Aucun CSV dans data/raw/")

    all_df = pd.concat(frames, ignore_index=True)
    n_before = len(all_df)

    all_df["url"] = all_df["url"].map(strip_query)
    all_df = (all_df.sort_values("date_scraping", na_position="first")
                    .drop_duplicates(subset="url", keep="last")
                    .sort_values(["source", "date_publication"], ascending=[True, False])
                    .reset_index(drop=True))

    out.parent.mkdir(parents=True, exist_ok=True)
    all_df.to_csv(out, index=False, encoding="utf-8")

    print(f"\n  Total lu          : {n_before}")
    print(f"  Doublons d'URL    : {n_before - len(all_df)}")
    print(f"  Fichier final     : {len(all_df)} offres -> {out.relative_to(ROOT)}")
    print("\n  Par source :")
    print(all_df["source"].value_counts().to_string())
    return all_df


if __name__ == "__main__":
    merge_raw()
