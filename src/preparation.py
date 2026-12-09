"""
Phase 3 CRISP-DM : fonctions de préparation des données.

Chaque fonction fait UNE transformation et est réutilisée à l'identique par
les notebooks ET par le portail (sprint 5), pour que les nouvelles offres
scrapées subissent exactement le même traitement que les données d'entraînement.
"""
from __future__ import annotations

import html
import re

import numpy as np
import pandas as pd

from .labeling import label_offer
from .text import clean_title, entreprise_from_title, normalize_text, strip_accents

# Bornes de plausibilité d'un salaire MENSUEL en TND (hypothèse documentée :
# en dessous de 300 ou au-dessus de 20 000 TND/mois, la valeur est jugée invalide,
# ex. le marqueur '9999 - 99999 TND' utilisé par certains recruteurs).
SALAIRE_MIN_PLAUSIBLE, SALAIRE_MAX_PLAUSIBLE = 300, 20_000

GOUVERNORATS = [
    "Tunis", "Ariana", "Ben Arous", "Manouba", "Nabeul", "Zaghouan", "Bizerte",
    "Beja", "Jendouba", "Kef", "Siliana", "Sousse", "Monastir", "Mahdia", "Sfax",
    "Kairouan", "Kasserine", "Sidi Bouzid", "Gabes", "Medenine", "Tataouine",
    "Gafsa", "Tozeur", "Kebili",
]
_GOV_NORM = {normalize_text(g): g for g in GOUVERNORATS}
_GOV_NORM.update({"la manouba": "Manouba", "le kef": "Kef", "el kef": "Kef",
                  "zaghouen": "Zaghouan", "medenin": "Medenine", "grand tunis": "Tunis"})

# Villes / quartiers fréquents dans les données -> gouvernorat (lieux sans gouvernorat écrit)
_VILLES = {
    "la marsa": "Tunis", "carthage": "Tunis", "le bardo": "Tunis", "bardo": "Tunis",
    "montplaisir": "Tunis", "lafayette": "Tunis", "belvedere": "Tunis", "lac": "Tunis",
    "centre urbain nord": "Tunis", "sidi daoud": "Tunis", "la goulette": "Tunis",
    "megrine": "Ben Arous", "rades": "Ben Arous", "ezzahra": "Ben Arous", "hammam lif": "Ben Arous",
    "ennasr": "Ariana", "soukra": "Ariana", "mnihla": "Ariana", "menzah": "Ariana", "raoued": "Ariana",
    "charguia": "Tunis", "hammamet": "Nabeul", "haouaria": "Nabeul", "soliman": "Nabeul",
    "solimen": "Nabeul", "kelibia": "Nabeul", "korba": "Nabeul", "grombalia": "Nabeul",
    "ksar hellal": "Monastir", "moknine": "Monastir", "khzema": "Sousse", "hammam sousse": "Sousse",
    "kalaa": "Sousse", "enfidha": "Sousse", "menzel bourguiba": "Bizerte", "mateur": "Bizerte",
    "djerba": "Medenine", "zarzis": "Medenine",
}
# Noms arabes (quelques offres ont un lieu écrit en arabe)
_ARABE = {"سوسة": "Sousse", "صفاقس": "Sfax", "نابل": "Nabeul", "أريانة": "Ariana",
          "اريانة": "Ariana", "بنزرت": "Bizerte", "المنستير": "Monastir", "بن عروس": "Ben Arous",
          "تونس": "Tunis"}   # en dernier : « تونس » désigne aussi le pays
# Pays / villes étrangères rencontrés (offres hors Tunisie)
_ETRANGER = r"""tripoli benghazi libye libya paris france kinshasa congo nouakchott nouadhibou mauritanie
canada beirut beyrouth liban koweit kuwait qatar doha dubai emirats riyad arabie oman senegal dakar
abidjan ivoire maroc casablanca algerie alger italie allemagne germany belgique espagne suisse
luxembourg tchad niger mali cameroun gabon djibouti egypte irak bahrein jordanie malte""".split()


# --------------------------------------------------------------------------
# Salaire
# --------------------------------------------------------------------------

def parse_salaire(value) -> tuple[float, float, str]:
    """Texte -> (salaire_min, salaire_max, statut).

    statut ∈ {'absent', 'confidentiel', 'affiché', 'invalide'}
    'Entre 500 DT et 1000 DT' -> (500, 1000, 'affiché')
    '1200 - 1500 TND'         -> (1200, 1500, 'affiché')
    'Plus 3000 DT'            -> (3000, nan, 'affiché')
    '9999 - 99999 TND'        -> (nan, nan, 'invalide')
    """
    if not isinstance(value, str) or not value.strip():
        return np.nan, np.nan, "absent"
    v = normalize_text(value)
    if "confidentiel" in v or "negoci" in v or "selon" in v:
        return np.nan, np.nan, "confidentiel"
    nums = [float(n.replace(" ", "")) for n in re.findall(r"\d[\d ]*", value.replace(" ", " "))]
    nums = [n for n in nums if n > 0]
    if not nums:
        return np.nan, np.nan, "absent"
    lo, hi = (nums[0], nums[1]) if len(nums) >= 2 else (nums[0], np.nan)
    if v.startswith("plus"):
        hi = np.nan
    if not np.isnan(hi) and hi < lo:              # incohérence : min > max -> on inverse
        lo, hi = hi, lo
    vals = [x for x in (lo, hi) if not np.isnan(x)]
    if any(x < SALAIRE_MIN_PLAUSIBLE or x > SALAIRE_MAX_PLAUSIBLE for x in vals):
        return np.nan, np.nan, "invalide"
    return lo, hi, "affiché"


# --------------------------------------------------------------------------
# Expérience et niveau d'études (deux vocabulaires différents selon le site)
# --------------------------------------------------------------------------

def parse_experience(value) -> tuple[float, float]:
    """Texte -> (années_min, années_max). Unifie les vocabulaires des deux sites :
    '1 à 3 ans' (Tanitjobs) et 'Entre 1 et 2 ans' (Keejob) -> même format."""
    if not isinstance(value, str):
        return np.nan, np.nan
    v = normalize_text(value)
    if "debutant" in v or "aucune" in v:
        return 0.0, 0.0
    if "moins d un an" in v:
        return 0.0, 1.0
    nums = [float(n) for n in re.findall(r"\d+", value)]
    if not nums:
        return np.nan, np.nan
    if "plus" in v or "minimum" in v:
        return nums[0], np.nan
    return (nums[0], nums[1]) if len(nums) >= 2 else (nums[0], nums[0])


# Niveau d'études -> nombre d'années après le Bac (variable ordinale)
_ETUDES = [
    (r"doctorat|phd|expert|recherche", 8), (r"medecin", 7),
    (r"bac \+ ?5|master|ingenieur|dess|dea|grandes ecoles", 5),
    (r"bac \+ ?4|maitrise", 4), (r"bac \+ ?3|licence", 3),
    (r"bac \+ ?2|bts|dut", 2), (r"bac \+ ?1", 1),
    (r"bac non valide|lycee|secondaire|bac professionnel|bep|cap|formations? professionnelles?", -1),
    (r"primaire", -2), (r"\bbac\b", 0),
]


def parse_niveau_etudes(value) -> float:
    """'Licence, Bac + 3' -> 3 ; plusieurs niveaux -> le MINIMUM exigé."""
    if not isinstance(value, str):
        return np.nan
    found = []
    for seg in strip_accents(value.lower()).split(","):
        # dans chaque segment, le premier motif de la liste (le plus précis) gagne :
        # 'bac + 3' ne doit pas être lu comme 'bac'
        lvl = next((lvl for pat, lvl in _ETUDES if re.search(pat, seg)), None)
        if lvl is not None:
            found.append(lvl)
    return float(min(found)) if found else np.nan


# --------------------------------------------------------------------------
# Lieu, contrat, langues
# --------------------------------------------------------------------------

def parse_lieu(value) -> tuple[str | None, str]:
    """-> (gouvernorat, pays). Trois sites, trois façons d'écrire un lieu :
    'Kalaa El Kebira, Sousse, Tunisie'          -> ('Sousse', 'Tunisie')
    'Menzel Bourguiba, Gouvernorat de Bizerte'  -> ('Bizerte', 'Tunisie')
    'Avenue 2 Mars, Ksar Hellal, Tunisia'       -> ('Monastir', 'Tunisie')   # ville connue
    'Djbal El West, zaghouen, Tuvalu'           -> ('Zaghouan', 'Tunisie')   # gouvernorat fait foi
    'Nouakchott'                                -> (None, 'Étranger')
    'nord'                                      -> (None, 'Tunisie')         # lieu inconnu
    """
    if not isinstance(value, str) or not value.strip(" -"):
        return None, "Inconnu"
    for ar, g in _ARABE.items():
        if ar in value:
            return g, "Tunisie"
    t = " " + normalize_text(value) + " "
    m = re.search(r"gouvernorat de (?:l )?([a-z ]+?)(?: tunisie| tunisia|$| )", t)
    if m and _GOV_NORM.get(m[1].strip()):
        return _GOV_NORM[m[1].strip()], "Tunisie"
    # gouvernorat cité n'importe où (on garde le dernier : 'Ville, Gouvernorat, Pays')
    found = [(mm.start(), g) for k, g in _GOV_NORM.items() for mm in re.finditer(rf" {k} ", t)]
    if found:
        return max(found)[1], "Tunisie"
    for ville, g in _VILLES.items():
        if f" {ville} " in t:
            return g, "Tunisie"
    if any(f" {w} " in t for w in _ETRANGER):
        return None, "Étranger"
    return None, "Tunisie"


CONTRATS = {"CDI": r"\bcdi\b", "CDD": r"\bcdd\b", "SIVP_CIVP": r"sivp|civp",
            "Karama": r"karama", "Freelance": r"freelance|independant",
            "Stage": r"stage", "Temps_partiel": r"temps partiel"}


def contrat_flags(value) -> dict[str, int]:
    v = normalize_text(value) if isinstance(value, str) else ""
    return {f"contrat_{k}": int(bool(re.search(p, v))) for k, p in CONTRATS.items()}


def nb_langues(value) -> float:
    return float(len([x for x in str(value).split(",") if x.strip()])) if isinstance(value, str) else np.nan


# --------------------------------------------------------------------------
# Pipeline de nettoyage d'un DataFrame brut
# --------------------------------------------------------------------------

# Valeurs qui ont l'air remplies mais ne contiennent aucune information
# (« valeurs manquantes déguisées ») -> remises à vide
DISGUISED_MISSING = {
    "entreprise": [r"^entreprise anonyme$", r"^confidentiel"],
    "mots_cles": [r"^fr[ée]quence des e-?mails"],          # widget newsletter capté sur Farojob
    "titre": [r"^farojob$"],                               # page du site au lieu d'une offre
}
DUREE_VALIDITE_DEFAUT = 30      # jours, durée par défaut des sites quand l'expiration n'est pas donnée


def fix_farojob(df: pd.DataFrame) -> pd.DataFrame:
    """Corrige les défauts du scraper Farojob constatés sur les données réelles :
    - 'entreprise' lue dans la barre latérale (souvent une AUTRE entreprise) -> nom tiré du titre ;
    - préfixe 'Entreprises, ' ; type de contrat = tout le menu du site -> dernière valeur."""
    out = df.copy()
    f = out["source"] == "farojob"
    from_title = out.loc[f, "titre"].map(entreprise_from_title)
    link = out.loc[f, "entreprise"].str.replace(r"^Entreprises,\s*", "", regex=True)
    out.loc[f, "entreprise"] = from_title.fillna(link)
    out.loc[f, "type_contrat"] = out.loc[f, "type_contrat"].str.split(",").str[-1].str.strip()
    return out


def enrich(df: pd.DataFrame) -> pd.DataFrame:
    """Ajoute toutes les colonnes dérivées, SANS supprimer de lignes.
    (les suppressions sont décidées et justifiées dans le notebook)"""
    out = fix_farojob(df)
    for col, pats in DISGUISED_MISSING.items():
        bad = out[col].fillna("").str.strip().str.contains("|".join(pats), case=False, regex=True)
        out.loc[bad, col] = np.nan
    # Clarté : entités HTML ('&amp;' -> '&') et espaces
    for col in ("titre", "entreprise", "description", "exigences"):
        out[col] = out[col].map(lambda x: re.sub(r"\s+", " ", html.unescape(x)).strip()
                                if isinstance(x, str) else x)
    out["titre_clean"] = out["titre"].map(clean_title)

    sal = out["salaire"].map(parse_salaire)
    out["salaire_min"], out["salaire_max"], out["salaire_statut"] = sal.str[0], sal.str[1], sal.str[2]
    exp = out["experience"].map(parse_experience)
    out["exp_min"], out["exp_max"] = exp.str[0], exp.str[1]
    out["niveau_etudes_num"] = out["niveau_etudes"].map(parse_niveau_etudes)
    lieu = out["lieu"].map(parse_lieu)
    out["gouvernorat"], out["pays"] = lieu.str[0], lieu.str[1]
    etranger = out["type_contrat"].fillna("").str.contains(r"tranger", case=False)  # Farojob
    out.loc[etranger, "pays"] = "Étranger"
    out = pd.concat([out, pd.DataFrame(out["type_contrat"].map(contrat_flags).tolist(),
                                       index=out.index)], axis=1)
    out["nb_langues"] = out["langues"].map(nb_langues)
    out["nombre_postes"] = pd.to_numeric(out["nombre_postes"], errors="coerce")

    for col in ("date_publication", "date_expiration", "date_scraping"):
        out[col] = pd.to_datetime(out[col], errors="coerce")
    out["duree_validite_j"] = (out["date_expiration"] - out["date_publication"]).dt.days
    out["age_offre_j"] = (out["date_scraping"] - out["date_publication"]).dt.days
    # Actualité : une offre est active si elle n'a pas expiré à la date de collecte
    # (sans date d'expiration -> durée par défaut des sites)
    fin = out["date_expiration"].fillna(out["date_publication"] + pd.Timedelta(days=DUREE_VALIDITE_DEFAUT))
    out["offre_active"] = (fin >= out["date_scraping"]).astype(int)

    txt = (out["titre_clean"].fillna("") + " " + out["description"].fillna(""))
    out["teletravail_texte"] = txt.map(lambda t: int(bool(re.search(
        r"teletravail|remote|hybride|a distance", normalize_text(t)))))
    out["len_description"] = out["description"].fillna("").str.len()

    lab = out.apply(lambda r: label_offer(r["titre"], r["description"]), axis=1)
    out["domaine"], out["methode_label"] = lab.str[0], lab.str[1]
    return out


def model_text(df: pd.DataFrame) -> pd.Series:
    """Texte donné au modèle : titre nettoyé + description + exigences + mots-clés."""
    return (df["titre_clean"].fillna("") + ". " + df["description"].fillna("") + " "
            + df["exigences"].fillna("") + " " + df["mots_cles"].fillna("")).str.strip()
