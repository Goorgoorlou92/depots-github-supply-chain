"""Leviers d'analyse tirés des grandes bases (donnees/masse_*.csv, voir collecte.py). Appelé par moteur.py.

Chaque calcul dit d'où il vient. Rien n'est complété à la main : une donnée absente reste absente.
"""
import datetime as dt, math, re
from collections import defaultdict
from statistics import mean, median
import collecte

LIENS = {"port": ("FMI PortWatch", "https://portwatch.imf.org/", "Escales et tonnages estimés à partir des positions des navires"),
         "fmi": ("FMI", "https://data.imf.org/", "Prix, monnaie, commerce par pays, perspectives économiques"),
         "commerce": ("ONU Comtrade", "https://comtradeplus.un.org/", "Déclarations de la douane sénégalaise, par produit et par pays"),
         "banque": ("Banque mondiale", "https://donnees.banquemondiale.org/pays/senegal", "Indicateurs du développement"),
         "fao": ("FAO", "https://www.fao.org/faostat/fr/", "Bilans alimentaires, sécurité alimentaire, prix aux producteurs"),
         "usda": ("USDA", "https://apps.fas.usda.gov/psdonline/", "Récoltes, importations, consommation et stocks par campagne"),
         "climat": ("NASA POWER", "https://power.larc.nasa.gov/", "Température la plus haute dans les 14 régions")}
FICHIERS = {"port": ["masse_port.csv"], "fmi": ["masse_fmi.csv"], "commerce": ["masse_commerce_an.csv", "masse_commerce_mois.csv"], "banque": ["masse_banque.csv"], "fao": ["masse_fao.csv"],
            "usda": ["masse_usda.csv"], "climat": ["masse_climat.csv"]}
# pour ces indicateurs, une valeur haute est défavorable (1) ou favorable (-1)
SENS = {"pcpipch": 1, "ggxwdg_ngdp": 1, "ggxcnl_ngdp": -1, "ggxonlb_ngdp": -1, "bca_ngdpd": -1, "ngdp_rpch": -1, "ggr_ngdp": -1, "ngdpdpc": -1}
lire = collecte.lire


def rang(L, v):
    return 100 * sum(x <= v for x in L) / len(L)


def pays():
    return {r["iso"]: r["nom"] for r in lire("masse_pays.csv")}


def longues():
    """série → {date: valeur}, pour toutes les bases rangées en longueur."""
    S = defaultdict(dict)
    for n in ("masse_fmi.csv", "masse_banque.csv", "masse_fao.csv", "masse_usda.csv", "masse_climat.csv"):
        for r in lire(n):
            S[r["serie"]][r["date"]] = float(r["valeur"])
    return S


# --- 1. fournisseurs : qui vend quoi, et ce que coûterait un arrêt
def fournisseurs(cfa):
    P, noms = pays(), collecte.PRODUITS
    mois = lire("masse_commerce_mois.csv")
    M = sorted({r["periode"] for r in mois})
    if len(M) < 24:
        return [], [], []
    douze, avant = set(M[-12:]), set(M[-24:-12])
    if (int(M[-1][:4]) * 12 + int(M[-1][5:])) - (int(M[-12][:4]) * 12 + int(M[-12][5:])) != 11:
        raise ValueError("Comtrade : il manque un mois parmi les douze derniers")
    G = defaultdict(lambda: defaultdict(lambda: [0.0, 0.0, 0.0]))
    for r in mois:
        k = r["code"], r["flux"]
        if k[0] in noms and k[1] == noms[k[0]][2]:
            if r["periode"] in douze:
                x = G[k][r["pays"]]
                x[0] += float(r["kg"]) / 1e6; x[1] += float(r["usd"]) * cfa[r["periode"]] / 1e9
            elif r["periode"] in avant:
                G[k][r["pays"]][2] += float(r["usd"]) * cfa[r["periode"]] / 1e9
    lignes, detail = [], []
    for (code, flux), Q in G.items():
        kt, val, val_avant = Q.get("MONDE", [0, 0, 0])
        if val < .5:  # moins de 500 millions de FCFA par an
            continue
        L = sorted(((p, *x) for p, x in Q.items() if p != "MONDE" and x[1] > 0), key=lambda x: -x[2])
        nommes = [x for x in L if x[0] in P]
        if not nommes:
            continue
        parts = [100 * x[2] / val for x in L]
        un = nommes[0]
        lignes.append({"code": code, "produit": noms[code][0], "filiere": noms[code][1], "sens": flux, "milliards": round(val, 1), "kt": round(kt, 1) if kt else None,
                       "variation": round(100 * (val / val_avant - 1), 1) if val_avant > .5 else None, "premier": P[un[0]], "part_premier": round(100 * un[2] / val, 1), "a_risque": round(un[2], 1),
                       "trois_premiers": round(sum(sorted(parts, reverse=True)[:3]), 1), "concentration": round(sum(p * p for p in parts) / 100, 1), "nb_pays": sum(p >= 1 for p in parts),
                       "debut": M[-12], "fin": M[-1]})
        for p, t, v, _ in L[:12]:
            if 100 * v / val >= .5:
                detail.append({"cle": code + "|" + p, "code": code, "produit": noms[code][0], "pays": P.get(p, "Pays non précisé"), "milliards": round(v, 2), "part": round(100 * v / val, 1),
                               "kt": round(t, 2) if t else None, "fcfa_kg": round(v * 1000 / t) if t > .01 else None})
    # évolution par année
    an, hist = defaultdict(dict), []
    for r in lire("masse_commerce_an.csv"):
        if r["code"] in noms and r["flux"] == noms[r["code"]][2]:
            an[r["code"], r["periode"]][r["pays"]] = float(r["usd"])
    for (code, a), Q in sorted(an.items()):
        t = Q.get("MONDE", 0)
        N = {p: v for p, v in Q.items() if p in P}
        if t > 1e6 and N:
            p = max(N, key=N.get)
            hist.append({"code": code, "annee": a, "premier": P[p], "part_premier": round(100 * N[p] / t, 1), "concentration": round(sum((100 * v / t) ** 2 for q, v in Q.items() if q != "MONDE") / 100, 1), "millions_usd": round(t / 1e6, 1)})
    return sorted(lignes, key=lambda r: -r["a_risque"]), detail, hist


# --- 2. port de Dakar : quatre semaines glissantes comparées aux mêmes semaines des années passées
def rythme_port():
    J = {}
    for r in lire("masse_port.csv"):
        if r["port"] == "Dakar":
            J[dt.date.fromisoformat(r["date"])] = r
    if not J:
        return [], []
    fin, S = max(J), {"Vrac sec (céréales, engrais, clinker)": ["import_vrac"], "Conteneurs": ["import_conteneurs"], "Citernes (carburants, gaz, huiles)": ["import_citernes"],
                      "Toutes les entrées": ["import_vrac", "import_conteneurs", "import_citernes", "import_divers", "import_vehicules"]}
    somme = lambda f, cols: sum(int(J[f - dt.timedelta(i)][c]) for i in range(28) for c in cols if f - dt.timedelta(i) in J) / 1000 if f - dt.timedelta(27) >= min(J) else None
    out, etat = [], []
    for nom, cols in S.items():
        cache = {}
        def s28(f):
            if f not in cache:
                cache[f] = somme(f, cols)
            return cache[f]
        for k in range(103, -1, -1):
            f = fin - dt.timedelta(7 * k)
            # mêmes semaines des cinq années d'avant, une semaine de part et d'autre
            passe = [x for a in range(1, 6) for e in (-7, 0, 7) for x in [s28(f - dt.timedelta(364 * a + e))] if x is not None]
            if len(passe) >= 6:
                out.append({"date": f.isoformat(), "serie": nom, "kt": round(s28(f), 1), "normal": round(median(passe), 1), "bas": round(min(passe), 1), "haut": round(max(passe), 1)})
        d = out[-1]
        etat.append({"serie": nom, "kt": d["kt"], "normal": d["normal"], "ecart": round(100 * (d["kt"] / d["normal"] - 1)), "etat": "Très bas" if d["kt"] < d["bas"] else "Très haut" if d["kt"] > d["haut"] else "Dans la fourchette",
                     "bas": d["bas"], "haut": d["haut"], "au": d["date"]})
    return out, etat


# --- 3. transmission : un cours mondial annonce-t-il un prix au Sénégal, et avec quelle avance ?
def ajuster(X, Y):
    n, mx, my = len(X), mean(X), mean(Y)
    sxx, syy = sum((x - mx) ** 2 for x in X), sum((y - my) ** 2 for y in Y)
    sxy = sum((x - mx) * (y - my) for x, y in zip(X, Y))
    return (0, 0) if not sxx or not syy else (sxy / math.sqrt(sxx * syy), sxy / sxx)


def decale(d, k):
    m = int(d[:4]) * 12 + int(d[5:7]) - 1 - k
    return "%04d-%02d" % (m // 12, m % 12 + 1)


def lien(cause, effet, avance_max=12):
    """Variations sur 12 mois. L'avance est choisie sur les deux premiers tiers de la période, puis vérifiée sur le dernier tiers, jamais vu."""
    g = lambda s: {d: 100 * (v / s[decale(d, 12)] - 1) for d, v in s.items() if s.get(decale(d, 12))}
    x, y = g(cause), g(effet)
    D = sorted(d for d in y if all(decale(d, k) in x for k in range(avance_max + 1)))
    if len(D) < 60:
        return None
    c = 2 * len(D) // 3
    app, ver = D[:c], D[c + 12:]  # douze mois d'écart : les variations annuelles se recouvrent
    paire = lambda L, k: ([x[decale(d, k)] for d in L], [y[d] for d in L])
    k = max(range(avance_max + 1), key=lambda k: ajuster(*paire(app, k))[0])
    r1, _ = ajuster(*paire(app, k))
    r2, _ = ajuster(*paire(ver, k)) if len(ver) >= 18 else (None, None)
    r, pente = ajuster(*paire(D, k))
    return {"avance_mois": k, "lien_appris": round(r1, 2), "lien_verifie": None if r2 is None else round(r2, 2), "effet_10": round(10 * pente, 1), "mois": len(D), "debut": D[0], "fin": D[-1],
            "verdict": "Pas assez de recul" if r2 is None else "Confirmé" if r1 >= .5 and r2 >= .5 else "Fragile" if r1 >= .3 and r2 >= .3 else "Non confirmé"}


def transmission(cours, S, cfa):
    local = defaultdict(dict)
    for r in lire("prix_marches_senegal.csv"):
        local[r["produit"]][r["date"]] = float(r["prix_median_fcfa_kg"])
    achat = defaultdict(dict)
    for r in lire("masse_commerce_mois.csv"):
        if r["pays"] == "MONDE" and float(r["kg"]) > 1e6:
            achat[r["code"]][r["periode"]] = float(r["usd"]) * cfa[r["periode"]] / float(r["kg"])
    prix, out = S.get("fmi.prix", {}), []
    for nom_c, col, nom_e, effet in (
            ("Riz brisé, cours mondial", "riz_brise_a1_usd_t", "Riz importé sur les marchés", local["Riz importé (brisé)"]), ("Maïs, cours mondial", "mais_usd_t", "Maïs importé sur les marchés", local["Maïs importé"]),
            ("Maïs, cours mondial", "mais_usd_t", "Mil sur les marchés", local["Mil"]),
            ("Riz brisé, cours mondial", "riz_brise_a1_usd_t", "Riz, prix payé en douane", achat["1006"]), ("Blé, cours mondial", "ble_hrw_usd_t", "Blé, prix payé en douane", achat["1001"]),
            ("Maïs, cours mondial", "mais_usd_t", "Maïs, prix payé en douane", achat["1005"]), ("Huile de palme, cours mondial", "huile_palme_usd_t", "Huile de palme, prix payé en douane", achat["1511"]),
            ("Sucre, cours mondial", "sucre_usd_kg", "Sucre, prix payé en douane", achat["1701"]), ("Pétrole, cours mondial", "brent_usd_baril", "Carburants, prix payé en douane", achat["2710"]),
            ("Urée, cours mondial", "uree_usd_t", "Engrais azotés, prix payé en douane", achat["3102"]),
            ("Pétrole, cours mondial", "brent_usd_baril", "Inflation du pays", prix), ("Blé, cours mondial", "ble_hrw_usd_t", "Inflation du pays", prix), ("Riz brisé, cours mondial", "riz_brise_a1_usd_t", "Inflation du pays", prix),
            ("Huile de palme, cours mondial", "huile_palme_usd_t", "Inflation du pays", prix)):
        L = lien(cours.get(col, {}), effet)
        if L:
            out.append({"cle": col + "|" + nom_e, "cause": nom_c, "effet": nom_e, **L})
    ordre = ["Confirmé", "Fragile", "Pas assez de recul", "Non confirmé"]
    return sorted(out, key=lambda r: (ordre.index(r["verdict"]), -r["lien_appris"]))


# --- 4. stocks et récoltes : combien de jours en réserve à la fin de la campagne
def stocks(S):
    out = []
    for c, nom in collecte.USDA.items():
        k = "usda.%s." % re.sub(r"\W+", "_", c.lower())
        g = lambda p, a: S.get(k + p, {}).get(a)
        for a in sorted(S.get(k + "conso", {}))[-16:]:
            conso = g("conso", a)
            if conso:
                out.append({"cle": c + a, "produit": nom, "campagne": "%s/%02d" % (a, (int(a) + 1) % 100), "production": g("production", a), "importations": g("import", a), "consommation": conso, "stock_fin": g("fin", a),
                            "jours": round(365 * (g("fin", a) or 0) / conso), "part_locale": round(100 * (g("production", a) or 0) / conso)})
    return out


# --- 5. comparaison avec onze pays d'Afrique
def voisins(S):
    out, P = [], pays()
    for code, (nom, unite) in collecte.MACRO.items():
        k = code.lower()
        V = {p: S.get("fmi.macro.%s.%s" % (k, p.lower()), {}) for p in collecte.VOISINS}
        sen = {a: v for a, v in V["SEN"].items() if int(a) < dt.date.today().year}
        if k not in SENS or not sen:
            continue
        a = max(sen)
        A = {p: v[a] for p, v in V.items() if a in v}
        ordre = sorted(A, key=lambda p: -SENS[k] * A[p])
        il_y_a = sen.get(str(int(a) - 5))
        out.append({"cle": code, "indicateur": nom, "unite": unite, "annee": a, "senegal": round(sen[a], 1), "cinq_ans_avant": None if il_y_a is None else round(il_y_a, 1), "mediane": round(median(v for p, v in A.items() if p != "SEN"), 1),
                    "place": ordre.index("SEN") + 1, "sur": len(A), "pire": P[ordre[0]], "meilleur": P[ordre[-1]]})
    return sorted(out, key=lambda r: r["place"])




def bibliotheque(S, cfa):
    F, L = {r["serie"]: r for r in lire("masse_series.csv")}, []
    M = defaultdict(dict)
    for r in lire("masse_commerce_mois.csv"):
        if r["pays"] == "MONDE" and r["code"] in collecte.PRODUITS:
            n, x = collecte.PRODUITS[r["code"]][0], "importations" if r["flux"] == "M" else "exportations"
            for s, nom, unite, v in (("kt", "%s, %s en tonnes" % (n, x), "milliers de tonnes", float(r["kg"]) / 1e6), ("usd", "%s, valeur des %s" % (n, x), "millions de dollars", float(r["usd"]) / 1e6)):
                if v:
                    k = "onu.%s.%s.%s" % (r["flux"].lower(), r["code"], s)
                    M[k][r["periode"]] = v
                    F[k] = {"source": "commerce", "theme": "Commerce par produit", "nom": nom, "unite": unite, "nature": "publié" if s == "usd" else "publié ou estimé par l’ONU"}
    for r in lire("masse_port.csv"):
        if r["port"] == "Dakar":
            for t, n in (("vrac", "vrac sec"), ("conteneurs", "conteneurs"), ("citernes", "citernes")):
                k = "port.dakar.import_" + t
                M[k][r["date"][:7]] = M[k].get(r["date"][:7], 0) + int(r["import_" + t]) / 1000
                F[k] = {"source": "port", "theme": "Port de Dakar", "nom": "Port de Dakar, entrées en " + n, "unite": "milliers de tonnes", "nature": "estimé par satellite"}
    # le dernier mois du port est incomplet
    fin = max((r["date"] for r in lire("masse_port.csv")), default="")
    for k in M:
        if k.startswith("port.") and (dt.date.fromisoformat(fin) + dt.timedelta(1)).day != 1:
            M[k].pop(fin[:7], None)
    for k, s in sorted({**S, **M}.items()):
        if k in F and len(s) >= 3:
            D = sorted(s)
            L.append({"serie": k, "nom": F[k]["nom"], "theme": F[k]["theme"], "source": LIENS[F[k]["source"]][0], "unite": F[k]["unite"], "nature": F[k]["nature"], "debut": D[0], "fin": D[-1], "points": len(D),
                      "valeurs": " ".join("%s:%s" % (d, collecte.court(s[d])) for d in D)})
    return L


def inventaire(L):
    lu, out = {r["source"]: r["lu"] for r in lire("masse_lectures.csv")}, []
    for s, (nom, url, quoi) in LIENS.items():
        n, dates = 0, set()
        for f in FICHIERS[s]:
            R = lire(f)
            col = [c for c in (R[0] if R else {}) if c not in ("serie", "date", "port", "periode", "flux", "code", "pays", "kg_estime")]
            n += len(R) * len(col)
            dates |= {r.get("date") or r.get("periode") for r in R}
        # les prévisions du FMI vont au-delà de l'année en cours
        passe = [d for d in dates if d <= dt.date.today().isoformat()]
        if n:
            out.append({"source": nom, "contenu": quoi, "valeurs": n, "series": sum(x["source"] == nom for x in L) or None, "debut": min(dates), "fin": max(passe), "lu": lu.get(s), "url": url})
    return out


def fragilites():
    """Mesures de douane utilisées par le score quand aucune part de fournisseur n'a été saisie à la main."""
    P, R = pays(), lire("masse_commerce_an.csv")
    if not R:
        return {}
    a = max(r["periode"] for r in R)
    T, sens = defaultdict(lambda: defaultdict(float)), {}
    for r in R:
        if r["periode"] == a and r["code"] in collecte.PRODUITS:
            n, f, x = collecte.PRODUITS[r["code"]]
            if f and x == r["flux"]:
                T[f][r["pays"]] += float(r["usd"])
                sens[f] = x
    out = {}
    for f, Q in T.items():
        N = {p: v for p, v in Q.items() if p in P}
        if Q["MONDE"] > 1e6 and N:
            p = max(N, key=N.get)
            out[f] = {"part": 100 * N[p] / Q["MONDE"], "pays": P[p], "annee": a, "flux": sens[f], "source": "Calcul sur les déclarations de douane, ONU Comtrade", "url": LIENS["commerce"][1]}
    return out


def main(cours, cfa):
    """cours : colonne → {date: prix en FCFA}. cfa : date → FCFA pour un dollar."""
    if not lire("masse_series.csv"):
        return {}
    S = longues()
    F, detail, hist = fournisseurs(cfa)
    port, etat_port = rythme_port()
    B = bibliotheque(S, cfa)
    return {"fournisseurs": F, "fournisseurs_pays": detail, "fournisseurs_ans": hist, "port_rythme": port, "port_etat": etat_port, "transmission": transmission(cours, S, cfa), "stocks": stocks(S),
            "voisins": voisins(S), "bibliotheque": B, "inventaire": inventaire(B)}
