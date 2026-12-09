# Job Search Portal — Tunisie

Projet Machine Learning (méthodologie CRISP-DM) : collecte d'offres d'emploi
tunisiennes, prétraitement, classification par domaine métier, portail web.

## Architecture du projet

```
job-search-portal/
├── README.md
├── requirements.txt
├── docs/                         Rédaction CRISP (une phase = un fichier)
│   └── 01_comprehension_metier.md
├── scraper/                      SPRINT 1 — collecte
│   ├── base.py                   Logique commune : requêtes polies, robots.txt, réessais, boucle
│   ├── utils.py                  Extraction JSON-LD, champs par libellé, dates FR, nettoyage
│   ├── tanitjobs.py              Scraper Tanitjobs
│   ├── keejob.py                 Scraper Keejob
│   ├── farojob.py                Scraper Farojob (WordPress)
│   └── run.py                    Ligne de commande + rapport de remplissage
├── data/
│   ├── raw/                      CSV bruts, jamais modifiés (un fichier par collecte)
│   ├── interim/                  Fusionné + dédoublonné (sprint 2)
│   ├── annotation/               Échantillon à vérifier à la main (sprint 2)
│   └── processed/                Prêt pour le ML (sprint 3)
├── notebooks/                    Sprints 2 à 4 : exploration, préparation, modélisation
├── src/                          Code réutilisé par les notebooks ET le portail
├── models/                       Modèles entraînés (.joblib)
├── app/
│   ├── backend/                  API (sprint 5)
│   └── frontend/                 Interface web (sprint 5)
├── reports/figures/              Graphiques pour la présentation
└── tests/                        Tests hors ligne du parsing
```

Principe : `data/raw/` n'est **jamais modifié**. Chaque étape lit le dossier
précédent et écrit dans le suivant, ce qui rend tout le pipeline reproductible.

## Installation

```bash
python -m venv .venv
# Windows : .venv\Scripts\activate      Linux/Mac : source .venv/bin/activate
pip install -r requirements.txt
python -m pytest tests -q          # doit afficher : 5 passed
```

Le mode navigateur (`--browser`) demande en plus : `playwright install chromium`

## Collecte (sprint 1)

```bash
# 1) Test rapide : 1 page par site, 5 offres max, HTML conservé
python -m scraper.run --max-pages 1 --max-offers 5 --debug

# 2) Collecte complète des nouvelles offres (ignore celles déjà dans data/raw/)
python -m scraper.run --max-pages 60 --incremental
```

À la fin, un **rapport de remplissage** indique le % de valeurs trouvées par
colonne. Une colonne importante à 0 % (titre, description, entreprise…)
signifie que la structure du site n'a pas été reconnue : envoyer alors le
fichier correspondant de `data/debug/` pour corriger le scraper.
