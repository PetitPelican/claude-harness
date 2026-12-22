# -*- coding: utf-8 -*-
"""`harnais relis` (lot 6, 21/12/2026) : la relecture à contexte neuf, contrôle de la
dernière étape d'un parcours de code. Le juge n'est jamais lancé pour de vrai ici :
`relecture._lance` est remplacé, et chaque essai dit ce qu'il a reçu."""
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "py"))
import relecture  # noqa: E402


def _git(d, *a):
    subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@t"] + list(a),
                   capture_output=True, check=True)


def _ecris(d, f, t):
    p = os.path.join(d, f)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as h:
        h.write(t)


class Base(unittest.TestCase):

    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp(prefix="relis-"))
        self.addCleanup(shutil.rmtree, self.d, True)
        self.data = os.path.join(self.d, "data")
        self.depot = os.path.join(self.d, "projet")
        os.makedirs(self.depot)
        _git(self.depot, "init", "-q", "-b", "main")
        _ecris(self.depot, "a.py", "def f():\n    return 1\n")
        _git(self.depot, "add", "-A")
        _git(self.depot, "commit", "-qm", "socle")
        _git(self.depot, "checkout", "-q", "-b", "travail")
        env = {"CLAUDE_PLUGIN_DATA": self.data, "CLAUDE_PROJECT_DIR": self.depot,
               "HARNAIS_FORFAIT": "max"}
        p = mock.patch.dict(os.environ, env)
        p.start()
        self.addCleanup(p.stop)
        self.recus = []
        self.reponse = "CONFIRME"

        def faux(argv, texte, cwd, env, delai):
            self.recus.append({"argv": argv, "texte": texte, "cwd": cwd, "env": env,
                               "vide": os.path.isdir(cwd) and os.listdir(cwd) in ([], [".git"]),
                               "git": os.path.isdir(os.path.join(cwd, ".git"))})
            return 0, self.reponse
        p2 = mock.patch.object(relecture, "_lance", side_effect=faux)
        p2.start()
        self.addCleanup(p2.stop)
        p3 = mock.patch.object(relecture, "executable", return_value="claude-essai")
        p3.start()
        self.addCleanup(p3.stop)

    def relis(self, *args):
        out = io.StringIO()
        with redirect_stdout(out):
            code = relecture.relis(["--depot", self.depot] + list(args))
        return code, out.getvalue()


class Relis(Base):

    def test_rien_a_relire_n_est_pas_un_succes(self):
        code, out = self.relis("--base", "main")
        self.assertEqual(code, 2)
        self.assertIn("rien à relire", out)
        self.assertEqual(self.recus, [], "aucun juge lancé")

    def test_le_juge_recoit_le_diff_et_ses_criteres_par_l_entree(self):
        _ecris(self.depot, "a.py", "def f():\n    return 2\n")
        _git(self.depot, "commit", "-qam", "deux")
        _ecris(self.depot, "b.py", "x = 3\n")
        _git(self.depot, "add", "b.py")                       # indexé, pas commité
        code, out = self.relis("--base", "main")
        self.assertEqual(code, 0)
        self.assertIn("CONFIRME", out)
        self.assertEqual(len(self.recus), 1)
        r = self.recus[0]
        self.assertIn("+    return 2", r["texte"], "le commité depuis la base")
        self.assertIn("+x = 3", r["texte"], "l'indexé aussi")
        self.assertIn("Ce que le relecteur de code juge", r["texte"], "ses critères livrés")
        self.assertNotIn(r["texte"], r["argv"], "jamais en argument : la ligne de commande "
                         "Windows s'arrête à 32 767 caractères")
        self.assertEqual(r["argv"][:2], ["claude-essai", "-p"])
        self.assertIn("opus", r["argv"], "le modèle du forfait")
        self.assertNotEqual(os.path.realpath(r["cwd"]), self.depot,
                            "contexte neuf : ni le CLAUDE.md ni la mémoire du projet")
        self.assertTrue(r["vide"], "le juge tourne dans un dossier vide")
        self.assertFalse(os.path.exists(r["cwd"]), "et ce dossier est retiré ensuite")
        self.assertNotIn("CLAUDE_PROJECT_DIR", r["env"], "rien ne mène au projet")
        self.assertEqual(r["env"].get("HARNAIS_JUGE"), "1")
        # L'isolement mesuré le 21/12/2026 : ni outil, ni MCP, ni réglages de
        # l'utilisateur, ni CLAUDE.md, et un dépôt neuf (donc sans mémoire).
        a = r["argv"]
        self.assertEqual(a[a.index("--tools") + 1], "")
        self.assertIn("--strict-mcp-config", a)
        self.assertEqual(a[a.index("--setting-sources") + 1], "project,local")
        self.assertEqual(r["env"].get("CLAUDE_CODE_DISABLE_CLAUDE_MDS"), "1")
        self.assertTrue(r["git"], "le dossier du juge est un dépôt neuf : sa propre racine")

    def test_un_contredit_echoue_et_rend_ses_retours(self):
        _ecris(self.depot, "a.py", "def f():\n    return 2\n")
        self.reponse = "CONTREDIT l'essai neuf ne vérifie rien\n- a.py:2 — valeur en dur"
        code, out = self.relis()                                # sans base : le non-commité
        self.assertEqual(code, 1)
        self.assertIn("CONTREDIT l'essai neuf ne vérifie rien", out)
        self.assertIn("a.py:2", out, "les retours suivent le verdict")
        self.reponse = "Peut-être."
        self.assertEqual(self.relis()[0], 1, "une réponse hors jeu n'est jamais un accord")
        self.reponse = "CONFIRME — rien de bloquant\n- a.py:2 — un nom à revoir"
        code, out = self.relis()
        self.assertEqual(code, 0, "un CONFIRME suivi de texte reste un accord")
        self.assertIn("un nom à revoir", out, "ses retours aussi")

    def test_avec_depot_le_parcours_est_celui_du_depot(self):
        _ecris(self.depot, "brain/mind/todo.md",
               "# todo\n\n## Parcours — Celui du dépôt\n\n- [>] 1. Une — sortie : x\n")
        _ecris(self.depot, "a.py", "def f():\n    return 2\n")
        ailleurs = os.path.join(self.d, "ailleurs")
        _ecris(ailleurs, "brain/mind/todo.md",
               "# todo\n\n## Parcours — Celui d'ailleurs\n\n- [>] 1. Une — sortie : y\n")
        with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": ailleurs}):
            self.relis()
        t = self.recus[0]["texte"]
        self.assertIn("Celui du dépôt", t)
        self.assertNotIn("Celui d'ailleurs", t)

    def test_le_parcours_en_cours_accompagne_le_diff(self):
        _ecris(self.depot, "brain/mind/todo.md",
               "# todo\n\n## Parcours — Export du rapport\n\n"
               "- [x] 1. Besoin ⏸ — sortie : un export CSV par mois\n"
               "- [>] 6. Contre-expertise — sortie : relecture\n\n## Autre\n- [ ] hors sujet\n")
        _ecris(self.depot, "a.py", "def f():\n    return 2\n")
        self.relis("--todo", os.path.join(self.depot, "brain/mind/todo.md"))
        t = self.recus[0]["texte"]
        self.assertIn("un export CSV par mois", t)
        self.assertNotIn("hors sujet", t, "la section du parcours seulement")

    def test_un_chemin_restreint_la_relecture(self):
        _ecris(self.depot, "a.py", "def f():\n    return 2\n")
        _ecris(self.depot, "c/d.py", "y = 1\n")
        _git(self.depot, "add", "-A")
        self.relis("--", "c")
        t = self.recus[0]["texte"]
        self.assertIn("+y = 1", t)
        self.assertNotIn("return 2", t)

    def test_les_fichiers_non_suivis_sont_nommes_non_relus(self):
        _ecris(self.depot, "a.py", "def f():\n    return 2\n")
        _ecris(self.depot, "neuf.py", "z = 1\n")
        code, out = self.relis()
        self.assertIn("neuf.py", out)
        self.assertIn("non relu", out)
        self.assertNotIn("z = 1", self.recus[0]["texte"])

    def test_trop_long_se_decoupe(self):
        _ecris(self.depot, "a.py", "x = 1\n" * (relecture.DIFF_MAX // 4))
        code, out = self.relis()
        self.assertEqual(code, 2)
        self.assertIn("trop long", out)
        self.assertEqual(self.recus, [])

    def test_un_juge_qui_ne_demarre_pas_ne_consomme_pas_le_plafond(self):
        _ecris(self.depot, "a.py", "def f():\n    return 2\n")
        with mock.patch.object(relecture, "executable", return_value=None):
            code, out = self.relis()
        self.assertEqual(code, 1)
        self.assertIn("introuvable", out)
        dossier = os.path.join(self.data, "relecture")
        self.assertEqual(relecture.compteur_jour(dossier)[1], 0)

    def test_sans_depot_neuf_pas_de_juge(self):
        _ecris(self.depot, "a.py", "def f():\n    return 2\n")
        vrai = subprocess.run

        def git_casse(argv, *a, **k):
            if argv[:2] == ["git", "init"]:
                return subprocess.CompletedProcess(argv, 128, b"", b"")
            return vrai(argv, *a, **k)
        with mock.patch.object(relecture.subprocess, "run", side_effect=git_casse):
            code, out = self.relis()
        self.assertEqual(code, 1)
        self.assertIn("isolé", out)
        self.assertEqual(self.recus, [], "aucun juge hors de son dépôt neuf")

        def git_lent(argv, *a, **k):
            if argv[:2] == ["git", "init"]:
                raise subprocess.TimeoutExpired(argv, 30)
            return vrai(argv, *a, **k)
        with mock.patch.object(relecture.subprocess, "run", side_effect=git_lent):
            code, out = self.relis()
        self.assertIn("isolé", out, "le délai de git n'est pas celui du juge")
        self.assertEqual(relecture.compteur_jour(os.path.join(self.data, "relecture"))[1], 0,
                         "aucun juge n'a tourné : le plafond n'est pas entamé")

    def test_le_plafond_du_jour_est_partage(self):
        _ecris(self.depot, "a.py", "def f():\n    return 2\n")
        dossier = os.path.join(self.data, "relecture")
        os.makedirs(dossier)
        _ecris(dossier, ".compteur", "%s %d" % (relecture.jour(), relecture.PLAFOND_JOUR))
        code, out = self.relis()
        self.assertEqual(code, 2)
        self.assertIn("plafond", out)
        self.assertEqual(self.recus, [])
        # Sous le plafond : la relecture compte.
        _ecris(dossier, ".compteur", "%s 3" % relecture.jour())
        self.relis()
        self.assertEqual(relecture.compteur_jour(dossier)[1], 4)

    def test_chaque_relecture_laisse_une_trace_sans_le_code(self):
        _ecris(self.depot, "a.py", "def f():\n    return 'secret_du_code'\n")
        self.reponse = "CONTREDIT motif\n- a.py:2 — un retour"
        self.relis()
        with open(os.path.join(self.data, "relecture", "relis.log"), encoding="utf-8") as h:
            t = h.read()
        self.assertIn("CONTREDIT motif", t)
        self.assertEqual(len(t.splitlines()), 1, "une ligne par relecture : le verdict, pas la réponse")
        self.assertIn("projet", t)
        self.assertNotIn("secret_du_code", t)

    def test_une_base_inconnue_est_une_erreur_d_usage(self):
        code, out = self.relis("--base", "n-existe-pas")
        self.assertEqual(code, 2)
        self.assertIn("n-existe-pas", out)
        self.assertEqual(self.recus, [])


class FinDeTour(Base):
    """Le juge des lignes `?constat` passe par le même lancement."""

    def test_une_demande_deposee_recoit_son_verdict(self):
        dossier = os.path.join(self.data, "relecture")
        _ecris(dossier, "abc.demande", "id: abc\nagent: x\n\n--- affirmation ---\nça tient\n")
        self.reponse = "CONTREDIT la vérification ne mesure pas ça"
        with redirect_stdout(io.StringIO()):
            relecture.main([])
        with open(os.path.join(dossier, "abc.verdict"), encoding="utf-8") as h:
            self.assertIn("verdict_relecteur: CONTREDIT la vérification", h.read())
        self.assertEqual(len(self.recus), 1)
        self.assertIn("ça tient", self.recus[0]["texte"], "par l'entrée")
        self.assertTrue(self.recus[0]["git"])


class Juge(unittest.TestCase):

    def test_le_cli_est_celui_du_processus_d_abord(self):
        d = os.path.realpath(tempfile.mkdtemp(prefix="relis-cli-"))
        self.addCleanup(shutil.rmtree, d, True)
        exe = os.path.join(d, "claude.exe")
        _ecris(d, "claude.exe", "")
        maison = os.path.join(d, "maison")
        _ecris(maison, ".local/bin/claude", "")
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_EXECPATH": exe, "HOME": maison,
                                          "USERPROFILE": maison}):
            self.assertEqual(relecture.executable(), exe)
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_EXECPATH": os.path.join(d, "absent"),
                                          "HOME": maison, "USERPROFILE": maison}):
            self.assertEqual(relecture.executable(), os.path.join(maison, ".local", "bin", "claude"))
        # Sous Windows, `shutil.which` cherche aussi dans le dossier courant : on se
        # place dans un dossier VIDE, pas dans celui qui porte `claude.exe`.
        vide = os.path.join(d, "vide-courant")
        os.makedirs(vide)
        ici = os.getcwd()
        os.chdir(vide)
        self.addCleanup(os.chdir, ici)
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_EXECPATH": "", "HOME": d, "USERPROFILE": d,
                                          "PATH": d + os.sep + "vide"}):
            self.assertIsNone(relecture.executable())
        # L'installeur natif de Windows pose `claude.exe` dans `~/.local/bin`.
        _ecris(maison, ".local/bin/claude.exe", "")
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_EXECPATH": "", "HOME": maison,
                                          "USERPROFILE": maison}):
            self.assertEqual(relecture.executable(),
                             os.path.join(maison, ".local", "bin", "claude") + ".exe")

    def test_le_modele_est_celui_du_forfait(self):
        with mock.patch.dict(os.environ, {"HARNAIS_FORFAIT": "max", "HARNAIS_HOTE": ""}):
            self.assertEqual(relecture.modele(), "opus")
        with mock.patch.dict(os.environ, {"HARNAIS_FORFAIT": "pro", "HARNAIS_HOTE": ""}):
            self.assertEqual(relecture.modele(), "sonnet")
        with mock.patch.dict(os.environ, {"HARNAIS_HOTE": "antigravity"}):
            self.assertEqual(relecture.modele(), relecture.MODELE, "forfait inconnu : le défaut")

    def test_un_juge_introuvable_ou_muet_est_insuffisant(self):
        with mock.patch.object(relecture, "executable", return_value=None):
            self.assertTrue(relecture.juge("x").startswith("INSUFFISANT"))
            self.assertIn("introuvable", relecture.juge("x"))

        def lent(*a, **k):
            raise subprocess.TimeoutExpired("claude", 1)
        with mock.patch.object(relecture, "executable", return_value="claude-essai"), \
                mock.patch.object(relecture, "_lance", side_effect=lent):
            v = relecture.juge("x")
        self.assertTrue(v.startswith("INSUFFISANT"))
        self.assertIn("pas répondu", v)


if __name__ == "__main__":
    unittest.main()
