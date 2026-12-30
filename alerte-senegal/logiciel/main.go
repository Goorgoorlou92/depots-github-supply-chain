// AlerteSenegal.exe : installe le logiciel dans le dossier de l'utilisateur, puis le lance.
// Tout est dans ce fichier : Python, le moteur, la page et la dernière base de données.
package main

import (
	"archive/zip"
	"bytes"
	"crypto/sha256"
	_ "embed"
	"encoding/hex"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
)

//go:embed construit/python.zip
var python []byte

//go:embed construit/projet.zip
var projet []byte

func empreinte(b []byte) string {
	s := sha256.Sum256(b)
	return hex.EncodeToString(s[:])[:16]
}

// extraire décompresse une archive. Aucun fichier ne peut sortir du dossier.
func extraire(b []byte, dossier string) error {
	z, err := zip.NewReader(bytes.NewReader(b), int64(len(b)))
	if err != nil {
		return err
	}
	for _, f := range z.File {
		if !filepath.IsLocal(f.Name) {
			return fmt.Errorf("chemin refusé : %s", f.Name)
		}
		p := filepath.Join(dossier, filepath.FromSlash(f.Name))
		if strings.HasSuffix(f.Name, "/") {
			continue
		}
		if err := os.MkdirAll(filepath.Dir(p), 0o755); err != nil {
			return err
		}
		if err := copier(f, p); err != nil {
			return err
		}
	}
	return nil
}

func copier(f *zip.File, p string) error {
	r, err := f.Open()
	if err != nil {
		return err
	}
	defer r.Close()
	w, err := os.Create(p)
	if err != nil {
		return err
	}
	if _, err = io.Copy(w, r); err != nil {
		w.Close()
		return err
	}
	return w.Close()
}

// installer n'écrit que si le contenu a changé. Le témoin est posé en dernier : une copie interrompue est refaite.
func installer(b []byte, dossier string) error {
	temoin := filepath.Join(dossier, ".installe")
	if t, err := os.ReadFile(temoin); err == nil && string(t) == empreinte(b) {
		return nil
	}
	if err := extraire(b, dossier); err != nil {
		return err
	}
	return os.WriteFile(temoin, []byte(empreinte(b)), 0o644)
}

func lancer() error {
	base := os.Getenv("ALERTE_BASE")
	if base == "" {
		local := os.Getenv("LOCALAPPDATA")
		if local == "" {
			return fmt.Errorf("dossier LOCALAPPDATA introuvable")
		}
		base = filepath.Join(local, "AlerteSenegal")
	}
	py := filepath.Join(base, "python-"+empreinte(python))
	pr := filepath.Join(base, "projet")
	if err := installer(python, py); err != nil {
		return err
	}
	if err := installer(projet, pr); err != nil {
		return err
	}
	// les anciennes versions de Python ne servent plus
	vieux, _ := filepath.Glob(filepath.Join(base, "python-*"))
	for _, v := range vieux {
		if v != py {
			os.RemoveAll(v)
		}
	}
	var env []string
	for _, e := range os.Environ() {
		if !strings.HasPrefix(strings.ToUpper(e), "PYTHON") {
			env = append(env, e)
		}
	}
	c := exec.Command(filepath.Join(py, "pythonw.exe"), "-s", filepath.Join(pr, "app", "logiciel.py"))
	c.Dir = pr
	c.Env = append(env, "PYTHONUTF8=1", "ALERTE_BASE="+base)
	return c.Start()
}

func main() {
	if err := lancer(); err != nil {
		avertir("Le logiciel n'a pas pu démarrer.\n\n" + err.Error())
		os.Exit(1)
	}
}
