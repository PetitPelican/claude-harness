# -*- coding: utf-8 -*-
"""L'état court (lot 3.5, 21/12/2026) : on ne ferme pas un chantier sans avoir
touché l'état (garde B22) ; un état au-delà de 40 lignes se range en archive,
rien n'est effacé."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ICI, "..", "py"))

import etat  # noqa: E402


def ecris(base, rel, texte):
    p = os.path.join(base, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="") as h:
        h.write(texte)
    return p


OUVERT = ("# todo\n\n## Parcours — Le chantier A\n- [x] 1. une étape — sortie : x\n"
          "- [>] 2. une autre — sortie : y\n")
CLOS = OUVERT.replace("[>] 2.", "[x] 2.")
AUTRE = "# todo\n\n## Parcours — Le chantier B\n- [>] 1. une étape — sortie : x\n"
ETAT = "---\nmaj: 2026-12-21\nsante: vert\njalon: x\n---\n\n# État\n\nOù on en est.\n"


class Base(unittest.TestCase):
    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp(prefix="essai-etat-"))
        self.env = mock.patch.dict(os.environ, {
            "CLAUDE_PLUGIN_DATA": os.path.join(self.d, "data"),
            "HOME": os.path.join(self.d, "maison"), "USERPROFILE": os.path.join(self.d, "maison")})
        self.env.start()
        self.a = os.path.join(self.d, "atelier", "Alpha")
        subprocess.run(["git", "init", "-q", "-b", "main", self.a], check=True)
        ecris(self.a, ".claude/settings.json", '{"enabledPlugins":{"harnais@atelier":true}}')
        ecris(self.a, "brain/fact/base.md", "---\ncap: x\n---\n\n## Nature\nx\n")
        self.state = ecris(self.a, "brain/mind/state.md", ETAT)
        self.todo = ecris(self.a, "brain/mind/todo.md", OUVERT)

    def tearDown(self):
        self.env.stop()
        shutil.rmtree(self.d, ignore_errors=True)

    def date_etat(self, quand):
        os.utime(self.state, (quand, quand))


class Cloture(Base):
    def test_un_chantier_clos_sans_toucher_l_etat_est_rappele_jusqu_a_ce_qu_il_bouge(self):
        self.date_etat(1000)
        self.assertIsNone(etat.cloture(self.a, OUVERT, self.state, maintenant=2000), "ouvert : rien")
        self.assertEqual(etat.cloture(self.a, CLOS, self.state, maintenant=3000), "Le chantier A")
        self.assertEqual(etat.cloture(self.a, CLOS, self.state, maintenant=4000), "Le chantier A",
                         "tant que l'état n'a pas bougé, le chantier reste dû")
        self.date_etat(3500)
        self.assertIsNone(etat.cloture(self.a, CLOS, self.state, maintenant=5000), "l'état a bougé")
        self.date_etat(1000)
        self.assertIsNone(etat.cloture(self.a, CLOS, self.state, maintenant=6000),
                          "une fois réglé, le chantier n'est plus dû")

    def test_l_etat_touche_dans_le_tour_qui_clot_suffit(self):
        self.date_etat(1000)
        self.assertIsNone(etat.cloture(self.a, OUVERT, self.state, maintenant=2000))
        self.date_etat(2500)
        self.assertIsNone(etat.cloture(self.a, CLOS, self.state, maintenant=3000))
        self.date_etat(1999)
        self.assertIsNone(etat.cloture(self.a, OUVERT.replace("A", "C"), self.state, maintenant=4000),
                          "TÉMOIN : un chantier neuf s'ouvre")
        self.assertEqual(etat.cloture(self.a, CLOS.replace("A", "C"), self.state, maintenant=5000),
                         "Le chantier C", "TÉMOIN : un état plus ancien que le dernier tour ouvert")

    def test_un_chantier_deja_clos_au_premier_passage_est_amnistie(self):
        self.date_etat(1000)
        self.assertIsNone(etat.cloture(self.a, CLOS, self.state, maintenant=3000))
        self.assertIsNone(etat.cloture(self.a, "# todo\n", self.state, maintenant=3000))

    def test_un_chantier_range_ou_remplace_par_un_autre_est_clos(self):
        self.date_etat(1000)
        etat.cloture(self.a, OUVERT, self.state, maintenant=2000)
        self.assertEqual(etat.cloture(self.a, AUTRE, self.state, maintenant=3000), "Le chantier A",
                         "la section rangée, un autre chantier ouvert : A s'est clos")
        self.assertIsNone(etat.cloture(self.a, AUTRE, self.state, maintenant=4000),
                          "B est désormais le chantier suivi, et il est ouvert")
        etat.cloture(self.a, OUVERT.replace("A", "D"), self.state, maintenant=5000)
        self.assertEqual(etat.cloture(self.a, "# todo\n", self.state, maintenant=6000), "Le chantier D",
                         "la section rangée, plus de parcours : D s'est clos")

    def test_chaque_agent_a_son_temoin(self):
        b = os.path.join(self.d, "atelier", "Beta")
        os.makedirs(b)
        self.date_etat(1000)
        etat.cloture(self.a, OUVERT, self.state, maintenant=2000)
        self.assertIsNone(etat.cloture(b, CLOS, self.state, maintenant=3000), "Beta n'a rien ouvert")
        self.assertEqual(etat.cloture(self.a, CLOS, self.state, maintenant=3000), "Le chantier A")


class GardeDeFinDeTour(Base):
    MARQUE = "est clos, mais l'état n'a pas bougé"

    def fin_de_tour(self, session="s1"):
        main = os.path.join(ICI, "..", "py", "main.py")
        tr = ecris(self.d, "tr/%s.jsonl" % session,
                   json.dumps({"type": "user", "message": {"content": "on avance"}}) + "\n")
        r = subprocess.run([sys.executable, main, "attente"], cwd=self.a, capture_output=True,
                           input=json.dumps({"session_id": session, "hook_event_name": "Stop",
                                             "transcript_path": tr}).encode(),
                           env=dict(os.environ, PYTHONUTF8="1", CLAUDE_PROJECT_DIR=self.a))
        return r.returncode, r.stderr.decode("utf-8", "replace")

    def test_B22_la_cloture_sans_etat_renvoie_une_fois_par_session(self):
        self.assertIn(self.MARQUE, etat.MSG_B22)
        code, err = self.fin_de_tour("s0")
        self.assertNotIn(self.MARQUE, err, "TÉMOIN : le chantier est ouvert")
        self.date_etat(time.time() - 3600)
        ecris(self.a, "brain/mind/todo.md", CLOS)
        code, err = self.fin_de_tour()
        self.assertEqual(code, 2, err)
        self.assertIn("« Le chantier A » " + self.MARQUE, err)
        self.assertIn("state.md", err)
        self.assertNotIn("harnais etat range", err, "8 lignes : pas de plafond dépassé")
        code, err = self.fin_de_tour()
        self.assertNotIn(self.MARQUE, err, "une fois par session")
        self.assertIn(self.MARQUE, self.fin_de_tour("s2")[1], "une autre session : encore dû")
        ecris(self.a, "brain/mind/state.md", ETAT + "\n".join("ligne %d" % i for i in range(40)) + "\n")
        code, err = self.fin_de_tour("s3")
        self.assertNotIn(self.MARQUE, err, "l'état a bougé")

    def test_B22_dit_le_plafond_quand_l_etat_le_depasse(self):
        self.fin_de_tour("s0")
        ecris(self.a, "brain/mind/state.md", ETAT + "\n".join("ligne %d" % i for i in range(40)) + "\n")
        self.date_etat(time.time() - 3600)
        ecris(self.a, "brain/mind/todo.md", CLOS)
        code, err = self.fin_de_tour()
        self.assertIn(self.MARQUE, err)
        self.assertIn("49 lignes pour un plafond de 40", err)
        self.assertIn("harnais etat range", err)


class Briefing(Base):
    """Lot 3.5 : plus d'alarme « TIÈDE » ni « PÉRIMÉ » ; l'âge reste dit."""

    def ligne(self, maj):
        import briefing
        ecris(self.a, "brain/mind/state.md", ETAT.replace("2026-12-21", maj))
        with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": self.a}):
            b = briefing.compose(self.a, self.a, "s")
        return [l for l in b.split("\n") if l.startswith("état   : ")][0]

    def test_l_age_sans_alarme(self):
        import datetime
        il_y_a = (datetime.date.today() - datetime.timedelta(days=60)).isoformat()
        l = self.ligne(il_y_a)
        self.assertTrue(l.startswith("état   : maj il y a 60 j · santé vert"), l)
        self.assertNotIn("PÉRIMÉ", l)
        l = self.ligne((datetime.date.today() - datetime.timedelta(days=12)).isoformat())
        self.assertTrue(l.startswith("état   : maj il y a 12 j"), l)
        self.assertNotIn("TIÈDE", l)
        self.assertTrue(self.ligne(datetime.date.today().isoformat()).startswith("état   : maj il y a 0 j"))
        self.assertTrue(self.ligne("2026-02-30").startswith("état   : EN-TÊTE ILLISIBLE · santé"),
                        "un en-tête illisible reste dit : c'est une panne")


LONG = ("---\nmaj: 2026-12-21\nsante: vert\njalon: x\n---\n\n# État\n\n"
        "## A\n" + "".join("a%d\n" % i for i in range(20)) + "\n"
        "## B\n" + "".join("b%d\n" % i for i in range(20)) + "\n"
        "## C\n" + "".join("c%d\n" % i for i in range(10)))


class Range(Base):
    def lance(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": self.a}), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = etat.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def archive(self):
        return os.path.join(self.a, "docs", "etat-archive.md")

    def test_le_decoupage_garde_les_premieres_sections_et_rien_ne_se_perd(self):
        garde, sort = etat.decoupe(LONG)
        self.assertTrue(garde.startswith("---\nmaj: 2026-12-21"))
        self.assertIn("## A\na0\n", garde)
        self.assertNotIn("## B", garde)
        self.assertLessEqual(len(garde.splitlines()), etat.ETAT_MAX)
        self.assertEqual([s.splitlines()[0] for s in sort], ["## B", "## C"])
        self.assertEqual(sorted((garde + "".join(sort)).split()), sorted(LONG.split()), "rien ne se perd")
        self.assertEqual(etat.decoupe(ETAT), (ETAT, []), "court : rien ne sort")

    def test_a_blanc_rien_ne_bouge(self):
        ecris(self.a, "brain/mind/state.md", LONG)
        code, out, _ = self.lance("range")
        self.assertEqual(code, 0)
        self.assertIn("2 section(s) partiraient", out)
        self.assertIn("## B", out)
        self.assertIn("À blanc", out)
        self.assertEqual(open(self.state, encoding="utf-8").read(), LONG)
        self.assertFalse(os.path.exists(self.archive()))

    def test_go_archive_le_surplus_date_et_rien_ne_se_perd(self):
        ecris(self.a, "brain/mind/state.md", LONG)
        code, out, _ = self.lance("range", "--go")
        self.assertEqual(code, 0, out)
        reste = open(self.state, encoding="utf-8").read()
        arch = open(self.archive(), encoding="utf-8").read()
        self.assertLessEqual(len(reste.splitlines()), etat.ETAT_MAX)
        self.assertIn("## Archivé le ", arch)
        self.assertIn("depuis l'état", arch)
        self.assertIn("## B\nb0\n", arch)
        self.assertIn("c9", arch)
        self.assertNotIn("## B", reste)
        self.lance("range", "--go")
        self.assertEqual(open(self.archive(), encoding="utf-8").read(), arch, "rien de plus à ranger")
        ecris(self.a, "brain/mind/state.md", reste + "\n## D\n" + "".join("d%d\n" % i for i in range(30)))
        self.lance("range", "--go")
        arch2 = open(self.archive(), encoding="utf-8").read()
        self.assertTrue(arch2.startswith(arch), "l'archive s'allonge, elle ne s'écrase pas")
        self.assertIn("d29", arch2)

    def test_une_premiere_section_trop_longue_se_resume_a_la_main(self):
        trop = "---\nmaj: 2026-12-21\n---\n\n## Phase\n" + "".join("p%d\n" % i for i in range(60))
        ecris(self.a, "brain/mind/state.md", trop)
        code, out, _ = self.lance("range", "--go")
        self.assertEqual(code, 0)
        self.assertIn("résume-la à la main", out)
        self.assertEqual(open(self.state, encoding="utf-8").read(), trop, "rien n'est coupé au milieu")
        self.assertFalse(os.path.exists(self.archive()))


if __name__ == "__main__":
    unittest.main()
