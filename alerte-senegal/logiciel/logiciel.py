"""Le logiciel : un petit serveur local, une fenêtre, et les mises à jour. Lancé par AlerteSenegal.exe.

Rien n'est envoyé sur Internet. Le serveur ne répond qu'à cet ordinateur.
Une mise à jour ne contient que des tableaux de données, contrôlés avant d'être acceptés. Jamais de programme.
"""
import csv, datetime as dt, http.server, io, json, os, re, secrets, shutil, subprocess, sys, tempfile, threading, time, urllib.request, webbrowser

APP = os.path.dirname(os.path.abspath(__file__))
PROJET = os.path.dirname(APP)
BASE = os.environ.get("ALERTE_BASE") or os.path.dirname(PROJET)
DON, SORTIES = os.path.join(PROJET, "donnees"), os.path.join(PROJET, "sorties")
MAX = 25_000_000
CANAL = "https://raw.githubusercontent.com/Goorgoorlou92/depots-github-supply-chain/main/alerte-senegal/base.json"
JETON = secrets.token_urlsafe(24)
JEUX = ["alertes", "dossier", "prix_villes", "evenements", "journal", "etat", "baril", "energie", "historique", "marges", "budget", "secteurs", "declencheurs",
        "scenarios", "scenarios_energie", "effets", "faits", "hypotheses", "mesures", "test_riz"]
SUIVIS = {"cours_jour.csv", "cours_mondiaux.csv", "change_eur_usd.csv", "journal.csv"}  # le logiciel les prolonge lui-même
verrou = threading.Lock()
etat = {"occupe": False, "message": "", "resultats": [], "calcul": 0}
dernier_signe = time.time()
fin = threading.Event()


def lire_texte(p, defaut=""):
    try:
        with open(p, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return defaut


VERSION = lire_texte(os.path.join(APP, "version.txt"), "?").strip()


def reglages(**neuf):
    p = os.path.join(BASE, "reglages.json")
    try:
        r = json.loads(lire_texte(p, "{}"))
    except ValueError:
        r = {}
    r.setdefault("canal", CANAL)  # vide si la personne l'a effacée
    if neuf:
        r.update(neuf)
        with open(p + ".tmp", "w", encoding="utf-8") as f:
            json.dump(r, f, ensure_ascii=False, indent=1)
        os.replace(p + ".tmp", p)
    return r


def outil(*args, cwd=PROJET, delai=240):
    """Lance un des programmes du projet sans ouvrir de fenêtre noire."""
    r = subprocess.run([sys.executable, *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=delai,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return r.returncode == 0, (r.stdout if r.returncode == 0 else r.stderr).strip()


def calculer():
    ok, texte = outil("moteur.py")
    etat["calcul"] += ok
    return ok, texte


def prolonger(neuf, vieux):
    """Garde les lignes locales plus récentes que celles du paquet."""
    a, b = list(csv.DictReader(io.StringIO(neuf))), list(csv.DictReader(io.StringIO(vieux)))
    if not a or not b or a[0].keys() != b[0].keys():
        return neuf
    fin_a = max(r["date"] for r in a)
    f = io.StringIO()
    w = csv.DictWriter(f, a[0].keys(), lineterminator="\n")
    w.writeheader()
    w.writerows(a + [r for r in b if r["date"] > fin_a])
    return f.getvalue()


def appliquer(paquet):
    """Remplace les données par celles du paquet, si elles sont plus récentes et passent tous les contrôles."""
    F, publie = paquet.get("fichiers"), str(paquet.get("publie", ""))
    if paquet.get("format") != 1 or not isinstance(F, dict) or not re.fullmatch(r"20\d\d-\d\d-\d\dT\d\d:\d\d:\d\dZ", publie):
        return False, "Ce fichier n'est pas une mise à jour d'Alerte Sénégal."
    if publie > (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ"):
        return False, "La date de cette mise à jour est dans le futur."
    if any(not re.fullmatch(r"[a-z_]{1,40}\.(csv|json)", n) or not isinstance(t, str) for n, t in F.items()):
        return False, "Cette mise à jour contient autre chose que des données. Refusée."
    local = lire_texte(os.path.join(BASE, "publie.txt")).strip()
    if os.path.isdir(DON) and publie <= local:
        return True, "Base déjà à jour (publiée le %s)." % jour_fr(local)
    with tempfile.TemporaryDirectory() as tmp:
        d = os.path.join(tmp, "essai")
        shutil.copytree(PROJET, d, copy_function=shutil.copyfile, ignore=shutil.ignore_patterns("sorties", "__pycache__", "app", "page", "donnees_precedentes"))
        os.makedirs(os.path.join(d, "donnees"), exist_ok=True)
        for n, t in F.items():
            vieux = lire_texte(os.path.join(DON, n))
            with open(os.path.join(d, "donnees", n), "w", encoding="utf-8", newline="") as f:
                f.write(prolonger(t, vieux) if n in SUIVIS and vieux else t)
        ok, texte = outil("test_moteur.py", cwd=d)
        if not ok:
            return False, "Mise à jour refusée : les contrôles échouent (%s)." % texte.split("\n")[-1][:120]
        neuf, avant = DON + "_neuf", os.path.join(PROJET, "donnees_precedentes")
        shutil.rmtree(neuf, ignore_errors=True)
        shutil.copytree(os.path.join(d, "donnees"), neuf, copy_function=shutil.copyfile)
    if os.path.isdir(DON):
        shutil.rmtree(avant, ignore_errors=True)
        os.replace(DON, avant)
    os.replace(neuf, DON)
    with open(os.path.join(BASE, "publie.txt"), "w") as f:
        f.write(publie)
    if est_plus_recent(str(paquet.get("logiciel", ""))):
        reglages(nouvelle=str(paquet["logiciel"]))
    return True, "Base du %s installée." % jour_fr(publie)


def est_plus_recent(v):
    n = lambda x: [int(i) for i in x.split(".")] if re.fullmatch(r"\d{1,4}(\.\d{1,4}){2}", x) else []
    return n(v) > n(VERSION)


def jour_fr(s):
    return "/".join(s[:10].split("-")[::-1])


def joli(texte):
    """Dernière ligne d'un programme, en français lisible."""
    t = re.sub(r"\s+", " ", texte.split("\n")[-1]).strip()
    t = re.sub(r"^(Baril et change|Cours mondiaux) : ", "", t)
    t = re.sub(r"\b(20\d\d)-(\d\d)-(\d\d)\b", r"\3/\2/\1", t)
    t = re.sub(r"\b(20\d\d)-(\d\d)\b", r"\2/\1", t)
    return (t[:1].upper() + t[1:])[:300] or "Fait."


def par_https(url, maximum=MAX):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "AlerteSenegal"}), timeout=40) as r:
        if not r.url.startswith("https://"):
            raise OSError("adresse non sécurisée")
        t = r.read(maximum + 1)
    if len(t) > maximum:
        raise OSError("fichier trop gros")
    return t


def mettre_a_jour(force):
    """Base publiée, baril du jour, cours du mois. Chaque étape peut échouer sans bloquer les autres."""
    if not verrou.acquire(blocking=False):
        return
    R, maintenant = [], time.time()
    try:
        etat.update(occupe=True, resultats=[])
        r = reglages()
        vu = r.get("vu", {})

        def etape(nom, titre, delai_h, faire):
            if not force and 0 <= maintenant - vu.get(nom, 0) < delai_h * 3600:
                return
            etat["message"] = titre
            try:
                ok, texte = faire()
            except (OSError, ValueError, subprocess.TimeoutExpired) as e:
                ok, texte = False, "Pas de réponse. Les données actuelles restent en place." if isinstance(e, OSError) else "Réponse illisible, ignorée."
            if not ok and "urlopen error" in texte:
                texte = "Pas de réponse. Les données actuelles restent en place."
            if ok:
                vu[nom] = maintenant
            R.append({"nom": titre, "ok": ok, "texte": joli(texte)})

        if r.get("canal"):
            etape("base", "Base publiée", 6, lambda: appliquer(json.loads(par_https(r["canal"]))))
        etape("jour", "Baril et change du jour", 12, lambda: outil("maj.py", "hebdo"))
        etape("mois", "Cours mondiaux du mois", 72, lambda: outil("maj.py", "classeur"))
        reglages(vu=vu)
        etat["message"] = "Calcul des scores"
        ok, texte = calculer()
        if not ok:
            R.append({"nom": "Calcul", "ok": False, "texte": texte.split("\n")[-1][:300]})
    except Exception as e:  # le logiciel doit rester utilisable quoi qu'il arrive
        R.append({"nom": "Mise à jour", "ok": False, "texte": "Erreur : %s" % e})
    finally:
        etat.update(occupe=False, message="", resultats=R)
        verrou.release()


def importer(nom, contenu):
    if not verrou.acquire(timeout=1):
        return False, "Une mise à jour est déjà en cours. Réessaie dans un instant."
    try:
        if nom.lower().endswith(".xlsx"):
            with tempfile.TemporaryDirectory() as tmp:
                p = os.path.join(tmp, "classeur.xlsx")
                with open(p, "wb") as f:
                    f.write(contenu)
                ok, texte = outil("maj.py", "mensuel", p)
                texte = joli(texte) if ok else "Ce classeur n'est pas celui de la Banque mondiale."
        else:
            try:
                p = json.loads(contenu.decode("utf-8"))
            except ValueError:
                return False, "Fichier illisible. Choisis un paquet .json ou le classeur .xlsx de la Banque mondiale."
            ok, texte = appliquer(p) if isinstance(p, dict) else (False, "Ce fichier n'est pas une mise à jour d'Alerte Sénégal.")
        if ok:
            calculer()
        return ok, texte
    finally:
        verrou.release()


class Page(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def repondre(self, corps, genre="application/json", code=200, **entetes):
        corps = corps if isinstance(corps, bytes) else (corps if isinstance(corps, str) else json.dumps(corps, ensure_ascii=False)).encode("utf-8")
        self.send_response(code)
        for k, v in {"Content-Type": genre + "; charset=utf-8", "Content-Length": len(corps), "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
                     "Content-Security-Policy": "default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'none'",
                     **{k.replace("_", "-"): v for k, v in entetes.items()}}.items():
            self.send_header(k, str(v))
        self.end_headers()
        self.wfile.write(corps)

    def permis(self):
        # un site ouvert dans un navigateur ne doit pas pouvoir parler au logiciel
        return self.headers.get("Host") == "127.0.0.1:%d" % self.server.server_port

    def do_GET(self):
        global dernier_signe
        chemin = self.path.split("?")[0]
        if not self.permis():
            return self.repondre("Refusé", "text/plain", 403)
        if chemin == "/":
            page = lire_texte(os.path.join(PROJET, "page", "index.html"))
            return self.repondre(lire_texte(os.path.join(APP, "coquille.html")).replace("@@JETON@@", JETON).replace("@@VERSION@@", VERSION).replace("@@PAGE@@", page), "text/html")
        if chemin == "/d3.js":
            with open(os.path.join(APP, "d3.min.js"), "rb") as f:
                return self.repondre(f.read(), "text/javascript")
        if chemin == "/etat":
            dernier_signe = time.time()
            r = reglages()
            return self.repondre({**etat, "canal": r.get("canal", ""), "publie": lire_texte(os.path.join(BASE, "publie.txt")).strip(), "nouvelle": r.get("nouvelle", "") if est_plus_recent(r.get("nouvelle", "")) else ""})
        if chemin == "/donnees":
            D = {}
            for n in JEUX:
                try:
                    D[n] = json.loads(lire_texte(os.path.join(SORTIES, n + ".json")))
                except ValueError:
                    pass
            return self.repondre(D)
        if chemin == "/note":
            ok, texte = outil("note_hebdo.py")
            return self.repondre(lire_texte(os.path.join(SORTIES, "note_hebdo.md")) if ok else "La note n'a pas pu être écrite.", "text/markdown", 200 if ok else 500,
                                 Content_Disposition='attachment; filename="note-alerte-senegal-%s.md"' % dt.date.today())
        self.repondre("Introuvable", "text/plain", 404)

    def do_POST(self):
        if not self.permis() or not secrets.compare_digest(self.headers.get("X-Jeton", ""), JETON):
            return self.repondre("Refusé", "text/plain", 403)
        n = int(self.headers.get("Content-Length") or 0)
        if not 0 <= n <= MAX:
            return self.repondre({"ok": False, "texte": "Fichier trop gros."}, code=413)
        corps = self.rfile.read(n)
        if self.path == "/maj":
            threading.Thread(target=mettre_a_jour, args=(True,), daemon=True).start()
            return self.repondre({"ok": True})
        if self.path.startswith("/importer/"):
            ok, texte = importer(self.path.rsplit(".", 1)[-1] and "f." + self.path.rsplit(".", 1)[-1], corps)
            return self.repondre({"ok": ok, "texte": texte})
        if self.path == "/canal":
            u = corps.decode("utf-8", "replace").strip()
            if u and not re.fullmatch(r"https://[\w.-]+/[^\s]{1,400}", u):
                return self.repondre({"ok": False, "texte": "L'adresse doit commencer par https://"})
            reglages(canal=u)
            if u:
                threading.Thread(target=mettre_a_jour, args=(True,), daemon=True).start()
            return self.repondre({"ok": True, "texte": "Adresse enregistrée." if u else "Adresse retirée."})
        if self.path == "/lien":
            u = corps.decode("utf-8", "replace")
            if re.fullmatch(r"https?://[^\s\"<>|^]{1,1000}", u):
                webbrowser.open(u)
            return self.repondre({"ok": True})
        self.repondre("Introuvable", "text/plain", 404)


def navigateur():
    for racine in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        for suite in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe"):
            p = os.path.join(os.environ.get(racine, "?"), suite)
            if os.path.exists(p):
                return p


def ouvrir(adresse):
    """Ouvre une vraie fenêtre d'application avec Edge ou Chrome, sinon le navigateur habituel."""
    if os.environ.get("ALERTE_SANS_FENETRE"):
        return None
    exe = navigateur()
    if exe:
        return subprocess.Popen([exe, "--app=" + adresse, "--user-data-dir=" + os.path.join(BASE, "fenetre"), "--no-first-run", "--no-default-browser-check", "--window-size=1240,900"])
    webbrowser.open(adresse)


def deja_ouvert():
    """Renvoie l'adresse du logiciel s'il tourne déjà."""
    a = lire_texte(os.path.join(BASE, "session.txt")).strip()
    if re.fullmatch(r"http://127\.0\.0\.1:\d+/", a):
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(a + "etat", timeout=2) as r:
                return a if "calcul" in json.load(r) else None
        except (OSError, ValueError):
            pass


def main():
    a = deja_ouvert()
    if a:
        return ouvrir(a)
    base = json.loads(lire_texte(os.path.join(APP, "paquet.json")))
    ok, texte = appliquer(base)
    if not ok and not os.path.isdir(DON):
        raise RuntimeError(texte)
    ok, texte = calculer()
    if not ok:
        raise RuntimeError(texte)
    serveur = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page)
    serveur.daemon_threads = True
    adresse = "http://127.0.0.1:%d/" % serveur.server_port
    with open(os.path.join(BASE, "session.txt"), "w") as f:
        f.write(adresse)
    threading.Thread(target=serveur.serve_forever, daemon=True).start()

    def regulier():
        while True:
            mettre_a_jour(False)
            time.sleep(3600)
    if not os.environ.get("ALERTE_HORS_LIGNE"):
        threading.Thread(target=regulier, daemon=True).start()
    fenetre = ouvrir(adresse)
    ferme = None
    while True:  # s'arrête quand la fenêtre est fermée
        time.sleep(3)
        if fenetre and fenetre.poll() is None:
            ferme = None
            continue
        ferme = ferme or time.time()
        # la fenêtre donne signe de vie toutes les 10 secondes, moins souvent si elle est réduite
        if time.time() - max(dernier_signe, ferme) > (90 if fenetre else 1800):
            break
    os.remove(os.path.join(BASE, "session.txt"))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        p = os.path.join(BASE, "erreur.txt")
        with open(p, "w", encoding="utf-8") as f:
            traceback.print_exc(file=f)
        if os.name == "nt" and not os.environ.get("ALERTE_SANS_FENETRE"):
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, "Le logiciel n'a pas pu démarrer.\nLe détail est dans :\n" + p, "Alerte Sénégal", 0x10)
        sys.exit(1)
