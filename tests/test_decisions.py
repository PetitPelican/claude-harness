# -*- coding: utf-8 -*-
"""Les décisions (lot 3.6, 21/12/2026) : une entrée de plus de 90 jours passe en
archive par année ; une ligne d'index reste ; rien n'est effacé."""
import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ICI, "..", "py"))

import decisions  # noqa: E402

JOUR = "2026-12-21"
TEXTE = ("# Décisions\n\nLe pourquoi de chaque choix.\n\n"
         "## 2025-11-02 — Une décision de l'an passé\n\nPourquoi : a.\nAlternative : b.\n\n"
         "## 2026-08-03 — Une décision d'août\n\nPourquoi : c.\n\n"
         "## 15/09/2026 — Une décision de septembre, à la française\n\nPourquoi : d.\n\n"
         "## Points ouverts — sans date\n\nUn point.\n\n"
         "## 03/12 — Une date sans année\n\nPourquoi : e.\n\n"
         "## 2026-12-01 — Une décision récente\n\nPourquoi : f.\n")


def lignes_pleines(t):
    return sorted(l for l in t.splitlines() if l.strip())


class Decoupe(unittest.TestCase):
    def test_au_dela_de_90_jours_par_annee_et_rien_ne_se_perd(self):
        reste, archives = decisions.decoupe(TEXTE, JOUR)
        self.assertEqual(sorted(archives), ["2025", "2026"])
        self.assertIn("## 2025-11-02 — Une décision de l'an passé\n\nPourquoi : a.", archives["2025"])
        self.assertIn("## 2026-08-03 — Une décision d'août", archives["2026"])
        self.assertIn("## 15/09/2026 — Une décision de septembre", archives["2026"],
                      "97 jours : la forme JJ/MM/AAAA se lit aussi")
        for garde in ("## Points ouverts — sans date", "## 03/12 — Une date sans année",
                      "## 2026-12-01 — Une décision récente", "# Décisions", "Le pourquoi de chaque choix."):
            self.assertIn(garde + "\n", reste, garde)
        self.assertNotIn("Pourquoi : a.", reste)
        self.assertIn("- 2025-11-02 — Une décision de l'an passé → `decisions-archive-2025.md`", reste)
        self.assertIn("- 15/09/2026 — Une décision de septembre, à la française → `decisions-archive-2026.md`",
                      reste)
        index = [l for l in reste.splitlines() if l.startswith("- ") and "→ `decisions-archive-" in l]
        self.assertEqual(len(index), 3, "une ligne d'index par décision archivée")
        sans_index = "\n".join(l for l in reste.splitlines()
                               if l not in index and l != decisions.INDEX)
        self.assertEqual(lignes_pleines(sans_index + "\n" + "".join(archives.values())),
                         lignes_pleines(TEXTE), "rien ne se perd, rien ne s'ajoute")

    def test_90_jours_tout_juste_reste(self):
        t = "# D\n\n## 2026-09-22 — Pile 90 jours\n\nx\n\n## 2026-09-21 — 91 jours\n\ny\n"
        reste, archives = decisions.decoupe(t, JOUR)
        self.assertIn("## 2026-09-22 — Pile 90 jours", reste)
        self.assertIn("## 2026-09-21 — 91 jours", archives["2026"])

    def test_rien_d_ancien_rien_ne_bouge(self):
        t = "# D\n\n## 2026-12-01 — Récente\n\nx\n"
        self.assertEqual(decisions.decoupe(t, JOUR), (t, {}))

    def test_une_date_impossible_ne_sort_pas(self):
        t = "# D\n\n## 2026-02-30 — Impossible\n\nx\n\n## 31/04/2025 — Impossible aussi\n\ny\n"
        self.assertEqual(decisions.decoupe(t, JOUR)[1], {})
        t = "# D\n\n## 15/09/26 — Année sur deux chiffres, ambiguë\n\nx\n"
        self.assertEqual(decisions.decoupe(t, JOUR)[1], {}, "l'an 26 ? ambigu : reste")
        self.assertEqual(list(decisions.decoupe(t.replace("/26 ", "/2025 "), JOUR)[1]), ["2025"],
                         "TÉMOIN : la même, l'année entière, sort")

    def test_l_index_existant_s_allonge(self):
        reste, _ = decisions.decoupe(TEXTE, JOUR)
        plus = reste.replace("## 2026-12-01 — Une décision récente", "## 2026-09-01 — Devenue ancienne")
        reste2, archives2 = decisions.decoupe(plus, JOUR)
        self.assertEqual(reste2.count(decisions.INDEX), 1, "un seul index")
        self.assertIn("- 2025-11-02 — Une décision de l'an passé → `decisions-archive-2025.md`", reste2)
        self.assertIn("- 2026-09-01 — Devenue ancienne → `decisions-archive-2026.md`", reste2)
        self.assertEqual(list(archives2), ["2026"])


class Commande(unittest.TestCase):
    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp(prefix="essai-decisions-"))
        self.a = os.path.join(self.d, "Alpha")
        subprocess.run(["git", "init", "-q", "-b", "main", self.a], check=True)
        self.f = os.path.join(self.a, "docs", "decisions.md")
        os.makedirs(os.path.dirname(self.f))
        with open(self.f, "w", encoding="utf-8", newline="") as h:
            h.write(TEXTE)

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def lance(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": self.a}), \
                mock.patch.object(decisions, "_aujourdhui", return_value=JOUR), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = decisions.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def lis(self, nom):
        with open(os.path.join(self.a, "docs", nom), encoding="utf-8") as h:
            return h.read()

    def test_a_blanc_rien_ne_bouge(self):
        code, out, _ = self.lance("range")
        self.assertEqual(code, 0)
        self.assertIn("3 décision(s) de plus de 90 jours", out)
        self.assertIn("decisions-archive-2025.md (1)", out)
        self.assertIn("decisions-archive-2026.md (2)", out)
        self.assertIn("À blanc", out)
        self.assertEqual(self.lis("decisions.md"), TEXTE)
        self.assertFalse(os.path.exists(os.path.join(self.a, "docs", "decisions-archive-2026.md")))

    def test_go_archive_et_une_seconde_fois_ajoute(self):
        code, out, _ = self.lance("range", "--go")
        self.assertEqual(code, 0, out)
        a26 = self.lis("decisions-archive-2026.md")
        self.assertTrue(a26.startswith("# Décisions archivées — 2026\n"))
        self.assertIn("## 2026-08-03 — Une décision d'août\n\nPourquoi : c.", a26)
        self.assertIn("Pourquoi : a.", self.lis("decisions-archive-2025.md"))
        self.assertNotIn("Pourquoi : c.", self.lis("decisions.md"))
        self.assertIn(decisions.INDEX, self.lis("decisions.md"))
        code, out, _ = self.lance("range", "--go")
        self.assertIn("rien à archiver", out)
        self.assertEqual(self.lis("decisions-archive-2026.md"), a26)
        with open(self.f, "a", encoding="utf-8", newline="") as h:
            h.write("\n## 2026-09-01 — Une autre ancienne\n\nPourquoi : g.\n")
        self.lance("range", "--go")
        a26b = self.lis("decisions-archive-2026.md")
        self.assertTrue(a26b.startswith(a26), "l'archive s'allonge, elle ne s'écrase pas")
        self.assertIn("Pourquoi : g.", a26b)

    def test_un_decoupage_qui_perdrait_une_ligne_n_ecrit_rien(self):
        vrai = decisions.decoupe

        def perd(texte, jour, jours=90):
            reste, archives = vrai(texte, jour, jours)
            return reste.replace("Le pourquoi de chaque choix.\n", ""), archives
        with mock.patch.object(decisions, "decoupe", perd):
            code, _, err = self.lance("range", "--go")
        self.assertEqual(code, 2)
        self.assertIn("perdrait ou doublerait", err)
        self.assertEqual(self.lis("decisions.md"), TEXTE)
        self.assertFalse(os.path.exists(os.path.join(self.a, "docs", "decisions-archive-2026.md")))
        code, _, _ = self.lance("range", "--go")
        self.assertEqual(code, 0, "TÉMOIN : le vrai découpage écrit")

    def test_sans_fichier_de_decisions(self):
        os.remove(self.f)
        code, _, err = self.lance("range")
        self.assertEqual(code, 2)
        self.assertIn("pas de décisions", err)

    def test_compte_pour_la_mesure(self):
        self.assertEqual(decisions.a_archiver(self.f, JOUR), 3)
        self.assertEqual(decisions.a_archiver(os.path.join(self.d, "absent.md"), JOUR), None)


if __name__ == "__main__":
    unittest.main()
