# depots-github-supply-chain

Outils de gestion des risques d'approvisionnement, appliqués au Sénégal.

- **[alerte-senegal](alerte-senegal/LISEZMOI.md)** : prototype d'alerte précoce. 25 filières vitales, un score et une fiche par filière, l'énergie en détail, des analyses tirées de sept bases internationales (douane, port, stocks, prix, finances publiques), des prévisions pour 2027 avec leur marge d'erreur, un contrôle de chaque donnée avant son entrée, et un logiciel Windows. Ce n'est pas un système officiel.
- **supply-chain-lab/installer.py** : installe et configure trois projets open source d'autres auteurs (simulation Monte-Carlo, prédiction des retards, agent IA). Leur code n'est pas copié ici.

## Logiciel Windows

[Télécharger AlerteSenegal.exe](https://github.com/Goorgoorlou92/depots-github-supply-chain/raw/main/telechargement/AlerteSenegal.exe) (Windows 10 et 11). Il se met à jour seul à partir de `alerte-senegal/base.json`, publié chaque lundi, chaque jeudi et le 13 du mois. Il affiche aussi, pour le contexte, les titres de l'Agence de presse sénégalaise et la météo de six villes.

Le fichier n'est pas signé : Windows peut afficher un avertissement au premier lancement. Son empreinte SHA-256 est dans `telechargement/AlerteSenegal.exe.sha256`.

## Chiffres clés

[Sénégal : les chiffres clés (PDF, 2 pages)](documents/Senegal_chiffres_cles.pdf), refait le 13 de chaque mois avec les dernières données. La date des chiffres est en haut du document.

## Essayer le moteur

Python 3.9 ou plus, rien à installer.

    cd alerte-senegal
    python test_moteur.py
    python moteur.py

Les sources des chiffres sont dans `alerte-senegal/donnees/`, avec un lien pour chaque valeur publiée.
