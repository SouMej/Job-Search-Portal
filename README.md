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
python -m pytest tests -q          # doit afficher : 6 passed
```

Le mode navigateur (`--browser`) demande en plus : `playwright install chromium`

## Collecte (sprint 1)

```bash
# 1) Test rapide : 1 page par site, 5 offres max, HTML conservé
python -m scraper.run --max-pages 1 --max-offers 5 --debug

# 2) Collecte complète des nouvelles offres (ignore celles déjà dans data/raw/)
python -m scraper.run --max-pages 60 --incremental
```

```bash
# 3) Fusionner tous les CSV de data/raw/ en un seul : data/interim/jobs_all.csv
python -m scraper.merge
```

À la fin de chaque collecte, un **rapport de remplissage** indique le % de valeurs trouvées par
colonne. Une colonne importante à 0 % (titre, description, entreprise…)
signifie que la structure du site n'a pas été reconnue : envoyer alors le
fichier correspondant de `data/debug/` pour corriger le scraper.

## Compréhension et préparation des données (sprints 2-3)

```bash
python -m scraper.merge                 # data/raw/*.csv -> data/interim/jobs_all.csv
cd notebooks
jupyter notebook                        # ouvrir 02 puis 03 et tout exécuter
```

| Fichier | Contenu |
|---|---|
| `notebooks/02_comprehension_donnees.ipynb` | Exploration, définition des 13 domaines, audit des 8 dimensions de qualité |
| `notebooks/03_preparation_donnees.ipynb` | Nettoyage, transformation, discrétisation, découpage, réduction de dimension |
| `src/text.py` | Nettoyage des titres, prétraitement du texte |
| `src/labeling.py` | Règles d'étiquetage par domaine |
| `src/preparation.py` | Conversion salaire / expérience / études / lieu / contrats |
| `src/quality.py` | Indicateurs de qualité, détection des quasi-doublons |
| `data/processed/jobs_clean.csv` | Données propres + colonne `split` (train / test / gold / non_etiquete) |
| `data/annotation/echantillon_a_verifier.csv` | 313 offres à vérifier à la main |
| `reports/audit_qualite_avant_apres.csv` | Audit qualité avant / après |
| `reports/figures/` | Graphiques pour la présentation |

## Modélisation et évaluation (sprint 4)

| Fichier | Contenu |
|---|---|
| `notebooks/04_modelisation_evaluation.ipynb` | 6 modèles comparés, évaluation sur test et sur l'échantillon vérifié, analyse d'erreurs |
| `notebooks/04b_camembert_colab.ipynb` | (optionnel, non exécuté) CamemBERT sur Google Colab |
| `data/annotation/echantillon_verifie.csv` | 310 offres vérifiées à la main (examen final) |
| `models/classifieur_domaine.joblib` + `.json` | modèle final (SVM mots + caractères, probabilités calibrées) |
| `src/predict.py` | `DomainClassifier().predict_df(df)` → domaine + confiance |
| `reports/comparaison_modeles.csv`, `reports/precision_regles_gold.csv` | tableaux de résultats |

## Portail web (sprint 5)

```bash
pip install -r requirements.txt
uvicorn app.backend.main:app --reload
```
Puis ouvrir **http://127.0.0.1:8000**. Au premier lancement (environ 15 s), la base `data/portal.db` est créée à partir de `data/processed/jobs_clean.csv`, et chaque offre est classée par le modèle.

| Page | Contenu |
|---|---|
| Offres | recherche, filtres (domaine, région, contrat, expérience, salaire, télétravail), détail d'une offre avec les probabilités du modèle |
| Marché | chiffres clés, offres par domaine, salaire médian, régions, performance du modèle |
| Tester le modèle | classer une offre collée à la main |
| Mettre à jour | lance le scraping incrémental → nettoyage → classification → ajout en base |

Documentation interactive de l'API : **http://127.0.0.1:8000/docs**
