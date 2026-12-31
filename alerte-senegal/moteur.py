"""Alerte précoce Sénégal, version 3 : toutes les filières, une fiche chacune. Python seul, aucune bibliothèque à installer.

Lancer : python moteur.py
Lit donnees/, écrit sorties/. Le catalogue des filières est dans donnees/filieres.csv.
Pour ajouter des données : maj.py, qui les contrôle avant de les accepter.
"""
import csv, datetime as dt, json, os
import analyse
from bisect import bisect_right
from statistics import mean

ICI = os.path.dirname(os.path.abspath(__file__))
CFA_PAR_EURO = 655.957
MIN_HISTO = 60       # mois d'historique exigés avant d'émettre un signal
PINK = "https://thedocs.worldbank.org/en/doc/74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/related/CMO-Historical-Data-Monthly.xlsx"
SEUIL_ALERTE = 90    # alerte si l'écart dépasse 90 % des écarts déjà observés
SEUIL_TENDANCE = 10  # points de pression sur 3 mois

RETARD_MAX = 4       # une filière n'est plus notée si son dernier cours a plus de 4 mois
ELEMENTS = {"import": ["cours", "prix", "part", "stock", "partenaire", "commerce"], "export": ["cours", "part", "partenaire", "commerce"],
            "local": ["prix", "part", "stock"]}


def lire(nom):
    chemin = os.path.join(ICI, "donnees", nom)
    if not os.path.exists(chemin):
        return []
    with open(chemin, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def series_fcfa():
    """Cours mondiaux convertis en FCFA : c'est ce que paie l'importateur."""
    fx = {r["date"]: float(r["usd_en_eur"]) * CFA_PAR_EURO for r in lire("change_eur_usd.csv")}
    s = {}
    for r in lire("cours_mondiaux.csv"):
        for k, v in r.items():
            if k != "date" and v and r["date"] in fx:
                s.setdefault(k, []).append((r["date"], float(v) * fx[r["date"]], float(v)))
    s["cout_electricite"] = cout_electricite(s)
    return s, fx


def cout_electricite(s):
    """Coût des combustibles des centrales : pétrole, gaz, charbon, pesés par les achats de Senelec en 2025.

    Indice 100 = moyenne de 2025.
    """
    F = {r["cle"]: float(r["valeur"]) for r in lire("faits.csv")}
    poids = {"brent_usd_baril": F["elec_dep_petrole"], "gaz_europe_usd_mmbtu": F["elec_dep_gnl"],
             "charbon_af_sud_usd_t": F["elec_dep_charbon"]}
    cours = {k: {d: v for d, v, _ in s[k]} for k in poids}
    base = {k: mean(v for d, v in cours[k].items() if d[:4] == "2025") for k in poids}
    out = []
    for d in sorted(set.intersection(*(set(c) for c in cours.values()))):
        x = 100 * sum(poids[k] * cours[k][d] / base[k] for k in poids) / sum(poids.values())
        out.append((d, x, x))
    return out


def signaux(serie):
    """Écart au prix moyen des 12 mois précédents, puis rang parmi les écarts PASSÉS.

    Le rang d'un mois n'utilise que les mois d'avant : pas d'information du futur.
    """
    vus, out = [], []
    for i in range(12, len(serie)):
        ecart = (serie[i][1] / mean(p[1] for p in serie[i - 12:i]) - 1) * 100
        tri = sorted(vus)
        rang = 100 * bisect_right(tri, ecart) / len(tri) if len(tri) >= MIN_HISTO else None
        out.append({"date": serie[i][0], "ecart": round(ecart, 1),
                    "rang": None if rang is None else round(rang, 1),
                    "alerte": rang is not None and rang >= SEUIL_ALERTE and ecart > 0})
        vus.append(ecart)
    return out


def note_stock(jours):
    """100 à 30 jours ou moins, 0 à 120 jours ou plus."""
    return max(0.0, min(100.0, (120 - jours) / 90 * 100))


def niveau(score):
    return "Critique" if score >= 75 else "Alerte" if score >= 60 else "Vigilance" if score >= 45 else "Normal"


def marges(F):
    """Marge électrique le soir, en MW : ce que le parc peut fournir moins la pointe.

    Le soir, le solaire donne zéro et le vent n'est pas garanti : on ne compte que le thermique et l'hydraulique,
    au taux de disponibilité de Senelec. Les importations des pays voisins ne sont pas comptées (volume non publié).
    """
    v = lambda k: float(F[k]["valeur"])
    dispo = v("elec_disponibilite") / 100
    parc = v("elec_mw_thermique") + v("elec_mw_hydro") - (v("elec_cap_nominal") - v("elec_cap_gasoil"))
    offre, cap, aout, automne = parc * dispo, v("elec_cap_gasoil"), v("elec_pointe_aout"), v("elec_pointe_automne")
    an_prochain = automne * (1 + v("elec_croissance") / 100)
    offre27 = offre + v("elec_gandon") * dispo
    return round(offre), [
        {"situation": "Pointe d'août 2026, tout fonctionne", "marge_mw": round(offre - aout)},
        {"situation": "Pointe d'août, Cap des Biches à l'arrêt", "marge_mw": round(offre - cap - aout)},
        {"situation": "Pointe d'août, Cap des Biches et barge touchés", "marge_mw": round(offre - cap - v("elec_barge_perte") - aout)},
        {"situation": "Pointe d'automne 2026, tout fonctionne", "marge_mw": round(offre - automne)},
        {"situation": "Automne 2027 avec Gandon, tout fonctionne", "marge_mw": round(offre27 - an_prochain)},
        {"situation": "Automne 2027 avec Gandon, Cap des Biches à l'arrêt", "marge_mw": round(offre27 - cap - an_prochain)}]


def autonomies(F):
    """Jours de consommation que les cuves peuvent contenir, pleines. Ce n'est pas le stock réel."""
    v = lambda k: float(F[k]["valeur"])
    j = lambda m3: m3 * v("densite_carburant") / (v("petrole_conso_kt") * 1000) * 365
    return {"cuves_carburant": round(j(v("petrole_cuves_m3"))),
            "cuves_carburant_apres": round(j(v("petrole_cuves_m3") + v("petrole_cuves_chantier_m3"))),
            "cuves_butane": round(v("butane_cuves_t") / v("butane_conso_t") * 365)}


def budget(F, brent):
    """Subvention nécessaire en 2027 selon le baril, prix à la pompe et tarifs inchangés.

    Pente tirée de 2026 : (subvention réelle - votée) / (baril réel - baril prévu). C'est un ordre de grandeur.
    """
    v = lambda k: float(F[k]["valeur"])
    b26 = mean(x for d, x in brent.items() if d[:4] == "2026")
    pente = (v("budget_energie_2026") - v("budget_energie_vote")) / (b26 - v("budget_baril_2026"))
    base = v("budget_energie_2026") - v("budget_gain_aout") * 7.5  # la hausse d'août jouera 12 mois au lieu de 4,5
    besoin = lambda b: base + pente * (b - b26)
    prevu = v("budget_energie_2027")
    return {"baril_moyen_2026": round(b26, 1), "milliards_pour_10_usd": round(pente * 10),
            "baril_equilibre": round(b26 - (base - prevu) / pente)}, \
           [{"baril_usd": b, "besoin": round(besoin(b)), "ecart_budget": round(besoin(b) - prevu)} for b in (70, 80, 95, 110, 125)]


def fr(x, d=1):
    """Nombre à la française : 1 234,5."""
    t = ("{:,.%df}" % d).format(float(x)).replace(",", "\u202f").replace(".", ",")
    return t.rstrip("0").rstrip(",") if "," in t else t


def num_mois(d):
    return int(d[:4]) * 12 + int(d[5:7])


def sens_risque(points, sens):
    """Pour un produit importé, le danger est la hausse ; pour un produit vendu à l'étranger, la baisse."""
    if sens != "export":
        return points
    return [{**p, "rang": None if p["rang"] is None else round(100 - p["rang"], 1),
             "alerte": p["rang"] is not None and p["rang"] <= 100 - SEUIL_ALERTE and p["ecart"] < 0} for p in points]


def prochaine(cadence, jour):
    """Prochaine mise à jour prévue : le lundi ou le jeudi suivant, ou le 13 du mois."""
    if cadence == "semaine":
        return jour + dt.timedelta(days=3 - jour.weekday() if jour.weekday() < 3 else 7 - jour.weekday())
    if jour.day < 13:
        return jour.replace(day=13)
    return dt.date(jour.year + jour.month // 12, jour.month % 12 + 1, 13)


def tableau(sig, F, jour, douane={}):
    """Une ligne par filière, plus le dossier de chacune : ce que l'on sait, d'où cela vient, ce qui manque."""
    v = lambda k: float(F[k]["valeur"])
    auto, marge = autonomies(F), marges(F)[1][3]["marge_mw"]
    part = lambda imp, prod: 100 * v(imp) / (v(imp) + v(prod))
    calcul_dep = {"riz": 100 * v("riz_import_net_kt") / v("riz_conso_kt"), "electricite": 100 * v("elec_thermique_gwh") / v("elec_production_gwh"),
                  "mais": part("mais_import_kt", "mais_prod_kt"), "sucre": part("sucre_import_kt", "sucre_prod_kt")}
    source_dep = {"riz": "riz_import_net_kt", "electricite": "elec_thermique_gwh", "mais": "mais_import_kt", "sucre": "sucre_import_kt"}
    stock = {"riz": (v("riz_stock_jours_autorites") + v("riz_stock_jours_importateurs")) / 2,
             "carburant": min(v("petrole_stock_legal"), auto["cuves_carburant"]), "butane": auto["cuves_butane"]}
    source_stock = {"riz": ("riz_stock_jours_autorites", "moyenne entre État et importateurs"), "carburant": ("petrole_stock_legal", "minimum légal, stock réel non publié"),
                    "butane": ("butane_cuves_t", "cuves pleines, calcul")}
    non_mesure = {"carburant", "butane"}  # obligation légale ou capacité des cuves, pas un stock constaté
    note_marge = max(0.0, min(100.0, 100 * (1 - marge / v("elec_cap_gasoil"))))  # 100 si la marge est nulle, 0 si elle couvre le Cap des Biches
    impayes = min(100.0, 100 * v("senelec_impayes") / v("senelec_ca"))
    villes, commerce, baril = lire("prix_villes.csv"), lire("commerce.csv"), lire("cours_jour.csv")
    veille = {r["filiere"]: r["date"] for r in lire("veille.csv")}
    lignes, dossier, prix_lignes = [], [], []
    for f in lire("filieres.csv"):
        pid, sens, col = f["id"], f["sens"], f["serie"]
        pts = sens_risque(sig[col], sens) if col in sig else []
        retard = num_mois(jour.isoformat()) - num_mois(pts[-1]["date"]) if pts else None
        d = pts[-1] if pts and retard <= RETARD_MAX else None
        choc = mean(x["rang"] for x in pts[-3:]) if d else None
        if f["stock_cle"]:
            stock[pid], source_stock[pid] = v(f["stock_cle"]), (f["stock_cle"], "")
        st, conc = stock.get(pid), v(f["conc_cle"]) if f["conc_cle"] else None
        # la douane sert quand aucune part n'a été publiée ailleurs, ou quand sa mesure est plus récente
        mesure = douane.get(pid) if pid != "electricite" else None
        if mesure and mesure["flux"] != ("X" if sens == "export" else "M"):
            mesure = None
        if mesure and conc is not None and F[f["conc_cle"]]["date"][:4] >= mesure["annee"]:
            mesure = None
        if mesure:
            conc = mesure["part"]
        dep_cle = f["dep_cle"] or source_dep.get(pid)
        dep = calcul_dep.get(pid, v(f["dep_cle"]) if f["dep_cle"] else None)
        valeurs = f["valeur_cles"].split("+") if f["valeur_cles"] else []
        montant = sum(v(k) for k in valeurs) if valeurs else None
        poids = 100 * montant / v("exp_total") if sens == "export" and valeurs else None
        if sens == "export":  # fragilité d'une vente : son poids (100 dès 25 % des exportations) et le poids du premier client
            vul = [min(100.0, 4 * poids)] + ([conc] if conc is not None else [])
            attendus = 2
        else:
            vul = ([dep] if dep is not None else []) + ([note_stock(st)] if st is not None else []) + ([conc] if conc is not None else [])
            attendus = 3
        if pid == "electricite":
            vul = [dep, note_marge, impayes]
        # une donnée absente compte 50 (neutre) : elle ne doit ni aggraver ni rassurer
        fragilite = mean(vul + [50] * (attendus - len(vul)))
        score = None if choc is None else 0.5 * choc + 0.5 * fragilite
        hyp = bool(dep_cle) and F[dep_cle]["statut"] == "hypothèse"
        documente = (choc is not None) + (poids is not None or (dep is not None and not hyp)) + (st is not None and pid not in non_mesure) + (conc is not None)
        documente += (pid == "electricite")  # impayés publiés ; la marge est une estimation
        documente -= f["proche"] == "1" and pid != "butane"  # le cours suivi n'est qu'un cousin du produit
        confiance = "Bonne" if documente >= 4 or (sens == "export" and documente >= 3) else "Moyenne" if documente >= 2 else "Faible"
        niv = "Non noté" if score is None else niveau(score)
        if niv == "Critique" and confiance == "Faible":
            niv = "Alerte"  # pas de niveau critique sans données solides

        # dossier de la filière
        D = {}
        if pts:
            D["cours"] = ("Cours mondial", "%s : %s%s %% par rapport aux 12 mois d'avant" % (f["serie_nom"], "+" if pts[-1]["ecart"] > 0 else "", fr(pts[-1]["ecart"])),
                          pts[-1]["date"], "Calcul sur les cours de la Banque mondiale", PINK, "proche du produit" if f["proche"] == "1" else "publié")
        noms = [p for p in f["prix_local"].split("|") if p]
        for p in noms:
            R = [r for r in villes if r["produit"] == p]
            if not R:
                continue
            mois = sorted({r["date"] for r in R})
            act = {r["ville"]: float(r["valeur"]) for r in R if r["date"] == mois[-1]}
            av = {r["ville"]: float(r["valeur"]) for r in R if len(mois) > 1 and r["date"] == mois[-2]}
            communs = [c for c in act if c in av]
            prix_lignes.append({"cle": pid + "|" + p, "filiere": pid, "produit": p, "unite": {"Kg": "kg", "L": "litre", "Unité": "unité", "Sac": "sac"}.get(R[0]["unite"], R[0]["unite"]), "date": mois[-1], **act,
                                "variation": round(100 * (mean(act[c] for c in communs) / mean(av[c] for c in communs) - 1), 1) if communs else None,
                                "ecart_villes": round(100 * (max(act.values()) / min(act.values()) - 1)), "url": R[-1]["url"]})
            if "prix" not in D:
                D["prix"] = ("Prix au Sénégal", "%s FCFA à Dakar (%s)" % (fr(act["Dakar"], 0), p), mois[-1], R[-1]["source"], R[-1]["url"], "publié")
        if poids is not None:
            D["part"] = ("Poids dans les exportations", "%s %%, soit %s milliards FCFA" % (fr(poids), fr(montant)), F[valeurs[0]]["date"], F[valeurs[0]]["source"], F[valeurs[0]]["url"], "publié")
        elif dep is not None:
            D["part"] = ("Part produite avec du combustible" if pid == "electricite" else "Part importée", fr(dep, 0) + " %", F[dep_cle]["date"], F[dep_cle]["source"], F[dep_cle]["url"], "hypothèse" if hyp else "publié")
        if montant and sens != "export":
            D["montant"] = ("Facture d'importation", "%s milliards FCFA" % fr(montant), F[valeurs[0]]["date"], F[valeurs[0]]["source"], F[valeurs[0]]["url"], "publié")
        if pid == "electricite":
            D["stock"] = ("Réserve du soir", "%d MW de marge" % marge, F["elec_pointe_automne"]["date"], "Estimation à partir des chiffres de Senelec", F["elec_mw_thermique"]["url"], "estimation")
            D["partenaire"] = ("Impayés de l'État", "%s milliards FCFA" % fr(v("senelec_impayes")), F["senelec_impayes"]["date"], F["senelec_impayes"]["source"], F["senelec_impayes"]["url"], "publié")
        elif st is not None:
            k, note = source_stock[pid]
            D["stock"] = ("Stock", "%s jours%s" % (fr(st, 0), " (%s)" % note if note else ""), F[k]["date"], F[k]["source"], F[k]["url"], "estimation" if pid in ("butane", "riz") else "publié")
        if conc is not None:
            D["partenaire"] = ("Premier client" if sens == "export" else "Premier fournisseur", "%s, %s %%" % (mesure["pays"], fr(conc, 0)), mesure["annee"], mesure["source"], mesure["url"], "calcul") if mesure else (
                "Premier client" if sens == "export" else "Premier fournisseur", "%s, %s %%" % (f["conc_nom"], fr(conc, 0)), F[f["conc_cle"]]["date"], F[f["conc_cle"]]["source"], F[f["conc_cle"]]["url"], "publié")
        for c in [c for c in f["commerce_cles"].split("|") if c]:
            R = sorted((r for r in commerce if r["cle"] == c), key=lambda r: r["date"])
            if R:
                av = " (%s en %s)" % (fr(R[-2]["valeur"]), R[-2]["date"]) if len(R) > 1 else ""
                D["commerce" if "commerce" not in D else "commerce_" + c] = (R[-1]["nom"], "%s milliards FCFA%s" % (fr(R[-1]["valeur"]), av), R[-1]["date"], R[-1]["source"], R[-1]["url"], "publié")
        noms_el = {"cours": "Cours mondial", "prix": "Prix au Sénégal", "part": "Poids dans les exportations" if sens == "export" else "Part importée", "stock": "Stock",
                   "partenaire": "Premier client" if sens == "export" else "Premier fournisseur", "commerce": "Commerce du dernier mois"}
        attendu = [e for e in ELEMENTS[sens] if not (pid == "electricite" and e in ("prix", "commerce"))]
        ordre = list(dict.fromkeys(["cours", "prix", "part", "montant", "stock", "partenaire", "commerce", *D]))
        for e in ordre:
            if e in D:
                n, val, date, src, url, statut = D[e]
                dossier.append({"cle": pid + "|" + e, "filiere": pid, "element": n, "valeur": val, "date": date, "statut": statut, "source": src, "url": url})
            elif e in attendu:
                dossier.append({"cle": pid + "|" + e, "filiere": pid, "element": noms_el[e], "valeur": "À trouver", "date": "", "statut": "manquant", "source": "", "url": ""})
        dates = [D[e][2] for e in ("cours", "prix", "commerce") if e in D and D[e][2]]
        if baril and col in ("brent_usd_baril", "cout_electricite"):
            dates.append(baril[-1]["date"])
        lignes.append({
            "id": pid, "produit": f["nom"], "secteur": f["groupe"], "sens": sens,
            "ecart_prix": d["ecart"] if d else None, "choc": None if choc is None else round(choc),
            "dependance": None if dep is None else round(dep), "dependance_statut": "" if dep is None else "hypothèse" if hyp else "publié",
            "poids_export": None if poids is None else round(poids, 1), "stock_jours": st, "concentration": None if conc is None else round(conc), "fragilite": round(fragilite),
            "score": None if score is None else round(score), "niveau": niv, "confiance": confiance,
            "elements": sum(e in D for e in attendu), "elements_attendus": len(attendu),
            "cadence": f["cadence"], "donnee": max(dates) if dates else "", "verifie": veille.get(pid, ""), "prochaine": prochaine(f["cadence"], dt.date.fromisoformat(veille[pid]) if pid in veille else jour).isoformat(),
            "source_maj": f["source_maj"], "pourquoi": f["pourquoi"], "action": f["action"]})
    lignes.sort(key=lambda r: -(r["score"] if r["score"] is not None else -1))
    return lignes, dossier, prix_lignes


def evolution(sig, tab):
    """Pression des prix, mois par mois : rang moyen des 3 derniers mois (100 = le pire écart déjà vu pour ce cours).

    Même mesure que le choc du score. Elle ne compte ni les stocks ni la dépendance, dont le passé n'est pas publié.
    """
    F, grille = {f["id"]: f for f in lire("filieres.csv")}, []
    for t in tab:
        f = F[t["id"]]
        pts = sens_risque(sig[f["serie"]], f["sens"]) if f["serie"] in sig else []
        if t["choc"] is None:  # cours trop ancien : la filière n'est pas notée
            continue
        for i in range(2, len(pts)):
            r3 = [p["rang"] for p in pts[i - 2:i + 1]]
            if pts[i]["date"] >= "2019-01" and None not in r3:
                grille.append({"cle": t["id"] + "|" + pts[i]["date"], "filiere": t["id"], "produit": t["produit"], "date": pts[i]["date"],
                               "pression": round(mean(r3)), "alerte": pts[i]["alerte"]})
    n, pays = len({g["filiere"] for g in grille}), []
    for d in sorted({g["date"] for g in grille}):
        L = [g for g in grille if g["date"] == d]
        if len(L) == n:  # toujours les mêmes filières, sinon la moyenne bougerait sans raison
            pays.append({"date": d, "pression": round(mean(g["pression"] for g in L), 1), "en_alerte": sum(g["alerte"] for g in L), "filieres": n})
    releves = lire("scores.csv")
    avant = max((r["date"] for r in releves if r["date"] < dt.date.today().isoformat()), default="")
    ancien = {r["filiere"]: r["score"] for r in releves if r["date"] == avant}
    tendances = []
    for t in tab:
        L = [g["pression"] for g in grille if g["filiere"] == t["id"]]
        if not L:
            continue
        e = L[-1] - L[-4]
        tendances.append({"id": t["id"], "produit": t["produit"], "tendance": "Monte" if e >= SEUIL_TENDANCE else "Baisse" if e <= -SEUIL_TENDANCE else "Stable",
                          "pression": L[-1], "il_y_a_3_mois": L[-4], "il_y_a_12_mois": L[-13], "ecart_3_mois": e,
                          "score": t["score"], "score_avant": int(ancien[t["id"]]) if ancien.get(t["id"]) else None, "releve_avant": avant})
    tendances.sort(key=lambda r: -r["ecart_3_mois"])
    return pays, grille, tendances


def test_passe(sig_riz, horizon=6, hausse=10):
    """Le signal riz mondial annonçait-il une hausse du riz importé sur les marchés sénégalais ?

    Hausse = prix moyen des mois t+4 à t+6 supérieur d'au moins 10 % à celui des mois t-2 à t.
    """
    p = {r["date"]: float(r["prix_median_fcfa_kg"]) for r in lire("prix_marches_senegal.csv")
         if r["produit"].startswith("Riz import")}
    dec = lambda d, n: (lambda k: "%d-%02d" % (k // 12, k % 12 + 1))(int(d[:4]) * 12 + int(d[5:]) - 1 + n)
    moy = lambda ds: mean(p[d] for d in ds) if all(d in p for d in ds) else None
    lignes = []
    for s in sig_riz:
        av, ap = moy([dec(s["date"], -i) for i in range(3)]), moy([dec(s["date"], horizon - i) for i in range(3)])
        if av and ap and s["rang"] is not None:
            var = (ap / av - 1) * 100
            lignes.append({"date": s["date"], "ecart": s["ecart"], "alerte": s["alerte"],
                           "variation_locale": round(var, 1), "hausse": var >= hausse})
    bilan = compter(lignes)
    return [{"periode": "Toute la période", **bilan},
            {"periode": "Sans la crise de 2007-2009", **compter([l for l in lignes if l["date"] >= "2010-01"])}], lignes


def compter(lignes):
    n = len(lignes)
    vp = sum(l["alerte"] and l["hausse"] for l in lignes)
    fa = sum(l["alerte"] and not l["hausse"] for l in lignes)
    rate = sum(l["hausse"] and not l["alerte"] for l in lignes)
    return {"mois_testes": n, "debut": lignes[0]["date"], "fin": lignes[-1]["date"], "alertes": vp + fa,
            "alertes_justes": vp, "fausses_alertes": fa, "hausses": vp + rate, "hausses_ratees": rate,
            "precision": round(100 * vp / (vp + fa)) if vp + fa else None,
            "rappel": round(100 * vp / (vp + rate)) if vp + rate else None,
            "frequence_base": round(100 * (vp + rate) / n)}


def cas(sig):
    """Début de l'épisode d'alerte qui précède chaque mesure connue (trous de 2 mois tolérés)."""
    with open(os.path.join(ICI, "donnees", "mesures.json"), encoding="utf-8") as f:
        mesures = json.load(f)
    num = lambda d: int(d[:4]) * 12 + int(d[5:])
    for m in mesures:
        avant = [s["date"] for s in sig[m["serie"]] if s["alerte"] and num(s["date"]) < num(m["mois"])]
        debut = None
        if avant and num(m["mois"]) - num(avant[-1]) <= 6:
            debut = avant[-1]
            for d in reversed(avant[:-1]):
                if num(debut) - num(d) > 3:
                    break
                debut = d
        m["premiere_alerte"] = debut
        m["avance_mois"] = num(m["mois"]) - num(debut) if debut else None
    return mesures


def simuler(jours0, conso_an, import_an, prod_an, perte, duree, remplacement, delai, suspension=0, mois=5):
    """Couverture de stock, mois par mois, en jours de consommation (minimum 0)."""
    conso, imp, prod = conso_an / 12, import_an / 12, prod_an / 12
    stock, out = jours0 / 365 * conso_an, [round(jours0)]
    for m in range(1, mois + 1):
        arrivees = imp
        if m <= suspension:
            arrivees = 0
        elif m <= duree:
            manque = imp * perte
            arrivees = imp - manque + (manque * remplacement if m > delai else 0)
        # hors choc, on suppose des arrivées égales aux besoins : le stock ne se reconstitue pas seul
        stock = max(0.0, stock + arrivees - max(0.0, conso - prod) if m <= max(duree, suspension) else stock)
        out.append(round(stock / conso_an * 365))
    return out


def scenarios(F, fx, brent_ref):
    v = lambda k: float(F[k]["valeur"])
    p = lambda k: v(k) / 100
    delai = int(v("riz_delai_livraison_mois"))
    riz = dict(conso_an=v("riz_conso_kt"), import_an=v("riz_conso_kt") - v("riz_prod_kt"), prod_an=v("riz_prod_kt"),
               perte=p("riz_part_1er_fournisseur") * p("sc_inde_perte"), duree=4,
               remplacement=p("sc_remplacement"), delai=delai, suspension=int(v("sc_suspension_mois")))
    ble = dict(conso_an=v("ble_conso_kt"), import_an=v("ble_conso_kt"), prod_an=0,
               perte=p("ble_part_russie") * p("sc_mernoire_perte"), duree=4,
               remplacement=p("sc_remplacement"), delai=delai)
    courbes = {"Riz, départ 60 jours (autorités)": simuler(v("riz_stock_jours_autorites"), **riz),
               "Riz, départ 30 jours (importateurs)": simuler(v("riz_stock_jours_importateurs"), **riz),
               "Blé, départ 55 jours (USDA)": simuler(v("ble_stock_jours"), **ble)}
    pet = dict(conso_an=v("petrole_conso_kt"), import_an=v("petrole_conso_kt"), prod_an=0, duree=4,
               remplacement=p("sc_remplacement"), delai=int(v("sc_delai_carburant_mois")))
    energie = {"Raffinerie à l'arrêt, départ 35 jours": simuler(v("petrole_stock_legal"), perte=p("sar_part"), **pet),
               "Arrivages bloqués, départ 35 jours": simuler(v("petrole_stock_legal"), perte=p("sc_arrivages_perte"), **pet),
               "Arrivages bloqués, départ 90 jours": simuler(v("petrole_stock_objectif"), perte=p("sc_arrivages_perte"), **pet)}
    # Énergie : 1 $ de plus par baril = change / 159 litres
    par_litre = fx / 158.987
    reel = v("gasoil_reel") + (v("sc_brent") - brent_ref) * par_litre
    ecart = reel - v("gasoil_pompe")
    pompe = ecart * p("sc_repercussion_pompe") / v("gasoil_pompe")
    transport = pompe * p("part_gasoil_transport")
    aliment = transport * p("part_transport_aliment")
    hr, hb = p("sc_hausse_riz") * p("part_import_prix_riz"), p("sc_hausse_ble") * p("part_ble_baguette")
    return courbes, energie, {
        "riz_min_60": min(courbes["Riz, départ 60 jours (autorités)"]),
        "riz_min_30": min(courbes["Riz, départ 30 jours (importateurs)"]),
        "ble_min": min(courbes["Blé, départ 55 jours (USDA)"]),
        "jours_perdus_suspension": round((v("riz_conso_kt") - v("riz_prod_kt")) / 12 / v("riz_conso_kt") * 365),
        "riz_hausse_pct": round(hr * 100, 1), "riz_prix": round(v("riz_prix_plafond_dakar") * (1 + hr)),
        "baguette_hausse_pct": round(hb * 100, 1), "baguette_prix": round(v("prix_baguette") * (1 + hb)),
        "gasoil_reel": round(reel), "gasoil_ecart": round(ecart), "gasoil_pompe_pct": round(pompe * 100, 1),
        "transport_pct": round(transport * 100, 1), "aliment_pct": round(aliment * 100, 1)}


def main():
    F = {r["cle"]: r for r in lire("faits.csv")}
    series, fx = series_fcfa()
    sig = {k: signaux(s) for k, s in series.items()}
    jour = dt.date.today()
    tab, dossier, prix = tableau(sig, F, jour, analyse.fragilites())
    baril = lire("cours_jour.csv")
    bilan, detail = test_passe(sig["riz_brise_a1_usd_t"])
    brent = {d: usd for d, _, usd in series["brent_usd_baril"]}
    dernier = series["brent_usd_baril"][-1][0]
    courbes, energie, effets = scenarios(F, fx[dernier], brent["2026-08"])
    offre_soir, marge = marges(F)
    synthese, besoin = budget(F, brent)
    auto = autonomies(F)
    effets.update(auto, **synthese, offre_soir_mw=offre_soir, marge_automne_mw=marge[3]["marge_mw"],
                  brent_dernier=brent[dernier], part_combustible=round(100 * float(F["elec_thermique_gwh"]["valeur"]) / float(F["elec_production_gwh"]["valeur"])),
                  carburant_blocage_mois1=energie["Arrivages bloqués, départ 35 jours"][1],
                  carburant_blocage_90_min=min(energie["Arrivages bloqués, départ 90 jours"]))
    f = lambda k: float(F[k]["valeur"])
    declencheurs = [
        {"signal": "Marge électrique le soir", "valeur": "%d MW (estimation)" % marge[3]["marge_mw"], "seuil": "Moins de %d MW, la perte du Cap des Biches" % f("elec_cap_gasoil"),
         "action": "Réserver de l'électricité chez les voisins, payer d'abord le combustible, aucune maintenance entre août et novembre", "etat": "Franchi" if marge[3]["marge_mw"] < f("elec_cap_gasoil") else "Sous le seuil"},
        {"signal": "Baril de pétrole", "valeur": "%d $ en moyenne en %s" % (round(brent[dernier]), "/".join(dernier.split("-")[::-1])), "seuil": "Plus de %d $, le budget 2027 ne suffit plus" % synthese["baril_equilibre"],
         "action": "Déclencher l'aide au transport de vivres et à la pêche avant la hausse à la pompe", "etat": "Franchi" if brent[dernier] > synthese["baril_equilibre"] else "Sous le seuil"},
        {"signal": "Autonomie en butane", "valeur": "%d jours au plus, cuves pleines" % auto["cuves_butane"], "seuil": "Moins de %d jours" % f("petrole_stock_legal"),
         "action": "Avancer la prochaine cargaison, agrandir les sphères de stockage", "etat": "Franchi" if auto["cuves_butane"] < f("petrole_stock_legal") else "Sous le seuil"},
        {"signal": "Stock de carburants", "valeur": "Non publié", "seuil": "Moins de %d jours, le minimum légal" % f("petrole_stock_legal"),
         "action": "Publier le stock chaque semaine, puis réserver le gasoil aux centrales, à l'eau et aux hôpitaux", "etat": "Inconnu"}]
    if baril:  # le baril du jour est plus frais que la moyenne du mois
        b = float(baril[-1]["brent_usd"])
        declencheurs[1].update(valeur="%d $ le %s" % (round(b), "/".join(baril[-1]["date"].split("-")[::-1])), etat="Franchi" if b > synthese["baril_equilibre"] else "Sous le seuil")
    hist = [{"filiere": f["id"], **{k: p[k] for k in ("date", "ecart", "alerte")}} for f in lire("filieres.csv") if f["serie"] in sig
            for p in sens_risque(sig[f["serie"]], f["sens"]) if p["date"] >= "2019-01"]
    n = lambda x: sum(r["niveau"] == x for r in tab)
    etat = [{"filieres": len(tab), "critiques": n("Critique"), "alertes": n("Alerte"), "non_notees": n("Non noté"), "calcul": jour.isoformat(),
             "qualite": round(100 * sum(r["elements"] for r in tab) / sum(r["elements_attendus"] for r in tab)),
             "donnees_acceptees": sum(r["decision"] == "Accepté" for r in lire("journal.csv")), "donnees_ecartees": sum(r["decision"] != "Accepté" for r in lire("journal.csv"))}]
    journal = [{"n": i, **r} for i, r in enumerate(lire("journal.csv"), 1)][::-1][:200]
    pays, grille, tendances = evolution(sig, tab)
    sorties = {"evolution": pays, "evolution_filieres": grille, "tendances": tendances, "energie": [r for r in tab if r["secteur"] == "Énergie"], "alertes": tab, "dossier": dossier, "prix_villes": prix, "etat": etat, "journal": journal,
               "evenements": [{"cle": r["filiere"] + "|" + r["url"], **r} for r in sorted(lire("evenements.csv"), key=lambda r: r["date"], reverse=True)],
               "baril": [{"date": r["date"], "brent_usd": float(r["brent_usd"]), "fcfa": round(float(r["brent_usd"]) * float(r["usd_en_eur"]) * CFA_PAR_EURO)} for r in baril],
               "marges": marge, "budget": besoin, "secteurs": lire("secteurs.csv"), "declencheurs": declencheurs,
               "scenarios_energie": [{"mois": i, "serie": n, "jours": j} for n, c in energie.items() for i, j in enumerate(c)], "historique": hist, "test_riz": bilan, "test_riz_detail": detail,
               "mesures": cas(sig), "effets": [{"donnees_jusqua": dernier, **effets}],
               "scenarios": [{"mois": i, "serie": n, "jours": j} for n, c in courbes.items() for i, j in enumerate(c)],
               "faits": [r for r in F.values() if r["statut"] == "publié"],
               "hypotheses": [r for r in F.values() if r["statut"] == "hypothèse"]}
    sorties.update(analyse.main({k: {d: x for d, x, _ in s} for k, s in series.items()}, fx))
    import prevision  # il se sert de ce fichier : on ne l'appelle qu'ici
    sorties.update(prevision.main())
    os.makedirs(os.path.join(ICI, "sorties"), exist_ok=True)
    for nom, lignes in sorties.items():
        with open(os.path.join(ICI, "sorties", nom + ".json"), "w", encoding="utf-8") as f:
            json.dump(lignes, f, ensure_ascii=False, indent=1, allow_nan=False)
    with open(os.path.abspath(__file__), encoding="utf-8") as f:
        meta = [{"label": "moteur.py", "value": f.read(), "type": "code", "lang": "python"},
                {"label": "Entrées", "value": "cours_mondiaux.csv, change_eur_usd.csv, prix_marches_senegal.csv, faits.csv, secteurs.csv, filieres.csv, prix_villes.csv, commerce.csv"}]
    os.makedirs(os.path.join(ICI, "sorties", "tableau_de_bord"), exist_ok=True)
    for nom, lignes in sorties.items():
        with open(os.path.join(ICI, "sorties", "tableau_de_bord", nom + ".json"), "w", encoding="utf-8") as f:
            json.dump({"rows": lignes, "meta": meta}, f, ensure_ascii=False, allow_nan=False)
    return sorties


if __name__ == "__main__":
    s = main()
    for r in s["alertes"]:
        print(r["produit"], r["niveau"], r["score"], "choc", r["choc"], "fragilité", r["fragilite"], r["ecart_prix"], r["confiance"], "%d/%d" % (r["elements"], r["elements_attendus"]))
    print(*s["test_riz"], sep="\n"); print(s["effets"][0])
    for k in ("mesures", "marges", "budget", "scenarios_energie", "declencheurs"): print(k, *s[k], sep="\n  ")
