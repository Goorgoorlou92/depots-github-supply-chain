"""python logiciel/fabriquer.py DOSSIER_DE_TRAVAIL : fabrique AlerteSenegal.exe (sous Linux, macOS ou Windows).

Il faut Go. Télécharge Python pour Windows (nuget.org), d3 (registry.npmjs.org) et go-winres, puis assemble le tout.
"""
import hashlib, io, json, os, shutil, struct, subprocess, sys, tarfile, urllib.request, zipfile, zlib

LOG = os.path.dirname(os.path.abspath(__file__))
PROJET = os.path.dirname(LOG)
PY, D3 = "3.13.17", "7.9.0"
SOMMES = {"python.nupkg": "dce409744b088f94c6e37ba41f8100c384c27e029e843237364c602d30d475e5", "d3.tgz": "7e36605710a2ba54846797c8c6d888911341b215ae53257dc32a49a0b824355e"}
INUTILE = ("Lib/site-packages/", "Lib/ensurepip/", "Lib/test/", "Lib/idlelib/", "Lib/tkinter/", "Lib/turtledemo/", "Lib/lib2to3/", "Lib/pydoc_data/", "Lib/venv/", "Lib/sqlite3/", "include/", "libs/",
           "DLLs/_test", "DLLs/sqlite3", "DLLs/_sqlite3", "DLLs/tcl", "DLLs/tk", "DLLs/_tkinter", "DLLs/_ctypes_test")


def prendre(url, nom, travail):
    p = os.path.join(travail, nom)
    if not os.path.exists(p):
        with urllib.request.urlopen(url, timeout=120) as r, open(p, "wb") as f:
            shutil.copyfileobj(r, f)
    h = hashlib.sha256(open(p, "rb").read()).hexdigest()
    if h != SOMMES[nom]:
        sys.exit("%s n'a pas l'empreinte attendue : %s" % (nom, h))
    return p


def icone(taille=256):
    """Une courbe d'alerte blanche sur fond vert, en PNG, sans bibliothèque."""
    n, pts = taille, [(.16, .6), (.34, .6), (.44, .3), (.6, .76), (.69, .5), (.84, .5)]
    def dist(x, y):
        m = 9.0
        for (a, b), (c, d) in zip(pts, pts[1:]):
            t = max(0, min(1, ((x - a) * (c - a) + (y - b) * (d - b)) / ((c - a) ** 2 + (d - b) ** 2)))
            m = min(m, ((x - a - t * (c - a)) ** 2 + (y - b - t * (d - b)) ** 2) ** .5)
        return m
    L = []
    for j in range(n):
        l = bytearray(b"\0")
        for i in range(n):
            x, y = (i + .5) / n, (j + .5) / n
            q = max(0, abs(x - .5) - .28), max(0, abs(y - .5) - .28)
            fond = max(0, min(1, (.22 - (q[0] ** 2 + q[1] ** 2) ** .5) * n))
            trait = max(0, min(1, (.045 - dist(x, y)) * n))
            l += bytes(round(c + (255 - c) * trait) for c in (29, 77, 58)) + bytes([round(255 * fond)])
        L.append(bytes(l))
    b = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return b"\x89PNG\r\n\x1a\n" + b(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 6, 0, 0, 0)) + b(b"IDAT", zlib.compress(b"".join(L), 9)) + b(b"IEND", b"")


def main(travail):
    os.makedirs(travail, exist_ok=True)
    travail = os.path.abspath(travail)
    d = os.path.join(travail, "source")
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(os.path.join(d, "construit"))
    version = open(os.path.join(LOG, "version.txt")).read().strip()
    nu = prendre("https://api.nuget.org/v3-flatcontainer/python/%s/python.%s.nupkg" % (PY, PY), "python.nupkg", travail)
    with zipfile.ZipFile(nu) as z, zipfile.ZipFile(os.path.join(d, "construit", "python.zip"), "w", zipfile.ZIP_DEFLATED, compresslevel=9) as s:
        for i in z.infolist():
            n = i.filename.removeprefix("tools/")
            if i.filename.startswith("tools/") and not n.startswith(INUTILE) and not i.is_dir():
                s.writestr(zipfile.ZipInfo(n, i.date_time), z.read(i), zipfile.ZIP_DEFLATED, 9)  # date d'origine : même contenu, même empreinte
    with tarfile.open(prendre("https://registry.npmjs.org/d3/-/d3-%s.tgz" % D3, "d3.tgz", travail)) as t:
        d3, licence = t.extractfile("package/dist/d3.min.js").read(), t.extractfile("package/LICENSE").read()
    paquet = os.path.join(travail, "paquet.json")
    subprocess.run([sys.executable, "publier.py", "paquet", paquet], cwd=PROJET, check=True)
    with zipfile.ZipFile(os.path.join(d, "construit", "projet.zip"), "w", zipfile.ZIP_DEFLATED, compresslevel=9) as s:
        for n in ("moteur.py", "analyse.py", "prevision.py", "collecte.py", "maj.py", "test_moteur.py", "note_hebdo.py", "LISEZMOI.md", "page/index.html"):
            s.write(os.path.join(PROJET, n), n)
        for n in ("logiciel.py", "coquille.html", "version.txt"):
            s.write(os.path.join(LOG, n), "app/" + n)
        s.write(paquet, "app/paquet.json")
        s.writestr("app/d3.min.js", d3)
        s.writestr("app/d3.LICENSE.txt", licence)
    for n in ("main.go", "avertir_windows.go", "go.mod"):
        shutil.copy(os.path.join(LOG, n), d)
    os.makedirs(os.path.join(d, "winres"))
    with open(os.path.join(d, "winres", "icone.png"), "wb") as f:
        f.write(icone())
    infos = {"FileDescription": "Alerte Sénégal", "ProductName": "Alerte Sénégal", "FileVersion": version, "ProductVersion": version, "OriginalFilename": "AlerteSenegal.exe",
             "Comments": "Prototype. Ce n'est pas un système officiel."}
    with open(os.path.join(d, "winres", "winres.json"), "w", encoding="utf-8") as f:
        json.dump({"RT_GROUP_ICON": {"APP": {"0000": "icone.png"}},
                   "RT_MANIFEST": {"#1": {"0409": {"identity": {"name": "AlerteSenegal", "version": version + ".0"}, "description": "Alerte Sénégal", "minimum-os": "win10",
                                                  "execution-level": "as invoker", "dpi-awareness": "per monitor v2", "use-common-controls-v6": True}}},
                   "RT_VERSION": {"#1": {"0000": {"fixed": {"file_version": version + ".0", "product_version": version + ".0"}, "info": {"040C": infos}}}}}, f, ensure_ascii=False)
    outils = os.path.join(travail, "outils")
    subprocess.run(["go", "install", "github.com/tc-hib/go-winres@v0.3.3"], check=True, env={**os.environ, "GOBIN": outils, "GOFLAGS": "-mod=mod"}, cwd=travail)
    w = os.path.join(outils, "go-winres" + (".exe" if os.name == "nt" else ""))
    subprocess.run([w, "make", "--arch", "amd64"], cwd=d, check=True)
    exe = os.path.join(travail, "AlerteSenegal.exe")
    subprocess.run(["go", "build", "-trimpath", "-ldflags", "-s -w -H=windowsgui", "-o", exe, "."], cwd=d, check=True, env={**os.environ, "GOOS": "windows", "GOARCH": "amd64", "CGO_ENABLED": "0"})
    print(exe, round(os.path.getsize(exe) / 1e6, 1), "Mo", hashlib.sha256(open(exe, "rb").read()).hexdigest())


if __name__ == "__main__":
    main(sys.argv[1]) if len(sys.argv) == 2 else sys.exit(__doc__)
