# Alerte précoce Sénégal, version 3

Prototype : 25 filières vitales, une fiche par filière, l'énergie en détail, des mises à jour chaque semaine ou chaque mois.

## Lancer
Python 3.9 ou plus, rien à installer.

    python test_moteur.py    # contrôles
    python moteur.py         # calcule scores et fiches
    python note_hebdo.py     # écrit la note d'une page

## Mettre à jour
    python maj.py hebdo                       # baril et change, par jour
    python maj.py mensuel entrees/CLASSEUR.xlsx   # Pink Sheet de la Banque mondiale
    python maj.py ansd entrees/PAGE.md URL    # tableau des prix par ville de l'ANSD
    python maj.py lot entrees/LOT.json        # chiffres, commerce, événements relevés à la main
    python maj.py veille riz,carburant        # filières vérifiées aujourd'hui
    python publier.py prepare                 # fichiers pour la page en ligne et archive

Une donnée entre si elle a une source et une date, si elle est plus récente ou comble un manque, si sa valeur est plausible (doublée ou divisée par deux : deuxième source exigée), et si les contrôles et le test sur le riz ne se dégradent pas. Tout est noté dans `donnees/journal.csv`.

## Logiciel Windows
`AlerteSenegal.exe` contient Python, le moteur, la page et la base. Il s'installe dans `%LOCALAPPDATA%\AlerteSenegal` au premier lancement, sans droits d'administrateur. Pour le retirer, supprimer ce dossier et le `.exe`.

- À l'ouverture puis toutes les heures, il vérifie ce qui est dû : baril et change (toutes les 12 heures), cours de la Banque mondiale (tous les 3 jours), base publiée sur ce dépôt, `base.json` (toutes les 6 heures ; adresse modifiable dans Réglages).
- Une base publiée est un fichier fait par `python publier.py paquet base.json`. Elle ne contient que des données. Elle est contrôlée sur une copie, et refusée si un contrôle échoue. La base d'avant est gardée dans `donnees_precedentes`.
- **En direct** : toutes les 15 minutes quand la fenêtre est ouverte, il lit les titres de l'Agence de presse sénégalaise et la météo de six villes (Open-Meteo, gratuit pour un usage non commercial seulement). Les titres sont triés par mots-clés et ne changent aucun score.
- Il n'envoie rien de personnel. Il ne répond qu'à cet ordinateur.

Fabriquer le logiciel (Go requis) : `python logiciel/fabriquer.py DOSSIER`, puis `python logiciel/essai_logiciel.py DOSSIER`.

## Fichiers
- `donnees/filieres.csv` : le catalogue. Une ligne de plus = une filière de plus.
- `donnees/faits.csv` : chiffres publiés et hypothèses. `donnees/secteurs.csv` : effets de l'énergie par secteur, jugés par moi.
- `donnees/cours_mondiaux.csv`, `cours_jour.csv`, `prix_villes.csv`, `commerce.csv`, `evenements.csv` : remplis par `maj.py`.

## Méthode
1. Cours mondiaux convertis en FCFA, comparés à la moyenne des 12 mois précédents.
2. Choc = rang de cet écart parmi tous les écarts passés (moyenne des 3 derniers mois). Alerte au-dessus de 90 %.
3. Fragilité = moyenne de la dépendance aux importations, du stock et du poids du premier fournisseur. Donnée absente = 50.
4. Score = moitié choc, moitié fragilité. 45 vigilance, 60 alerte, 75 critique. Jamais critique si la confiance est faible.

Ces poids et ces seuils sont mes choix, pas une norme. Ils n'ont pas été ajustés pour embellir le test.

## Évolution
- **Pression des prix** : la même mesure que le choc du score, mois par mois. La courbe du pays est la moyenne des filières notées. Les stocks et la dépendance n'y sont pas, faute de passé publié.
- **Relevés** : `publier.py prepare` garde les scores du jour dans `donnees/scores.csv`, pour montrer ce qui change d'une mise à jour à l'autre.

## Exportations
Le danger est la baisse du cours : l'alerte s'allume quand l'écart est parmi les 10 % les plus bas. Fragilité = poids dans les exportations (100 dès 25 % du total, seuil choisi par moi) et part du premier client.

Une filière sans cours mondial, ou dont le cours a plus de quatre mois, n'est pas notée. Sa fiche dit ce qui manque.

## Énergie : calculs propres
- **Coût des combustibles des centrales** : pétrole, gaz européen et charbon sud-africain, pesés par les achats de Senelec en 2025. Les prix réels des contrats ne sont pas publics.
- **Marge du soir** : (thermique + hydraulique, Cap des Biches ramené de 360 à 240 MW) x 85,26 % de disponibilité, moins la pointe. Solaire et vent comptés à zéro, importations des voisins non comptées. La disponibilité est celle du parc propre de Senelec, appliquée à tout le parc.
- **Fragilité de l'électricité** : part des combustibles, marge (100 si nulle, 0 si elle couvre la perte du Cap des Biches), impayés de l'État rapportés aux ventes.
- **Blocage pétrolier** : départ au minimum légal de 35 jours, faute de stock publié.
- **Budget 2027** : pente tirée de 2026, (790,3 - 250) / (baril moyen - 64 $). Ordre de grandeur, à prix et tarifs inchangés.

## Limites
- Le signal énergie n'est pas testé sur une longue période, contrairement au riz.
- L'État et le syndicat peuvent donner des chiffres différents sur la dette envers Senelec. Celui du syndicat est utilisé.
- Pas de stock public trouvé pour les carburants, le butane, l'huile et les médicaments.
- Le butane est suivi par le pétrole, l'huile par la palme : ce sont des approximations.
- Neuf filières ne sont pas notées, faute de cours comparable : mil, oignon, pomme de terre, lait, bœuf, médicaments, ciment, pêche, zircon.
- Le test ne porte que sur le riz, seul produit avec des prix locaux mensuels longs ; ses prix locaux s'arrêtent en mars 2026.
- Le système suit des prix et des stocks, jamais des personnes ni des mouvements sociaux.

## Sources
Banque mondiale (Pink Sheet) ; PAM via HDX (CC BY-IGO), repris du dépôt kheuch1492/senegal-food-prices ; taux de change : datasets/exchange-rates ; USDA, ANSD, Primature et presse : liens dans `faits.csv` et `mesures.json`.
