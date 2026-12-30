"""Mises à jour : aucune donnée n'entre sans passer les contrôles.

python maj.py hebdo                       baril et change, jour par jour (téléchargés)
python maj.py mensuel CLASSEUR.xlsx       cours mondiaux de la Banque mondiale (Pink Sheet)
python maj.py classeur                    la même chose, en téléchargeant le classeur
python maj.py ansd PAGE.md URL            tableau des prix par ville de l'ANSD (texte du PDF)
python maj.py lot LOT.json                chiffres, commerce et événements relevés à la main
python maj.py veille riz,carburant        note que ces filières ont été vérifiées aujourd'hui

Règle d'entrée. Une donnée est acceptée si :
  1. elle a une source en https et une date ni future, ni plus ancienne que celle déjà connue ;
  2. sa valeur est plausible par rapport à la précédente, ou confirmée par un deuxième site ;
  3. elle apporte quelque chose : plus récente, ou élément qui manquait ;
  4. après son ajout, les contrôles du moteur passent et la qualité ne baisse pas.
Tout est noté dans donnees/journal.csv, y compris les refus. « Rien de neuf » n'est pas une donnée : ce n'est pas noté.
"""
import csv, datetime as dt, io, json, os, re, shutil, subprocess, sys, tempfile, urllib.request, zipfile
from urllib.parse import urlparse
import xml.etree.ElementTree as ET

ICI = os.path.dirname(os.path.abspath(__file__))
DON = os.path.join(ICI, "donnees")
JOUR = dt.date.today().isoformat()
BRUT = "https://raw.githubusercontent.com/datasets/"
PINK = "https://thedocs.worldbank.org/en/doc/74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/related/CMO-Historical-Data-Monthly.xlsx"
COLONNES = {  # colonne du moteur : intitulé exact du classeur (sans les **)
    "brent_usd_baril": "Crude oil, Brent", "riz_thai5_usd_t": "Rice, Thai 5%", "riz_vn5_usd_t": "Rice, Viet Namese 5%",
    "riz_brise_a1_usd_t": "Rice, Thai A.1", "ble_hrw_usd_t": "Wheat, US HRW", "uree_usd_t": "Urea",
    "huile_palme_usd_t": "Palm oil", "charbon_af_sud_usd_t": "Coal, South African", "gaz_europe_usd_mmbtu": "Natural gas, Europe",
    "mais_usd_t": "Maize", "sucre_usd_kg": "Sugar, world", "coton_usd_kg": "Cotton, A Index", "huile_arachide_usd_t": "Groundnut oil",
    "dap_usd_t": "DAP", "or_usd_once": "Gold", "minerai_fer_usd": "Iron ore, cfr spot"}
JOURNAL = ["date", "type", "quoi", "decision", "motif", "effet", "source", "url"]
CLES = {"fait": ["cle"], "prix_ville": ["date", "produit", "ville"], "commerce": ["date", "cle"], "evenement": ["filiere", "url"]}
FICHIER = {"fait": "faits.csv", "prix_ville": "prix_villes.csv", "commerce": "commerce.csv", "evenement": "evenements.csv"}
CHAMPS = {"fait": ["cle", "valeur", "unite", "statut", "date", "source", "url"],
          "prix_ville": ["date", "produit", "unite", "ville", "valeur", "source", "url"],
          "commerce": ["date", "cle", "nom", "sens", "valeur", "source", "url"],
          "evenement": ["date", "filiere", "titre", "source", "url"]}


def lire(dossier, nom):
    p = os.path.join(dossier, nom)
    if not os.path.exists(p):
        return []
    with open(p, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def ecrire(dossier, nom, champs, lignes):
    with open(os.path.join(dossier, nom), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, champs, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(lignes)


def noter(entrees):
    j = lire(DON, "journal.csv")
    for e in entrees:
        j.append({**dict.fromkeys(JOURNAL, ""), "date": JOUR, **e})
    ecrire(DON, "journal.csv", JOURNAL, j)
    for e in entrees:
        print("%-12s %s : %s %s" % (e["decision"], e["quoi"], e["motif"], e.get("effet", "")))


def borne(d):
    """Fin de la période : 2025, 2025/26, 2026-11 et 2026-11-05 deviennent comparables."""
    d = str(d)
    m = re.fullmatch(r"(\d{4})(?:/\d{2}|-(\d{2})(?:-(\d{2}))?)?", d)
    if not m or (m[2] and not 1 <= int(m[2]) <= 12):
        return None
    return "%s-%s-%s" % (m[1], m[2] or "12", m[3] or "31")


def debut(d):
    m = re.match(r"(\d{4})(-\d{2})?(-\d{2})?", str(d))
    return m[1] + (m[2] or "-01") + (m[3] or "-01")


def plausible(neuf, vieux, facteur):
    if vieux is None or vieux == 0 or (vieux < 0) != (neuf < 0):
        return True
    return 1 / facteur <= neuf / vieux <= facteur


def controler(x, connus, filieres):
    """Renvoie (décision, motif). Contrôles 1 à 3."""
    t = x.get("type")
    if t not in FICHIER:
        return "Refusé", "type inconnu"
    if not all(str(x.get(c, "")).strip() for c in CHAMPS[t] if c not in ("statut", "nom")):
        return "Refusé", "information manquante"
    if urlparse(x["url"]).scheme != "https" or not urlparse(x["url"]).netloc:
        return "Refusé", "pas de source vérifiable"
    if borne(x["date"]) is None or debut(x["date"]) > JOUR:
        return "Refusé", "date absente ou dans le futur"
    ancien = next((r for r in connus[t] if all(r[c] == str(x[c]) for c in CLES[t])), None)
    if t == "evenement":
        if x["filiere"] not in filieres:
            return "Refusé", "filière inconnue"
        return ("Refusé", "déjà connu") if ancien else ("Accepté", "événement nouveau")
    try:
        v = float(x["valeur"])
    except ValueError:
        return "Refusé", "valeur non numérique"
    if v != v or abs(v) == float("inf"):
        return "Refusé", "valeur non numérique"
    if t == "fait":
        if ancien is None:
            return "Refusé", "clé inconnue du moteur : elle n'améliorerait rien"
        if ancien["unite"] != x["unite"]:
            return "Refusé", "unité différente de %s" % ancien["unite"]
        if ancien["statut"] == "publié" and borne(x["date"]) < debut(ancien["date"]):
            return "Refusé", "plus ancien que la valeur connue"
        if float(ancien["valeur"]) == v and borne(x["date"]) == borne(ancien["date"]):
            return "Refusé", "déjà connu"
        prec, facteur = (float(ancien["valeur"]) if ancien["statut"] == "publié" else None), 2
        if x["unite"] == "%" and not -100 <= v <= 100:
            return "Refusé", "pourcentage impossible"
    else:
        if v < 0:
            return "Refusé", "valeur négative"
        if ancien and float(ancien["valeur"]) == v:
            return "Refusé", "déjà connu"
        meme = [r for r in connus[t] if all(r[c] == str(x[c]) for c in CLES[t][1:]) and r["date"] <= str(x["date"])]
        prec, facteur = (float(max(meme, key=lambda r: r["date"])["valeur"]) if meme else None), (2 if t == "prix_ville" else 12)
    if not plausible(v, prec, facteur):
        u2 = x.get("url2", "")
        if not (u2.startswith("https://") and urlparse(u2).netloc != urlparse(x["url"]).netloc):
            return "À confirmer", "écart trop fort avec %s : il faut une deuxième source" % prec
        return "Accepté", "écart fort, confirmé par une deuxième source"
    if ancien and ancien.get("statut") == "hypothèse":
        return "Accepté", "remplace une hypothèse par un chiffre publié"
    return "Accepté", "plus récent" if prec is not None else "élément qui manquait"


def ajouter(dossier, x):
    t = x["type"]
    L = lire(dossier, FICHIER[t])
    neuf = {c: str(x.get(c, "")) for c in CHAMPS[t]}
    if t == "fait":
        neuf["statut"] = "publié"
    i = next((i for i, r in enumerate(L) if all(r[c] == neuf[c] for c in CLES[t])), None)
    if i is None:
        L.append(neuf)
    else:
        L[i] = neuf
    ecrire(dossier, FICHIER[t], CHAMPS[t], L)


def essai(changer):
    """Contrôle 4 : applique le changement sur une copie, lance les contrôles, compare avant et après.

    Renvoie (accepté, motif, effet). La vraie base n'est modifiée que si tout passe.
    """
    def etat(d):
        r = subprocess.run([sys.executable, "test_moteur.py"], cwd=d, capture_output=True, text=True, timeout=120)
        if r.returncode:
            return None, r.stderr.strip().split("\n")[-1][:160]
        lis = lambda n: json.load(open(os.path.join(d, "sorties", n + ".json"), encoding="utf-8"))
        return {"qualite": lis("etat")[0]["qualite"], "juste": lis("test_riz")[0]["precision"],
                "scores": {r["produit"]: (r["score"], r["niveau"]) for r in lis("alertes")}}, ""
    with tempfile.TemporaryDirectory() as tmp:
        d = os.path.join(tmp, "essai")
        shutil.copytree(ICI, d, copy_function=shutil.copyfile, ignore=shutil.ignore_patterns("sorties", "page", "*.zip", "__pycache__", "entrees"))
        avant, err = etat(d)
        if avant is None:
            return False, "le moteur échouait déjà avant : " + err, ""
        changer(os.path.join(d, "donnees"))
        apres, err = etat(d)
        if apres is None:
            return False, "les contrôles du moteur échouent : " + err, ""
        if apres["qualite"] < avant["qualite"]:
            return False, "la qualité baisserait de %s à %s %%" % (avant["qualite"], apres["qualite"]), ""
        if apres["juste"] < avant["juste"] - 5:
            return False, "le test sur le passé se dégraderait de %s à %s %%" % (avant["juste"], apres["juste"]), ""
    changer(DON)
    n = lambda s: "non noté" if s is None else str(s)
    eff = ["%s %s → %s" % (k, n(avant["scores"].get(k, (None,))[0]), n(s[0])) for k, s in apres["scores"].items()
           if avant["scores"].get(k, (None,))[0] != s[0]]
    if apres["qualite"] > avant["qualite"]:
        eff.append("dossiers remplis à %s %% (avant : %s %%)" % (apres["qualite"], avant["qualite"]))
    return True, "", ", ".join(eff) or "aucun score ne change"


def lot(items):
    filieres = {r["id"] for r in lire(DON, "filieres.csv")}
    connus = {t: lire(DON, f) for t, f in FICHIER.items()}
    verdicts = [(x, *controler(x, connus, filieres)) for x in items]
    bons = [x for x, d, _ in verdicts if d == "Accepté"]
    entrees = [{"type": x.get("type", ""), "quoi": nom(x), "decision": d, "motif": m, "source": x.get("source", ""), "url": x.get("url", "")}
               for x, d, m in verdicts if d != "Accepté"]
    if bons:
        ok, motif, effet = essai(lambda d: [ajouter(d, x) for x in bons])
        if ok:
            # une ligne par chiffre ou événement ; une seule par source pour les tableaux de prix et de commerce
            groupes = {}
            for x, d, m in verdicts:
                if d == "Accepté":
                    groupes.setdefault((x["type"], x["url"]) if x["type"] in ("prix_ville", "commerce") else id(x), []).append((x, m))
            for G in groupes.values():
                x, m = G[0]
                quand = " et ".join(sorted({y["date"] for y, _ in G}))
                if x["type"] == "prix_ville" and len(G) > 1:
                    quoi = "%d prix relevés dans %d villes, %s" % (len(G), len({y["ville"] for y, _ in G}), quand)
                elif len(G) > 1:
                    quoi = "%d montants du commerce extérieur, %s" % (len(G), quand)
                else:
                    quoi = nom(x)
                entrees.append({"type": x["type"], "quoi": quoi, "decision": "Accepté", "motif": m, "source": x["source"], "url": x["url"],
                                "effet": "" if x["type"] == "evenement" else ("avec tout le lot, " if len(groupes) > 1 else "") + effet})
        elif len(bons) == 1:
            x = bons[0]
            entrees.append({"type": x["type"], "quoi": nom(x), "decision": "Refusé", "motif": motif, "source": x["source"], "url": x["url"]})
        else:  # un élément du lot pose problème : on les essaie un par un
            noter(entrees)
            for x in bons:
                lot([x])
            return
    noter(entrees)


def nom(x):
    t = x.get("type")
    if t == "evenement":
        return x.get("titre", "")
    if t == "fait":
        return "%s : %s %s" % (x.get("source", x.get("cle")), x.get("valeur"), x.get("unite", ""))
    if t == "commerce":
        return "%s, %s : %s milliards FCFA" % (x.get("nom", x.get("cle")), x.get("date"), x.get("valeur"))
    return "%s à %s, %s : %s" % (x.get("produit"), x.get("ville"), x.get("date"), x.get("valeur"))


def telecharger(chemin):
    with urllib.request.urlopen(BRUT + chemin, timeout=40) as r:
        return list(csv.DictReader(io.StringIO(r.read().decode("utf-8"))))


def hebdo():
    fx = {r["Date"]: float(r["Exchange rate"]) for r in telecharger("exchange-rates/main/data/daily.csv")
          if r["Country"] == "Euro" and r["Exchange rate"]}
    baril = {r["Date"]: float(r["Price"]) for r in telecharger("oil-prices/main/data/brent-daily.csv") if r["Price"]}
    L = lire(DON, "cours_jour.csv")
    connus = {r["date"] for r in L}
    depuis = (dt.date.today() - dt.timedelta(days=200)).isoformat()
    neufs, dernier = [], float(L[-1]["brent_usd"]) if L else None
    for d in sorted(baril):
        if d < depuis or d in connus or d > JOUR or (L and d < L[-1]["date"]):
            continue
        jours_fx = [k for k in fx if k <= d]
        if not jours_fx or not plausible(baril[d], dernier, 1.5):
            noter([{"type": "cours", "quoi": "Baril du %s : %s $" % (d, baril[d]), "decision": "À confirmer", "motif": "écart trop fort avec la veille", "url": BRUT + "oil-prices"}])
            continue
        dernier = baril[d]
        neufs.append({"date": d, "brent_usd": baril[d], "usd_en_eur": fx[max(jours_fx)]})
    src = {"source": "EIA et Réserve fédérale via DataHub", "url": "https://github.com/datasets/oil-prices"}
    if not neufs:
        return print("Baril et change : rien de plus récent que le %s" % (L[-1]["date"] if L else "?"))
    ok, motif, effet = essai(lambda d: ecrire(d, "cours_jour.csv", ["date", "brent_usd", "usd_en_eur"], L + neufs))
    noter([{"type": "cours", "quoi": "Baril et change, %d jours jusqu'au %s" % (len(neufs), neufs[-1]["date"]), "decision": "Accepté" if ok else "Refusé",
            "motif": motif or "plus récent", "effet": effet, **src}])


def lire_classeur(chemin):
    """Lit la feuille « Monthly Prices » d'un xlsx sans bibliothèque."""
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    rid = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
    with zipfile.ZipFile(chemin) as z:
        if sum(i.file_size for i in z.infolist()) > 200_000_000:
            sys.exit("Classeur anormalement gros, abandon.")
        textes = ["".join(t.text or "" for t in si.iter("{%s}t" % ns["m"])) for si in ET.fromstring(z.read("xl/sharedStrings.xml"))]
        rels = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
        f = next(s for s in ET.fromstring(z.read("xl/workbook.xml")).find("m:sheets", ns) if s.get("name") == "Monthly Prices")
        feuille = ET.fromstring(z.read("xl/" + rels[f.get(rid)].lstrip("/").removeprefix("xl/")))
    lignes = []
    for row in feuille.iter("{%s}row" % ns["m"]):
        d = {}
        for c in row:
            v = c.find("m:v", ns)
            if v is not None:
                d[re.match(r"[A-Z]+", c.get("r"))[0]] = textes[int(v.text)] if c.get("t") == "s" else v.text
        lignes.append(d)
    return lignes


def classeur():
    """Télécharge le classeur. Son adresse change chaque année : on la lit sur la page de la Banque mondiale."""
    adresse = PINK
    try:
        q = urllib.request.Request("https://www.worldbank.org/en/research/commodity-markets", headers={"User-Agent": "Mozilla/5.0 (compatible; AlerteSenegal)"})
        with urllib.request.urlopen(q, timeout=40) as r:
            m = re.search(r"https://thedocs\.worldbank\.org/[\w/.-]*CMO-Historical-Data-Monthly\.xlsx", r.read(5_000_000).decode("utf-8", "replace"))
            adresse = m[0] if m else PINK
    except OSError:
        pass  # page indisponible : on essaie la dernière adresse connue
    q = urllib.request.Request(adresse, headers={"User-Agent": "Mozilla/5.0 (compatible; AlerteSenegal)"})
    with urllib.request.urlopen(q, timeout=90) as r:
        contenu = r.read(20_000_001)
    if len(contenu) > 20_000_000 or contenu[:2] != b"PK":
        sys.exit("Le fichier reçu n'est pas le classeur attendu.")
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, "classeur.xlsx")
        with open(p, "wb") as f:
            f.write(contenu)
        mensuel(p, adresse)


def mensuel(chemin, adresse=PINK):
    lignes = lire_classeur(chemin)
    tete = next(l for l in lignes if "Crude oil, Brent" in l.values())
    ou = {v.replace("*", "").strip(): k for k, v in tete.items()}
    manque = [v for v in COLONNES.values() if v not in ou]
    if manque:
        sys.exit("Colonnes introuvables dans le classeur : %s" % manque)
    neuf = {}
    for l in lignes:
        m = re.fullmatch(r"(\d{4})M(\d\d)", str(l.get("A", "")))
        if m and m[1] >= "1995":
            r = {}
            for c, t in COLONNES.items():
                try:
                    r[c] = float(l.get(ou[t], ""))
                except ValueError:
                    r[c] = None
            neuf["%s-%s" % (m[1], m[2])] = r
    vieux = {r["date"]: r for r in lire(DON, "cours_mondiaux.csv")}
    douteux, prec, L = [], {}, []
    for d in sorted(set(vieux) | set(neuf)):
        ligne = {"date": d}
        for c in COLONNES:
            v = neuf.get(d, {}).get(c)
            if v is not None and d not in vieux and (v <= 0 or not plausible(v, prec.get(c), 2.5)):
                douteux.append("%s %s : %s" % (COLONNES[c], d, v))
                v = None
            if v is None:
                v = vieux.get(d, {}).get(c) or None
            if v is not None:
                prec[c] = float(v)
            ligne[c] = "" if v is None else "%g" % round(float(v), 4)
        L.append(ligne)
    fx = {r["date"]: r["usd_en_eur"] for r in lire(DON, "change_eur_usd.csv")}
    for r in telecharger("exchange-rates/main/data/monthly.csv"):
        if r["Country"] == "Euro" and r["Exchange rate"] and r["Date"][:7] >= "1999-01" and plausible(float(r["Exchange rate"]), float(fx.get(r["Date"][:7], r["Exchange rate"])), 1.05):
            fx[r["Date"][:7]] = r["Exchange rate"]
    F = [{"date": d, "usd_en_eur": fx[d]} for d in sorted(fx)]
    src = {"source": "Banque mondiale, Pink Sheet", "url": adresse}
    if douteux:
        noter([{"type": "cours", "quoi": x, "decision": "À confirmer", "motif": "plus du double ou moins de la moitié du mois précédent", **src} for x in douteux])
    if L == lire(DON, "cours_mondiaux.csv") and [r["usd_en_eur"] for r in F] == [r["usd_en_eur"] for r in lire(DON, "change_eur_usd.csv")]:
        return print("Cours mondiaux : rien de plus récent que %s" % L[-1]["date"])
    ok, motif, effet = essai(lambda d: (ecrire(d, "cours_mondiaux.csv", ["date", *COLONNES], L), ecrire(d, "change_eur_usd.csv", ["date", "usd_en_eur"], F)))
    noter([{"type": "cours", "quoi": "%d cours mondiaux jusqu'à %s" % (len(COLONNES), L[-1]["date"]), "decision": "Accepté" if ok else "Refusé",
            "motif": motif or "plus récent ou élément qui manquait", "effet": effet, **src}])


MOIS = dict(zip("jan fev mar avr mai juin juil aou sep oct nov dec".split(), range(1, 13)))


def ansd(chemin, url):
    """Tableau « PRODUITS | Unité | Dakar oct-26 | Dakar nov-26 | … » du bulletin des prix de l'ANSD."""
    with open(chemin, encoding="utf-8") as f:
        T = [[c.strip() for c in l.strip().strip("|").split("|")] for l in f if l.lstrip().startswith("|")]
    i = next((i for i, l in enumerate(T) if l[0].upper() == "PRODUITS"), None)
    if i is None:
        sys.exit("Tableau des prix introuvable dans ce bulletin.")
    cols = []
    for c in T[i][2:]:
        m = re.fullmatch(r"(.+?)\s+([a-zéûA-Z]+)\.?-(\d{2})", c)
        k = m[2].lower().translate(str.maketrans("éèû", "eeu")) if m else ""
        n = next((v for a, v in MOIS.items() if k.startswith(a)), None)
        if n is None:
            sys.exit("Colonne non comprise : " + c)
        cols.append((m[1], "20%s-%02d" % (m[3], n)))
    items = []
    for l in T[i + 1:]:
        if len(l) != len(T[i]) or set(l[0]) <= {"-", ":", " "}:
            if items:
                break
            continue
        for (ville, d), v in zip(cols, l[2:]):
            v = v.replace(" ", "").replace("\u202f", "").replace("\xa0", "").replace(",", ".")
            if v:
                items.append({"type": "prix_ville", "date": d, "produit": l[0], "unite": l[1], "ville": ville, "valeur": v,
                              "source": "ANSD, bulletin des prix à la consommation", "url": url})
    lot(sorted(items, key=lambda x: x["date"]))


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["hebdo"]:
        hebdo()
    elif a[:1] == ["mensuel"] and len(a) == 2:
        mensuel(a[1])
    elif a == ["classeur"]:
        classeur()
    elif a[:1] == ["ansd"] and len(a) == 3:
        ansd(a[1], a[2])
    elif a[:1] == ["veille"] and len(a) == 2:
        ids = a[1].split(",")
        inconnus = set(ids) - {r["id"] for r in lire(DON, "filieres.csv")}
        if inconnus:
            sys.exit("Filières inconnues : %s" % inconnus)
        V = {r["filiere"]: r["date"] for r in lire(DON, "veille.csv")} | dict.fromkeys(ids, JOUR)
        ecrire(DON, "veille.csv", ["filiere", "date"], [{"filiere": k, "date": v} for k, v in V.items()])
    elif a[:1] == ["lot"] and len(a) == 2:
        with open(a[1], encoding="utf-8") as f:
            lot(json.load(f))
    else:
        sys.exit(__doc__)
