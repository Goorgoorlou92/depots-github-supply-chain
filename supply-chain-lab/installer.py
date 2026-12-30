#!/usr/bin/env python3
"""Installe et configure le labo supply chain (Windows, macOS, Linux).

Prerequis : git et Python 3.11 a 3.13.
  python installer.py            -> monte-carlo + prediction des retards
  python installer.py --redhat   -> ajoute l'agent Red Hat (demande aussi Node.js 22)
"""
import os, shutil, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MC, AG, RH = "monte-carlo", "Agentic-SupplyChain-Decision-System", "ai-supply-chain-agent"
REPOS = {
    MC: ("https://github.com/samirsaci/monte-carlo", "c8291a4de2c3d427df1c995ab998a14dbc202d45"),
    AG: ("https://github.com/pattyish/Agentic-SupplyChain-Decision-System", "a54a710547c3e44f0a651fc1573d93116f344e4e"),
    RH: ("https://github.com/rh-ai-quickstart/ai-supply-chain-agent", "6fbff8ed164fe82cd4c84d09299a126843975968"),
}
ENV = {**os.environ, "MPLBACKEND": "Agg", "PYTHONUTF8": "1",
       "MLFLOW_DISABLE_AGENT_HINT": "1", "DISABLE_PANDERA_IMPORT_WARNING": "True"}


def run(*cmd, cwd):
    print("  $", " ".join(map(str, cmd)), flush=True)
    subprocess.run(list(map(str, cmd)), cwd=cwd, check=True, env=ENV)


def clone(name):
    url, commit = REPOS[name]
    dest = HERE / name
    if not dest.exists():
        run("git", "clone", "-q", url, dest, cwd=HERE)
        run("git", "checkout", "-q", commit, cwd=dest)  # version testee
    return dest


def venv(folder):
    py = folder / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not py.exists():
        run(sys.executable, "-m", "venv", folder / ".venv", cwd=folder)
    return py


def patch(path, old, new):
    text = path.read_text(encoding="utf-8")
    if new in text:
        return
    if old not in text:
        sys.exit(f"Correctif impossible : texte introuvable dans {path}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def main():
    if not (3, 11) <= sys.version_info[:2] <= (3, 13):
        sys.exit("Python 3.11, 3.12 ou 3.13 requis.")
    if not shutil.which("git"):
        sys.exit("git est requis : https://git-scm.com")

    print("== 1. monte-carlo")
    d = clone(MC)
    # 'yaml' s'appelle 'pyyaml' sur PyPI ; pulp 3+ n'a plus LpStatus
    (d / "requirements.txt").write_text("pandas\nnumpy\npulp<3\nmatplotlib\nopenpyxl\npyyaml\n")
    py = venv(d)
    run(py, "-m", "pip", "install", "-q", "-r", "requirements.txt", cwd=d)
    run(py, "monte_carlo_simulation.py", cwd=d)

    print("== 2. prediction des retards (gros telechargement)")
    d = clone(AG)
    (d / "constraints.txt").write_text("numba>=0.61\nllvmlite>=0.44\npandas<3\nscikit-learn<1.8\n")
    # bug : sort_values n'accepte pas errors=
    patch(d / "src/models/train_xgboost.py",
          '    df.sort_values("ship_date", inplace=True, errors="ignore")\n',
          '    if "ship_date" in df.columns:\n        df.sort_values("ship_date", inplace=True)\n')
    # donnees de demo figees fin 2025 : le seuil de 7 jours bloque tout
    patch(d / "configs/config.yaml", "max_allowed_freshness_days: 7\n",
          "max_allowed_freshness_days: 3650\n")
    py = venv(d)
    run(py, "-m", "pip", "install", "-q", "-r", "requirements.txt", "-c", "constraints.txt", cwd=d)
    run(py, "-m", "src.models.train_xgboost", cwd=d)
    run(py, "-m", "src.models.train_lstm", cwd=d)
    run(py, "-m", "pytest", "-q", cwd=d)

    if "--redhat" in sys.argv:
        print("== 3. agent Red Hat")
        npm = shutil.which("npm")
        if not npm:
            sys.exit("Node.js 22 est requis : https://nodejs.org")
        d = clone(RH)
        run("git", "submodule", "update", "--init", "--recursive", cwd=d)
        py = venv(d / "app/backend")
        run(py, "-m", "pip", "install", "-q", "-r", "requirements-dev.txt", cwd=d / "app/backend")
        run(npm, "install", "--no-audit", "--no-fund", cwd=d / "app/frontend")

    print(f"\nTermine. Tableau de bord :\n  cd \"{HERE / AG}\"\n  \"{venv(HERE / AG)}\" -m streamlit run dashboard/streamlit_app.py")


if __name__ == "__main__":
    main()
