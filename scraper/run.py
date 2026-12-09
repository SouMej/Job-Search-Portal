"""
Point d'entrée du scraping.

Exemples (depuis la racine du projet) :
  # test rapide : 1 page par site, 5 offres max, HTML gardé pour analyse
  python -m scraper.run --max-pages 1 --max-offers 5 --debug

  # collecte complète
  python -m scraper.run --max-pages 60

  # seulement Farojob, avec un vrai navigateur (si requests est bloqué)
  python -m scraper.run --sites farojob --browser

  # mise à jour : ignore les offres déjà présentes dans data/raw/
  python -m scraper.run --incremental

Sortie : data/raw/<site>_<AAAAMMJJ_HHMM>.csv  + un rapport de remplissage.
"""
from __future__ import annotations

import argparse
import csv
import logging
from datetime import datetime
from pathlib import Path

import pandas as pd

from . import SCRAPERS
from .base import COLUMNS, strip_query

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"


def known_urls_in(raw_dir: Path) -> set[str]:
    """Toutes les URLs déjà présentes dans les CSV de data/raw/."""
    urls: set[str] = set()
    for f in raw_dir.glob("*.csv"):
        try:
            urls.update(strip_query(u) for u in pd.read_csv(f, usecols=["url"])["url"].dropna())
        except (ValueError, pd.errors.EmptyDataError):
            pass
    return urls


def fill_report(path: Path) -> None:
    """Affiche le % de valeurs non vides par colonne.
    -> si une colonne importante est à 0 %, le sélecteur doit être corrigé."""
    df = pd.read_csv(path)
    if df.empty:
        print(f"  {path.name} : aucune offre collectée")
        return
    filled = (df.notna().mean() * 100).round(0).astype(int)
    print(f"\n  {path.name} : {len(df)} offres")
    for col in COLUMNS:
        bar = "#" * (filled[col] // 10)
        flag = "  <-- vide" if filled[col] == 0 else ""
        print(f"    {col:<17} {filled[col]:>3}% {bar}{flag}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Scraping des offres d'emploi tunisiennes")
    ap.add_argument("--sites", nargs="+", default=list(SCRAPERS), choices=list(SCRAPERS))
    ap.add_argument("--max-pages", type=int, default=5, help="pages de liste par site")
    ap.add_argument("--max-offers", type=int, default=None, help="offres max par site")
    ap.add_argument("--incremental", action="store_true",
                    help="ignorer les URLs déjà présentes dans data/raw/")
    ap.add_argument("--browser", action="store_true", help="utiliser Playwright")
    ap.add_argument("--debug", action="store_true", help="sauver le HTML dans data/debug/")
    ap.add_argument("--out", type=Path, default=RAW_DIR)
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)-9s %(message)s",
                        datefmt="%H:%M:%S")
    args.out.mkdir(parents=True, exist_ok=True)
    known = known_urls_in(args.out) if args.incremental else set()
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    debug_dir = ROOT / "data" / "debug" if args.debug else None

    outputs = []
    for site in args.sites:
        scraper = SCRAPERS[site](debug_dir=debug_dir, use_browser=args.browser)
        path = args.out / f"{site}_{stamp}.csv"
        n = 0
        # On écrit ligne par ligne : si le script s'arrête, rien n'est perdu.
        with path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=COLUMNS)
            writer.writeheader()
            try:
                for row in scraper.run(args.max_pages, args.max_offers, known):
                    writer.writerow(row)
                    n += 1
                    if n % 25 == 0:
                        f.flush()
                        logging.info("%s : %s offres enregistrées", site, n)
            except KeyboardInterrupt:
                logging.warning("Interrompu par l'utilisateur, fichier conservé.")
            finally:
                scraper.close()
        logging.info("%s terminé : %s offres -> %s", site, n, path)
        outputs.append(path)

    print("\n=== Rapport de remplissage ===")
    for p in outputs:
        fill_report(p)


if __name__ == "__main__":
    main()
