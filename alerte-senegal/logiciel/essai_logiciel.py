"""python logiciel/essai_logiciel.py DOSSIER : installe le contenu du .exe dans un dossier neuf et essaie le logiciel, sans fenêtre."""
import datetime as dt, json, os, re, shutil, subprocess, sys, time, urllib.error, urllib.request, zipfile

T = os.path.abspath(sys.argv[1])
B = os.path.join(T, "essai")
shutil.rmtree(B, ignore_errors=True)
with zipfile.ZipFile(os.path.join(T, "source", "construit", "projet.zip")) as z:
    z.extractall(os.path.join(B, "projet"))
P = json.load(open(os.path.join(T, "paquet.json"), encoding="utf-8"))
sess = os.path.join(B, "session.txt")
p = subprocess.Popen([sys.executable, os.path.join(B, "projet", "app", "logiciel.py")], env={**os.environ, "ALERTE_BASE": B, "ALERTE_SANS_FENETRE": "1", "ALERTE_HORS_LIGNE": "1", "PYTHONUTF8": "1"})
try:
    for _ in range(150):
        if os.path.exists(sess):
            break
        time.sleep(.2)
    A = open(sess).read()

    def appel(chemin, corps=None, **h):
        try:
            with urllib.request.urlopen(urllib.request.Request(A + chemin, corps, {k.replace("_", "-"): v for k, v in h.items()}), timeout=60) as r:
                t = r.read().decode()
                return r.status, json.loads(t) if "json" in r.headers["Content-Type"] else t
        except urllib.error.HTTPError as e:
            return e.code, None

    page = appel("")[1]
    J = re.search(r"'X-Jeton': '([^']+)'", page)[1]
    assert "@@" not in page and 'id="fiche"' in page
    D = appel("donnees")[1]
    assert len(D) == 41 and len(D["alertes"]) == 25 and appel("etat")[1]["publie"] == P["publie"]
    # un site malveillant ne peut ni lire ni commander
    assert appel("donnees", Host="mechant.example")[0] == 403 and appel("maj", b"")[0] == 403 and appel("maj", b"", X_Jeton="faux")[0] == 403
    assert appel("../reglages.json")[0] == 404
    envoi = lambda x, ext="json": appel("importer/f." + ext, x if isinstance(x, bytes) else json.dumps(x).encode(), X_Jeton=J)[1]
    fichiers = lambda: {n: open(os.path.join(B, "projet", "donnees", n), encoding="utf-8").read() for n in sorted(os.listdir(os.path.join(B, "projet", "donnees")))}
    avant = fichiers()
    demain = (dt.datetime.fromisoformat(P["publie"]) + dt.timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    # refus : pas des données, du code, un chemin, le futur, une base cassée
    for mauvais in (b"bonjour", {}, [], {**P, "publie": demain, "fichiers": {"moteur.py": "x"}}, {**P, "publie": demain, "fichiers": {"../x.csv": "x"}}, {**P, "publie": "2099-01-01T00:00:00Z"},
                    {**P, "publie": demain, "fichiers": {**P["fichiers"], "faits.csv": "cle,valeur\n"}}):
        r = envoi(mauvais)
        assert not r["ok"], mauvais
    assert not envoi(b"PK pas un classeur", "xlsx")["ok"]
    assert fichiers() == avant, "un refus a modifié la base"
    # une base plus récente est acceptée, sans perdre les cours plus récents déjà relevés
    F = dict(P["fichiers"])
    L = F["cours_jour.csv"].strip().split("\n")
    F["cours_jour.csv"] = "\n".join(L[:-3]) + "\n"
    F["faits.csv"] = F["faits.csv"].replace("riz_stock_jours_autorites,60", "riz_stock_jours_autorites,45")
    assert F["faits.csv"] != P["fichiers"]["faits.csv"]
    r = envoi({**P, "publie": demain, "logiciel": "9.0.0", "fichiers": F})
    assert r["ok"], r
    apres = fichiers()
    assert apres["cours_jour.csv"].strip().split("\n") == L and "autorites,45" in apres["faits.csv"]
    e = appel("etat")[1]
    assert e["nouvelle"] == "9.0.0" and e["publie"] == demain
    assert next(r["stock_jours"] for r in appel("donnees")[1]["alertes"] if r["id"] == "riz") == 37.5
    assert "déjà à jour" in envoi(P)["texte"]
    # le direct : titres triés, liens d'ailleurs et entités refusés
    sys.path.insert(0, os.path.join(B, "projet", "app"))
    import logiciel as g
    flux = lambda t, l="https://aps.sn/a/", d="Thu, 31 Dec 2026 10:00:00 +0000": ("<rss><channel><item><title>%s</title><link>%s</link><pubDate>%s</pubDate></item></channel></rss>" % (t, l, d)).encode()
    assert g.lire_flux(flux("Hausse du prix du riz à Kaolack"))[0]["themes"] == ["Riz et céréales", "Prix et budget"]
    assert g.lire_flux(flux("Finale de lutte à Thiès"))[0]["themes"] == [] and g.themes("Un gazon neuf, une militante, un parisien") == []
    assert not g.lire_flux(flux("x", "https://autre.sn/a")) and not g.lire_flux(flux("x", "javascript:alert(1)")) and not g.lire_flux(flux("x", d="hier"))
    try:
        g.lire_flux(b"<!DOCTYPE x [<!ENTITY a 'b'>]><rss/>"); raise SystemExit("entité acceptée")
    except ValueError:
        pass
    assert appel("direct")[1]["actus"] == [] and appel("direct", Host="mechant.example")[0] == 403
    # réglages
    assert e["canal"].startswith("https://raw.githubusercontent.com/Goorgoorlou92/")
    assert appel("canal", b"", X_Jeton=J)[1]["ok"] and appel("etat")[1]["canal"] == ""
    assert not appel("canal", b"http://x.sn/a.json", X_Jeton=J)[1]["ok"]
    assert appel("note")[1].startswith("# Note d'alerte")
    # un deuxième lancement ne démarre pas un deuxième logiciel
    q = subprocess.run([sys.executable, os.path.join(B, "projet", "app", "logiciel.py")], env={**os.environ, "ALERTE_BASE": B, "ALERTE_SANS_FENETRE": "1"}, timeout=30)
    assert q.returncode == 0 and open(sess).read() == A
    print("Essai du logiciel réussi")
finally:
    p.terminate()
