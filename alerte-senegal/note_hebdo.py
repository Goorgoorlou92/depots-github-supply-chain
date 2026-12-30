"""python note_hebdo.py : écrit sorties/note_hebdo.md à partir du dernier calcul (sans IA : aucun chiffre inventé)."""
import os, moteur

s = moteur.main()
A, e, T = s["alertes"], s["effets"][0], s["test_riz"]
fr = lambda x: ("%+.1f" % x).replace(".", ",")
h = [r for r in A if r["niveau"] in ("Critique", "Alerte")]
L = ["# Note d'alerte approvisionnement, Sénégal", "", "Cours mondiaux jusqu'à %s. Prototype, à valider par un expert avant diffusion." % e["donnees_jusqua"], "",
     "## Produits à surveiller", ""]
for r in h:
    L.append("- **%s : %s** (score %s sur 100, confiance %s). Prix en FCFA : %s %% par rapport à la moyenne des 12 mois précédents."
             % (r["produit"], r["niveau"].lower(), r["score"], r["confiance"].lower(), fr(r["ecart_prix"])))
L += ["", "## Seuils d'action", ""]
L += ["- %s : %s. Seuil : %s. %s. À faire : %s." % (d["signal"], d["valeur"], d["seuil"][0].lower() + d["seuil"][1:], d["etat"], d["action"][0].lower() + d["action"][1:]) for d in s["declencheurs"]]
L += ["", "## Si la crise arrive (simulation)", "",
      "- Électricité : le soir, l'arrêt du Cap des Biches laisse un manque de %d MW à la pointe d'août." % -s["marges"][1]["marge_mw"],
      "- Carburants : arrivages bloqués, le stock de 35 jours tombe à %d jours en un mois." % e["carburant_blocage_mois1"],
      "- Budget 2027 : il tient jusqu'à environ %d $ le baril, à prix inchangés." % e["baril_equilibre"],
      "- Riz : un mois de suspension des importations retire environ %d jours de stock." % e["jours_perdus_suspension"],
      "- Riz : avec l'Inde qui restreint ses ventes, le stock tombe à %d jours (départ 60) ou %d jour (départ 30)." % (e["riz_min_60"], e["riz_min_30"]),
      "- Blé : sans les volumes russes, le stock tombe à %d jours." % e["ble_min"],
      "- Gasoil : à 125 $ le baril, l'écart entre coût réel et pompe atteint %d FCFA par litre." % e["gasoil_ecart"],
      "", "## Fiabilité", "",
      "- Test sur le riz, %s à %s : %d %% des alertes étaient justes ; %d %% sans la crise de 2007-2009."
      % (T[0]["debut"], T[0]["fin"], T[0]["precision"], T[1]["precision"]),
      "- Sources et hypothèses : donnees/faits.csv", ""]
with open(os.path.join(moteur.ICI, "sorties", "note_hebdo.md"), "w", encoding="utf-8") as f:
    f.write("\n".join(L))
print("\n".join(L))
