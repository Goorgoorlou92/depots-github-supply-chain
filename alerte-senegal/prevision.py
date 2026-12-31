"""Prévisions de prix pour l'année à venir, avec leur marge d'erreur mesurée sur le passé.

Lancer : python prevision.py
Chaque méthode doit battre la règle la plus simple, « le prix ne bouge plus », sur deux périodes séparées du passé.
Sinon, c'est cette règle qui est gardée. La fourchette vient des erreurs déjà commises, pas d'une formule.
Les prévisions du mois sont figées dans donnees/previsions_archive.csv, puis comparées aux prix réels.
"""
import csv, math, os
import moteur
from analyse import decale, longues

MEMOIRE = 60         # mois du prix habituel
FREIN = .97          # part de l'écart au prix habituel encore là un mois plus tard
DEBUT = 72           # mois d'historique avant le premier essai
NOMS = {"rien": "Prix inchangé", "retour": "Retour lent vers le prix habituel", "elan": "Poursuite freinée de la tendance"}
UNITES = [("usd_baril", "FCFA le baril"), ("usd_mmbtu", "FCFA le MMBtu"), ("usd_kg", "FCFA le kilo"), ("usd_once", "FCFA l’once"), ("cout_", "indice de coût"), ("", "FCFA la tonne")]
VOISIN = {"riz_brise_a1_usd_t": "riz_thai5_usd_t"}  # pas de prévision publiée pour le riz brisé : on compare avec un riz proche
CHAMPS = ["edition", "serie", "mois", "depart", "centre", "bas", "haut"]


def mean(v):
    v = list(v)
    return math.fsum(v) / len(v)


def quantile(tri, q):
    i = q * (len(tri) - 1)
    b = int(i)
    return tri[b] + (tri[min(b + 1, len(tri) - 1)] - tri[b]) * (i - b)


def chemin(L, methode, H):
    """Prix prévus (en logarithme) pour les H mois suivants. L s'arrête au dernier prix connu."""
    y = L[-1]
    if methode == "retour":
        c = mean(L[-MEMOIRE:])
        return [c + (y - c) * FREIN ** h for h in range(1, H + 1)]
    if methode == "elan":
        g = (y - L[-4]) / 3
        return [y + g * sum(.7 ** j for j in range(1, h + 1)) for h in range(1, H + 1)]
    return [y] * H


def annuel(connus, prevus):
    return math.log(mean(math.exp(v) for v in connus + prevus))


def essais(L, H, connus):
    """Pour chaque mois du passé : ce que chaque méthode aurait prévu, moins ce qui est arrivé.

    La fenêtre a la même forme qu'aujourd'hui : `connus` mois déjà passés dans l'année, puis la fin de l'année.
    """
    out, M = [], 12 - connus
    for i in range(DEBUT, len(L) - H):
        r = {"i": i}
        reel, faits = L[i + 1:i + H + 1], L[i + 1 - connus:i + 1]
        for m in NOMS:
            p = chemin(L[:i + 1], m, H)
            r[m] = [a - b for a, b in zip(reel, p)] + [annuel(faits, reel[-M:]) - annuel(faits, p[-M:])]
        out.append(r)
    return out


def choisir(E, H):
    """Une méthode n'est gardée que si elle bat « prix inchangé » sur les deux périodes. Renvoie aussi les tests."""
    coupe = E[0]["i"] + 2 * (E[-1]["i"] - E[0]["i"]) // 3
    avant, apres = [e for e in E if e["i"] + H <= coupe], [e for e in E if e["i"] > coupe]
    erreur = lambda P, m: mean(abs(e[m][-1]) for e in P)
    gagne = [m for m in NOMS if m != "rien" and all(erreur(P, m) < erreur(P, "rien") for P in (avant, apres))]
    m = min(gagne, key=lambda m: erreur(avant, m)) if gagne else "rien"
    tri = sorted(e[m][-1] for e in avant)
    bas, haut = quantile(tri, .1), quantile(tri, .9)
    return {"methode": m, "essais": len(avant) + len(apres), "erreur": 100 * (math.exp(erreur(apres, m)) - 1),
            "gain": 100 * (1 - erreur(apres, m) / erreur(apres, "rien")),
            "couverture": 100 * mean(bas <= e[m][-1] <= haut for e in apres)}


def ecarts(V):
    """Écart au prix moyen des 12 mois d'avant, comme dans le score."""
    s, out = sum(V[:12]), []
    for i in range(12, len(V)):
        out.append((V[i] * 12 / s - 1) * 100)
        s += V[i] - V[i - 12]
    return out


def seuil(vus, sens):
    """Écart à partir duquel l'alerte prix se déclenche : les 10 % les plus forts déjà vus, du côté du danger."""
    tri = sorted(vus)
    k = int(len(tri) * (100 - moteur.SEUIL_ALERTE) / 100)
    return min(0, tri[k]) if sens == "export" else max(0, tri[-k - 1])


def alerte(base, suite, M, s, sens):
    E = ecarts(base + suite)[-M:]
    return min(E) <= s if sens == "export" else max(E) >= s


def risque(P, vus, c, erreurs, M, sens):
    """Part des erreurs passées qui, ajoutées à la prévision, mènent à une alerte prix pendant l'année prévue."""
    s, base = seuil(vus, sens), P[-12:]
    return mean(alerte(base, [math.exp(a + b) for a, b in zip(c, e)], M, s, sens) for e in erreurs)


def essai_risque(L, E, m, H, M, sens):
    """Rejoue le calcul du risque dans le passé : (chance annoncée, alerte vue ou non, fréquence connue à ce moment)."""
    P, out = [math.exp(v) for v in L], []
    tous = ecarts(P)
    vrai = {e["i"]: alerte(P[e["i"] - 11:e["i"] + 1], P[e["i"] + 1:e["i"] + H + 1], M, seuil(tous[:e["i"] - 11], sens), sens) for e in E}
    for e in E[60 + H::3]:
        i = e["i"]
        passe = [x for x in E if x["i"] + H <= i]
        out.append((risque(P[:i + 1], tous[:i - 11], chemin(L[:i + 1], m, H), [x[m] for x in passe[::2]], M, sens), vrai[i], mean(vrai[x["i"]] for x in passe)))
    return out


def cible(dernier):
    """Année prévue : celle qui contient le deuxième mois après le dernier prix connu."""
    return int(decale(dernier, -2)[:4])


def indice(serie, an):
    """Inflation moyenne de l'année : le rythme récent ou le rythme habituel, selon ce qui a le mieux marché.

    Chaque mois prévu part du même mois un an plus tôt : les prix montent toujours avant les récoltes.
    """
    D = sorted(serie)
    L, H = [math.log(serie[d]) for d in D], (an * 12 + 12) - (int(D[-1][:4]) * 12 + int(D[-1][5:]))

    def suite(i, m):
        n, T = {"recent": 12, "habituel": 120}[m], L[:i + 1]
        g = (L[i] - L[i - n]) / n * 12
        for _ in range(H):
            T.append(T[-12] + g)
        return T

    def inflation(T):
        return 100 * (mean(map(math.exp, T[-12:])) / mean(map(math.exp, T[-24:-12])) - 1)
    err = {m: [inflation(L[:i + H + 1]) - inflation(suite(i, m)) for i in range(120, len(L) - H)] for m in ("recent", "habituel")}
    m = min(err, key=lambda m: mean(map(abs, err[m])))
    c, tri = inflation(suite(len(L) - 1, m)), sorted(err[m])
    return {"centre": round(c, 1), "bas": round(c + quantile(tri, .1), 1), "haut": round(c + quantile(tri, .9), 1), "erreur": round(mean(map(abs, tri)), 1),
            "methode": {"recent": "Rythme des 12 derniers mois", "habituel": "Rythme des 10 dernières années"}[m], "dernier": D[-1], "essais": len(tri)}


def series():
    """Cours en FCFA et dernier change. Le Brent du mois en cours est ajouté dès que 15 cotations sont connues."""
    s, fx = moteur.series_fcfa()
    S = {k: {d: (cfa, usd) for d, cfa, usd in v} for k, v in s.items()}
    prix, B, T, taux = {k: {d: v[0] for d, v in x.items()} for k, x in S.items()}, {}, {}, fx[max(fx)]
    for r in moteur.lire("cours_jour.csv"):
        T.setdefault(r["date"][:7], []).append(float(r["usd_en_eur"]) * moteur.CFA_PAR_EURO)
        B.setdefault(r["date"][:7], []).append(float(r["brent_usd"]) * T[r["date"][:7]][-1])
    d = decale(max(prix["brent_usd_baril"]), -1)
    if len(B.get(d, [])) >= 15:
        prix["brent_usd_baril"][d], taux = mean(B[d]), mean(T[d])
    return prix, taux


def main():
    prix, taux = series()
    edition = max(d for k, x in prix.items() if k != "brent_usd_baril" for d in x)
    an = cible(edition)
    inst = [r for r in moteur.lire("previsions_institutions.csv") if r["annee"] == str(an)]
    F = {r["cle"]: r for r in moteur.lire("faits.csv")}
    filieres = [f for f in moteur.lire("filieres.csv") if f["serie"] in prix]
    lignes, courbes, calcul = [], [], {}
    for k, x in prix.items():
        D = sorted(x)
        f = next((f for f in filieres if f["serie"] == k), None)
        if f is None or len(D) < 200 or decale(D[-1], -moteur.RETARD_MAX) < edition:
            continue
        L, H = [math.log(x[d]) for d in D], (an * 12 + 12) - (int(D[-1][:4]) * 12 + int(D[-1][5:]))
        connus = max(0, 12 - H)
        E = essais(L, H, connus)
        t = choisir(E, H)
        m, c = t["methode"], chemin(L, t["methode"], H)
        tri = [sorted(e[m][h] for e in E) for h in range(H + 1)]
        centre = annuel(L[len(L) - connus:], c[-(12 - connus):])
        val = lambda v: float("%.4g" % math.exp(v))
        suivants = [decale(D[-1], -h) for h in range(1, H + 1)]
        avant = [x[d] for d in D if d[:4] == str(an - 1)] + [math.exp(v) for d, v in zip(suivants, c) if d[:4] == str(an - 1)]
        reference = mean(avant)
        part = lambda seuil: 100 * mean(math.exp(centre + e) > seuil * reference for e in tri[-1])
        r = {"serie": k, "nom": f["serie_nom"], "unite": next(u for m, u in UNITES if m in k), "annee": an, "dernier_mois": D[-1], "dernier": val(L[-1]), "moyenne_avant": float("%.4g" % reference),
             "centre": val(centre), "bas": val(centre + quantile(tri[-1], .1)), "haut": val(centre + quantile(tri[-1], .9)),
             "methode": NOMS[m], "erreur": round(t["erreur"]), "gain": round(t["gain"], 1), "couverture": round(t["couverture"]), "essais": t["essais"],
             "chance_hausse10": round(part(1.1)), "chance_baisse10": round(100 - part(.9))}
        r["variation"] = round(100 * (r["centre"] / reference - 1), 1)
        for g in ("bas", "haut"):
            r["variation_" + g] = round(100 * (r[g] / reference - 1), 1)
        repere = VOISIN.get(k, k)
        base = reference if repere == k else mean(v for d, v in prix[repere].items() if d[:4] == str(an - 1))
        for i in (i for i in inst if i["cle"] == repere):
            v = 100 * (float(i["valeur"]) * taux / base - 1)
            r.setdefault("institutions", []).append("%s : %s %s%s" % (i["organisme"], i["valeur"].replace(".", ","), i["unite"], "" if repere == k else " pour le " + i["nom"].lower()))
            r.setdefault("inst_var", []).append(v)
            r["accord"] = min(r.get("accord", 1), int(r["variation_bas"] <= v <= r["variation_haut"]))
        r["institutions"] = " ; ".join(r.get("institutions", [])) or None
        r["inst_variation"] = round(mean(r.pop("inst_var")), 1) if r["institutions"] else None
        r["accord"] = {0: "Hors de notre fourchette", 1: "Dans notre fourchette", None: None}[r.get("accord")]
        lignes.append(r)
        courbes += [{"serie": k, "mois": d, "reel": val(math.log(x[d])), "centre": None, "bas": None, "haut": None} for d in D[-24:]]
        courbes += [{"serie": k, "mois": d, "reel": None, "centre": val(v), "bas": val(v + quantile(q, .1)), "haut": val(v + quantile(q, .9))} for d, v, q in zip(suivants, c, tri)]
        calcul[k] = (L, E, m, H, 12 - connus, c, r)
    # risque d'alerte prix par filière, seulement si le calcul bat la simple fréquence passée
    R, notes, vu = [], [], {}
    for f in filieres:
        if f["serie"] not in calcul:
            continue
        L, E, m, H, M, c, r = calcul[f["serie"]]
        cle = (f["serie"], f["sens"])
        if cle not in vu:
            P = [math.exp(v) for v in L]
            vu[cle] = (risque(P, ecarts(P), c, [e[m] for e in E], M, f["sens"]), essai_risque(L, E, m, H, M, f["sens"]))
            notes += vu[cle][1]
        p, passe = vu[cle]
        R.append({"filiere": f["id"], "produit": f["nom"], "serie": f["serie"], "serie_nom": f["serie_nom"], "sens": f["sens"], "annee": an, "chance": round(100 * p),
                  "habituel": round(100 * mean(v for _, v, _ in passe)), "danger": "baisse" if f["sens"] == "export" else "hausse", "proche": f["proche"] == "1"})
    brier = lambda j: mean((n[j] - n[1]) ** 2 for n in notes)
    tranches = []
    for a, b in ((0, .25), (.25, .5), (.5, .75), (.75, 1.01)):
        T = [n for n in notes if a <= n[0] < b]
        if T:
            tranches.append({"annonce": "%d à %d %%" % (100 * a, min(100, 100 * b)), "cas": len(T), "chance_moyenne": round(100 * mean(n[0] for n in T)), "vu": round(100 * mean(n[1] for n in T))})
    # subvention de l'énergie : le budget rapporté au baril, pour chaque prévision
    s = {d: u for d, _, u in moteur.series_fcfa()[0]["brent_usd_baril"]}
    synthese, _ = moteur.budget(F, s)
    b26, v = synthese["baril_moyen_2026"], lambda k: float(F[k]["valeur"])
    besoin = lambda b: v("budget_energie_2026") - v("budget_gain_aout") * 7.5 + synthese["milliards_pour_10_usd"] / 10 * (b - b26)
    br, budget = next((r for r in lignes if r["serie"] == "brent_usd_baril"), None), []
    if an == 2027 and br:
        for nom, usd in [("Notre fourchette, bas", br["bas"] / taux), ("Notre prévision", br["centre"] / taux), ("Notre fourchette, haut", br["haut"] / taux)] + \
                        [(i["organisme"], float(i["valeur"])) for i in inst if i["cle"] == "brent_usd_baril"]:
            budget.append({"cas": nom, "baril_usd": round(usd), "besoin": round(besoin(usd)), "prevu": v("budget_energie_2027"), "ecart_budget": round(besoin(usd) - v("budget_energie_2027"))})
        budget.sort(key=lambda r: r["baril_usd"])
    pays = [{"cle": i["nom"] + "|" + i["organisme"], "indicateur": i["nom"], "organisme": i["organisme"], "valeur": float(i["valeur"]), "unite": i["unite"], "avant": float(i["avant"]) if i["avant"] else None,
             "publie": i["publie"], "url": i["url"]} for i in inst if i["cle"].startswith("pays.")]
    inf = longues().get("fmi.prix")
    if inf:
        z = indice(inf, an)
        pays.append({"cle": "Inflation moyenne|Notre calcul", "indicateur": "Inflation moyenne", "organisme": "Notre calcul", "valeur": z["centre"], "unite": "%", "avant": None, "publie": z["dernier"],
                     "url": None, "note": "Entre %s et %s %% dans 8 cas sur 10. %s." % (str(z["bas"]).replace(".", ","), str(z["haut"]).replace(".", ","), z["methode"])})
    bilan = [{"edition": edition, "annee": an, "series": len(lignes), "essais": sum(r["essais"] for r in lignes), "couverture": round(mean(r["couverture"] for r in lignes)),
              "erreur": round(mean(r["erreur"] for r in lignes)), "battent": sum(r["methode"] != NOMS["rien"] for r in lignes), "gain": round(mean(r["gain"] for r in lignes), 1),
              "risque_cas": len(notes), "risque_erreur": round(brier(0), 3), "risque_simple": round(brier(2), 3), "risque_fiable": brier(0) < brier(2),
              "taux": round(taux, 1), "sources": " ; ".join(sorted({"%s|%s|%s" % (i["organisme"], i["publie"], i["url"]) for i in inst if not i["cle"].startswith("pays.")}))}]
    if not bilan[0]["risque_fiable"]:  # pas mieux que l'habitude : on montre l'habitude, pas une fausse précision
        for r in R:
            r["chance"] = None
    return {"previsions": lignes, "previsions_mois": courbes, "previsions_risque": sorted(R, key=lambda r: -(r["chance"] or 0)), "previsions_tests": tranches,
            "previsions_budget": budget, "previsions_pays": pays, "previsions_bilan": bilan, "previsions_suivi": suivi(prix)}


def suivi(prix, archive=None):
    """Compare chaque prévision figée au prix réel, et à la règle « prix inchangé »."""
    out = {}
    for r in moteur.lire("previsions_archive.csv") if archive is None else archive:
        reel = prix.get(r["serie"], {}).get(r["mois"])
        if reel is None or r["mois"] <= r["edition"]:
            continue
        o = out.setdefault((r["edition"], r["serie"]), [])
        o.append((abs(float(r["centre"]) / reel - 1), abs(float(r["depart"]) / reel - 1), float(r["bas"]) <= reel <= float(r["haut"])))
    return [{"cle": e + "|" + s, "edition": e, "serie": s, "mois": len(o), "erreur": round(100 * mean(x[0] for x in o), 1), "erreur_simple": round(100 * mean(x[1] for x in o), 1),
             "dans": sum(x[2] for x in o)} for (e, s), o in sorted(out.items())]


def figer(sorties):
    """Enregistre la prévision du mois une seule fois : on ne réécrit jamais une prévision après coup."""
    e, A = sorties["previsions_bilan"][0]["edition"], moteur.lire("previsions_archive.csv")
    if any(r["edition"] == e for r in A):
        return 0
    depart = {r["serie"]: r["dernier"] for r in sorties["previsions"]}
    N = [{"edition": e, "depart": depart[r["serie"]], **{k: r[k] for k in ("serie", "mois", "centre", "bas", "haut")}} for r in sorties["previsions_mois"] if r["reel"] is None]
    with open(os.path.join(moteur.ICI, "donnees", "previsions_archive.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, CHAMPS, lineterminator="\n")
        w.writeheader()
        w.writerows(A + N)
    return len(N)


if __name__ == "__main__":
    s = main()
    for r in s["previsions"]:
        print(r["nom"], r["dernier_mois"], r["dernier"], "| moy.", r["moyenne_avant"], "->", r["centre"], "[%s ; %s]" % (r["bas"], r["haut"]), "%+.1f %%" % r["variation"], r["methode"],
              "err", r["erreur"], "gain", r["gain"], "couv", r["couverture"], "+10:", r["chance_hausse10"], "-10:", r["chance_baisse10"], "|", r["institutions"], r["inst_variation"], r["accord"])
    for k in ("previsions_risque", "previsions_tests", "previsions_budget", "previsions_pays", "previsions_bilan", "previsions_suivi"):
        print(k, *s[k], sep="\n  ")
