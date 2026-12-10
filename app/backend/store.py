"""
Stockage des offres : base SQLite (persistante) + copie en mémoire (rapide).

- Au premier démarrage, la base est créée à partir de data/processed/jobs_clean.csv
  et chaque offre reçoit le domaine PRÉDIT par le modèle (avec sa confiance).
- Les requêtes du portail filtrent la copie en mémoire (~4 000 offres : < 10 ms).
- Après une mise à jour (scraping), les nouvelles offres sont ajoutées à la base
  puis la copie en mémoire est rechargée.
"""
from __future__ import annotations

import sqlite3
import threading
from pathlib import Path

import pandas as pd

from src.predict import DomainClassifier
from src.text import normalize_text

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "data" / "portal.db"
CLEAN_CSV = ROOT / "data" / "processed" / "jobs_clean.csv"

COLUMNS = [
    "url", "source", "titre", "entreprise", "lieu", "gouvernorat", "secteur", "type_contrat",
    "contrat_CDI", "contrat_CDD", "contrat_SIVP_CIVP", "contrat_Karama", "contrat_Freelance",
    "contrat_Stage", "contrat_Temps_partiel", "teletravail_texte",
    "seniorite", "exp_min", "niveau_etudes", "salaire", "salaire_min", "salaire_max",
    "salaire_statut", "date_publication", "date_expiration", "offre_active", "description",
    "exigences", "texte_pre", "domaine", "confiance", "domaine_regles", "date_scraping",
]
CONTRATS = {"contrat_CDI": "CDI", "contrat_CDD": "CDD", "contrat_SIVP_CIVP": "SIVP / CIVP",
            "contrat_Karama": "Karama", "contrat_Freelance": "Freelance", "contrat_Stage": "Stage",
            "contrat_Temps_partiel": "Temps partiel"}


class Store:
    def __init__(self):
        self.lock = threading.Lock()
        self.clf = DomainClassifier()
        self.df = pd.DataFrame()
        self.updated_at = None
        if not DB_PATH.exists():
            self._init_db()
        self.reload()

    # ------------------------------------------------------------- base
    def _init_db(self):
        d = pd.read_csv(CLEAN_CSV)
        d = d.rename(columns={"domaine": "domaine_regles"})
        d["titre"] = d["titre_clean"]
        interim = ROOT / "data" / "interim" / "jobs_all.csv"
        if "date_scraping" not in d and interim.exists():      # date de collecte (traçabilité)
            dates = pd.read_csv(interim, usecols=["url", "date_scraping"]).drop_duplicates("url")
            d = d.merge(dates, on="url", how="left")
        pred = self.clf.predict_texts(d["texte_pre"].fillna(""))
        d = d.join(pred.rename(columns={"domaine_predit": "domaine"}))
        self.write(d, replace=True)

    def write(self, d: pd.DataFrame, replace: bool = False):
        d = d.reindex(columns=COLUMNS)
        with sqlite3.connect(DB_PATH) as con:
            if replace:
                d.to_sql("offres", con, if_exists="replace", index=False)
                con.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_url ON offres(url)")
            else:
                d.to_sql("_nouvelles", con, if_exists="replace", index=False)
                con.execute("INSERT OR IGNORE INTO offres SELECT * FROM _nouvelles")
                con.execute("DROP TABLE _nouvelles")

    def reload(self):
        with sqlite3.connect(DB_PATH) as con:
            d = pd.read_sql("SELECT rowid AS id, * FROM offres", con)
        for col in ("date_publication", "date_expiration", "date_scraping"):
            d[col] = pd.to_datetime(d[col], errors="coerce")
        d["recherche"] = (d["titre"].fillna("") + " " + d["entreprise"].fillna("") + " "
                          + d["description"].fillna("").str[:600]).map(normalize_text)
        d["contrats"] = d.apply(lambda r: [lab for c, lab in CONTRATS.items() if r.get(c) == 1], axis=1)
        with self.lock:
            self.df = d
            self.updated_at = d["date_scraping"].max()

    def known_urls(self) -> set[str]:
        return set(self.df["url"])

    # --------------------------------------------------------- requêtes
    def filter(self, q=None, domaine=None, gouvernorat=None, contrat=None, seniorite=None,
               salaire=False, actives=True, teletravail=False) -> pd.DataFrame:
        d = self.df
        m = pd.Series(True, index=d.index)
        if actives:
            m &= d["offre_active"] == 1
        if q:
            for mot in normalize_text(q).split():
                m &= d["recherche"].str.contains(mot, regex=False)
        if domaine:
            m &= d["domaine"].isin(domaine)
        if gouvernorat:
            m &= d["gouvernorat"].isin(gouvernorat)
        if contrat:
            cols = [c for c, lab in CONTRATS.items() if lab in contrat]
            m &= d[cols].eq(1).any(axis=1) if cols else False
        if seniorite:
            m &= d["seniorite"].isin(seniorite)
        if salaire:
            m &= d["salaire_statut"] == "affiché"
        if teletravail:
            m &= d["teletravail_texte"] == 1
        return d[m]
