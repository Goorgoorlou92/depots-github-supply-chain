"""python publier.py prepare            calcule tout, écrit l'archive du projet et la liste des fichiers à envoyer
python publier.py paquet FICHIER.json données à envoyer au logiciel Windows
python publier.py docs URLS.json      écrit page/docs/*.json ; URLS.json : {"alertes": "/_blob/…", …}

La page en ligne lit un fichier par jeu de données. L'archive contient les données et le code : elle permet de
reprendre le projet sur une machine neuve (python publier.py restaurer ARCHIVE.json DOSSIER).
"""
import csv, datetime as dt, hashlib, json, os, sys
import moteur, prevision

ICI = moteur.ICI
CODE = ["moteur.py", "analyse.py", "prevision.py", "collecte.py", "maj.py", "test_moteur.py", "note_hebdo.py", "fiche.py", "publier.py"]
LOGICIEL = ["logiciel.py", "coquille.html", "main.go", "avertir_windows.go", "go.mod", "fabriquer.py", "essai_logiciel.py", "version.txt"]
BM = moteur.PINK
TITRES = {
    "alertes": ("Filières et scores", "Une ligne par filière. Scores calculés à partir des cours de la Banque mondiale, de chiffres publiés et de quelques parts importées supposées.", BM),
    "dossier": ("Dossier de chaque filière", "Ce que l'on sait de chaque filière, avec la période, le statut et le lien de la source.", None),
    "prix_villes": ("Prix par ville", "Prix moyens relevés par l'ANSD dans six villes.", "https://www.ansd.sn/"),
    "evenements": ("Événements par filière", "Décisions et alertes relevées dans la presse, avec leur lien.", None),
    "journal": ("Journal des données reçues", "Chaque entrée proposée, acceptée ou non, et pourquoi.", None),
    "etat": ("État de la page", "Comptes tirés du dernier calcul.", None),
    "baril": ("Prix du baril par jour", "Brent relevé par l'EIA et change de la Réserve fédérale, publiés par DataHub.", "https://github.com/datasets/oil-prices"),
    "energie": ("Scores de l'énergie", "Scores calculés à partir des cours de la Banque mondiale, du rapport 2025 de Senelec et de deux parts importées supposées.", BM),
    "historique": ("Écarts de prix mensuels", "Cours de la Banque mondiale convertis en FCFA, comparés aux 12 mois précédents.", BM),
    "evolution": ("Pression des prix sur le pays", "Moyenne, sur toutes les filières notées, du rang de l'écart de prix des trois derniers mois. Calcul sur les cours de la Banque mondiale.", BM),
    "evolution_filieres": ("Pression des prix par filière", "Rang de l'écart de prix, moyenne de trois mois. 100 est le pire écart déjà vu.", BM),
    "tendances": ("Tendance de chaque filière", "Pression des prix aujourd'hui, il y a trois mois et il y a un an, et score au relevé précédent.", BM),
    "fournisseurs": ("Partenaires par produit", "Douze derniers mois déclarés à la douane sénégalaise, convertis en FCFA. Source : ONU Comtrade.", "https://comtradeplus.un.org/"),
    "fournisseurs_pays": ("Achats et ventes par pays", "Part, valeur, tonnage et prix payé, par produit et par pays, sur les douze derniers mois déclarés.", "https://comtradeplus.un.org/"),
    "fournisseurs_ans": ("Premier partenaire par année", "Part du premier partenaire de chaque produit, année par année depuis 2012.", "https://comtradeplus.un.org/"),
    "port_rythme": ("Entrées au port de Dakar", "Tonnages sur quatre semaines, estimés par le FMI d'après les navires, et niveau normal des cinq années précédentes.", "https://portwatch.imf.org/"),
    "port_etat": ("État du port de Dakar", "Les quatre dernières semaines comparées à la normale.", "https://portwatch.imf.org/"),
    "transmission": ("Cours mondiaux et prix au Sénégal", "Avance et force du lien, vérifiées sur une période que le calcul n'a pas vue.", None),
    "stocks": ("Récoltes, besoins et stocks", "Estimations et prévisions de l'USDA par campagne.", "https://apps.fas.usda.gov/psdonline/"),
    "voisins": ("Le Sénégal et onze pays d'Afrique", "Perspectives de l'économie mondiale du FMI.", "https://data.imf.org/"),
    "bibliotheque": ("Bibliothèque de séries", "Toutes les séries longues sur le Sénégal, une ligne par série, avec leur source.", None),
    "inventaire": ("Grandes bases utilisées", "Organisme, contenu, volume, période et date de lecture.", None),
    "previsions": ("Prévisions de l'année", "Estimations calculées sur les cours de la Banque mondiale et de l'EIA. Fourchettes tirées des erreurs passées. Ce ne sont pas des certitudes.", BM),
    "previsions_mois": ("Prévisions mois par mois", "Prix réels des deux dernières années, puis estimation et fourchette pour chaque mois.", BM),
    "previsions_risque": ("Risque d'alerte prix", "Chance estimée qu'une alerte prix se déclenche au moins un mois dans l'année.", BM),
    "previsions_tests": ("Test du risque annoncé", "Chances annoncées sur les années passées, comparées aux alertes vraiment arrivées.", BM),
    "previsions_budget": ("Subvention de l'énergie", "Estimation selon le prix du baril, avec les prix à la pompe d'aujourd'hui.", None),
    "previsions_pays": ("Prévisions des organismes", "Chiffres publiés par le FMI, le ministère des Finances et la BCEAO, avec leur lien.", None),
    "previsions_bilan": ("Fiabilité des prévisions", "Tests de la méthode sur les années passées.", None),
    "previsions_suivi": ("Prévisions comparées à la réalité", "Chaque prévision est figée à sa date puis comparée au prix réel.", None),
    "archive": ("Archive du projet", "Code et données du projet, pour le reprendre sur une autre machine.", None),
}
RYTHME = {"alertes": "Lundi, jeudi et le 13 du mois", "baril": "Lundi et jeudi", "tendances": "Lundi, jeudi et le 13 du mois", "evolution": "Le 13 du mois", "evolution_filieres": "Le 13 du mois", "prix_villes": "Le 13 du mois", "historique": "Le 13 du mois",
          "port_rythme": "Lundi et jeudi", "port_etat": "Lundi et jeudi", "bibliotheque": "Lundi, jeudi et le 13 du mois", "inventaire": "Lundi, jeudi et le 13 du mois", "stocks": "Lundi et jeudi",
          "fournisseurs": "Le 13 du mois", "fournisseurs_pays": "Le 13 du mois", "fournisseurs_ans": "Le 13 du mois", "transmission": "Le 13 du mois", **{"previsions" + x: "Le 13 du mois" for x in ("", "_mois", "_risque", "_tests", "_suivi")}, "previsions_bilan": "Le 13 du mois", "previsions_budget": "Lundi, jeudi et le 13 du mois", "previsions_pays": "Le 13 du mois", "voisins": "Lundi et jeudi"}
JEUX = ["evolution", "evolution_filieres", "tendances", "alertes", "dossier", "prix_villes", "evenements", "journal", "etat", "baril", "energie", "historique", "marges", "budget", "secteurs", "declencheurs",
        "scenarios", "scenarios_energie", "effets", "faits", "hypotheses", "mesures", "test_riz",
        "fournisseurs", "fournisseurs_pays", "fournisseurs_ans", "port_rythme", "port_etat", "transmission", "stocks", "voisins", "bibliotheque", "inventaire",
        "previsions", "previsions_mois", "previsions_risque", "previsions_tests", "previsions_budget", "previsions_pays", "previsions_bilan", "previsions_suivi"]


def fichiers():
    d = sorted(os.listdir(os.path.join(ICI, "donnees")))
    # les grandes bases sont dans le dépôt public et se relisent avec collecte.py : l'archive reste légère
    d = [n for n in d if not n.startswith("masse_")]
    return CODE + ["LISEZMOI.md", "page/index.html"] + ["logiciel/" + n for n in LOGICIEL if os.path.exists(os.path.join(ICI, "logiciel", n))] + ["donnees/" + n for n in d]


def empreinte():
    h = hashlib.sha256()
    for n in CODE:
        with open(os.path.join(ICI, n), "rb") as f:
            h.update(n.encode() + b"\0" + f.read() + b"\0")
    return h.hexdigest()


def relever(alertes, jour):
    """Garde les scores du jour : c'est ce qui permet de montrer ce qui change d'une mise à jour à l'autre."""
    L = [r for r in moteur.lire("scores.csv") if r["date"] != jour]
    L += [{"date": jour, "filiere": r["id"], "score": "" if r["score"] is None else r["score"], "niveau": r["niveau"]} for r in alertes]
    with open(os.path.join(ICI, "donnees", "scores.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, ["date", "filiere", "score", "niveau"], lineterminator="\n")
        w.writeheader()
        w.writerows(sorted(L, key=lambda r: r["date"]))


def prepare():
    s = moteur.main()
    relever(s["alertes"], dt.date.today().isoformat())
    n = prevision.figer(s)
    if n:
        print("Prévision figée :", s["previsions_bilan"][0]["edition"], n, "valeurs")
    L = []
    for n in fichiers():
        with open(os.path.join(ICI, n), encoding="utf-8", newline="") as f:
            L.append({"fichier": n, "contenu": f.read()})
    with open(os.path.join(ICI, "sorties", "tableau_de_bord", "archive.json"), "w", encoding="utf-8") as f:
        json.dump({"rows": L, "meta": [{"label": "Empreinte du code", "value": empreinte()}]}, f, ensure_ascii=False)
    print("Empreinte du code :", empreinte())
    for n in JEUX + ["archive"]:
        print(os.path.join(ICI, "sorties", "tableau_de_bord", n + ".json"))


def paquet(sortie):
    """Les données seules, pour le logiciel Windows. Jamais de code : le logiciel n'accepte que des tableaux."""
    F = {}
    for n in sorted(os.listdir(os.path.join(ICI, "donnees"))):
        if n.endswith((".csv", ".json")):
            with open(os.path.join(ICI, "donnees", n), encoding="utf-8", newline="") as f:
                F[n] = f.read()
    v = open(os.path.join(ICI, "logiciel", "version.txt"), encoding="utf-8").read().strip()
    with open(sortie, "w", encoding="utf-8") as f:
        json.dump({"format": 1, "publie": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "logiciel": v, "fichiers": F}, f, ensure_ascii=False)
    print("Paquet de données :", sortie)


def docs(chemin):
    with open(chemin, encoding="utf-8") as f:
        urls = json.load(f)
    at = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for n, u in urls.items():
        p = os.path.join(ICI, "page", "docs", n + ".json")
        d = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
        if n in TITRES:
            t, desc, lien = TITRES[n]
            d.update(title=t, description=desc, **({"link": lien} if lien else {}))
        if n in RYTHME:
            d.update(schedule=RYTHME[n], staleAfterHours=336 if "undi" in RYTHME[n] else 1488)
        d["source"] = {"kind": "file", "url": u, "name": n + ".json", "format": "json"}
        d["updated"] = {"at": at, "by": "Claude"}
        with open(p, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
    with open(os.path.join(ICI, "page", "index.html"), encoding="utf-8") as f, open(os.path.join(ICI, "page", "docs", "index.json"), "w", encoding="utf-8") as g:
        json.dump({"text": f.read()}, g, ensure_ascii=False)
    print(len(urls), "documents prêts dans page/docs")


def restaurer(archive, dossier):
    with open(archive, encoding="utf-8") as f:
        for r in json.load(f)["rows"]:
            p = os.path.realpath(os.path.join(dossier, r["fichier"]))
            if not p.startswith(os.path.realpath(dossier) + os.sep):
                sys.exit("Chemin refusé : " + r["fichier"])
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8", newline="") as g:
                g.write(r["contenu"])


if __name__ == "__main__":
    a = sys.argv[1:]
    if a == ["prepare"]:
        prepare()
    elif a[:1] == ["paquet"] and len(a) == 2:
        paquet(a[1])
    elif a[:1] == ["docs"] and len(a) == 2:
        docs(a[1])
    elif a[:1] == ["restaurer"] and len(a) == 3:
        restaurer(a[1], a[2])
    elif a == ["empreinte"]:
        print(empreinte())
    else:
        sys.exit(__doc__)
