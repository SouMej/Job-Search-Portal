"""
Fonctions utilitaires partagées par les trois scrapers.

Stratégie d'extraction (de la plus fiable à la moins fiable) :
  1. Données structurées JSON-LD (schema.org/JobPosting) que beaucoup de
     sites d'emploi intègrent pour Google Jobs.
  2. Recherche de champs par libellé ("Type de contrat :", "Expérience", ...)
     -> ne dépend pas des classes CSS, donc résiste mieux aux changements.
  3. Sélecteurs propres à chaque site (dans tanitjobs.py, keejob.py, farojob.py).
"""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import date, timedelta

from bs4 import BeautifulSoup, Tag

# --------------------------------------------------------------------------
# Nettoyage de texte
# --------------------------------------------------------------------------

def clean(text: str | None) -> str | None:
    """Supprime les espaces multiples / retours à la ligne. Renvoie None si vide."""
    if text is None:
        return None
    text = re.sub(r"\s+", " ", str(text)).strip()
    return text or None


def html_to_text(html: str | None) -> str | None:
    """Convertit un fragment HTML en texte brut (les <li> deviennent des '* ')."""
    if not html:
        return None
    soup = BeautifulSoup(html, "lxml")
    for li in soup.find_all("li"):
        li.insert_before("* ")
    return clean(soup.get_text(" "))


def normalize(text: str) -> str:
    """Minuscules + suppression des accents : 'Expérience' -> 'experience'.
    Sert à comparer des libellés sans se soucier des accents ni de la casse."""
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c)).strip()


# --------------------------------------------------------------------------
# Dates en français
# --------------------------------------------------------------------------

MOIS = {
    "janvier": 1, "fevrier": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6,
    "juillet": 7, "aout": 8, "septembre": 9, "octobre": 10, "novembre": 11,
    "decembre": 12,
}


def parse_french_date(text: str | None, today: date | None = None) -> str | None:
    """Convertit une date écrite de plusieurs façons en 'AAAA-MM-JJ'.

    Formats gérés : '2026-12-08', '2026-12-08T10:00:00+01:00', '08/12/2026',
    '8 décembre 2026', "aujourd'hui", 'hier', 'il y a 3 jours / semaines / mois'.
    Renvoie None si aucun format ne correspond (valeur manquante, pas d'erreur).
    """
    if not text:
        return None
    today = today or date.today()
    t = normalize(text)

    # Format ISO (avec ou sans heure)
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", t)
    if m:
        return f"{m[1]}-{m[2]}-{m[3]}"

    # Format JJ/MM/AAAA ou JJ-MM-AAAA ou JJ.MM.AAAA
    m = re.search(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", t)
    if m:
        return date(int(m[3]), int(m[2]), int(m[1])).isoformat()

    # Format '8 décembre 2026'
    m = re.search(r"(\d{1,2})\s+([a-z]+)\s+(\d{4})", t)
    if m and m[2] in MOIS:
        return date(int(m[3]), MOIS[m[2]], int(m[1])).isoformat()

    # Dates relatives
    if "aujourd" in t:
        return today.isoformat()
    if "hier" in t:
        return (today - timedelta(days=1)).isoformat()
    m = re.search(r"il y a\s+(\d+)\s+(minute|heure|jour|semaine|mois|an)", t)
    if m:
        n, unit = int(m[1]), m[2]
        days = {"minute": 0, "heure": 0, "jour": n, "semaine": 7 * n,
                "mois": 30 * n, "an": 365 * n}[unit]
        return (today - timedelta(days=days)).isoformat()
    return None


# --------------------------------------------------------------------------
# 1) Extraction JSON-LD (schema.org/JobPosting)
# --------------------------------------------------------------------------

def _iter_jsonld(obj):
    """Parcourt récursivement un objet JSON-LD (listes, @graph) et renvoie chaque dict."""
    if isinstance(obj, list):
        for item in obj:
            yield from _iter_jsonld(item)
    elif isinstance(obj, dict):
        yield obj
        if "@graph" in obj:
            yield from _iter_jsonld(obj["@graph"])


def find_jobposting(soup: BeautifulSoup) -> dict | None:
    """Cherche un bloc <script type="application/ld+json"> de type JobPosting."""
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "")
        except (json.JSONDecodeError, TypeError):
            continue  # JSON mal formé : on ignore ce bloc
        for obj in _iter_jsonld(data):
            t = obj.get("@type")
            if t == "JobPosting" or (isinstance(t, list) and "JobPosting" in t):
                return obj
    return None


def _as_text(value) -> str | None:
    """Les champs JSON-LD peuvent être une chaîne, une liste ou un dict -> texte."""
    if value is None:
        return None
    if isinstance(value, list):
        parts = [_as_text(v) for v in value]
        return clean(", ".join(p for p in parts if p))
    if isinstance(value, dict):
        return clean(value.get("name") or value.get("credentialCategory")
                     or value.get("description"))
    return clean(str(value))


def _salary_text(base_salary) -> str | None:
    """Transforme baseSalary (schema.org) en texte du type '1200 - 1500 TND'."""
    if not isinstance(base_salary, dict):
        return _as_text(base_salary)
    currency = base_salary.get("currency", "")
    value = base_salary.get("value", {})
    if isinstance(value, dict):
        lo, hi = value.get("minValue"), value.get("maxValue")
        single = value.get("value")
        if lo and hi:
            return clean(f"{lo} - {hi} {currency}")
        if single:
            return clean(f"{single} {currency}")
    elif value:
        return clean(f"{value} {currency}")
    return None


def jobposting_to_record(jp: dict) -> dict:
    """Convertit un JobPosting JSON-LD vers notre schéma de colonnes."""
    org = jp.get("hiringOrganization")
    loc = jp.get("jobLocation")
    if isinstance(loc, list):
        loc = loc[0] if loc else None
    lieu = None
    if isinstance(loc, dict):
        addr = loc.get("address", {})
        if isinstance(addr, dict):
            parts = [addr.get("addressLocality"), addr.get("addressRegion"),
                     _as_text(addr.get("addressCountry"))]
            lieu = clean(", ".join(p for p in parts if p))
        else:
            lieu = _as_text(addr)

    return {
        "titre": _as_text(jp.get("title")),
        "entreprise": _as_text(org),
        "lieu": lieu,
        "secteur": _as_text(jp.get("industry")),
        "metiers": _as_text(jp.get("occupationalCategory")),
        "type_contrat": _as_text(jp.get("employmentType")),
        "mode_travail": _as_text(jp.get("jobLocationType")),
        "experience": _as_text(jp.get("experienceRequirements")),
        "niveau_etudes": _as_text(jp.get("educationRequirements")),
        "salaire": _salary_text(jp.get("baseSalary")),
        "date_publication": parse_french_date(_as_text(jp.get("datePosted"))),
        "date_expiration": parse_french_date(_as_text(jp.get("validThrough"))),
        "description": html_to_text(jp.get("description")),
        "exigences": html_to_text(_as_text(jp.get("qualifications"))),
        "nombre_postes": _as_text(jp.get("totalJobOpenings")),
        "mots_cles": _as_text(jp.get("skills")),
    }


# --------------------------------------------------------------------------
# 2) Extraction par libellé
# --------------------------------------------------------------------------

# Pour chaque colonne : les libellés possibles qu'on peut lire sur la page.
# (comparés sans accents ni majuscules, en "commence par")
LABELS = {
    "entreprise": ["entreprise", "societe", "employeur", "recruteur"],
    "lieu": ["lieu", "localisation", "ville", "region", "adresse", "gouvernorat"],
    "secteur": ["secteur", "secteur d'activite", "secteurs", "domaine", "categorie"],
    "metiers": ["metier", "metiers", "fonction"],
    "type_contrat": ["type de contrat", "type d'emploi", "type de poste",
                     "type d'offre", "contrat", "type d'emploi desire"],
    "mode_travail": ["mode de travail", "teletravail", "lieu de travail"],
    "experience": ["experience", "niveau d'experience", "experience requise",
                   "annees d'experience"],
    "niveau_etudes": ["niveau d'etude", "niveau d'etudes", "niveau d'education",
                      "diplome", "formation"],
    "langues": ["langue", "langues"],
    "salaire": ["salaire", "remuneration", "salaire propose"],
    "date_publication": ["date de publication", "publie le", "publiee le",
                         "date d'ajout", "publie", "date de mise en ligne"],
    "date_expiration": ["date d'expiration", "date limite", "expire le",
                        "date de cloture", "expiration"],
    "statut": ["statut"],
    "mots_cles": ["mots cles", "mots-cles", "mot cle", "competences", "tags"],
    "nombre_postes": ["nombre de postes", "postes vacants", "nombre de poste",
                      "nombre d'emplois", "postes"],
}

# Balises qui portent typiquement un libellé
LABEL_TAGS = ["dt", "th", "strong", "b", "span", "label", "h3", "h4", "h5",
              "li", "div", "p", "td", "small"]


def _value_after_label(el: Tag, label_text: str) -> str | None:
    """Étant donné l'élément qui contient le libellé, trouve la valeur associée."""
    own = clean(el.get_text(" ")) or ""
    # Cas 1 : 'Salaire : 1200 TND' dans le même élément
    if ":" in own:
        after = clean(own.split(":", 1)[1])
        if after:
            return after
    # Cas 2 : <dt>Salaire</dt><dd>1200 TND</dd>  ou  <th>..</th><td>..</td>
    sib = el.find_next_sibling()
    if sib is not None:
        txt = clean(sib.get_text(" "))
        if txt and len(txt) < 300:
            return txt
    # Cas 3 : <div><span>Salaire</span> 1200 TND</div> -> texte du parent moins le libellé
    parent = el.parent
    if parent is not None:
        ptxt = clean(parent.get_text(" ")) or ""
        if ptxt.lower().startswith(own.lower()):
            rest = clean(ptxt[len(own):].lstrip(" :"))
            if rest and len(rest) < 300:
                return rest
    return None


def extract_labeled_fields(soup: BeautifulSoup, fields: list[str] | None = None) -> dict:
    """Parcourt les petits éléments de la page et associe libellé -> valeur.

    On ne regarde que les éléments courts (< 45 caractères) pour éviter de
    prendre un paragraphe de description qui contiendrait le mot 'salaire'.
    """
    fields = fields or list(LABELS)
    found: dict[str, str] = {}
    for el in soup.find_all(LABEL_TAGS):
        raw = clean(el.get_text(" "))
        if not raw or len(raw) > 45:
            continue
        head = normalize(raw.split(":", 1)[0])
        # On garde le libellé le PLUS LONG qui correspond : 'lieu de travail'
        # doit aller vers mode_travail, pas vers lieu ; 'date d'expiration'
        # vers date_expiration, pas vers date_publication.
        # « commence par » n'est accepté que pour un élément feuille (sans balise
        # enfant) ; sinon un conteneur <li><span>Libellé</span><span>Valeur</span>
        # serait lu comme un libellé et on prendrait le <li> suivant comme valeur.
        is_leaf = el.find(True) is None
        best_field, best_len, inline = None, 0, False
        for field in fields:
            for lab in LABELS[field]:
                match = head == lab or (is_leaf and head.startswith(lab + " "))
                if match and len(lab) > best_len:
                    best_field, best_len, inline = field, len(lab), head != lab
        if best_field is None or best_field in found:
            continue
        if inline and ":" not in raw:
            # Feuille 'Salaire 1200 TND' : la valeur est la suite du texte
            value = clean(raw[best_len:])
        else:
            value = _value_after_label(el, raw)
        if value and normalize(value) != head:
            found[best_field] = value
    return found


def section_text(soup: BeautifulSoup, headings: list[str]) -> str | None:
    """Renvoie le texte qui suit un titre de section ('Description du poste', ...)
    jusqu'au titre suivant. Utile pour la description et les exigences."""
    wanted = [normalize(h) for h in headings]
    for h in soup.find_all(["h1", "h2", "h3", "h4", "h5", "strong", "b"]):
        title = normalize(clean(h.get_text(" ")) or "")
        if not any(title.startswith(w) for w in wanted):
            continue
        parts = []
        for sib in h.find_next_siblings():
            if sib.name in ("h1", "h2", "h3", "h4") :
                break
            txt = clean(sib.get_text(" "))
            if txt:
                parts.append(txt)
        text = clean(" ".join(parts))
        if text and len(text) > 30:
            return text
    return None


def meta_content(soup: BeautifulSoup, *names: str) -> str | None:
    """Lit <meta property="og:title" content="..."> ou <meta name="description">."""
    for name in names:
        tag = soup.find("meta", attrs={"property": name}) or soup.find("meta", attrs={"name": name})
        if tag and tag.get("content"):
            return clean(tag["content"])
    return None


def merge(*records: dict) -> dict:
    """Fusionne plusieurs dicts : la première valeur non vide gagne.
    -> on passe d'abord le JSON-LD (fiable), puis les libellés, puis les sélecteurs."""
    out: dict = {}
    for rec in records:
        for k, v in rec.items():
            if out.get(k) in (None, "") and v not in (None, ""):
                out[k] = v
    return out
