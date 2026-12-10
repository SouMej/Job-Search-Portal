# Phase 6 CRISP-DM — Déploiement : le portail « Radar Emploi » (résumé)

## Architecture
```
 Tanitjobs / Keejob / Farojob
            │  scraper/ (incrémental, robots.txt, pauses)
            ▼
 data/raw/*.csv  ──►  src/preparation.enrich  ──►  filtres qualité (sprint 3)
                                                     │
                                  src/predict.py (SVM calibré, sprint 4)
                                                     ▼
                         SQLite data/portal.db  ──►  copie en mémoire
                                                     │
                         FastAPI app/backend  ──►  page web app/frontend
```

## API (FastAPI)
| Méthode | Route | Rôle |
|---|---|---|
| GET | `/api/offres` | liste filtrée et paginée (q, domaine, gouvernorat, contrat, seniorite, salaire, teletravail, tri, page) |
| GET | `/api/offres/{id}` | détail + les 3 domaines les plus probables |
| GET | `/api/filtres` | valeurs des filtres et effectifs |
| GET | `/api/stats` | indicateurs du marché + performance du modèle |
| POST | `/api/classer` | classe un texte fourni par l'utilisateur |
| POST / GET | `/api/actualiser` | lance / suit la mise à jour (tâche de fond) |

## Choix de conception
- **Même chaîne de traitement qu'à l'entraînement** pour les nouvelles offres : `enrich` → filtres qualité → `preprocess` → modèle. Sans ça, les prédictions seraient faussées.
- **Données brutes conservées** : chaque mise à jour écrit aussi un CSV dans `data/raw/`.
- **Offres expirées masquées** (`offre_active`), mais conservées en base.
- **Doublons** : URL unique (index SQLite), plus contrôle titre + entreprise + début de description.
- **Transparence** : confiance affichée pour chaque offre ; sous 40 %, « Domaine incertain » ; dans le détail, les 3 domaines les plus probables.
- **« Temps réel »** : quasi temps réel, par mise à jour à la demande (bouton) ; planifiable (cron) en production.
- Requêtes servies depuis la mémoire : environ 8 ms par recherche sur ~3 700 offres.

## Limites
- Le scraping dépend de la structure des sites (cf. sprint 1 : rapport de remplissage, mode `--debug`).
- La détection de quasi-doublons du sprint 3 (cosinus) n'est pas rejouée à chaque mise à jour : seuls les doublons exacts sont filtrés.
- Pas d'authentification ni de compte utilisateur (hors périmètre).
