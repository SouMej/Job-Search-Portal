# Phase 2 CRISP-DM — Compréhension des données (résumé)

Détail et code : `notebooks/02_comprehension_donnees.ipynb`

## Données
- **4 179 offres** issues de 3 sites : Tanitjobs (2 966), Keejob (864) et Farojob (349).
- Collecte les 08 et 09/12/2026 ; offres publiées entre 2017 (Farojob) et le 09/12/2026.
- 60 % des offres se situent dans le Grand Tunis (Tunis, Ariana, Ben Arous, Manouba).
- Descriptions : 95,5 % en français, 3,1 % en anglais, le reste en arabe, italien ou allemand.

## Constats principaux
1. **Les valeurs manquantes dépendent du site** : Farojob ne fournit presque ni expérience, ni niveau d'études, ni date d'expiration ; `metiers` et `statut` n'existent que chez Keejob.
2. **Salaire** : absent (57 %) ou « Confidentiel » (18 %) dans 75 % des offres. C'est une donnée manquante non aléatoire.
3. **Valeurs manquantes déguisées (446)** : « Entreprise Anonyme », un widget de newsletter capté dans `mots_cles` (Farojob), des pages du site au lieu d'offres.
4. **Erreur de précision du scraper Farojob** : l'entreprise enregistrée ne correspond au titre (« X recrute … ») que dans 44 % des cas. Le scraper lisait la barre latérale. Il a été corrigé, et les données déjà collectées sont corrigées en phase 3.
5. **Actualité** : chez Farojob, seules 3 % des offres sont encore actives (âge médian 622 jours), contre 100 % chez Tanitjobs et Keejob.
6. **Vocabulaires différents** : 27 libellés d'expérience, 42 de niveau d'études, 30 formats de salaire.
7. **Pas d'étiquette « domaine métier »** : `secteur` décrit l'entreprise. Il compte 123 libellés, 25 % des offres en ont plusieurs, et une offre « Assistant » apparaît sous 67 secteurs différents.

## Définition des classes : 13 domaines métier
Construits à partir des titres observés, par étiquetage faible (règles de mots-clés appliquées au titre, ordre de priorité, exceptions explicites).

| Domaine | Offres |
|---|---|
| Commercial & Vente | 668 |
| Ingénierie, Maintenance & BTP | 602 |
| Production & Qualité | 510 |
| Finance, Comptabilité & Audit | 428 |
| Logistique, Achats & Transport | 347 |
| RH, Administration & Juridique | 285 |
| Informatique & Développement | 248 |
| Service client & Centre d'appels | 223 |
| Marketing, Communication & Design | 216 |
| Santé & Pharmacie | 151 |
| Hôtellerie, Restauration & Tourisme | 132 |
| Enseignement & Formation | 84 |
| Data & IA | 62 |
| *Non classé* | *223* |

Couverture des règles : 94,7 %. Déséquilibre : la plus grande classe est 10,8 fois plus grande que la plus petite → métrique **F1-macro**.

## Audit qualité (8 dimensions) — état initial
Tableau complet : `reports/audit_qualite_avant.csv`.
