"""
Prédiction du domaine métier pour de nouvelles offres (utilisé par le portail).

    from src.predict import DomainClassifier
    clf = DomainClassifier()
    clf.predict_df(df)   # df : colonnes brutes du scraper -> + domaine_predit, confiance

Le texte passe EXACTEMENT par le même prétraitement qu'à l'entraînement
(model_text -> preprocess), sinon les prédictions seraient faussées.
"""
from __future__ import annotations

import json
from pathlib import Path

import joblib
import pandas as pd

from .preparation import model_text
from .text import clean_title, preprocess

MODELS = Path(__file__).resolve().parent.parent / "models"
SEUIL_INCERTAIN = 0.40      # en dessous : le portail affiche « domaine incertain »


class DomainClassifier:
    def __init__(self, path: Path = MODELS / "classifieur_domaine.joblib"):
        self.model = joblib.load(path)
        meta = path.with_suffix(".json")
        self.meta = json.loads(meta.read_text(encoding="utf-8")) if meta.exists() else {}

    def predict_texts(self, texts_pre: pd.Series) -> pd.DataFrame:
        proba = self.model.predict_proba(texts_pre)
        best = proba.argmax(axis=1)
        return pd.DataFrame({"domaine_predit": self.model.classes_[best],
                             "confiance": proba.max(axis=1).round(3)}, index=texts_pre.index)

    def predict_df(self, df: pd.DataFrame) -> pd.DataFrame:
        work = df.copy()
        if "titre_clean" not in work:
            work["titre_clean"] = work["titre"].map(clean_title)
        for col in ("description", "exigences", "mots_cles"):
            if col not in work:
                work[col] = ""
        texts = model_text(work).map(preprocess)
        out = df.join(self.predict_texts(texts))
        out["domaine_incertain"] = out["confiance"] < SEUIL_INCERTAIN
        return out
