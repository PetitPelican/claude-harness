# -*- coding: utf-8 -*-
"""La garde des commandes (0.19.22) : UN hook par outil shell à la place de cinq.

Le contrat : ce que l'une des cinq gardes d'avant refusait, `garde-commande` le
refuse encore, avec la même sortie, octet pour octet, et le même code. Chaque
refus a son témoin qui passe. Tout passe par le lanceur, comme Claude Code."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)
sys.path.insert(0, os.path.join(RACINE, "py"))
sys.path.insert(0, ICI)
import adopte  # noqa: E402
import env_windows  # noqa: E402
import garde_commande  # noqa: E402

LANCEUR = os.path.join(RACINE, "bin", "harnais")


def muet(f, *a):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return f(*a)


def git(d, *a):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t"] + list(a), cwd=d,
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.h = os.path.realpath(tempfile.mkdtemp(prefix="garde-commande-"))
        cls.env = dict(env_windows.essentiel(), **{
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": cls.h,
            "USERPROFILE": cls.h, "CLAUDE_PLUGIN_DATA": os.path.join(cls.h, "data"),
            "LANG": "C.UTF-8"})
        # Une équipe typée (OPS, PO) : la Production y naît fermée.
        x = os.path.join(cls.h, "Equipe")
        os.makedirs(x)
        with mock.patch.dict(os.environ, {"HOME": cls.h, "USERPROFILE": cls.h,
                                          "CLAUDE_PLUGIN_DATA": cls.env["CLAUDE_PLUGIN_DATA"]}):
            assert muet(adopte.main, [x, "--equipe", "OPS,PO", "--modeles", "ops,po", "--go"]) == 0
        cls.po = os.path.join(x, "agents", "PO")
        # Un dépôt dont les faits sont indexés : le garde de la mémoire refuse leur commit.
        cls.faits = os.path.join(cls.h, "Faits")
        os.makedirs(os.path.join(cls.faits, ".fact"))
        os.makedirs(os.path.join(cls.faits, ".mind"))
        git(cls.faits, "init", "-q", "-b", "main")
        for n in ("base", "architecture", "stack", "rules"):
            with open(os.path.join(cls.faits, ".fact", n + ".md"), "w", encoding="utf-8") as f:
                f.write("---\ncap: x\n---\n")
        with open(os.path.join(cls.faits, ".mind", "state.md"), "w", encoding="utf-8") as f:
            f.write("---\nmaj: 2026-10-12\nsante: vert\njalon: x\n---\n")
        git(cls.faits, "add", "-A")
        git(cls.faits, "commit", "-qm", "init")
        with open(os.path.join(cls.faits, ".fact", "base.md"), "a", encoding="utf-8") as f:
            f.write("x\n")
        git(cls.faits, "add", "-A")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.h, True)

    def hook(self, sous, cwd, cmd, outil="Bash", projet=True):
        """(code, sortie, erreur) du hook lancé comme Claude Code le lance."""
        env = dict(self.env)
        if projet:
            env["CLAUDE_PROJECT_DIR"] = cwd
        charge = {"tool_name": outil, "tool_input": {"command": cmd}, "cwd": cwd,
                  "session_id": "essai", "hook_event_name": "PreToolUse"}
        o = subprocess.run(["sh", LANCEUR, sous], input=json.dumps(charge).encode("utf-8"),
                           cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return o.returncode, o.stdout.decode("utf-8", "replace"), o.stderr.decode("utf-8", "replace")


def decision(sortie):
    return json.loads(sortie)["hookSpecificOutput"]["permissionDecision"] if sortie.strip() else None


class LesCinqRefus(Base):

    def cas(self):
        # (garde d'avant, dossier, commande, décision attendue, avec CLAUDE_PROJECT_DIR)
        return (("mind-guard", self.faits, "git commit -m x", "deny", False),
                ("production", self.po, "git push origin main", "deny", True),
                ("coffre", self.po, "doppler secrets set CLE=x", "deny", True),
                ("consignes", self.po, "echo x >> CLAUDE.md", "deny", True),
                ("envoi", self.po, "git push origin HEAD:refs/for/main", "ask", True))

    def test_chaque_refus_d_avant_l_est_encore_a_l_identique(self):
        for sous, cwd, cmd, attendue, projet in self.cas():
            with self.subTest(garde=sous):
                code, avant, _ = self.hook(sous, cwd, cmd, projet=projet)
                self.assertEqual((code, decision(avant)), (0, attendue),
                                 "la garde %s seule doit décider" % sous)
                code2, apres, _ = self.hook("garde-commande", cwd, cmd, projet=projet)
                self.assertEqual(code2, code)
                self.assertEqual(apres, avant, "même sortie, octet pour octet")

    def test_temoin_une_commande_neutre_passe_sans_un_mot(self):
        for cwd, projet in ((self.po, True), (self.faits, False)):
            for outil in ("Bash", "PowerShell"):
                code, out, err = self.hook("garde-commande", cwd, "git status --short",
                                           outil=outil, projet=projet)
                self.assertEqual((code, out, err), (0, "", ""), (cwd, outil))

    def test_temoins_des_cinq_cas(self):
        """Le même geste, rendu inoffensif, passe la garde unique."""
        for cwd, cmd, projet in ((self.faits, "git status", False),
                                 (self.po, "git push --dry-run origin po", True),
                                 (self.po, "doppler secrets set CLE=x --silent", True),
                                 (self.po, "cat CLAUDE.md", True)):
            code, out, _ = self.hook("garde-commande", cwd, cmd, projet=projet)
            self.assertEqual((code, out), (0, ""), cmd)

    def test_le_premier_refus_l_emporte(self):
        cmd = "git push origin main && doppler secrets set CLE=x"
        _, prod, _ = self.hook("production", self.po, cmd)
        _, coffre, _ = self.hook("coffre", self.po, cmd)
        self.assertEqual((decision(prod), decision(coffre)), ("deny", "deny"))
        self.assertNotEqual(prod, coffre)
        _, apres, _ = self.hook("garde-commande", self.po, cmd)
        self.assertEqual(apres, prod, "production passe avant le coffre")

    def test_powershell_rejoue_production_et_envoi_a_l_identique(self):
        for sous, cmd in (("production", "git push origin main"), ("envoi", "git push origin HEAD:refs/for/main")):
            _, avant, _ = self.hook(sous, self.po, cmd, outil="PowerShell")
            self.assertIsNotNone(decision(avant), sous)
            _, apres, _ = self.hook("garde-commande", self.po, cmd, outil="PowerShell")
            self.assertEqual(apres, avant, sous)

    def test_powershell_est_juge_comme_bash(self):
        # Audits du 22/12/2026 (CTO, Archi) : sous PowerShell, ni la mémoire, ni le coffre,
        # ni les consignes ne jugeaient ; `& $g push` et `Start-Process git` passaient la
        # Production. Ce test remplace celui qui consacrait le trou.
        cas = (("mind-guard", self.faits, "git commit -m x", False),
               ("coffre", self.po, "Get-Content .env", True),
               ("coffre", self.po, "doppler secrets set CLE=x", True),
               ("consignes", self.po, "Set-Content CLAUDE.md x", True),
               ("consignes", self.po, "'x' | Out-File -Append CLAUDE.md", True),
               ("production", self.po, "$g = 'git'; & $g push origin main", True),
               ("production", self.po, "Start-Process git -ArgumentList 'push','origin','main'", True))
        for sous, cwd, cmd, projet in cas:
            with self.subTest(cmd=cmd):
                code, out, _ = self.hook("garde-commande", cwd, cmd, outil="PowerShell",
                                         projet=projet)
                self.assertEqual((code, decision(out)), (0, "deny"), out)
                self.assertTrue(json.loads(out)["hookSpecificOutput"]["permissionDecisionReason"]
                                .startswith(sous.replace("mind-guard", "")), out[:200])

    def test_powershell_lance_depuis_bash_est_juge(self):
        for cmd in ("powershell -c \"Set-Content CLAUDE.md x\"",
                    "pwsh -NoProfile -Command \"Start-Process git -ArgumentList 'push','origin','main'\""):
            with self.subTest(cmd=cmd):
                code, out, _ = self.hook("garde-commande", self.po, cmd)
                self.assertEqual((code, decision(out)), (0, "deny"), out)

    def test_powershell_ordinaire_passe(self):
        for cmd in ("Get-Content README.md", "Get-ChildItem -Force", "git status --short",
                    "Set-Content notes.md 'voir CLAUDE.md'", "$x = Get-Content .env",
                    "Copy-Item CLAUDE.md sauvegarde.md"):
            with self.subTest(cmd=cmd):
                code, out, err = self.hook("garde-commande", self.po, cmd, outil="PowerShell")
                self.assertEqual((code, out), (0, ""), err)


class Pannes(unittest.TestCase):

    def faux(self, nom, f):
        m = types.ModuleType(nom)
        m.main = f
        sys.modules[nom] = m
        self.addCleanup(sys.modules.pop, nom, None)

    def test_une_garde_qui_plante_ne_fait_pas_taire_la_suivante(self):
        def plante(_):
            raise RuntimeError("boum")

        def refuse(_):
            sys.stdout.write('{"refus": 1}\n')
        self.faux("garde_plante", plante)
        self.faux("garde_refuse", refuse)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            sortie, code = garde_commande.juge("{}", (("plante", "garde_plante"),
                                                      ("refuse", "garde_refuse")))
        self.assertEqual((sortie, code), ('{"refus": 1}\n', 0))
        self.assertIn("erreur interne dans « plante » — RuntimeError: boum", err.getvalue())
        self.assertIn("Le garde n'a pas jugé.", err.getvalue())
        # Personne ne décide et une garde qui refuse a planté : la commande est REFUSÉE
        # (audits du 22/12/2026 : avant, code 1, et la commande passait sans jugement).
        with contextlib.redirect_stderr(io.StringIO()):
            sortie, code = garde_commande.juge("{}", (("plante", "garde_plante"),))
        self.assertEqual(code, 0)
        d = json.loads(sortie)["hookSpecificOutput"]
        self.assertEqual(d["permissionDecision"], "deny")
        self.assertIn("« plante »", d["permissionDecisionReason"])
        self.assertIn("RuntimeError", d["permissionDecisionReason"])

    def test_si_seule_la_garde_des_envois_plante_l_humain_clique(self):
        def plante(_):
            raise RuntimeError("boum")
        self.faux("garde_plante", plante)
        with contextlib.redirect_stderr(io.StringIO()):
            sortie, code = garde_commande.juge("{}", (("envoi", "garde_plante"),))
        self.assertEqual(json.loads(sortie)["hookSpecificOutput"]["permissionDecision"], "ask")

    def test_une_garde_seule_qui_plante_refuse(self):
        import main as point_entree

        def plante(_):
            raise RuntimeError("boum")
        self.faux("garde_plante", plante)
        for sous, attendu in (("coffre", 2), ("contournement", 2), ("sous-agent", 2),
                              ("usage", 1)):
            with self.subTest(sous=sous), mock.patch.object(sys, "stdin", io.StringIO("{}")), \
                    contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(point_entree._joue(sous, "garde_plante", "main", "stdin", []),
                                 attendu)
                self.assertIn("boum", err.getvalue())

    def test_au_dela_du_delai_la_garde_refuse_elle_meme(self):
        prog = ("import sys, time, types; sys.path.insert(0, %r); import garde_commande as g; "
                "m = types.ModuleType('lente'); m.main = lambda e: time.sleep(10); "
                "sys.modules['lente'] = m; g.GARDES = (('lente', 'lente'),); "
                "sys.exit(g.main('{}', delai=0.5))" % os.path.join(RACINE, "py"))
        t = time.monotonic()
        o = subprocess.run([sys.executable, "-c", prog], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, env=dict(os.environ, PYTHONIOENCODING="utf-8"),
                           timeout=30)
        duree = time.monotonic() - t
        self.assertEqual(o.returncode, 0, o.stderr)
        d = json.loads(o.stdout.decode("utf-8"))["hookSpecificOutput"]
        self.assertEqual(d["permissionDecision"], "deny")
        self.assertIn("n'a pas fini de juger", d["permissionDecisionReason"])
        self.assertLess(duree, 8, "la montre coupe avant la fin de la garde lente")

    def test_temoin_un_jugement_rapide_ne_reveille_pas_la_montre(self):
        self.faux("garde_vite", lambda e: None)
        with mock.patch.object(garde_commande, "GARDES", (("vite", "garde_vite"),)):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(garde_commande.main("{}", delai=0.2), 0)
            time.sleep(0.4)          # la montre, annulée, ne parle plus
        self.assertEqual(out.getvalue(), "")

    def test_sans_python_la_garde_refuse(self):
        env = dict(os.environ, HARNAIS_PYTHON=os.path.join(RACINE, "nulle-part", "python"))
        o = subprocess.run(["sh", LANCEUR, "garde-commande"], input=b"{}", env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(o.returncode, 2)

    def test_sans_python_chaque_garde_qui_refuse_refuse(self):
        # Archi et le CTO, 22/12/2026 : le lanceur oubliait `sous-agent` et
        # `contournement`, que `main.py` compte parmi les gardes qui refusent.
        import main as point_entree
        env = dict(os.environ, HARNAIS_PYTHON=os.path.join(RACINE, "nulle-part", "python"))
        for sous in point_entree._REFUSE:
            with self.subTest(sous=sous):
                o = subprocess.run(["sh", LANCEUR, sous], input=b"{}", env=env,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                self.assertEqual(o.returncode, 2)


class Declaration(unittest.TestCase):

    def test_un_seul_hook_par_outil_shell(self):
        with open(os.path.join(RACINE, "hooks", "hooks.json"), encoding="utf-8") as f:
            pre = json.load(f)["hooks"]["PreToolUse"]
        for outil in ("Bash", "PowerShell"):
            g = [x for x in pre if outil in x.get("matcher", "").split("|")]
            self.assertEqual(len(g), 1, "%s : un seul hook PreToolUse" % outil)
            h = g[0]["hooks"]
            self.assertEqual(len(h), 1)
            self.assertIn('exec sh "$b" garde-commande;', h[0]["command"])
            self.assertEqual(h[0]["timeout"], 30)
            self.assertRegex(h[0]["command"], r"exit 2\s*$")
        # Les autres outils gardent leur garde à eux.
        par = {x["matcher"]: x["hooks"][0]["command"] for x in pre}
        self.assertIn(' coffre;', par["Read|Grep"])
        self.assertIn(' consignes;', par["Edit|Write|MultiEdit|NotebookEdit"])


if __name__ == "__main__":
    unittest.main()
