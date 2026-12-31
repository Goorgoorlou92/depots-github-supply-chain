"""python fiche.py : écrit documents/Senegal_chiffres_cles.pdf à partir de sorties/tableau_de_bord (lancer publier.py prepare avant).

Les phrases suivent les chiffres. Si une donnée manque ou si la page déborde, rien n'est remplacé.
Il faut Node et Playwright.
"""
import datetime as dt, html as H, json, os, re, subprocess, sys, tempfile

ICI = os.path.dirname(os.path.abspath(__file__))
SORTIE = os.path.join(os.path.dirname(ICI), "documents", "Senegal_chiffres_cles.pdf")
JEUX = ["alertes", "fournisseurs", "stocks", "transmission", "voisins", "port_etat"]
MOIS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
PRODUITS = {"1005": "Maïs", "1701": "Sucre", "0703": "Oignons et ail", "2711": "Gaz (dont butane)", "1511": "Huile de palme", "3004": "Médicaments", "1006": "Riz", "2710": "Carburants", "1001": "Blé"}
COURANTS = {"electricite": ("Électricité", "Sans courant, l'eau, les hôpitaux et le froid s'arrêtent."), "butane": ("Gaz butane", "Les ménages cuisinent au butane."),
            "carburant": ("Carburant", "Il fait rouler les camions et sortir les pirogues."), "riz": ("Riz", "C'est la base des repas, et il est en grande partie importé."),
            "sucre": ("Sucre", "La production locale ne couvre pas les besoins."), "ble": ("Blé", "Tout le blé du pain est importé."),
            "mais": ("Maïs", "Il nourrit surtout la volaille."), "huile": ("Huile végétale", "Elle est importée pour plus de la moitié."), "engrais": ("Engrais", "Les récoltes en dépendent.")}
CSS = """@page{size:A4;margin:0}*{box-sizing:border-box}body{margin:0;font:11pt/1.45 Inter,"DejaVu Sans",sans-serif;color:#1c211e}
.p{width:210mm;height:296.8mm;padding:17mm 18mm 13mm;position:relative;break-after:page;overflow:hidden}.p:last-child{break-after:auto}
h1{font-size:25pt;line-height:1.15;margin:0 0 8px;font-weight:650;letter-spacing:-.02em}h2{font-size:14.5pt;margin:0 0 4px;font-weight:650;line-height:1.25}p{margin:0 0 8px}.g{color:#59635d}section{margin-top:23px}
.k{display:grid;grid-template-columns:repeat(3,1fr);gap:18px;margin-top:20px;border-top:2px solid #1d4d3a;padding-top:14px}.k b{display:block;font-size:23pt;line-height:1.1;color:#1d4d3a;font-weight:650}.k span{font-size:10pt;display:block;margin-top:5px}
.b{display:grid;grid-template-columns:66mm 1fr 14mm;gap:10px;align-items:center;margin:6.5px 0;font-size:10.5pt}.b small{color:#59635d;font-size:9.5pt;margin-left:7px}.t{background:#eef1ef;height:13px;border-radius:3px}.t i{display:block;height:100%;background:#1d4d3a;border-radius:3px}.b>b{text-align:right;font-weight:600}
svg{width:100%;display:block}.v{font:600 13px Inter;fill:#1c211e}.l{font:12px Inter;fill:#59635d}
table{border-collapse:collapse;width:100%;font-size:10.5pt}td{border-bottom:1px solid #dde2df;padding:7px 10px 7px 0;vertical-align:top}td:first-child{white-space:nowrap}td:nth-child(2){white-space:nowrap;font-weight:600}.n{font-size:9.5pt;margin:6px 0 0}
.f{position:absolute;left:18mm;right:18mm;bottom:11mm;font-size:8.5pt;color:#59635d;border-top:1px solid #dde2df;padding-top:7px;line-height:1.4}"""
JS = """const {chromium}=require('playwright');(async()=>{const b=await chromium.launch(),p=await b.newPage();await p.goto('file://'+process.argv[2]);await p.emulateMedia({media:'print'});
const trop=await p.evaluate(()=>[...document.querySelectorAll('.p')].map((e,i)=>{const r=e.getBoundingClientRect(),f=e.querySelector('.f');const fin=f?f.getBoundingClientRect().top-8:r.bottom-30;return Math.max(...[...e.querySelectorAll('section')].map(s=>s.getBoundingClientRect().bottom))>fin?i+1:0}).filter(Boolean));
if(trop.length){console.error('texte trop long, page '+trop.join(', '));process.exit(1)}
await p.pdf({path:process.argv[3],preferCSSPageSize:true,printBackground:true,tagged:true});await b.close()})().catch(e=>{console.error(e.message);process.exit(1)})"""


def n(v, d=0):
    """12345.6 → 12 346 ; une décimale nulle disparaît."""
    s = ("{:,.%df}" % d).format(v)
    if d and s.endswith("." + "0" * d):
        s = s[:-d - 1]
    s = s.replace(",", "\u202f").replace(".", ",")
    return s.lstrip("-") if not re.search("[1-9]", s) else s


def pc(v, d=0):
    return n(v, d) + " %"


def jour(s):
    a, m, j = s.split("-")
    return "%s %s %s" % ("1er" if int(j) == 1 else int(j), MOIS[int(m) - 1], a)


def mois(s):
    return MOIS[int(s[5:7]) - 1] + " " + s[:4]


def riz_texte(R):
    """Titre des réserves : le chiffre décide de la phrase."""
    j = [r["jours"] for r in R]
    ans, moy = 0, sum(j[-6:-1]) / 5
    for v in reversed(j[:-1]):
        if v <= j[-1]:
            break
        ans += 1
    if ans == len(j) - 1:
        return "Les réserves de riz sont au plus bas depuis au moins %d ans" % ans
    if ans >= 5:
        return "Les réserves de riz sont au plus bas depuis %d ans" % ans
    if j[-1] < moy * .9:
        return "Les réserves de riz sont plus basses que d'habitude"
    return "Les réserves de riz sont plus hautes que d'habitude" if j[-1] > moy * 1.1 else "Les réserves de riz sont proches de la moyenne"


def port_texte(P):
    P = {r["serie"].split(" ")[0]: r for r in P}
    v, c = P["Vrac"], P["Conteneurs"]
    def niveau(r):
        e = r["ecart"]
        t = "au niveau habituel" if abs(e) < 5 else pc(abs(e)) + (" en dessous" if e < 0 else " au-dessus") + " du niveau habituel"
        if abs(e) >= 5:
            t += {"Dans la fourchette": ", mais comme certaines années passées", "Très bas": ", plus bas que toutes les années comparées", "Très haut": ", plus haut que toutes les années comparées"}[r["etat"]]
        return t
    return "Quatre semaines finies le %s. Céréales, engrais et autres marchandises en vrac : %s. Conteneurs : %s. Ce sont des estimations faites à partir des mouvements des navires." % (jour(v["au"]), niveau(v), niveau(c))


def page(D, date):
    e = H.escape
    achats = [r for r in D["fournisseurs"] if r["sens"] == "M"]
    seuls = sum(r["part_premier"] >= 50 for r in achats)
    dep = sorted((r for r in achats if r["code"] in PRODUITS), key=lambda r: -r["part_premier"])
    R = [r for r in D["stocks"] if r["produit"] == "Riz"]
    riz = next(r for r in dep if r["code"] == "1006")
    assert len(dep) == len(PRODUITS) and len(R) >= 7, "produits ou campagnes manquants"
    lien = next((r for r in D["transmission"] if r["cause"].startswith("Riz brisé") and r["effet"].startswith("Riz importé") and r["verdict"] == "Confirmé" and r["avance_mois"] and r["effet_10"] > 0), None)
    V = {r["cle"]: r for r in D["voisins"]}
    dette, croiss, prix = V["GGXWDG_NGDP"], V["NGDP_RPCH"], V["PCPIPCH"]
    # tonnage à remplacer en trois mois si le premier fournisseur de riz s'arrête, même calcul que le simulateur
    tonnes = round(riz["kt"] * riz["part_kt"] / 100 / 4) * 1000
    note = sorted(((r["score"], *COURANTS[r["id"]]) for r in D["alertes"] if r["id"] in COURANTS and r["score"] is not None), key=lambda x: -x[0])[:6]
    k = [("%d sur %d" % (seuls, len(achats)), "produits importés suivis viennent pour moitié ou plus d'un seul pays"),
         ("%s jours" % n(R[-1]["jours"]), "de riz en réserve à la fin de la campagne %s, selon l'USDA" % R[-1]["campagne"])]
    k.append(("%d mois" % lien["avance_mois"], "entre une hausse du riz dans le monde et sa hausse sur les marchés sénégalais") if lien else (pc(dette["senegal"], 1), "du PIB : la dette publique en %s" % dette["annee"]))
    barres = "".join('<div class="b"><span>%s<small>%s</small></span><div class="t"><i style="width:%.1f%%"></i></div><b>%s</b></div>' % (e(PRODUITS[r["code"]]), e(r["premier"]), min(100, r["part_premier"]), pc(r["part_premier"])) for r in dep)
    S, haut, pas, w = R[-6:], 150, 640 / 6, 62
    m, svg = max(r["jours"] for r in S) or 1, ""
    for i, r in enumerate(S):
        h = r["jours"] / m * haut
        svg += '<rect x="%.0f" y="%.0f" width="%d" height="%.0f" rx="3" fill="%s"/><text x="%.0f" y="%.0f" text-anchor="middle" class="v">%s</text><text x="%.0f" y="188" text-anchor="middle" class="l">%s</text>' % (i * pas + (pas - w) / 2, 20 + haut - h, w, h, "#1d4d3a" if i == 5 else "#a9beb3", i * pas + pas / 2, 13 + haut - h, n(r["jours"]), i * pas + pas / 2, e(r["campagne"]))
    lignes = lambda L: "<table>" + "".join("<tr>" + "".join("<td>%s</td>" % e(str(x)) for x in l) + "</tr>" for l in L) + "</table>"
    def face(r):
        x, y = r["senegal"], r["mediane"]
        return "%s milieu des %d autres pays (%s)." % ("Proche du" if abs(x - y) < .5 else "Au-dessus du" if x > y else "En dessous du", r["sur"] - 1, pc(y, 1))
    rang = "C'est la plus élevée des %d pays d'Afrique comparés." % dette["sur"] if dette["place"] == 1 else "Elle est au %de rang des plus élevées, sur %d pays d'Afrique." % (dette["place"], dette["sur"])
    bloc_lien = '<section style="margin-top:0"><h2>Le prix du riz mondial prévient à l\'avance</h2><p>Dans le passé, quand le riz a augmenté de 10 %% dans le monde, le riz importé a augmenté d\'environ %s sur les marchés sénégalais, %d mois plus tard. Ce décalage laisse du temps pour se préparer.</p></section>' % (pc(lien["effet_10"]), lien["avance_mois"]) if lien else ""
    t = '<!DOCTYPE html><html lang="fr"><meta charset="utf-8"><title>Sénégal : les chiffres clés de nos approvisionnements</title><style>' + CSS + "</style>"
    t += '<div class="p"><h1>D\'où vient ce que le Sénégal mange et consomme</h1><p class="g">Les chiffres clés, au %s</p><div class="k">%s</div>' % (jour(date), "".join("<div><b>%s</b><span>%s</span></div>" % (e(a), e(b)) for a, b in k))
    t += '<section><h2>Beaucoup de produits dépendent d\'un seul pays</h2><p class="g">Part du premier fournisseur dans la valeur des achats, %s à %s</p>%s' % (mois(riz["debut"]), mois(riz["fin"]), barres)
    t += "<p style=\"margin-top:12px\">Si ce pays arrête de vendre, il faut vite trouver ailleurs. Exemple : trois mois sans le riz du premier fournisseur (%s), c'est environ %s tonnes à remplacer.</p></section>" % (e(riz["premier"]), n(tonnes))
    t += '<section><h2>%s</h2><p class="g">Jours de consommation en réserve à la fin de chaque campagne</p><svg viewBox="0 0 640 194">%s<line x1="0" x2="640" y1="170" y2="170" stroke="#b9c2bd"/></svg><p class="g n">Estimations du ministère américain de l\'Agriculture (USDA). La dernière campagne est une prévision tant qu\'elle n\'est pas finie.</p></section></div>' % (riz_texte(R), svg)
    t += '<div class="p">%s<section%s><h2>Les produits de la vie courante à surveiller</h2><p class="g">Note de risque sur 100 : hausse du prix mondial et fragilité du pays, à parts égales</p>%s<p style="margin-top:12px">Une note élevée ne veut pas dire qu\'une pénurie arrive. Elle dit où un problème ferait le plus mal, et où il faut regarder en premier.</p></section>' % (bloc_lien, "" if lien else ' style="margin-top:0"', lignes((b, a, c) for a, b, c in note))
    t += '<section><h2>L\'argent du pays</h2>%s<p class="g n">Année %s. Le PIB est la richesse produite par le pays en un an.</p></section>' % (lignes([("Dette publique", pc(dette["senegal"], 1) + " du PIB", "Contre %s cinq ans plus tôt. %s" % (pc(dette["cinq_ans_avant"], 1), rang)), ("Croissance", pc(croiss["senegal"], 1) + " par an", face(croiss)), ("Hausse des prix", pc(prix["senegal"], 1) + " par an", face(prix))]), dette["annee"])
    t += "<section><h2>Le port de Dakar</h2><p>%s</p></section>" % e(port_texte(D["port_etat"]))
    t += '<div class="f">Sources : douane sénégalaise via UN Comtrade (fournisseurs) ; USDA (réserves) ; FMI (économie) ; FMI PortWatch (port) ; Banque mondiale et PAM (prix du riz). Les notes de risque et les comparaisons sont des calculs du prototype « Alerte précoce Sénégal ». Ce n\'est pas un système officiel. Le pays indiqué est celui déclaré à la douane.</div></div></html>'
    assert not re.search(r"\b(None|nan|inf)\b", re.sub("<style>.*?</style>", "", t)), "chiffre manquant"
    return t


def charger():
    D = {}
    for j in JEUX:
        with open(os.path.join(ICI, "sorties", "tableau_de_bord", j + ".json"), encoding="utf-8") as f:
            D[j] = json.load(f)["rows"]
    # part en tonnes du premier fournisseur, pour l'exemple du riz
    with open(os.path.join(ICI, "sorties", "tableau_de_bord", "fournisseurs_pays.json"), encoding="utf-8") as f:
        kt = {(r["code"], r["pays"]): r["kt"] for r in json.load(f)["rows"]}
    for r in D["fournisseurs"]:
        r["part_kt"] = 100 * (kt.get((r["code"], r["premier"])) or 0) / r["kt"] if r["kt"] else 0
    return D


def imprimer(texte, sortie):
    os.makedirs(os.path.dirname(sortie), exist_ok=True)
    with tempfile.TemporaryDirectory() as d:
        for nom, x in (("f.html", texte), ("f.js", JS)):
            with open(os.path.join(d, nom), "w", encoding="utf-8") as f:
                f.write(x)
        pdf = os.path.join(d, "f.pdf")
        r = subprocess.run(["node", os.path.join(d, "f.js"), os.path.join(d, "f.html"), pdf], capture_output=True, text=True, timeout=90)
        if r.returncode:
            sys.exit("PDF non remplacé : " + r.stderr.strip()[-400:])
        b = open(pdf, "rb").read()
    pages = len(re.findall(rb"/Type\s*/Page\b", b))
    if pages != 2:
        sys.exit("PDF non remplacé : %d pages au lieu de 2" % pages)
    with open(sortie, "wb") as f:
        f.write(b)


if __name__ == "__main__":
    D = charger()
    with open(os.path.join(ICI, "sorties", "tableau_de_bord", "etat.json"), encoding="utf-8") as f:
        date = json.load(f)["rows"][0]["calcul"]
    imprimer(page(D, date), SORTIE)
    print("PDF à jour au", jour(date), ":", SORTIE)
