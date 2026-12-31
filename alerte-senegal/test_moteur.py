"""python test_moteur.py : contrôles du moteur."""
import moteur as m

def serie(v): return [("%d-%02d" % (2000 + i // 12, i % 12 + 1), x, x) for i, x in enumerate(v)]

# 1. pas d'information du futur : changer la fin ne change pas les signaux d'avant
base = [100 + (i * 7) % 13 for i in range(120)]
assert m.signaux(serie(base))[:90] == m.signaux(serie(base[:102] + [999] * 18))[:90]
# 2. un doublement du prix déclenche une alerte, une chute non
assert m.signaux(serie(base + [250]))[-1]["alerte"] and not m.signaux(serie(base + [20]))[-1]["alerte"]
# 3. stock : sans choc il reste stable ; un mois sans importation coûte un mois d'importations
k = dict(conso_an=1200, import_an=600, prod_an=600, perte=0, remplacement=0, delai=2)
assert set(m.simuler(60, duree=4, **k)) == {60}
assert m.simuler(60, duree=4, suspension=1, **k)[1] == round(60 - 50 / 1200 * 365)
# 4. note de stock et niveaux
assert (m.note_stock(30), m.note_stock(120), m.niveau(75), m.niveau(44)) == (100, 0, "Critique", "Normal")
# 5. calcul complet : comptes cohérents, scores entre 0 et 100
s = m.main(); b = s["test_riz"][0]
assert b["alertes_justes"] + b["fausses_alertes"] == b["alertes"] and b["alertes_justes"] + b["hausses_ratees"] == b["hausses"]
assert all(r["score"] is None or 0 <= r["score"] <= 100 for r in s["alertes"])
# 6. électricité : perdre le Cap des Biches coûte exactement sa puissance ; plus de demande réduit la marge
F = {r["cle"]: r for r in m.lire("faits.csv")}
g = [x["marge_mw"] for x in m.marges(F)[1]]
assert abs(g[0] - g[1] - 240) <= 1 and g[3] < g[0]
# 7. budget : au baril d'équilibre, le besoin tombe sur le budget prévu ; un baril plus cher coûte plus
b = s["budget"]
assert all(x["besoin"] < y["besoin"] for x, y in zip(b, b[1:]))
eq = s["effets"][0]["baril_equilibre"]
assert all((x["ecart_budget"] > 0) == (x["baril_usd"] > eq) for x in b)
# 8. pétrole : un mois sans arrivage coûte 30 jours
c = [r["jours"] for r in s["scenarios_energie"] if r["serie"].endswith("90 jours")]
assert c[0] - c[1] == 30
# 9. indice des combustibles : moyenne 2025 = 100
i = [v for d, v, _ in m.series_fcfa()[0]["cout_electricite"] if d[:4] == "2025"]
assert abs(sum(i) / len(i) - 100) < 1e-6
# 10. exportations : c'est la baisse du cours qui alerte, pas la hausse
haut, bas = m.signaux(serie(base + [250])), m.signaux(serie(base + [20]))
assert not m.sens_risque(haut, "export")[-1]["alerte"] and m.sens_risque(bas, "export")[-1]["alerte"]
# 11. catalogue : identifiants uniques, chaque clé citée existe, aucun niveau critique avec une confiance faible
C = m.lire("filieres.csv"); ids = [f["id"] for f in C]
assert len(set(ids)) == len(ids) == len(s["alertes"])
assert all(k in F for f in C for k in [f["dep_cle"], f["stock_cle"], f["conc_cle"], *f["valeur_cles"].split("+")] if k)
assert not any(r["niveau"] == "Critique" and r["confiance"] == "Faible" for r in s["alertes"])
# 12. calendrier : la prochaine mise à jour est toujours après aujourd'hui
import datetime as dt
for j in range(400):
    x = dt.date(2026, 1, 1) + dt.timedelta(days=j)
    assert x < m.prochaine("semaine", x) <= x + dt.timedelta(days=7) and x < m.prochaine("mois", x) <= x + dt.timedelta(days=31)
# 13. entrée des données : on accepte le neuf et on écarte le douteux
import maj
K = {"fait": [dict(cle="a", valeur="10", unite="%", statut="publié", date="2026-01", source="s", url="https://x.sn")], "prix_ville": [], "commerce": [], "evenement": []}
c = lambda **k: maj.controler({**dict(type="fait", cle="a", valeur=11, unite="%", date="2026-02", source="s", url="https://x.sn/1"), **k}, K, {"riz"})[0]
assert c() == "Accepté" and c(valeur=60) == "À confirmer" and c(valeur=60, url2="https://y.sn") == "Accepté"
assert c(valeur=60, url2="https://x.sn/2") == "À confirmer"
assert {c(url=""), c(date="2025-12"), c(date="2099-01"), c(unite="MW"), c(cle="b"), c(valeur="abc"), c(valeur="nan"), c(valeur=10, date="2026-01")} == {"Refusé"}
# 14. évolution : le dernier mois est bien le choc du score, et rien ne dépend du futur
ev, der = {r["filiere"]: r["pression"] for r in s["evolution_filieres"]}, {r["id"]: r["choc"] for r in s["alertes"] if r["choc"] is not None}
assert ev == der and {r["id"] for r in s["tendances"]} == set(der) and all(0 <= r["pression"] <= 100 for r in s["evolution"])
import moteur
coupe = {k: v[:-6] for k, v in {k: m.signaux(x) for k, x in m.series_fcfa()[0].items()}.items()}
vieux = moteur.evolution(coupe, s["alertes"])[0]
assert vieux and vieux == s["evolution"][:len(vieux)]
# 15. lien entre deux prix : une avance de 4 mois est retrouvée, un hasard n'est jamais confirmé
import math, random, analyse, collecte
g = random.Random(7)
D = [analyse.decale("2026-12", k) for k in range(239, -1, -1)]
def marche(n):
    x, L = 0, []
    for _ in range(n):
        x += g.gauss(0, .04); L.append(100 * math.exp(x))
    return L
c = marche(244)
r = analyse.lien(dict(zip(D, c[4:])), dict(zip(D, [v * (1 + g.gauss(0, .01)) for v in c[:240]])))
assert r["avance_mois"] == 4 and r["verdict"] == "Confirmé" and 9 < r["effet_10"] < 11
hasard = [analyse.lien(dict(zip(D, marche(240))), dict(zip(D, marche(240))))["verdict"] for _ in range(60)]
assert hasard.count("Confirmé") <= 6, hasard.count("Confirmé")
# 16. grandes bases : parts cohérentes, port comparé au passé seulement, une lecture plus pauvre est refusée
if s["fournisseurs"]:
    assert all(0 < r["part_premier"] <= 100.5 and r["a_risque"] <= r["milliards"] * 1.005 for r in s["fournisseurs"])
    for c in {r["code"] for r in s["fournisseurs_pays"]}:
        assert sum(r["part"] for r in s["fournisseurs_pays"] if r["code"] == c) <= 100.6, c
    assert all(r["bas"] <= r["normal"] <= r["haut"] for r in s["port_rythme"]) and all(r["points"] >= 3 for r in s["bibliotheque"])
    assert len({r["serie"] for r in s["bibliotheque"]}) == len(s["bibliotheque"]) and all(1 <= r["place"] <= r["sur"] for r in s["voisins"])
import tempfile
garde = collecte.DON
with tempfile.TemporaryDirectory() as collecte.DON:
    L = [{"date": "2026-%02d" % m, "v": m} for m in range(1, 11)]
    assert collecte.ranger("x.csv", ["date", "v"], L, "date", ["date"]) == 10
    for mauvais in (L[:5], L[:9] + [{"date": "2026-09", "v": 1}], []):
        try:
            collecte.ranger("x.csv", ["date", "v"], mauvais, "date", ["date"]); assert False, "lecture pauvre acceptée"
        except ValueError:
            pass
    assert len(collecte.lire("x.csv")) == 10
collecte.DON = garde
# 17. prévisions : rien du futur, une méthode inutile est écartée, une tendance vraie est retrouvée, l'archive ne bouge pas
import prevision
L = [math.log(v) for v in marche(300)]
E1, E2 = prevision.essais(L[:260], 13, 0), prevision.essais(L, 13, 0)
assert E1 == E2[:len(E1)] and all(len(e["rien"]) == 14 for e in E1)
assert prevision.chemin(L, "rien", 3) == [L[-1]] * 3 and prevision.cible("2026-11") == 2027 and prevision.cible("2027-10") == 2027
def rappel():
    x, T = 0, []
    for _ in range(300):
        x = .9 * x + g.gauss(0, .06); T.append(5 + x)
    return T
assert sum(prevision.choisir(prevision.essais(rappel(), 13, 0), 13)["methode"] == "retour" for _ in range(10)) >= 8
assert sum(prevision.choisir(prevision.essais([math.log(v) for v in marche(300)], 13, 0), 13)["gain"] > 15 for _ in range(12)) <= 2
P = {r["serie"]: r for r in s["previsions"]}
assert P and all(r["bas"] <= r["centre"] <= r["haut"] and 0 <= r["couverture"] <= 100 and r["chance_hausse10"] + r["chance_baisse10"] <= 101 for r in P.values())
for r in s["previsions_mois"]:
    assert (r["reel"] is None) == (r["centre"] is not None) and (r["reel"] is not None or r["bas"] <= r["centre"] <= r["haut"])
assert all(r["chance"] is None or 0 <= r["chance"] <= 100 for r in s["previsions_risque"])
assert {r["serie"] for r in s["previsions_risque"]} <= set(P)
faux = [dict(edition="2026-01", serie="x", mois=m, depart=100, centre=110, bas=90, haut=120) for m in ("2026-01", "2026-02", "2026-03")]
assert prevision.suivi({"x": {"2026-01": 1, "2026-02": 110}}, faux) == [{"cle": "2026-01|x", "edition": "2026-01", "serie": "x", "mois": 1, "erreur": 0, "erreur_simple": 9.1, "dans": 1}]
for r in m.lire("previsions_institutions.csv"):
    assert r["url"].startswith("https://") and r["publie"] <= m.dt.date.today().isoformat() and math.isfinite(float(r["valeur"])), r
vues = [(r["edition"], r["serie"], r["mois"]) for r in m.lire("previsions_archive.csv")]
assert len(vues) == len(set(vues)) and all(mo > e for e, _, mo in vues)
print("17 contrôles réussis")
