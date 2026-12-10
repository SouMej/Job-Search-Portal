"""
API du portail d'emploi + service de la page web.

Lancer depuis la racine du projet :
    uvicorn app.backend.main:app --reload
puis ouvrir http://127.0.0.1:8000
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from src.text import preprocess

from .refresh import Refresher
from .store import CONTRATS, Store

FRONT = Path(__file__).resolve().parents[1] / "frontend"
SENIORITE = ["Débutant [0;1[", "Junior [1;3[", "Confirmé [3;5[", "Senior [5;+∞["]

app = FastAPI(title="Radar Emploi Tunisie", version="1.0")
store = Store()
refresher = Refresher(store)


def _clean(v):
    """Valeurs JSON propres : NaN -> None, dates -> 'AAAA-MM-JJ', numpy -> Python."""
    if v is None or v is pd.NaT or (isinstance(v, float) and math.isnan(v)):
        return None
    if isinstance(v, pd.Timestamp):
        return None if pd.isna(v) else v.strftime("%Y-%m-%d")
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating,)):
        return None if np.isnan(v) else float(v)
    return v


def _card(r: pd.Series) -> dict:
    return {k: _clean(r.get(k)) for k in (
        "id", "titre", "entreprise", "gouvernorat", "lieu", "source", "domaine", "confiance",
        "salaire_min", "salaire_max", "salaire_statut", "date_publication", "seniorite",
        "teletravail_texte", "offre_active")} | {"contrats": r["contrats"]}


def _split(v: Optional[str]) -> list[str]:
    return [x for x in (v or "").split("|") if x]


# ------------------------------------------------------------------ offres
@app.get("/api/offres")
def offres(q: str = "", domaine: str = "", gouvernorat: str = "", contrat: str = "",
           seniorite: str = "", salaire: bool = False, actives: bool = True, teletravail: bool = False,
           tri: str = "recent", page: int = Query(1, ge=1), taille: int = Query(20, ge=1, le=100)):
    d = store.filter(q, _split(domaine), _split(gouvernorat), _split(contrat), _split(seniorite),
                     salaire, actives, teletravail)
    if tri == "salaire":
        d = d.sort_values(["salaire_max", "salaire_min"], ascending=False, na_position="last")
    else:
        d = d.sort_values(["date_publication", "id"], ascending=False)
    total = len(d)
    page_df = d.iloc[(page - 1) * taille: page * taille]
    return {"total": total, "page": page, "pages": max(1, math.ceil(total / taille)),
            "offres": [_card(r) for _, r in page_df.iterrows()]}


@app.get("/api/offres/{oid}")
def offre(oid: int):
    d = store.df
    r = d[d["id"] == oid]
    if r.empty:
        raise HTTPException(404, "Offre introuvable")
    r = r.iloc[0]
    out = _card(r) | {k: _clean(r.get(k)) for k in (
        "url", "description", "exigences", "secteur", "type_contrat", "niveau_etudes", "salaire",
        "date_expiration", "domaine_regles")}
    # Domaines les plus probables, pour expliquer la classification
    proba = store.clf.model.predict_proba([r["texte_pre"] or ""])[0]
    top = np.argsort(proba)[::-1][:3]
    out["top_domaines"] = [{"domaine": store.clf.model.classes_[i], "proba": round(float(proba[i]), 3)} for i in top]
    return out


@app.get("/api/filtres")
def filtres(actives: bool = True):
    d = store.df[store.df["offre_active"] == 1] if actives else store.df
    vc = lambda s: [{"valeur": k, "n": int(v)} for k, v in s.value_counts().items()]
    return {
        "domaines": vc(d["domaine"]),
        "gouvernorats": vc(d["gouvernorat"].dropna()),
        "contrats": [{"valeur": lab, "n": int((d[c] == 1).sum())} for c, lab in CONTRATS.items()],
        "seniorite": [{"valeur": s, "n": int((d["seniorite"] == s).sum())} for s in SENIORITE],
    }


# ------------------------------------------------------------------ marché
@app.get("/api/stats")
def stats():
    d = store.df[store.df["offre_active"] == 1]
    sal = d[d["salaire_statut"] == "affiché"].assign(
        ref=lambda x: x[["salaire_min", "salaire_max"]].mean(axis=1))
    med = sal.groupby("domaine")["ref"].agg(["median", "count"])
    med = med[med["count"] >= 10].sort_values("median", ascending=False)
    exp = d.groupby("domaine")["exp_min"].median()
    return {
        "actives": int(len(d)),
        "entreprises": int(d["entreprise"].nunique()),
        "gouvernorats": int(d["gouvernorat"].nunique()),
        "part_salaire": round(float((d["salaire_statut"] == "affiché").mean()), 3),
        "teletravail": round(float(d["teletravail_texte"].mean()), 3),
        "mise_a_jour": _clean(store.updated_at),
        "par_domaine": [{"domaine": k, "n": int(v), "exp_mediane": _clean(exp.get(k))}
                        for k, v in d["domaine"].value_counts().items()],
        "par_gouvernorat": [{"gouvernorat": k, "n": int(v)} for k, v in d["gouvernorat"].value_counts().head(10).items()],
        "salaire_median": [{"domaine": k, "median": round(float(r["median"])), "n": int(r["count"])} for k, r in med.iterrows()],
        "par_source": [{"source": k, "n": int(v)} for k, v in d["source"].value_counts().items()],
        "modele": store.clf.meta,
    }


# ------------------------------------------------------------ classifieur
class Texte(BaseModel):
    titre: str = Field("", max_length=300)
    description: str = Field("", max_length=8000)


@app.post("/api/classer")
def classer(t: Texte):
    if len((t.titre + t.description).strip()) < 3:
        raise HTTPException(422, "Écrivez au moins un titre de poste.")
    texte = preprocess(f"{t.titre}. {t.description}")
    proba = store.clf.model.predict_proba([texte])[0]
    order = np.argsort(proba)[::-1]
    return {"texte_pretraite": texte,
            "resultats": [{"domaine": store.clf.model.classes_[i], "proba": round(float(proba[i]), 3)} for i in order[:5]]}


# ------------------------------------------------------------ mise à jour
@app.post("/api/actualiser")
def actualiser(max_pages: int = Query(3, ge=1, le=20)):
    if not refresher.start(max_pages):
        return {"lance": False, "statut": refresher.status}
    return {"lance": True, "statut": refresher.status}


@app.get("/api/actualiser")
def statut_actualisation():
    return refresher.status | {"mise_a_jour": _clean(store.updated_at)}


# ------------------------------------------------------------ page web
app.mount("/static", StaticFiles(directory=FRONT), name="static")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(FRONT / "index.html")
