"""
Audit de la qualité des données selon les 8 dimensions du cours
(complétude, précision, conformité, cohérence, actualité, pertinence, unicité, clarté)
+ détection des quasi-doublons par similarité cosinus.
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer

from .preparation import DISGUISED_MISSING
from .text import entreprise_from_title, normalize_text

RAW_COLUMNS = [
    "source", "url", "reference", "titre", "entreprise", "lieu", "secteur",
    "metiers", "type_contrat", "mode_travail", "experience", "niveau_etudes",
    "langues", "salaire", "date_publication", "date_expiration", "statut",
    "description", "exigences", "nombre_postes", "mots_cles", "date_scraping",
]


def _pattern(s: str) -> str:
    """'1200 - 1500 TND' -> '# - # TND' : sert à compter les FORMATS distincts."""
    return re.sub(r"\d+", "#", s.strip())


def near_duplicate_pairs(df: pd.DataFrame, threshold: float = 0.9, chunk: int = 1000) -> pd.DataFrame:
    """Paires d'offres (i, j) dont le texte titre + description a une similarité
    cosinus TF-IDF >= threshold. Calcul par blocs pour limiter la mémoire."""
    text = (df["titre_clean"].fillna("") + " " + df["description"].fillna("")).map(normalize_text)
    X = TfidfVectorizer(min_df=1, sublinear_tf=True).fit_transform(text)  # lignes normées L2
    idx = df.index.to_numpy()
    rows = []
    for start in range(0, X.shape[0], chunk):
        S = (X[start:start + chunk] @ X.T).tocoo()
        for a, b, s in zip(S.row, S.col, S.data):
            i, j = start + a, b
            if i < j and s >= threshold:
                rows.append((idx[i], idx[j], round(float(s), 3)))
    return pd.DataFrame(rows, columns=["i", "j", "similarite"])


def audit(raw: pd.DataFrame, e: pd.DataFrame, n_near_dup: int | None = None) -> pd.DataFrame:
    """raw : colonnes brutes ; e : même données passées par preparation.enrich()."""
    n = len(e)
    pct = lambda x: round(100 * x / n, 1)
    titre_raw = raw["titre"].fillna("")
    sect = raw["secteur"].dropna().str.split(",").explode().str.strip()
    t_norm = e["titre_clean"].fillna("").map(normalize_text)
    junior = t_norm.str.contains(r"\b(?:junior|stagiaire|debutant|pfe)\b")
    senior = t_norm.str.contains(r"\b(?:senior|confirme|experimente|directeur|head)\b")
    present = [c for c in RAW_COLUMNS if c in raw]
    one_source = [c for c in present if raw.groupby("source")[c].apply(lambda s: s.notna().mean()).min() == 0
                  and raw[c].notna().any()] if raw["source"].nunique() > 1 else []

    disguised = sum(int(raw[c].fillna("").str.strip().str.contains("|".join(p), case=False, regex=True).sum())
                    for c, p in DISGUISED_MISSING.items() if c in raw)
    faro = raw[raw["source"] == "farojob"]
    pref = faro["titre"].map(entreprise_from_title)
    ok = pref.notna()
    ent_bad = int(sum(not (a.lower()[:6] in str(b).lower() or str(b).lower().replace("entreprises, ", "")[:6] in a.lower())
                      for a, b in zip(pref[ok], faro.loc[ok, "entreprise"])))
    actives = e["offre_active"] if "offre_active" in e else (e["date_expiration"] >= e["date_scraping"])
    rows = [
        ("Complétude", "% de cellules vides (colonnes brutes)", round(100 * raw[present].isna().mean().mean(), 1)),
        ("Complétude", "Valeurs manquantes déguisées (« Entreprise Anonyme »…)", disguised),
        ("Complétude", "% d'offres sans salaire exploitable", pct((e["salaire_statut"] != "affiché").sum())),
        ("Complétude", "% d'offres sans expérience exploitable", pct(e["exp_min"].isna().sum())),
        ("Complétude", "% d'offres sans niveau d'études exploitable", pct(e["niveau_etudes_num"].isna().sum())),
        ("Précision", "Salaires invalides (hors 300–20 000 TND)", int((e["salaire_statut"] == "invalide").sum())),
        ("Précision", "Descriptions de moins de 50 caractères", int((e["len_description"] < 50).sum())),
        ("Précision", "Dates de publication après la collecte", int((e["age_offre_j"] < 0).sum())),
        ("Précision", "Entreprise Farojob incohérente avec le titre", ent_bad),
        ("Conformité", "Formats de salaire distincts", raw["salaire"].dropna().map(_pattern).nunique()),
        ("Conformité", "Libellés d'expérience distincts", raw["experience"].nunique()),
        ("Conformité", "Libellés de niveau d'études distincts", raw["niveau_etudes"].nunique()),
        ("Cohérence", "Expiration avant publication", int((e["duree_validite_j"] < 0).sum())),
        ("Cohérence", "Titre junior/stagiaire mais ≥ 5 ans exigés", int((junior & (e["exp_min"] >= 5)).sum())),
        ("Cohérence", "Titre senior/confirmé mais ≤ 1 an exigé", int((senior & (e["exp_max"] <= 1)).sum())),
        ("Cohérence", "Libellés de secteur distincts (vocabulaires des sites)", sect.nunique()),
        ("Actualité", "Âge médian des offres à la collecte (jours)", float(e["age_offre_j"].median())),
        ("Actualité", "% d'offres inactives à la collecte", pct((actives == 0).sum())),
        ("Actualité", "Durée de validité > 90 jours", int((e["duree_validite_j"] > 90).sum())),
        ("Pertinence", "Offres hors Tunisie", int((e["pays"] == "Étranger").sum())),
        ("Pertinence", "Colonnes constantes (une seule valeur)", int(sum(raw[c].nunique() <= 1 for c in present))),
        ("Pertinence", "Colonnes remplies par un seul site", len(one_source)),
        ("Unicité", "Doublons exacts (titre + entreprise + description)",
         int(e.assign(_t=t_norm).duplicated(["_t", "entreprise", "description"]).sum())),
        ("Unicité", "Doublons titre nettoyé + entreprise", int(e.assign(_t=t_norm).duplicated(["_t", "entreprise"]).sum())),
        ("Clarté", "Titres avec entités HTML (&amp; …)", int(titre_raw.str.contains(r"&\w+;").sum())),
        ("Clarté", "Titres avec bruit ('| ville', '(H/F)')", int(titre_raw.str.contains(r"\||\(\s*[HhFf]\s*/").sum())),
        ("Clarté", "Titres de plus de 80 caractères", int((titre_raw.str.len() > 80).sum())),
    ]
    if n_near_dup is not None:
        k = max(i for i, r in enumerate(rows) if r[0] == "Unicité") + 1
        rows.insert(k, ("Unicité", "Quasi-doublons (cosinus ≥ 0,9)", n_near_dup))
    return pd.DataFrame(rows, columns=["dimension", "indicateur", "valeur"])
