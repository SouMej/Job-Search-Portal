# Phase 1 CRISP-DM — Compréhension du problème métier

## 1. Contexte

En Tunisie, les offres d'emploi sont publiées sur plusieurs sites spécialisés
(Tanitjobs, Keejob, Farojob…). Chaque site a sa propre structure, ses propres
catégories et ses propres conventions (« Informatique » d'un côté,
« IT / Télécom » de l'autre). Un chercheur d'emploi doit donc consulter plusieurs
sites et ne peut pas filtrer les offres de façon homogène.

## 2. Objectifs métier

| # | Objectif | Bénéficiaire |
|---|----------|--------------|
| O1 | Centraliser les offres de plusieurs sites tunisiens dans un portail unique | Chercheurs d'emploi |
| O2 | Classer chaque offre dans un **domaine métier** homogène, indépendant du site source | Chercheurs d'emploi |
| O3 | Garder le portail à jour automatiquement | Chercheurs d'emploi |
| O4 | Fournir une vue d'ensemble du marché (domaines, régions, contrats, salaires affichés) | Étudiants, orientation |

## 3. Formulation en problème de Machine Learning

Selon la définition de Tom Mitchell (un problème d'apprentissage est défini par ⟨T, P, E⟩) :

- **T — Tâche** : classification supervisée multi-classes d'une offre (titre + description) dans un domaine métier.
- **E — Expérience** : un corpus d'offres scrapées et étiquetées par domaine.
- **P — Performance** : F1-score macro sur un jeu de test jamais vu pendant l'entraînement.

Le **F1-macro** est préféré à l'accuracy : les domaines seront déséquilibrés
(beaucoup d'offres commerciales et industrielles, peu en Data & IA). L'accuracy
récompenserait un modèle qui ignore les petites classes.

## 4. Critères de succès

| Type | Critère | Seuil visé |
|------|---------|------------|
| ML | F1-macro sur le jeu de test | ≥ 0,80 |
| ML | Gain par rapport à la référence (règles par mots-clés) | > 0 et significatif |
| Données | Taux de doublons après traitement | < 1 % |
| Données | Offres avec date de publication valide | 100 % |
| Portail | Délai entre la publication et l'affichage | < 24 h (collecte périodique) |

Note : il s'agit d'un **quasi temps réel**. Le portail se met à jour par collecte
périodique, pas instantanément.

## 5. Sources de données

| Source | Type | Technique | Remarque |
|--------|------|-----------|----------|
| Tanitjobs | Site spécialisé | requests + BeautifulSoup | Rendu côté serveur |
| Keejob | Site spécialisé | requests + BeautifulSoup | Rendu côté serveur |
| Farojob | WordPress | requests + BeautifulSoup | Contient aussi des offres à l'étranger |
| LinkedIn, Facebook | Réseaux sociaux | — | **Exclus** : leurs conditions d'utilisation interdisent le scraping |

Jeu initial : `data/raw/jobs_tunisie_initial.csv`, **3 752 offres** (Tanitjobs 2 888,
Keejob 864), publiées entre le 28/08/2026 et le 08/12/2026.

## 6. Contraintes et éthique

- Respect de `robots.txt`, pause de 1 à 2,5 s entre deux requêtes, aucun contournement de protection.
- Aucune donnée personnelle de recruteur (téléphone, e-mail) n'est utilisée pour le modèle.
- Chaque offre affichée renvoie vers l'annonce d'origine : le portail ne remplace pas les sites sources.
- Usage pédagogique et non commercial.

## 7. Risques identifiés

| Risque | Impact | Réponse |
|--------|--------|---------|
| Pas d'étiquette « domaine » fiable : le secteur publié décrit l'entreprise, pas le poste | Pas d'apprentissage supervisé direct | Étiquetage par règles + vérification manuelle d'un échantillon |
| Catégories différentes selon les sites | Incohérence | Référentiel de domaines commun (phase 2) |
| Même offre publiée sur plusieurs sites | Biais, fuite entre entraînement et test | Dédoublonnage exact et approximatif avant la séparation |
| Changement de structure HTML d'un site | Collecte cassée | Extraction en 3 niveaux (JSON-LD → libellés → sélecteurs) + rapport de remplissage |
| Textes en français, anglais, parfois arabe | Prétraitement plus complexe | Détection de la langue, n-grammes de caractères |

## 8. Plan du projet (sprints)

| Sprint | Phase CRISP | Livrable |
|--------|-------------|----------|
| 1 | Compréhension métier + collecte | Ce document, module `scraper/` |
| 2 | Compréhension des données | Exploration, audit des 8 dimensions de qualité, choix des classes |
| 3 | Préparation des données | Nettoyage, transformation, discrétisation, réduction de dimension |
| 4 | Modélisation + évaluation | Comparaison des modèles, analyse d'erreurs |
| 5 | Déploiement | Portail web fonctionnel avec mise à jour automatique |
| 6 | Restitution | Présentation |
