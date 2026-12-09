# Phase 3 CRISP-DM — Préparation des données (résumé)

Détail et code : `notebooks/03_preparation_donnees.ipynb` — fonctions réutilisables : `src/`

## 1. Nettoyage
| Problème (dimension) | Traitement | Effet |
|---|---|---|
| Titres bruités (clarté) | `clean_title` : retrait de « \| ville », « (H/F) », « (e) », « .e », « X recrute », entités HTML | 2 918 titres → 0 bruité |
| Offres à l'étranger (pertinence) | Retirées | −33 offres |
| Colonnes sans information (pertinence) | `statut`, `metiers` supprimées ; `mode_travail` → indicateur de télétravail tiré du texte ; `date_expiration` → `offre_active` | — |
| Offres expirées (actualité) | Gardées pour l'apprentissage, **masquées dans le portail** | 8 % inactives (surtout Farojob) |
| Salaires impossibles (précision) | Hors [300 ; 20 000] TND/mois → « invalide » | 21 → 0 |
| Entreprise Farojob erronée (précision) | Remplacée par l'entreprise citée dans le titre | 183 incohérences → 0 |
| Pages sans offre, textes vides (précision) | Retirés | −3 offres |
| Valeurs manquantes déguisées (complétude) | Remises à vide | 446 → 0 |
| Formats multiples (conformité) | Salaire → TND ; expérience → années ; études → Bac+N ; contrats → 7 indicateurs ; lieu → gouvernorat (3 formats de lieu, noms arabes, villes) | 1 format par variable |
| Doublons (unicité) | Exacts + quasi-doublons (cosinus ≥ 0,95, même métier, même lieu), dont 13 paires entre deux sites ; on garde l'offre la plus complète | −137 offres |

**Résultat clé sur l'unicité** : une similarité textuelle élevée n'implique pas un doublon. La plupart des paires à ≥ 0,9 sont des offres **différentes** publiées avec un même modèle de description (vendeurs Zara, Bershka, Stradivarius dans plusieurs magasins). Elles sont gardées, mais **regroupées** pour le découpage entraînement / test.

### Valeurs manquantes (méthodes du cours)
| Variable | Méthode |
|---|---|
| Salaire (75 %) | **Pas d'imputation** : l'absence est une information (statut + indicateur) |
| Expérience (23 %) | **Substitution par régression** (forêt aléatoire : MAE 1,10 an, contre 1,23 avec la médiane) + indicateur |
| Niveau d'études (33 %), nombre de postes, langues | **Substitution fréquente** (mode) + indicateur |
| Durée de validité (Farojob) | Constante métier : 30 jours |
| Exigences, mots-clés, secteur | **Substitution fictive** (vide / « Non précisé ») |

### Valeurs aberrantes (IQR)
Repérées mais **conservées**, car plausibles. Limite de la méthode observée : 86 % des offres durent exactement 30 jours, donc IQR = 0.

## 2. Transformation
- **Standardisation** choisie : avec min-max, une offre de 423 jours écrase 100 % des autres dans [0 ; 0,1].
- One-hot sur le gouvernorat (23 → 12 colonnes, regroupement < 1 %) ; ordinal pour les études.
- Texte : minuscules, sans accents, sans URL/chiffres, mots vides FR+EN, racinisation Snowball → −45 % de mots ; TF-IDF (1-2 mots) normé L2.

## 3. Discrétisation
- Expérience → Débutant [0;1[ (955), Junior [1;3[ (2 210), Confirmé [3;5[ (483), Senior [5;+∞[ (358).
- Salaire (asymétrie 4,45) : **quantiles** plutôt qu'amplitude égale, qui met 96 % des offres dans la 1re classe.

## 4. Réduction de la numérosité et découpage
- **Échantillon gold** : 310 offres (échantillonnage stratifié, ≥ 10 par domaine), à vérifier à la main.
- **Entraînement / test** : 2 783 / 696 offres, découpage **stratifié et groupé** (`StratifiedGroupKFold`). 0 modèle de description partagé entre l'entraînement et le test ou le gold.
- 196 offres « Non classé » à prédire par le modèle.

## 5. Réduction de dimension (TF-IDF : 27 087 variables, 0,5 % non nulles)
| Méthode | Résultat (F1-macro en validation croisée) |
|---|---|
| Filtrage χ² | 100 mots : 0,644 ; 1 000 : 0,765 ; 3 000 : 0,773 ; tous : 0,774 |
| Intégrée (L1) | 301 à 1 919 mots gardés selon C (1 à 7 % du vocabulaire) |
| Wrapper (SFS) | Variables structurées seules : ≤ 0,11 → l'information est dans le texte |
| ACP (variables numériques) | 4 composantes (Kaiser, 59 %) ; CP1 = axe de séniorité (expérience, études / opposé aux contrats SIVP) |
| LSA (TruncatedSVD) | 300 axes : 0,763 contre 0,774 pour le TF-IDF complet |
| AFC domaine × études | Liaison significative (χ² = 520, p ≈ 1,5e-74, V de Cramér = 0,20) |

## Bilan
4 179 → **4 006 offres propres** (Tanitjobs 2 842, Keejob 829, Farojob 335), dont 3 677 actives pour le portail.
Avant / après : `reports/audit_qualite_avant_apres.csv`. Données : `data/processed/jobs_clean.csv`.
