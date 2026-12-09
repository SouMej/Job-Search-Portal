# Phases 4 et 5 CRISP-DM — Modélisation et évaluation (résumé)

Détail et code : `notebooks/04_modelisation_evaluation.ipynb`

## Protocole
- **train** (2 783 offres) : apprentissage et réglage des hyperparamètres par `GridSearchCV`, en validation croisée à 3 plis stratifiée et groupée, avec le F1-macro comme critère.
- **test** (696 offres, étiquettes des règles) : comparaison des modèles.
- **gold** (305 offres, étiquettes vérifiées une par une à l'aveugle) : examen final, jamais utilisé pour choisir un modèle.
- Le texte est représenté en TF-IDF à l'intérieur d'un `Pipeline` : pas de fuite de données.

## Références
| | accuracy gold | F1-macro gold |
|---|---|---|
| Naïf (classe majoritaire) | 0,174 | 0,023 |
| Règles de mots-clés | 0,807 | 0,811 |

## Résultats
| Modèle | F1 CV | F1 test | F1 gold | Acc. gold | ms/offre |
|---|---|---|---|---|---|
| **SVM mots + caractères (retenu)** | **0,799** | **0,775** | **0,815** | **0,839** | 0,67 |
| SVM linéaire | 0,792 | 0,771 | 0,808 | 0,846 | 0,10 |
| Régression logistique | 0,784 | 0,757 | 0,805 | 0,839 | 0,10 |
| XGBoost | 0,741 | 0,725 | 0,809 | 0,816 | 0,19 |
| Random Forest | 0,730 | 0,720 | 0,795 | 0,826 | 0,29 |
| Naive Bayes | 0,741 | 0,688 | 0,748 | 0,816 | 0,12 |

## Points clés
1. **Les modèles linéaires dominent**, comme on l'attend sur du texte creux en grande dimension. Random Forest et XGBoost sont moins bons et plus lents.
2. **Les scores sont plus élevés sur le gold que sur le test** : les modèles corrigent une partie des erreurs des règles (29 corrections contre 19 dégradations sur le gold).
3. **Modèle contre règles** : 83,9 % contre 80,7 % d'accuracy, soit +3,3 points, mais l'intervalle de confiance à 95 % de la différence, **[−1,0 ; +7,5]**, contient 0. Le gain n'est pas statistiquement établi avec 305 offres. En revanche, le modèle classe aussi les 196 offres que les règles laissaient « Non classé ».
4. **Ablation** : sur le test, « titre seul » semble le meilleur (0,829), parce que les étiquettes viennent du titre. Sur le gold, **titre + description** est le meilleur (0,815, contre 0,787 pour le titre seul). Évalué uniquement sur les étiquettes des règles, on aurait choisi le mauvais modèle.
5. **Confusions** entre domaines voisins : Production ↔ Ingénierie, Commercial ↔ Service client, Data ↔ Informatique.

## Critères de succès
| Critère | Seuil | Résultat |
|---|---|---|
| F1-macro gold | ≥ 0,80 | **0,815 ✅** |
| Gain par rapport aux règles | > 0 | +3,3 pts, non significatif ⚠️ |
| Prédiction rapide | temps réel | < 1 ms/offre ✅ |

## Modèle déployé
`models/classifieur_domaine.joblib` : SVM mots + caractères (C = 1), réentraîné sur train + test (3 479 offres), avec probabilités calibrées (sigmoïde, plis groupés). Utilisation : `src/predict.py` (`DomainClassifier`). Sous 40 % de confiance, le portail affiche « domaine incertain ».

## Optionnel
`notebooks/04b_camembert_colab.ipynb` : fine-tuning de CamemBERT, prêt pour Google Colab (GPU). **Non exécuté**, faute d'accès au modèle depuis l'environnement de travail.
