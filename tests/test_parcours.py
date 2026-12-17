# -*- coding: utf-8 -*-
"""`harnais parcours` — la todo devient un parcours (0.20.12)."""
import datetime
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ICI, "..", "py"))
import parcours  # noqa: E402

LANCEUR = os.path.join(ICI, "..", "bin", "harnais")

TODO = """# Ce qui attend

## Parcours — Rapport des ventes

- [x] 1. Besoin — sortie : le oui de l'humain
- [>] 2. Inventaire — sortie : chaque source nommée
- [ ] 3. Modèle

## Plus tard

- [x] **Faite** et finie
      avec sa suite sur deux lignes
- [ ] Ouverte
- [X] Faite aussi
- [x] Rejouée ?constat par la fin de tour
      ↻ machine :: test -f x :: x existe
- [x] **Demandée dans le fil** — le 01/12 · cible 1a2b3c
- [~] En cours, reste
* [x] Étoile, sort

Texte libre qui reste.
"""


class Range(unittest.TestCase):

    def test_les_faites_sortent_le_reste_demeure(self):
        reste, sorti, longues = parcours.range_todo(TODO)
        self.assertEqual(sorti, ["- [x] **Faite** et finie\n      avec sa suite sur deux lignes",
                                 "- [X] Faite aussi", "* [x] Étoile, sort"])
        for garde in ("- [x] 1. Besoin", "- [>] 2. Inventaire", "- [ ] Ouverte", "?constat",
                      "↻ machine", "cible 1a2b3c", "- [~] En cours", "Texte libre qui reste.",
                      "## Plus tard", "## Parcours — Rapport des ventes"):
            self.assertIn(garde, reste, garde)
        self.assertNotIn("avec sa suite", reste)
        self.assertNotIn("Faite aussi", reste)
        self.assertEqual(longues, [])
        # Rien de perdu : ce qui reste et ce qui sort font toutes les lignes non vides.
        self.assertEqual(sorted(x for x in TODO.split("\n") if x.strip()),
                         sorted(x for x in (reste + "\n" + "\n".join(sorti)).split("\n") if x.strip()))

    def test_un_parcours_fini_sort_en_entier(self):
        t = "# T\n\n## Parcours — Fini\n\n- [x] Un\n- [x] Deux\n\n## Ensuite\n\n- [ ] Trois\n"
        reste, sorti, _ = parcours.range_todo(t)
        self.assertEqual(sorti, ["## Parcours — Fini\n\n- [x] Un\n- [x] Deux"])
        self.assertEqual(reste, "# T\n\n## Ensuite\n\n- [ ] Trois\n")
        # Un parcours en cours garde ses étapes cochées.
        t2 = t.replace("- [x] Deux", "- [ ] Deux")
        self.assertEqual(parcours.range_todo(t2)[1], [])
        # En fin de fichier aussi, jusqu'à sa dernière ligne.
        reste, sorti, _ = parcours.range_todo("# T\n\n## Parcours — Fin\n- [x] Un\n- [x] Deux")
        self.assertEqual(sorti, ["## Parcours — Fin\n- [x] Un\n- [x] Deux"])
        self.assertEqual(reste, "# T\n")

    def test_une_sous_tache_ouverte_reste(self):
        reste, sorti, _ = parcours.range_todo("- [x] Parent fini\n  - [ ] Enfant ouvert\n  suite de l'enfant\n")
        self.assertEqual(sorti, ["- [x] Parent fini"])
        self.assertIn("  - [ ] Enfant ouvert\n  suite de l'enfant", reste)

    def test_une_tache_trop_longue_est_signalee(self):
        t = "- [ ] " + "mot " * 300 + "\n- [ ] courte\n"
        self.assertEqual(len(parcours.range_todo(t)[2]), 1)
        self.assertEqual(parcours.range_todo("- [ ] " + "m" * 900 + "\n")[2], [])


class Commande(unittest.TestCase):

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.todo = os.path.join(self.d, "todo.md")
        with open(self.todo, "w", encoding="utf-8", newline="") as f:
            f.write(TODO)

    def lance(self, *a):
        o = subprocess.run(["sh", LANCEUR, "parcours"] + list(a), capture_output=True, timeout=60,
                           env=dict(os.environ, CLAUDE_PROJECT_DIR=self.d))
        return o.returncode, o.stdout.decode("utf-8"), o.stderr.decode("utf-8")

    def test_a_blanc_puis_go(self):
        code, out, _ = self.lance("range", self.todo)
        self.assertEqual(code, 0)
        self.assertIn("3 morceau(x) sortirai(en)t, 4 ligne(s) sur", out)
        self.assertIn("à blanc", out)
        with open(self.todo, encoding="utf-8") as f:
            self.assertEqual(f.read(), TODO, "à blanc, rien n'est écrit")
        self.assertFalse(os.path.exists(os.path.join(self.d, "todo-fait.md")))
        code, out, _ = self.lance("range", self.todo, "--go")
        self.assertEqual(code, 0, out)
        with open(os.path.join(self.d, "todo-fait.md"), encoding="utf-8") as f:
            fait = f.read()
        jour = datetime.date.today().strftime("%Y-%m-%d")
        self.assertIn("## Sorti le %s\n\n- [x] **Faite** et finie\n      avec sa suite" % jour, fait)
        with open(self.todo, encoding="utf-8") as f:
            self.assertNotIn("Faite aussi", f.read())
        # Une seconde fois : rien de plus ne sort, l'archive grandit sans s'écraser.
        code, out, _ = self.lance("range", self.todo, "--go")
        self.assertIn("0 morceau(x)", out)
        with open(os.path.join(self.d, "todo-fait.md"), encoding="utf-8") as f:
            self.assertEqual(f.read(), fait)
        # Une nouvelle tâche finie s'ajoute à l'archive, qui garde les précédentes.
        with open(self.todo, "a", encoding="utf-8") as f:
            f.write("- [x] Finie plus tard\n")
        self.lance("range", self.todo, "--go")
        with open(os.path.join(self.d, "todo-fait.md"), encoding="utf-8") as f:
            apres = f.read()
        self.assertTrue(apres.startswith(fait.rstrip("\n")), "l'archive n'est jamais écrasée")
        self.assertIn("- [x] Finie plus tard", apres)

    def test_une_todo_windows_garde_ses_fins_de_ligne(self):
        with open(self.todo, "w", encoding="utf-8", newline="") as f:
            f.write(TODO.replace("\n", "\r\n"))
        code, out, _ = self.lance("range", self.todo, "--go")
        self.assertIn("3 morceau(x)", out)
        for p in (self.todo, os.path.join(self.d, "todo-fait.md")):
            with open(p, "rb") as f:
                b = f.read()
            self.assertEqual(b.count(b"\n"), b.count(b"\r\n"), p)
        with open(self.todo, "rb") as f:
            self.assertNotIn(b"\r\n\r\n\r\n", f.read())

    def test_l_etape_et_les_erreurs(self):
        code, out, _ = self.lance(self.todo)
        self.assertEqual(code, 0)
        self.assertIn("parcours: Rapport des ventes · étape 2/3 Inventaire — sortie : chaque source nommée", out)
        code, _, err = self.lance("range", os.path.join(self.d, "absente.md"))
        self.assertEqual(code, 1)
        self.assertIn("pas de todo", err)


if __name__ == "__main__":
    unittest.main()
