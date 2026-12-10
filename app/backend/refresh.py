"""
Mise à jour du portail : scraping incrémental -> préparation -> classification -> base.

Exactement la même chaîne que pendant le projet :
  scraper (sprint 1)  ->  enrich + filtres de qualité (sprint 3)  ->  modèle (sprint 4)
"""
from __future__ import annotations

import csv
import threading
from datetime import datetime

import pandas as pd

from scraper import SCRAPERS
from scraper.base import COLUMNS as RAW_COLUMNS
from src.preparation import enrich, model_text
from src.text import normalize_text, preprocess

from .store import ROOT, Store

RAW_DIR = ROOT / "data" / "raw"


class Refresher:
    def __init__(self, store: Store):
        self.store = store
        self.status = {"etat": "inactif", "message": "", "nouvelles": 0, "debut": None, "fin": None}
        self._thread: threading.Thread | None = None

    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self, max_pages: int = 3):
        if self.running():
            return False
        self.status = {"etat": "en_cours", "message": "Démarrage…", "nouvelles": 0,
                       "debut": datetime.now().isoformat(timespec="seconds"), "fin": None}
        self._thread = threading.Thread(target=self._run, args=(max_pages,), daemon=True)
        self._thread.start()
        return True

    def _run(self, max_pages: int):
        try:
            known = self.store.known_urls()
            rows = []
            stamp = datetime.now().strftime("%Y%m%d_%H%M")
            for site, cls in SCRAPERS.items():
                self.status["message"] = f"Lecture de {site}…"
                scraper = cls()
                site_rows = []
                try:
                    for row in scraper.run(max_pages=max_pages, known_urls=known):
                        site_rows.append(row)
                        self.status["message"] = f"Lecture de {site} : {len(site_rows)} nouvelles offres"
                except Exception as exc:  # un site en panne ne bloque pas les autres
                    self.status["message"] = f"{site} indisponible ({exc.__class__.__name__}), suite…"
                finally:
                    scraper.close()
                if site_rows:                       # données brutes conservées, comme au sprint 1
                    RAW_DIR.mkdir(parents=True, exist_ok=True)
                    with (RAW_DIR / f"{site}_{stamp}.csv").open("w", newline="", encoding="utf-8") as f:
                        w = csv.DictWriter(f, fieldnames=RAW_COLUMNS)
                        w.writeheader(); w.writerows(site_rows)
                rows += site_rows

            n = self._integrate(pd.DataFrame(rows, columns=RAW_COLUMNS)) if rows else 0
            self.status.update(etat="termine", nouvelles=n,
                               message=f"{n} nouvelle(s) offre(s) ajoutée(s)" if n else "Aucune nouvelle offre")
        except Exception as exc:
            self.status.update(etat="erreur", message=f"Échec de la mise à jour : {exc}")
        finally:
            self.status["fin"] = datetime.now().isoformat(timespec="seconds")

    def _integrate(self, raw: pd.DataFrame) -> int:
        self.status["message"] = "Nettoyage et classification…"
        e = enrich(raw)
        # mêmes règles de qualité qu'au sprint 3
        e = e[(e["pays"] != "Étranger") & e["titre"].notna() & (e["len_description"] >= 50)]
        # doublons exacts avec les offres déjà en base (même titre, entreprise, description)
        base = self.store.df
        key = lambda df: (df["titre"].fillna("").map(normalize_text) + "|" + df["entreprise"].fillna("").map(normalize_text)
                          + "|" + df["description"].fillna("").str[:300].map(normalize_text))
        e = e[~key(e.assign(titre=e["titre_clean"])).isin(set(key(base)))]
        if e.empty:
            return 0
        e["texte_pre"] = model_text(e).map(preprocess)
        e["seniorite"] = pd.cut(e["exp_min"], [0, 1, 3, 5, float("inf")], right=False,
                                labels=["Débutant [0;1[", "Junior [1;3[", "Confirmé [3;5[", "Senior [5;+∞["]).astype(str)
        e.loc[e["exp_min"].isna(), "seniorite"] = None
        e = e.rename(columns={"domaine": "domaine_regles"})          # étiquette des règles (traçabilité)
        pred = self.store.clf.predict_texts(e["texte_pre"])
        e = e.join(pred.rename(columns={"domaine_predit": "domaine"}))  # domaine affiché = modèle
        e["titre"] = e["titre_clean"]
        for col in ("date_publication", "date_expiration", "date_scraping"):
            e[col] = e[col].dt.strftime("%Y-%m-%d")
        self.store.write(e)
        self.store.reload()
        return len(e)
