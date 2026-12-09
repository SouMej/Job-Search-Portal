"""
Étiquetage faible (weak supervision) : domaine métier par règles de mots-clés.

Pourquoi des règles ? Le champ « secteur » des sites décrit l'ENTREPRISE, pas
le POSTE (un développeur dans une banque est publié en « Banque / Finance »).
Il n'existe donc aucune étiquette « domaine métier » fiable à apprendre.

Méthode :
  1. Exceptions explicites (ex. 'délégué médical' = métier commercial).
  2. Règles sur le TITRE nettoyé, testées dans un ORDRE DE PRIORITÉ fixe
     (du domaine le plus spécifique au plus général).
  3. Si le titre ne suffit pas : comptage des mots-clés dans la DESCRIPTION,
     accepté seulement si un domaine domine nettement.
  4. Sinon : « Non classé » -> exclu de l'entraînement, mais le modèle
     prédira son domaine (c'est justement l'intérêt du ML).

La qualité de ces étiquettes est mesurée sur un échantillon vérifié à la main
(data/annotation/), jamais supposée.
"""
from __future__ import annotations

import re

from .text import clean_title, normalize_text

# Ordre = priorité (premier domaine trouvé dans le titre = étiquette)
DOMAINS: dict[str, list[str]] = {
    "Data & IA": [
        r"\bdata\b", r"machine learning", r"deep learning", r"intelligence artificielle",
        r"\bia\b", r"\bai\b", r"big data", r"business intelligence", r"\bbi\b",
        r"power bi", r"analyste de donnees", r"donnees", r"statistic", r"\bnlp\b", r"computer vision",
    ],
    "Informatique & Développement": [
        r"develop", r"\bdev\b", r"full ?stack", r"front ?end", r"back ?end", r"\bweb\b",
        r"\bmobile\b", r"logiciel", r"software", r"informati", r"\bit\b", r"devops", r"cloud",
        r"reseau", r"systemes? (d.information|informatique)", r"\bsi\b", r"cyber", r"securite (des )?(si|systemes|informatique)",
        r"testeur", r"\bqa\b", r"\bphp\b", r"\bjava\b", r"dotnet", r"asp net", r"angular", r"react",
        r"python", r"odoo", r"\berp\b", r"\bsap\b", r"helpdesk", r"programm", r"wordpress",
        r"\bsql\b", r"integrateur", r"\bdba\b", r"salesforce", r"\bcrm\b", r"\bux\b", r"\bui\b",
        r"technicien (support|informatique)", r"webmaster", r"power platform", r"\bbim\b", r"administrat\w* (systeme|reseau|base|bd|si|it)",
    ],
    "Santé & Pharmacie": [
        r"medec", r"infirm", r"pharma", r"\bsante\b", r"medical", r"laboratoire d.analyse",
        r"kine", r"\bdentai", r"sage femme", r"aide soignant", r"optic", r"biolog",
        r"paramedic", r"veterinai", r"psycholog", r"radiolog", r"orthophon", r"nutrition",
        r"preparat\w* en pharmacie", r"therapeut", r"instrumentist", r"ambulanc", r"patientele",
    ],
    "Enseignement & Formation": [
        r"enseign", r"professeu", r"formateu", r"formatrice", r"educat", r"institut",
        r"teacher", r"tuteur", r"tutor", r"puericult", r"\becole\b", r"documentaliste",
        r"bibliothec", r"orientation", r"surveillant", r"animatri", r"maitresse",
    ],
    "Hôtellerie, Restauration & Tourisme": [
        r"hotel", r"cuisin", r"chef de partie", r"serveu", r"barman", r"barista", r"patiss",
        r"boulang", r"restaura", r"touris", r"voyage", r"femme de chambre", r"housekeep",
        r"steward", r"animat\w* (touristique|hotel)", r"croissant", r"pizza", r"traiteur",
        r"chef de rang", r"maitre d.hotel", r"\bspa\b", r"commis", r"crepier",
        r"guest relation", r"gouvernante", r"valet", r"reservation", r"billetterie", r"escale",
    ],
    "Marketing, Communication & Design": [
        r"marketing", r"community", r"communication", r"graphi", r"design", r"infograph",
        r"content", r"contenu", r"webmarket", r"\bseo\b", r"social media", r"reseaux sociaux", r"brand",
        r"evenementiel", r"audiovisuel", r"monteu", r"video", r"photograph", r"redact",
        r"journalis", r"copywrit", r"media", r"cadreu", r"motion",
    ],
    "Service client & Centre d'appels": [
        r"teleconseil", r"tele ?operat", r"televente", r"teleprospect", r"telemarket",
        r"centre d.appel", r"call ?cent", r"service client", r"relation client",
        r"customer", r"charge\w* de clientele", r"conseill\w* client", r"support client",
        r"hotline", r"operat\w* telephon", r"\bagent\w* (de )?(saisie|back office)",
        r"back office", r"\bchat\b", r"televend", r"francophone", r"germanophone", r"italophone",
        r"anglophone", r"hispanophone", r"bilingue", r"booking", r"kunden", r"clienti",
        r"relations? clients?", r"\bsav\b", r"apres vente", r"qualification de leads",
        r"mise en relation",
    ],
    "Finance, Comptabilité & Audit": [
        r"compta", r"audit", r"financ", r"controle\w* de gestion", r"tresor", r"fiscal",
        r"banque", r"bancaire", r"credit", r"recouvrement", r"assuranc", r"actuai",
        r"factur", r"expert comptable", r"risque", r"microfinance", r"caisse d",
        r"\bchange\b", r"debt", r"patrimoine",
    ],
    "RH, Administration & Juridique": [
        r"ressources humaines", r"\brh\b", r"\bdrh\b", r"recrut", r"talent", r"paie",
        r"assistant\w* (de )?direction", r"assistant\w* administrat", r"secretai",
        r"office manager", r"reception", r"accueil", r"juridique", r"juriste", r"avocat",
        r"administrati", r"standardiste", r"\bhr\b", r"gestionnaire de personnel",
        r"assistant\w* de gestion", r"notaire", r"\bhrbp\b", r"\bhr\b", r"human resources", r"bureau d.ordre",
    ],
    "Logistique, Achats & Transport": [
        r"logisti", r"magasinier", r"supply", r"achat", r"achet", r"approvision", r"stock",
        r"transport", r"chauffeur", r"livreu", r"coursier", r"transit", r"import",
        r"export", r"douan", r"cariste", r"manutention", r"entrepot", r"inventaire",
        r"planificat", r"ordonnanc", r"dispatch", r"\bmagasin\b",
    ],
    "Commercial & Vente": [
        r"commerc", r"vendeu", r"\bvente", r"business develop", r"sales", r"caissi",
        r"account manager", r"key account", r"prospect", r"negocia", r"agent\w* immobili",
        r"boutique", r"chef de rayon", r"merchandis", r"showroom", r"conseill\w* de vente",
        r"responsable de magasin", r"responsable magasin", r"franchise", r"distribut",
        r"immobili", r"chef de produit",
    ],
    "Production & Qualité": [
        r"operat", r"ouvri", r"production", r"qualite", r"\bhse\b", r"methode", r"process",
        r"lean", r"textile", r"couture", r"couturi", r"piqueu", r"soud", r"polissage",
        r"usine", r"cabl", r"emballage", r"montage", r"assemblage", r"confection",
        r"controleu\w* qualite", r"conditionnement", r"injection", r"plasturg", r"securite",
        r"\bhygien", r"environnement", r"agroaliment", r"\behs\b",
        r"conducteu\w* (de )?(machine|ligne)", r"imprim", r"thermoform", r"machiniste",
    ],
    "Ingénierie, Maintenance & BTP": [
        r"ingenieu", r"maintenance", r"technicien", r"electri", r"electromeca", r"mecani",
        r"automat", r"genie civil", r"\bbtp\b", r"chantier", r"batiment", r"travaux",
        r"architect", r"dessinat", r"projeteu", r"bureau d.etude", r"topograph", r"plomb",
        r"frigori", r"climatis", r"menuisi", r"peintre", r"macon", r"grutier", r"\bcnc\b",
        r"tolerie", r"electronic", r"electroniq", r"mecatron", r"metrolog", r"hvac",
        r"froid", r"engineer", r"conducteur de travaux", r"chef de projet", r"\bcao\b",
        r"autocad", r"solidworks", r"energie", r"photovolta",
    ],
}

# Métiers dont le domaine n'est pas celui de leurs mots (vérifiés avant tout le reste)
OVERRIDES: list[tuple[str, str]] = [
    (r"delegu\w* medic", "Commercial & Vente"),
    (r"visiteu\w* medic", "Commercial & Vente"),
    (r"technico.?commerc", "Commercial & Vente"),
    (r"^\s*commerci", "Commercial & Vente"),
    (r"developpement (commercial|des affaires)|business develop", "Commercial & Vente"),
    (r"ingenieu\w* commerc", "Commercial & Vente"),
    (r"ingenieu\w* (logiciel|developp|informatique|devops|cloud|reseau|systemes?)", "Informatique & Développement"),
    (r"(data|donnees).{0,15}(scien|analy|engineer|ingenieur)", "Data & IA"),
    (r"comptable", "Finance, Comptabilité & Audit"),
    (r"charge\w* de recouvrement", "Finance, Comptabilité & Audit"),
    (r"assistant\w* commercial", "Commercial & Vente"),
    (r"chef de projet (it|informatique|digital|web)", "Informatique & Développement"),
]

UNLABELED = "Non classé"
LABELS = list(DOMAINS)
_COMPILED = {d: [re.compile(p) for p in pats] for d, pats in DOMAINS.items()}
_OVERRIDES = [(re.compile(p), d) for p, d in OVERRIDES]


def _hits(text: str) -> dict[str, int]:
    """Nombre de mots-clés distincts trouvés par domaine."""
    return {d: sum(bool(p.search(text)) for p in pats) for d, pats in _COMPILED.items()}


def _match_title(t: str) -> tuple[str, str] | None:
    for pat, dom in _OVERRIDES:
        if pat.search(t):
            return dom, "override"
    for dom, pats in _COMPILED.items():          # ordre de priorité
        if any(p.search(t) for p in pats):
            return dom, "titre"
    return None


def label_offer(titre: str | None, description: str | None = None) -> tuple[str, str]:
    """Renvoie (domaine, méthode) ; méthode ∈ {'override', 'titre', 'description', 'aucune'}.

    Les titres Tanitjobs ont souvent la forme 'Métier – précisions'. On cherche
    d'abord dans la partie 'Métier' seule (sinon 'Comptable – logiciel SAP'
    serait classé en Informatique à cause de 'SAP'), puis dans le titre entier.
    """
    full = clean_title(titre) or ""
    main = re.split(r"\s[–—-]\s", full)[0]
    for part in (main, full):
        res = _match_title(" " + normalize_text(part) + " ")
        if res:
            return res
    if isinstance(description, str) and description:
        h = sorted(_hits(" " + normalize_text(description[:1500]) + " ").items(),
                   key=lambda kv: kv[1], reverse=True)
        (d1, n1), (_, n2) = h[0], h[1]
        if n1 >= 3 and n1 >= 2 * max(n2, 1):    # domaine nettement dominant
            return d1, "description"
    return UNLABELED, "aucune"
