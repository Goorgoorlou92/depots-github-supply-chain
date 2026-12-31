"""python collecte.py SOURCE…   télécharge les grandes bases officielles sur le Sénégal et les range dans donnees/
python collecte.py semaine    port, fmi, usda, climat
python collecte.py tout       les mêmes, plus commerce, banque et fao (environ dix minutes, Comtrade limite le débit)

Sources : port (FMI PortWatch), fmi (FMI), commerce (ONU Comtrade), banque (Banque mondiale), fao (FAOSTAT), usda (USDA PSD), climat (NASA POWER).
Règle : une base n'est remplacée que si la nouvelle lecture n'est ni plus courte ni plus ancienne. Sinon l'ancienne reste.
"""
import csv, datetime as dt, io, json, math, os, re, sys, time, urllib.error, urllib.request, xml.etree.ElementTree as ET, zipfile

ICI = os.path.dirname(os.path.abspath(__file__))
DON = os.path.join(ICI, "donnees")
AUJ = dt.date.today()
ISO, M49 = "SEN", 686
VOISINS = ["SEN", "BEN", "BFA", "CIV", "CMR", "GHA", "GIN", "MAR", "MLI", "NER", "NGA", "TGO"]

# code douanier SH à 4 chiffres : nom, filière du catalogue, sens du risque
PRODUITS = {
    "1006": ("Riz", "riz", "M"), "1001": ("Blé", "ble", "M"), "1005": ("Maïs", "mais", "M"), "1008": ("Mil et autres petites céréales", "mil", "M"),
    "1507": ("Huile de soja", "huile", "M"), "1511": ("Huile de palme", "huile", "M"), "1512": ("Huile de tournesol", "huile", "M"),
    "1701": ("Sucre", "sucre", "M"), "0703": ("Oignons et ail", "oignon", "M"), "0701": ("Pommes de terre", "pomme_de_terre", "M"),
    "0402": ("Lait en poudre et concentré", "lait", "M"), "0202": ("Viande de bœuf congelée", "boeuf", "M"), "2002": ("Concentré de tomate", "", "M"), "2106": ("Préparations alimentaires", "", "M"),
    "3102": ("Engrais azotés", "engrais", "M"), "3104": ("Engrais potassiques", "engrais", "M"), "3105": ("Engrais composés", "engrais", "M"), "3808": ("Pesticides", "engrais", "M"),
    "3004": ("Médicaments", "medicaments", "M"), "3002": ("Vaccins et sérums", "medicaments", "M"),
    "2523": ("Ciment et clinker", "ciment", "M"), "7207": ("Demi-produits en acier", "fer", "M"), "7208": ("Tôles d’acier", "fer", "M"), "7213": ("Fil machine", "fer", "M"), "7214": ("Barres d’acier", "fer", "M"),
    "2701": ("Charbon", "electricite", "M"), "2709": ("Pétrole brut", "petrole_brut", "X"), "2710": ("Carburants et produits raffinés", "carburant", "M"), "2711": ("Gaz de pétrole et gaz naturel", "butane", "M"),
    "8502": ("Groupes électrogènes", "electricite", "M"), "8504": ("Transformateurs électriques", "electricite", "M"), "8541": ("Panneaux solaires et semi-conducteurs", "electricite", "M"),
    "8704": ("Camions", "", "M"), "4011": ("Pneus", "", "M"),
    "7108": ("Or", "or", "X"), "2809": ("Acide phosphorique", "phosphates", "X"), "2510": ("Phosphates", "phosphates", "X"), "0303": ("Poisson congelé", "peche", "X"), "0302": ("Poisson frais", "peche", "X"),
    "0307": ("Poulpe, seiche et coquillages", "peche", "X"), "1202": ("Arachides", "arachide", "X"), "1508": ("Huile d’arachide", "arachide", "X"), "5201": ("Coton", "coton", "X"), "2615": ("Zircon", "zircon", "X"), "2614": ("Titane", "zircon", "X"),
}
REGIONS = {"Dakar": (14.72, -17.47), "Diourbel": (14.65, -16.23), "Fatick": (14.34, -16.41), "Kaffrine": (14.11, -15.55), "Kaolack": (14.15, -16.07), "Kédougou": (12.56, -12.18), "Kolda": (12.89, -14.94),
           "Louga": (15.61, -16.23), "Matam": (15.66, -13.26), "Saint-Louis": (16.02, -16.49), "Sédhiou": (12.71, -15.56), "Tambacounda": (13.77, -13.67), "Thiès": (14.79, -16.93), "Ziguinchor": (12.58, -16.27)}


def lire(nom):
    try:
        with open(os.path.join(DON, nom), encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))
    except OSError:
        return []


def prendre(url, essais=4, delai=90):
    for k in range(essais):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "AlerteSenegal"}), timeout=delai) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code != 429 and e.code < 500 or k == essais - 1:
                raise
            attente = re.search(rb"(\d+) seconds", e.read() or b"")
            time.sleep(int(attente[1]) + 1 if attente else 5 * 2 ** k)
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if k == essais - 1:
                raise
            time.sleep(3 * 2 ** k)


def court(v):
    """Six chiffres significatifs suffisent et divisent la taille des fichiers par deux."""
    v = float(v)
    if not math.isfinite(v):
        raise ValueError("valeur illisible")
    t = "%.6g" % v
    return str(int(float(t))) if float(t).is_integer() and abs(v) < 1e18 else (repr(float(t)) if "e" in t else t)


def ranger(nom, champs, lignes, cle_date, cles, controle=True):
    """Écrit le fichier seulement s'il est complet, sans doublon, et au moins aussi long et récent que l'ancien."""
    ancien = lire(nom)
    vus = {tuple(r[c] for c in cles) for r in lignes}
    if not lignes or len(vus) != len(lignes):
        raise ValueError("%s : vide ou avec des doublons (%d lignes, %d différentes)" % (nom, len(lignes), len(vus)))
    if controle and ancien and (len(lignes) < .97 * len(ancien) or max(r[cle_date] for r in lignes) < max(r[cle_date] for r in ancien)):
        raise ValueError("%s : la nouvelle lecture est plus pauvre que l'ancienne (%d lignes contre %d), refusée" % (nom, len(lignes), len(ancien)))
    p = os.path.join(DON, nom)
    with open(p + ".tmp", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, champs, lineterminator="\n")
        w.writeheader()
        w.writerows(sorted(lignes, key=lambda r: tuple(r[c] for c in cles)))
    os.replace(p + ".tmp", p)
    return len(lignes)


def series(source, nom_fichier, L, fiches):
    """L : (série, date, valeur). fiches : série → (thème, nom, unité, nature)."""
    n = ranger(nom_fichier, ["serie", "date", "valeur"], [{"serie": s, "date": d, "valeur": court(v)} for s, d, v in L], "date", ["serie", "date"])
    autres = [r for r in lire("masse_series.csv") if r["source"] != source]
    neuves = [{"serie": s, "source": source, "theme": f[0], "nom": f[1], "unite": f[2], "nature": f[3]} for s, f in fiches.items()]
    with open(os.path.join(DON, "masse_series.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, ["serie", "source", "theme", "nom", "unite", "nature"], lineterminator="\n")
        w.writeheader()
        w.writerows(sorted(autres + neuves, key=lambda r: r["serie"]))
    return n


# --- FMI PortWatch : escales et tonnages par jour, estimés à partir des positions des navires
PORT = "https://services9.arcgis.com/weJ1QsnbMYJlCHdG/arcgis/rest/services/Daily_Ports_Data/FeatureServer/0/query?where=ISO3='SEN'"
TYPES = {"container": "conteneurs", "dry_bulk": "vrac", "general_cargo": "divers", "roro": "vehicules", "tanker": "citernes"}


def port():
    attendu = json.loads(prendre(PORT + "&returnCountOnly=true&f=json"))["count"]
    A, saut = {}, 0
    while True:
        d = json.loads(prendre(PORT + "&outFields=*&orderByFields=ObjectId&resultOffset=%d&resultRecordCount=1000&f=json" % saut))
        F = [x["attributes"] for x in d["features"]]
        A.update({x["ObjectId"]: x for x in F})
        saut += len(F)
        if not F or not d.get("exceededTransferLimit"):
            break
    if len(A) != attendu:
        raise ValueError("PortWatch : %d lignes lues sur %d" % (len(A), attendu))
    champs = ["date", "port"] + [p + "_" + t for p in ("escales", "import", "export") for t in TYPES.values()]
    noms = {"port272": "Dakar", "fso159": "Terminal pétrolier 1", "fso160": "Terminal pétrolier 2"}
    L = [{"date": x["date"][:10], "port": noms.get(x["portid"], x["portname"]), **{f + "_" + t: x[a + "_" + k] or 0 for a, f in (("portcalls", "escales"), ("import", "import"), ("export", "export")) for k, t in TYPES.items()}} for x in A.values()]
    # en mer, on ne garde que les jours où un navire est passé
    L = [r for r in L if r["port"] == "Dakar" or any(r[c] for c in champs[2:])]
    return ranger("masse_port.csv", champs, L, "date", ["port", "date"])


# --- FMI : prix, commerce par pays, banque centrale, perspectives
FMI = "https://api.imf.org/external/sdmx/2.1/data/"
MONNAIE = {"S121_N_NFRA_CBS": "Avoirs extérieurs nets de la banque centrale", "S121_N_NCO_S1311MIXED_CBS": "Crédit net de la banque centrale à l’État", "S121_A_ACO_ODCORP_CBS": "Prêts de la banque centrale aux banques",
           "S121_L_MB_CBS": "Base monétaire", "S121_L_CIC_IMB_CBS": "Billets et pièces en circulation"}
MACRO = {"PCPIPCH": ("Inflation moyenne", "% par an"), "NGDP_RPCH": ("Croissance", "% par an"), "GGXWDG_NGDP": ("Dette publique", "% du PIB"), "GGXCNL_NGDP": ("Solde budgétaire", "% du PIB"), "GGXONLB_NGDP": ("Solde budgétaire hors intérêts", "% du PIB"),
         "BCA_NGDPD": ("Solde extérieur courant", "% du PIB"), "GGR_NGDP": ("Recettes publiques", "% du PIB"), "GGX_NGDP": ("Dépenses publiques", "% du PIB"), "NID_NGDP": ("Investissement", "% du PIB"), "NGSD_NGDP": ("Épargne nationale", "% du PIB"),
         "NGDPDPC": ("Production par habitant", "dollars"), "NGDPD": ("Production totale (PIB)", "milliards de dollars"), "TM_RPCH": ("Volume des importations", "% par an"), "TX_RPCH": ("Volume des exportations", "% par an"), "LP": ("Population", "millions")}


PAYS = {"RUS": "Russie", "CHN": "Chine", "HKG": "Hong Kong", "KOR": "Corée du Sud", "PRK": "Corée du Nord", "COD": "République démocratique du Congo", "COG": "Congo", "CZE": "Tchéquie", "SVK": "Slovaquie", "GBR": "Royaume-Uni", "TWN": "Taïwan", "MKD": "Macédoine du Nord"}


def sdmx(chemin):
    for e in ET.fromstring(prendre(FMI + chemin)).iter():
        if e.tag.endswith("}Series") or e.tag == "Series":
            yield e.attrib, [(o.get("TIME_PERIOD").replace("-M", "-"), float(o.get("OBS_VALUE"))) for o in e if o.tag.split("}")[-1] == "Obs" and o.get("OBS_VALUE") not in (None, "", "NaN")]


def fmi():
    t = prendre("https://api.imf.org/external/sdmx/2.1/codelist/IMF/CL_COUNTRY")
    pays = {}
    for e in ET.fromstring(t).iter():
        if e.tag.endswith("}Code"):
            n = {c.get("{http://www.w3.org/XML/1998/namespace}lang"): c.text for c in e if c.tag.endswith("}Name")}
            if re.fullmatch(r"[A-Z]{3}", e.get("id")):
                nom = re.sub(r"\s+", " ", n.get("fr") or n.get("en")).strip()
                pays[e.get("id")] = PAYS.get(e.get("id")) or (nom if "Congo" in nom or "Corée" in nom else nom.split(",")[0])
    ranger("masse_pays.csv", ["iso", "nom"], [{"iso": k, "nom": v} for k, v in pays.items()], "iso", ["iso"])
    L, F = [], {}
    for a, o in sdmx("IMF.STA,CPI/SEN....M?startPeriod=2000"):
        if a.get("COICOP_1999") == "_T" and a.get("TYPE_OF_TRANSFORMATION") == "IX" and a.get("INDEX_TYPE") == "CPI" and o:
            L += [("fmi.prix", d, v) for d, v in o]
            F["fmi.prix"] = ("Prix", "Indice des prix à la consommation", "indice", "publié")
    for a, o in sdmx("IMF.STA,MFS_CBS/SEN...M?startPeriod=2000"):
        if a["INDICATOR"] in MONNAIE and a.get("TYPE_OF_TRANSFORMATION") == "XDC" and o:
            s = "fmi.monnaie." + a["INDICATOR"].lower()
            L += [(s, d, v / 1e9) for d, v in o]
            F[s] = ("Monnaie et budget", MONNAIE[a["INDICATOR"]], "milliards de FCFA", "publié")
    for a, o in sdmx("IMF.STA,IMTS/SEN...M?startPeriod=2019"):
        c, sens = a["COUNTERPART_COUNTRY"], {"MG_CIF_USD": "Importations", "XG_FOB_USD": "Exportations"}.get(a["INDICATOR"])
        if sens and (c == "G001" or c in pays) and sum(v for _, v in o) > 5e6:
            s = "fmi.commerce.%s.%s" % ("m" if sens[0] == "I" else "x", c.lower())
            L += [(s, d, v / 1e6) for d, v in o]
            F[s] = ("Commerce par pays", sens + (" totales" if c == "G001" else (", " + pays[c])), "millions de dollars", "publié")
    for a, o in sdmx("IMF.RES,WEO/%s..A?startPeriod=2000" % "+".join(VOISINS)):
        if a["INDICATOR"] in MACRO and o:
            (nom, unite), c = MACRO[a["INDICATOR"]], a["COUNTRY"]
            s = "fmi.macro.%s.%s" % (a["INDICATOR"].lower(), c.lower())
            div = 10 ** int(a.get("SCALE", 0)) if unite.startswith("mil") else 1
            L += [(s, d, v / div) for d, v in o]
            F[s] = ("Économie", nom + ", " + pays[c], unite, "publié, prévisions après %d" % (AUJ.year - 1))
    if not {"fmi.prix", "fmi.monnaie.s121_n_nfra_cbs", "fmi.commerce.m.g001", "fmi.macro.ggxwdg_ngdp.sen"} <= set(F):
        raise ValueError("FMI : une série essentielle manque")
    return series("fmi", "masse_fmi.csv", L, F)


# --- ONU Comtrade : importations et exportations par produit et par pays
COM = "https://comtradeapi.un.org/public/v1/"


def comtrade(freq, periode, codes, flux):
    """L'accès public renvoie 500 lignes au plus : on coupe la demande en deux tant que la réponse est pleine."""
    time.sleep(1.5)
    d = json.loads(prendre(COM + "preview/C/%s/HS?reporterCode=%d&period=%s&cmdCode=%s&flowCode=%s&motCode=0&customsCode=C00&partner2Code=0&includeDesc=true" % (freq, M49, periode, ",".join(codes), flux)))["data"]
    if len(d) >= 500:
        if len(codes) == 1:
            raise ValueError("Comtrade : réponse coupée pour " + codes[0])
        m = len(codes) // 2
        return comtrade(freq, periode, codes[:m], flux) + comtrade(freq, periode, codes[m:], flux)
    return d


def commerce(depuis_an=2012, depuis_mois=2019):
    champs = ["periode", "flux", "code", "pays", "kg", "usd", "kg_estime"]
    total = 0
    for freq, nom, debut in (("A", "masse_commerce_an.csv", depuis_an), ("M", "masse_commerce_mois.csv", depuis_mois)):
        dispo = sorted({(str(x["period"]), x["lastReleased"][:10]) for x in json.loads(prendre(COM + "getDA/C/%s/HS?reporterCode=%d" % (freq, M49)))["data"] if int(str(x["period"])[:4]) >= debut})
        fait = {r["periode"]: r["publie"] for r in lire("masse_commerce_suivi.csv")}
        G = {}
        for r in lire(nom):
            G.setdefault(r["periode"], []).append(r)
        for p, publie in reversed(dispo):  # le plus récent d'abord
            joli = p if freq == "A" else p[:4] + "-" + p[4:]
            if fait.get(joli) == publie and joli in G:
                continue
            R = []
            for flux in "MX":
                codes, pas = [c for c, v in PRODUITS.items() if v[2] == flux] + ["TOTAL"], 14 if freq == "A" else 20
                for k in range(0, len(codes), pas):
                    R += comtrade(freq, p, codes[k:k + pas], flux)
            G[joli] = [{"periode": joli, "flux": r["flowCode"], "code": r["cmdCode"], "pays": "MONDE" if r["partnerCode"] == 0 else r["partnerISO"] or "?%s" % r["partnerCode"],
                        "kg": court(r["netWgt"] or 0), "usd": court(r["primaryValue"] or 0), "kg_estime": int(bool(r["isNetWgtEstimated"]))} for r in R]
            fait[joli] = publie
            print(" ", joli, len(R), "lignes", flush=True)
            # on range après chaque période : une coupure ne fait rien perdre
            total = ranger(nom, champs, [r for L in G.values() for r in L], "periode", champs[:4])
            ranger("masse_commerce_suivi.csv", ["periode", "publie"], [{"periode": a, "publie": b} for a, b in fait.items()], "periode", ["periode"])
    return total


# --- Banque mondiale : tous les indicateurs du pays
def banque():
    noms = {x["id"]: x["name"] for x in json.loads(prendre("https://api.worldbank.org/v2/fr/indicator?source=2&format=json&per_page=2000"))[1]}
    Z = zipfile.ZipFile(io.BytesIO(prendre("https://api.worldbank.org/v2/fr/country/%s?downloadformat=csv" % ISO)))
    n = next(x for x in Z.namelist() if x.startswith("API_"))
    t = Z.read(n).decode("utf-8-sig").splitlines()
    k = next(i for i, l in enumerate(t) if "Indicator Code" in l)
    L, F = [], {}
    for r in csv.DictReader(t[k:]):
        V = [(a, r[a]) for a in r if a and re.fullmatch(r"\d{4}", a) and int(a) >= 1990 and r[a] not in ("", None)]
        if len(V) >= 3:
            s = "bm." + r["Indicator Code"].lower()
            F[s] = ("Indicateurs du pays", re.sub(r"\s+", " ", noms.get(r["Indicator Code"]) or r["Indicator Name"]).strip(), "voir le nom", "publié")
            L += [(s, a, v) for a, v in V]
    return series("banque", "masse_banque.csv", L, F)


# --- FAO : bilans alimentaires, sécurité alimentaire, prix payés aux producteurs
FAO = "https://bulks-faostat.fao.org/production/"
BILAN = {"Production": "Production", "Import quantity": "Importations", "Export quantity": "Exportations", "Stock Variation": "Variation de stock", "Domestic supply quantity": "Quantité disponible", "Food": "Consommation humaine",
         "Losses": "Pertes", "Food supply (kcal/capita/day)": "Calories par personne et par jour", "Import dependency ratio": "Part importée"}


NOMS_FAO = {"2511": "Blé", "2513": "Orge", "2514": "Maïs", "2515": "Seigle", "2516": "Avoine", "2517": "Mil",
             "2518": "Sorgho", "2520": "Autres céréales", "2531": "Pommes de terre", "2532": "Manioc", "2533": "Patates douces", "2534": "Autres racines",
             "2535": "Ignames", "2536": "Canne à sucre", "2537": "Betterave à sucre", "2541": "Sucre non raffiné", "2542": "Sucre", "2543": "Autres édulcorants",
             "2546": "Haricots secs", "2547": "Pois secs", "2549": "Autres légumes secs", "2551": "Noix", "2552": "Arachides", "2555": "Soja",
             "2557": "Tournesol (graines)", "2558": "Colza et moutarde (graines)", "2559": "Coton (graines)", "2560": "Noix de coco", "2561": "Sésame (graines)", "2562": "Palmistes",
             "2563": "Olives", "2570": "Autres oléagineux", "2571": "Huile de soja", "2572": "Huile d’arachide", "2573": "Huile de tournesol", "2574": "Huile de colza",
             "2575": "Huile de coton", "2576": "Huile de palmiste", "2577": "Huile de palme", "2578": "Huile de coco", "2579": "Huile de sésame", "2580": "Huile d’olive",
             "2581": "Huile de son de riz", "2582": "Huile de maïs", "2586": "Autres huiles", "2601": "Tomates", "2602": "Oignons", "2605": "Autres légumes",
             "2611": "Oranges et mandarines", "2612": "Citrons", "2613": "Pamplemousses", "2614": "Autres agrumes", "2615": "Bananes", "2616": "Plantains",
             "2617": "Pommes", "2618": "Ananas", "2619": "Dattes", "2620": "Raisins", "2625": "Autres fruits", "2630": "Café",
             "2633": "Cacao", "2635": "Thé", "2640": "Poivre", "2641": "Piment", "2642": "Girofle", "2645": "Autres épices",
             "2655": "Vin", "2656": "Bière", "2657": "Boissons fermentées", "2658": "Boissons alcoolisées", "2659": "Alcool non alimentaire", "2680": "Aliments pour bébés",
             "2731": "Viande de bœuf", "2732": "Viande de mouton et de chèvre", "2733": "Viande de porc", "2734": "Volaille", "2735": "Autres viandes", "2736": "Abats",
             "2737": "Graisses animales", "2740": "Beurre", "2743": "Crème", "2744": "Œufs", "2745": "Miel", "2761": "Poissons d’eau douce",
             "2762": "Poissons de fond", "2763": "Sardinelles et autres pélagiques", "2764": "Autres poissons de mer", "2765": "Crustacés", "2766": "Poulpes, seiches et calmars", "2767": "Autres mollusques",
             "2769": "Autres animaux aquatiques", "2775": "Plantes aquatiques", "2781": "Huile de poisson", "2782": "Huile de foie de poisson", "2807": "Riz", "2848": "Lait (sans le beurre)",
             "2899": "Divers", "2901": "Tous les aliments", "2903": "Aliments végétaux", "2905": "Ensemble des céréales", "2907": "Ensemble des racines", "2908": "Ensemble des cultures à sucre",
             "2909": "Ensemble des sucres", "2911": "Ensemble des légumes secs", "2912": "Ensemble des noix", "2913": "Ensemble des oléagineux", "2914": "Ensemble des huiles végétales", "2918": "Ensemble des légumes",
             "2919": "Ensemble des fruits", "2922": "Café, thé et cacao", "2923": "Ensemble des épices", "2924": "Ensemble des alcools", "2928": "Ensemble divers", "2941": "Aliments d’origine animale",
             "2943": "Ensemble des viandes", "2945": "Ensemble des abats", "2946": "Ensemble des graisses animales", "2948": "Ensemble du lait", "2949": "Ensemble des œufs", "2960": "Ensemble des poissons et fruits de mer",
             "2961": "Autres produits de la mer", "1013": "Viande de mouton", "1020": "Lait de chèvre", "1033": "Viande de chèvre", "1056": "Viande de porc", "1062": "Œufs de poule",
             "108": "Autres céréales", "1095": "Viande de poulet", "1121": "Viande de cheval", "1123": "Viande d’âne", "1138": "Viande de chameau", "116": "Pommes de terre",
             "1182": "Miel", "122": "Patates douces", "125": "Manioc", "149": "Autres racines", "156": "Canne à sucre", "195": "Niébé",
             "211": "Autres légumes secs", "217": "Noix de cajou", "242": "Arachides en coque", "257": "Huile de palme", "27": "Riz paddy", "328": "Coton graine",
             "329": "Graines de coton", "339": "Autres graines oléagineuses", "358": "Choux", "388": "Tomates", "403": "Oignons", "463": "Autres légumes",
             "486": "Bananes", "490": "Oranges", "56": "Maïs", "567": "Pastèques", "571": "Mangues", "603": "Autres fruits tropicaux",
             "723": "Autres épices", "767": "Coton fibre", "79": "Mil", "826": "Tabac", "83": "Sorgho", "882": "Lait de vache",
             "94": "Fonio", "945": "Viande de bœuf", "982": "Lait de brebis", "210011": "Personnes sous-alimentées", "210041": "Part de la population sous-alimentée", "210071": "Personnes en insécurité alimentaire grave",
             "210071F": "Femmes en insécurité alimentaire grave", "210071M": "Hommes en insécurité alimentaire grave", "210081": "Personnes en insécurité alimentaire modérée ou grave", "210081F": "Femmes en insécurité alimentaire modérée ou grave", "210081M": "Hommes en insécurité alimentaire modérée ou grave", "210091": "Part de la population en insécurité alimentaire modérée ou grave",
             "210091F": "Part des femmes en insécurité alimentaire modérée ou grave", "210091M": "Part des hommes en insécurité alimentaire modérée ou grave", "21010": "Énergie alimentaire disponible par rapport aux besoins", "21012": "Part de l’énergie tirée des céréales et des racines", "21013": "Protéines disponibles par personne", "21014": "Protéines animales disponibles par personne",
             "21016": "Densité du réseau ferré", "21025": "Part des enfants de moins de 5 ans en retard de croissance", "210250": "Enfants de moins de 5 ans en retard de croissance", "21026": "Part des enfants de moins de 5 ans trop maigres", "210260": "Enfants de moins de 5 ans trop maigres", "21031": "Variabilité de l’offre alimentaire par personne",
             "21033": "Importations alimentaires rapportées aux exportations", "21034": "Part des terres arables équipées pour l’irrigation", "21035": "Dépendance aux importations de céréales", "210401": "Part de la population en insécurité alimentaire grave", "210401F": "Part des femmes en insécurité alimentaire grave", "210401M": "Part des hommes en insécurité alimentaire grave",
             "21041": "Part des enfants de moins de 5 ans en surpoids", "210410": "Enfants de moins de 5 ans en surpoids", "21042": "Part des adultes obèses", "210420": "Adultes obèses", "21043": "Part des femmes de 15 à 49 ans anémiées", "210430": "Femmes de 15 à 49 ans anémiées",
             "21044": "Part des bébés nourris seulement au sein jusqu’à 5 mois", "21045": "Part de la population avec une eau potable sûre", "21046": "Part de la population avec un assainissement sûr", "21047": "Part de la population avec au moins un accès de base à l’eau", "21048": "Part de la population avec au moins un assainissement de base", "21049": "Part des bébés de faible poids",
             "210490": "Nouveau-nés de faible poids", "21056": "Besoin minimal en énergie", "21057": "Besoin moyen en énergie", "21058": "Inégalité de la consommation d’énergie (coefficient de variation)", "21059": "Pertes d’énergie dans le commerce de détail", "21061": "Lipides disponibles par personne",
             "22000": "Énergie alimentaire disponible (moyenne de 3 ans)", "220001": "Énergie alimentaire disponible", "22013": "Production par habitant, en parité de pouvoir d’achat"}
UNITES_FAO = {"1000 t": "milliers de tonnes", "million No": "millions", "kcal/cap/d": "kcal par personne et par jour", "g/cap/d": "grammes par personne et par jour", "Int$/cap": "dollars internationaux", "No": "", "km": "km pour 100 km²"}


def fao():
    def lignes(nom):
        Z = zipfile.ZipFile(io.BytesIO(prendre(FAO + nom, delai=240)))
        with Z.open(next(n for n in Z.namelist() if "All_Data" in n)) as f:
            for r in csv.DictReader(io.TextIOWrapper(f, "utf-8", "replace")):
                if r["Area Code (M49)"].strip("'") == str(M49) and r["Value"] not in ("", None):
                    yield r
    L, F = {}, {}
    nom = lambda r: NOMS_FAO.get(r["Item Code"], r["Item"])
    nature = lambda r: {"A": "publié", "X": "publié"}.get(r["Flag"], "estimé par la FAO")
    for r in lignes("FoodBalanceSheets_E_All_Data_(Normalized).zip"):
        if r["Element"] in BILAN:
            s = "fao.bilan.%s.%s" % (r["Item Code"], r["Element Code"])
            L[s, r["Year"]] = r["Value"]
            F[s] = ("Bilan alimentaire", nom(r) + ", " + BILAN[r["Element"]].lower(), UNITES_FAO.get(r["Unit"], r["Unit"]), nature(r))
    for r in lignes("Food_Security_Data_E_All_Data_(Normalized).zip"):
        if r["Element"] == "Value":
            try:
                float(r["Value"])
            except ValueError:  # « <2.5 »
                continue
            s = "fao.securite." + r["Item Code"]
            L[s, r["Year"][-4:]] = r["Value"]
            F[s] = ("Sécurité alimentaire", nom(r) + (", moyenne de 3 ans" if "3-year" in r["Item"] and "3 ans" not in nom(r) else ""), UNITES_FAO.get(r["Unit"], r["Unit"]), nature(r))
    for r in lignes("Prices_E_All_Data_(Normalized).zip"):
        if r["Element"] == "Producer Price (LCU/tonne)" and r["Months"] == "Annual value":
            s = "fao.producteur." + r["Item Code"]
            L[s, r["Year"]] = r["Value"]
            F[s] = ("Prix aux producteurs", nom(r) + ", prix payé au producteur", "FCFA par tonne", nature(r))
    return series("fao", "masse_fao.csv", [(s, d, v) for (s, d), v in L.items()], F)


# --- USDA : production, importations, consommation et stocks par campagne, prévision de l'année comprise
USDA = {"Rice, Milled": "Riz", "Wheat": "Blé", "Corn": "Maïs", "Millet": "Mil", "Sorghum": "Sorgho", "Oilseed, Peanut": "Arachide", "Oil, Peanut": "Huile d’arachide", "Oil, Palm": "Huile de palme", "Oil, Soybean": "Huile de soja"}
POSTES = {"Beginning Stocks": ("debut", "stock de début"), "Production": ("production", "production"), "Imports": ("import", "importations"), "Domestic Consumption": ("conso", "consommation"),
          "Exports": ("export", "exportations"), "Ending Stocks": ("fin", "stock de fin"), "Area Harvested": ("surface", "surface récoltée"), "Yield": ("rendement", "rendement")}


def usda():
    L, F = [], {}
    for g in ("grains_pulses", "oilseeds"):
        Z = zipfile.ZipFile(io.BytesIO(prendre("https://apps.fas.usda.gov/psdonline/downloads/psd_%s_csv.zip" % g)))
        with Z.open(Z.namelist()[0]) as f:
            for r in csv.DictReader(io.TextIOWrapper(f, "utf-8-sig")):
                if r["Country_Name"] == "Senegal" and r["Commodity_Description"] in USDA and r["Attribute_Description"] in POSTES and int(r["Market_Year"]) >= 1990:
                    c, (k, nom) = r["Commodity_Description"], POSTES[r["Attribute_Description"]]
                    s = "usda.%s.%s" % (re.sub(r"\W+", "_", c.lower()), k)
                    L.append((s, r["Market_Year"], r["Value"]))
                    F[s] = ("Stocks et campagnes", USDA[c] + ", " + nom, {"surface": "milliers d’hectares", "rendement": "tonnes par hectare"}.get(k, "milliers de tonnes"), "estimé par l’USDA")
    return series("usda", "masse_usda.csv", L, F)


# --- NASA : chaleur par région et par mois
def climat():
    L, F = [], {}
    for region, (la, lo) in REGIONS.items():
        P = json.loads(prendre("https://power.larc.nasa.gov/api/temporal/monthly/point?parameters=T2M_MAX&community=AG&longitude=%s&latitude=%s&start=1991&end=%d&format=JSON" % (lo, la, AUJ.year)))["properties"]["parameter"]
        for k, code, nom, unite in (("T2M_MAX", "chaleur", "température la plus haute", "°C"),):  # pluie écartée : 1 057 mm à Matam en juin 2025, impossible
            s = "nasa.%s.%s" % (code, region.lower())
            F[s] = ("Climat", region + ", " + nom, unite, "estimé par la NASA")
            for m, v in P[k].items():
                if m[4:] != "13" and v > -900 and m < AUJ.strftime("%Y%m"):
                    jours = (dt.date(int(m[:4]) + (m[4:] == "12"), int(m[4:]) % 12 + 1, 1) - dt.date(int(m[:4]), int(m[4:]), 1)).days
                    L.append((s, m[:4] + "-" + m[4:], v * jours if code == "pluie" else v))
    return series("climat", "masse_climat.csv", L, F)


SOURCES = {"port": port, "fmi": fmi, "usda": usda, "climat": climat, "commerce": commerce, "banque": banque, "fao": fao}


def main(noms):
    if noms == ["tout"]:
        noms = list(SOURCES)
    elif noms == ["semaine"]:
        noms = ["port", "fmi", "usda", "climat"]
    if not noms or any(n not in SOURCES for n in noms):
        sys.exit(__doc__)
    rate = 0
    for n in noms:
        t = time.time()
        try:
            print("%s : %d lignes, %.0f s" % (n, SOURCES[n](), time.time() - t), flush=True)
            suivi = [r for r in lire("masse_lectures.csv") if r["source"] != n] + [{"source": n, "lu": AUJ.isoformat()}]
            with open(os.path.join(DON, "masse_lectures.csv"), "w", encoding="utf-8", newline="") as f:
                w = csv.DictWriter(f, ["source", "lu"], lineterminator="\n")
                w.writeheader()
                w.writerows(sorted(suivi, key=lambda r: r["source"]))
        except Exception as e:  # une source en panne ne bloque pas les autres, l'ancienne base reste
            rate += 1
            print("%s : échec, ancienne base gardée (%s : %s)" % (n, type(e).__name__, str(e)[:200]), flush=True)
    return rate


if __name__ == "__main__":
    sys.exit(1 if main(sys.argv[1:]) else 0)
