"""Prétraitement de texte : normalisation, mots vides FR/EN, racinisation."""
from __future__ import annotations

import re
import unicodedata

from nltk.stem.snowball import SnowballStemmer

_STEM_FR = SnowballStemmer("french")

# Mots vides : français + anglais + mots très fréquents dans TOUTES les offres
# (ils n'aident pas à distinguer un domaine d'un autre).
STOPWORDS = set("""
a au aux avec ce ces dans de des du elle en et eux il ils je la le les leur lui ma mais me meme
mes moi mon ne nos notre nous on ou par pas pour qu que qui sa se ses son sur ta te tes toi ton
tu un une vos votre vous c d j l m n s t y ete etre avoir sont est ont fait faire plus tres
cette cet comme ainsi afin aussi tout tous toute toutes sans sous selon entre chez dont
the and or of to in for with on at by from as is are be an this that will you your our we
our their it its have has can all any
poste postes offre offres emploi recrute recrutons recherche recherchons candidat candidats
candidature profil h f hf mission missions principales principale niveau ans annee annees
experience minimum maitrise bonne bon bonnes capacite sens esprit travail equipe societe
entreprise tunisie tunis cdi cdd sivp temps plein job description postuler cv merci envoyer
""".split())


def strip_accents(text: str) -> str:
    text = unicodedata.normalize("NFKD", text)
    return "".join(c for c in text if not unicodedata.combining(c))


def normalize_text(text: str | None) -> str:
    """Minuscules, sans accents, sans URL / e-mail / téléphone / chiffres / ponctuation."""
    if not isinstance(text, str):
        return ""
    t = strip_accents(text.lower())
    t = re.sub(r"https?://\S+|www\.\S+", " ", t)
    t = re.sub(r"\S+@\S+", " ", t)
    t = re.sub(r"\+?\d[\d\s.-]{6,}\d", " ", t)       # numéros de téléphone
    t = re.sub(r"[^a-z\s]", " ", t)                   # garde uniquement les lettres latines
    return re.sub(r"\s+", " ", t).strip()


def tokenize(text: str, stem: bool = True) -> list[str]:
    toks = [w for w in normalize_text(text).split() if len(w) > 2 and w not in STOPWORDS]
    return [_STEM_FR.stem(w) for w in toks] if stem else toks


def preprocess(text: str | None, stem: bool = True) -> str:
    """Texte prêt pour TF-IDF : 'Développeurs Full-Stack H/F' -> 'developpeur full stack'."""
    return " ".join(tokenize(text, stem))


RECRUTE_RE = re.compile(r"^(.{2,70}?)\s+(?:recrute(?:nt)?|is hiring|is looking for|embauche)\s+"
                        r"(?:des |un |une |le |la |l['’]\s?)?", re.I)


def entreprise_from_title(title: str | None) -> str | None:
    """'Hôtel le Pacha recrute Commis de Restaurant' -> 'Hôtel le Pacha' (format Farojob)."""
    if not isinstance(title, str):
        return None
    m = RECRUTE_RE.match(title)
    return m[1].strip() if m else None


def clean_title(title: str | None) -> str | None:
    """Retire ce qui n'est pas le métier : '| Ville', '(H/F)', '– 2 postes'.
    'Comptable (H/F) – facturation | Sfax' -> 'Comptable – facturation'"""
    if not isinstance(title, str):
        return None
    t = title.split("|")[0]                                       # suffixe ville Tanitjobs
    t = RECRUTE_RE.sub("", t)                                     # préfixe 'Entreprise recrute' (Farojob)
    t = re.sub(r"(?<=\w)\.(?:e|es|ne|nes|se|ses|re|res|rice|rices|trice|trices)\b", "", t)  # Chargé.e
    # marques d'écriture inclusive : Assistant(e) -> Assistant, Contrôleur(se) -> Contrôleur
    t = re.sub(r"\((e|ne|se|re|ère|ere|trice|rice|euse|le|ve|fe|s|es)\)", "", t, flags=re.I)
    t = re.sub(r"\(\s*[HhFf]\s*/\s*[HhFf]\s*\)|\b[HhFf]\s*/\s*[HhFf]\b", " ", t)
    t = re.sub(r"[–-]\s*\d+\s*postes?", " ", t, flags=re.I)
    t = re.sub(r"\s+", " ", t).strip(" -–,")
    return t or None
