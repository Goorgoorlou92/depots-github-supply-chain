# depots-github-supply-chain

Outils de gestion des risques d'approvisionnement, appliqués au Sénégal.

- **[alerte-senegal](alerte-senegal/LISEZMOI.md)** : prototype d'alerte précoce. 25 filières vitales, un score et une fiche par filière, l'énergie en détail, un contrôle de chaque donnée avant son entrée, et un logiciel Windows. Ce n'est pas un système officiel.
- **supply-chain-lab/installer.py** : installe et configure trois projets open source d'autres auteurs (simulation Monte-Carlo, prédiction des retards, agent IA). Leur code n'est pas copié ici.

## Essayer l'alerte

Python 3.9 ou plus, rien à installer.

    cd alerte-senegal
    python test_moteur.py
    python moteur.py

Les sources des chiffres sont dans `alerte-senegal/donnees/`, avec un lien pour chaque valeur publiée.
