# Alerte précoce Sénégal, version 4

Prototype : 25 filières vitales, une fiche par filière, l'énergie en détail, des mises à jour chaque semaine ou chaque mois.

## Lancer
Python 3.9 ou plus, rien à installer.

    python test_moteur.py    # contrôles
    python moteur.py         # calcule scores et fiches
    python prevision.py      # affiche les prévisions de l'année et leurs tests
    python note_hebdo.py     # écrit la note d'une page
    python fiche.py          # écrit ../documents/Senegal_chiffres_cles.pdf (après publier.py prepare ; Node et Playwright requis)

## Collecter les grandes bases
    python collecte.py semaine    # port, FMI, USDA, températures
    python collecte.py commerce   # douane (ONU Comtrade), reprend où il s'est arrêté
    python collecte.py tout       # tout, avec Banque mondiale et FAO

Les séries longues vont dans `donnees/masse_*.csv` (une ligne par valeur) et leur liste dans `masse_series.csv`. Une lecture plus courte, plus ancienne ou avec des doublons est refusée. `analyse.py` en tire les leviers : fournisseurs, port, lien entre cours et prix, stocks, comparaison avec onze pays.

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
- Les grandes bases ne sont pas relues par le logiciel : elles arrivent avec la base publiée.
- Il n'envoie rien de personnel. Il ne répond qu'à cet ordinateur.

Fabriquer le logiciel (Go requis) : `python logiciel/fabriquer.py DOSSIER`, puis `python logiciel/essai_logiciel.py DOSSIER`.

## Fichiers
- `donnees/filieres.csv` : le catalogue. Une ligne de plus = une filière de plus.
- `donnees/faits.csv` : chiffres publiés et hypothèses. `donnees/secteurs.csv` : effets de l'énergie par secteur, jugés par moi.
- `donnees/cours_mondiaux.csv`, `cours_jour.csv`, `prix_villes.csv`, `commerce.csv`, `evenements.csv` : remplis par `maj.py`.

## Méthode
1. Cours mondiaux convertis en FCFA, comparés à la moyenne des 12 mois précédents.
2. Choc = rang de cet écart parmi tous les écarts passés (moyenne des 3 derniers mois). Alerte au-dessus de 90 %.
3. Fragilité = moyenne de la dépendance aux importations, du stock et du poids du premier fournisseur. Donnée absente = 50. Depuis la version 1.3 du logiciel, le poids du premier fournisseur vient des déclarations douanières quand aucun chiffre publié plus récent n'existe.
4. Score = moitié choc, moitié fragilité. 45 vigilance, 60 alerte, 75 critique. Jamais critique si la confiance est faible.

Ces poids et ces seuils sont mes choix, pas une norme. Ils n'ont pas été ajustés pour embellir le test.

## Évolution
- **Pression des prix** : la même mesure que le choc du score, mois par mois. La courbe du pays est la moyenne des filières notées. Les stocks et la dépendance n'y sont pas, faute de passé publié.
- **Relevés** : `publier.py prepare` garde les scores du jour dans `donnees/scores.csv`, pour montrer ce qui change d'une mise à jour à l'autre.

## Prévisions de l'année
`prevision.py` estime le prix moyen de l'année à venir, en FCFA, pour chaque cours suivi.
- Trois règles sont rejouées sur le passé : prix inchangé, retour lent vers la moyenne de cinq ans, poursuite freinée de la tendance. Une règle ne remplace « prix inchangé » que si elle fait mieux sur deux périodes séparées. C'est rarement le cas.
- **Fourchette** : 10 % à 90 % des erreurs passées. Au test, elle contient le vrai prix moins souvent que les 80 % visés. Le taux de chaque cours est affiché.
- **Risque d'alerte** : part des erreurs passées qui mèneraient à une alerte prix au moins un mois dans l'année. Affiché seulement s'il fait mieux que la fréquence habituelle. Les cas testés se chevauchent : ils ne sont pas indépendants.
- **Organismes** : `donnees/previsions_institutions.csv`, une ligne par chiffre avec son lien. Leurs prévisions passées n'ont pas été testées ici.
- **Archive** : `publier.py prepare` fige une fois par mois les prévisions dans `donnees/previsions_archive.csv`. Elles ne sont jamais réécrites, puis elles sont comparées aux prix réels.
- Les règles ne connaissent ni les guerres, ni les récoltes, ni les décisions à venir. Rien n'est prévu sur les personnes ou les mouvements sociaux.

## Exportations
Le danger est la baisse du cours : l'alerte s'allume quand l'écart est parmi les 10 % les plus bas. Fragilité = poids dans les exportations (100 dès 25 % du total, seuil choisi par moi) et part du premier client.

Une filière sans cours mondial, ou dont le cours a plus de quatre mois, n'est pas notée. Sa fiche dit ce qui manque.

## Énergie : calculs propres
- **Coût des combustibles des centrales** : pétrole, gaz européen et charbon sud-africain, pesés par les achats de Senelec en 2025. Les prix réels des contrats ne sont pas publics.
- **Marge du soir** : (thermique + hydraulique, Cap des Biches ramené de 360 à 240 MW) x 85,26 % de disponibilité, moins la pointe. Solaire et vent comptés à zéro, importations des voisins non comptées. La disponibilité est celle du parc propre de Senelec, appliquée à tout le parc.
- **Fragilité de l'électricité** : part des combustibles, marge (100 si nulle, 0 si elle couvre la perte du Cap des Biches), impayés de l'État rapportés aux ventes.
- **Blocage pétrolier** : départ au minimum légal de 35 jours, faute de stock publié.
- **Budget 2027** : pente tirée de 2026, (790,3 - 250) / (baril moyen - 64 $). Ordre de grandeur, à prix et tarifs inchangés.

## Leviers d'analyse
- **Arrêt d'un fournisseur** : douze derniers mois déclarés, répartis à parts égales entre les mois. Le surcoût est choisi par l'utilisateur.
- **Port** : tonnages estimés par le FMI, comparés à la médiane des mêmes semaines des cinq années précédentes.
- **Cours mondial et prix au Sénégal** : variations sur douze mois. L'avance est choisie sur les deux premiers tiers et vérifiée sur le dernier. Sur 1 500 couples de séries au hasard, 4 sont confirmés à tort. Un lien n'est pas une cause.
- **Stocks** : estimations de l'USDA, pas un relevé.

## Limites
- Les déclarations douanières mensuelles manquent de mai 2022 à décembre 2023. Le pays déclaré peut être celui du négociant.
- La pluie estimée par la NASA a été écartée : elle donnait 1 057 mm à Matam pour juin 2025, ce qui n'est pas possible.
- Les Perspectives de l'économie mondiale lues ne donnent pas de prévision pour le Sénégal. Celles de l'onglet Prévisions viennent du communiqué du FMI du 21 décembre 2026.
- Le signal énergie n'est pas testé sur une longue période, contrairement au riz.
- L'État et le syndicat peuvent donner des chiffres différents sur la dette envers Senelec. Celui du syndicat est utilisé.
- Pas de stock public trouvé pour les carburants, le butane, l'huile et les médicaments.
- Le butane est suivi par le pétrole, l'huile par la palme : ce sont des approximations.
- Neuf filières ne sont pas notées, faute de cours comparable : mil, oignon, pomme de terre, lait, bœuf, médicaments, ciment, pêche, zircon.
- Le test ne porte que sur le riz, seul produit avec des prix locaux mensuels longs ; ses prix locaux s'arrêtent en mars 2026.
- Le système suit des prix et des stocks, jamais des personnes ni des mouvements sociaux.

## Sources et droits des grandes bases
Chaque base garde les conditions de son éditeur, à respecter pour toute réutilisation :
- Source : UN Comtrade. Extrait de moins de 100 000 lignes, gratuit et non commercial (https://uncomtrade.org/docs/re-dissemination-of-data).
- © FMI : perspectives économiques, prix, monnaie, commerce par pays ; PortWatch, avec l'UN Global Platform (https://www.imf.org/en/about/copyright-and-terms). Les totaux sur quatre semaines, les comparaisons et les conversions sont calculés ici.
- Banque mondiale, indicateurs du développement ; FAO, FAOSTAT ; USDA, PSD ; NASA POWER.

Aucun de ces organismes n'approuve ce projet.

## Autres sources
Banque mondiale (Pink Sheet) ; PAM via HDX (CC BY-IGO), repris du dépôt kheuch1492/senegal-food-prices ; taux de change : datasets/exchange-rates ; USDA, ANSD, Primature et presse : liens dans `faits.csv` et `mesures.json`.
