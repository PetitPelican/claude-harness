# -*- coding: utf-8 -*-
"""Le garde de la Production (0.19) : une équipe typée naît fermée, seul l'agent
nommé pousse, et seulement muni d'un laissez-passer daté. Chaque refus a son témoin."""
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "py"))
import adopte  # noqa: E402
import production  # noqa: E402


def muet(f, *a):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return f(*a)


class Base(unittest.TestCase):
    def setUp(self):
        self.h = os.path.realpath(tempfile.mkdtemp(prefix="prod-"))
        self.addCleanup(shutil.rmtree, self.h, True)
        env = mock.patch.dict(os.environ, {"HOME": self.h, "USERPROFILE": self.h,
                                           "CLAUDE_PLUGIN_DATA": os.path.join(self.h, "data")})
        env.start()
        self.addCleanup(env.stop)

    def equipe(self, *extra):
        x = os.path.join(self.h, "Equipe")
        os.makedirs(x)
        self.assertEqual(muet(adopte.main, [x, "--equipe", "OPS,PO", "--go"] + list(extra)), 0)
        return x

    def juge(self, agent_dir, cmd, cwd=None):
        with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": agent_dir}):
            return production.juge({"tool_name": "Bash", "cwd": cwd or agent_dir,
                                    "tool_input": {"command": cmd}})

    def passe(self, agent_dir, motif="oui de l'humain"):
        with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": agent_dir}):
            return muet(production.laissez_passer, [motif])


class Equipe(Base):
    def setUp(self):
        super().setUp()
        self.x = self.equipe("--modeles", "ops,po")
        self.ops = os.path.join(self.x, "agents", "OPS")
        self.po = os.path.join(self.x, "agents", "PO")

    def test_une_equipe_typee_nait_fermee(self):
        e = production._entete(os.path.join(self.x, "fact", "rules.md"))
        self.assertEqual(e["production-agent"], "OPS")
        self.assertIn("main", e["production"])

    def test_po_ne_pousse_jamais_sur_main_meme_muni(self):
        for cmd in ("git push origin main", "git push origin HEAD:main", "git push origin +main",
                    "git push origin refs/heads/main", "git push --all", "git push origin 'refs/heads/*'",
                    "env X=1 git push origin main", "echo ok && git push origin main",
                    "cd code && git push origin main", "git -C code push origin main",
                    "gh pr merge 12 --merge"):
            m = self.juge(self.po, cmd)
            self.assertIsNotNone(m, cmd)
            self.assertIn("OPS", m, cmd)
        self.assertEqual(self.passe(self.po), 1, "PO ne s'accorde pas de laissez-passer")
        self.assertIsNotNone(self.juge(self.po, "git push origin main"))
        # TÉMOIN : sa branche de travail passe.
        self.assertIsNone(self.juge(self.po, "git push origin po"))
        self.assertIsNone(self.juge(self.po, "git -C code push origin dev"))

    def test_un_push_nu_depuis_main_est_vu(self):
        code_ops = os.path.join(self.ops, "code")      # le dépôt principal, sur `main`
        self.assertIsNotNone(self.juge(self.po, "git push", cwd=code_ops))
        # TÉMOIN : depuis la copie de PO, sur sa branche `po`.
        self.assertIsNone(self.juge(self.po, "git push", cwd=os.path.join(self.po, "code")))

    def test_ops_pousse_avec_un_laissez_passer_et_seulement_avec(self):
        m = self.juge(self.ops, "git push origin main")
        self.assertIsNotNone(m)
        self.assertIn("laissez-passer", m)
        self.assertEqual(self.passe(self.ops, "l'humain : « oui, mets en ligne »"), 0)
        self.assertIsNone(self.juge(self.ops, "git push origin main"))
        projet = self.x
        _, log = production._fichiers(projet)
        with open(log, encoding="utf-8") as h:
            j = h.read()
        self.assertIn("déposé", j)
        self.assertIn("usage", j)
        # TÉMOIN : périmé, il ne sert plus.
        f, _ = production._fichiers(projet)
        vieux = time.time() - 16 * 60
        os.utime(f, (vieux, vieux))
        self.assertIsNotNone(self.juge(self.ops, "git push origin main"))

    def test_l_outil_powershell_pousse_aussi(self):
        with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": self.po}):
            m = production.juge({"tool_name": "PowerShell", "cwd": self.po,
                                 "tool_input": {"command": "git push origin main"}})
        self.assertIsNotNone(m)

    def test_le_hook_rend_un_refus_lisible_par_claude_code(self):
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": self.po}), contextlib.redirect_stdout(out):
            production.main(json.dumps({"tool_name": "Bash", "cwd": self.po,
                                        "tool_input": {"command": "git push origin main"}}))
        self.assertEqual(json.loads(out.getvalue())["hookSpecificOutput"]["permissionDecision"], "deny")


class Vercel(Base):
    """0.19.7 : la publication Vercel se ferme comme une branche de production."""
    PROD = ("vercel --prod", "vercel deploy --prod", "vercel deploy --prebuilt --prod",
            "npx vercel --prod", "npx --yes vercel@latest deploy --prod", "pnpm dlx vercel --prod",
            "env VERCEL_ORG_ID=x /usr/local/bin/vercel --prod", r'"C:\outils\vercel.cmd" --prod',
            "vercel --scope equipe --prod", "vercel -p site --prod", "vc --prod",
            "vercel --environment production", "vercel deploy --environment=production",
            "vercel --target production", "vercel promote dpl_123", "vercel rollback",
            "vercel redeploy site.vercel.app", "vercel redeploy site.vercel.app -e production",
            "echo ok && vercel --prod", "cd web && npx vercel deploy --prod")
    TEMOINS = ("vercel", "vercel deploy", "vercel -p site", "vercel --project site",
               "npx vercel deploy --yes", "vercel --environment preview", "vercel build --prod",
               "vercel pull --environment=production", "vercel promote status",
               "vercel redeploy site.vercel.app --environment preview", "vercel ls",
               "git push origin main", "grep -r 'vercel --prod' .")

    def setUp(self):
        super().setUp()
        x = self.equipe("--modeles", "ops,po")
        self.ops = os.path.join(x, "agents", "OPS")
        self.po = os.path.join(x, "agents", "PO")
        f = os.path.join(x, "fact", "rules.md")
        with open(f, encoding="utf-8") as h:
            t = h.read()
        # Un projet Vercel seul : pas de branche fermée, seule la publication l'est.
        t = re.sub(r"(?m)^production:.*\n", "production-commandes: vercel\n", t, count=1)
        with open(f, "w", encoding="utf-8") as h:
            h.write(t)

    def test_le_garde_mord_sans_laissez_passer_et_s_ouvre_avec(self):
        for cmd in self.PROD:
            m = self.juge(self.ops, cmd)
            self.assertIsNotNone(m, cmd)
            self.assertIn("laissez-passer", m, cmd)
        for cmd in self.TEMOINS:
            self.assertIsNone(self.juge(self.ops, cmd), cmd)
        self.assertEqual(self.passe(self.ops, "l'humain : « oui, publie »"), 0)
        for cmd in self.PROD:
            self.assertIsNone(self.juge(self.ops, cmd), cmd)

    def test_seul_l_agent_nomme_publie(self):
        self.assertEqual(self.passe(self.po), 1)
        for cmd in self.PROD:
            m = self.juge(self.po, cmd)
            self.assertIsNotNone(m, cmd)
            self.assertIn("OPS", m, cmd)
        self.assertIsNone(self.juge(self.po, "vercel deploy"))

    def test_rien_sans_la_cle(self):
        """TÉMOIN : une équipe qui ferme ses branches sans déclarer vercel le laisse ouvert."""
        x = os.path.join(self.h, "Autre")
        os.makedirs(x)
        muet(adopte.main, [x, "--equipe", "OPS,PO", "--modeles", "ops,po", "--go"])
        self.assertIsNone(self.juge(os.path.join(x, "agents", "OPS"), "vercel --prod"))
        self.assertIsNotNone(self.juge(os.path.join(x, "agents", "OPS"), "git push origin main"))

    def test_le_garde_voit_le_laissez_passer_pose_depuis_le_shell(self):
        """0.19.9 (relevé par un agent seul le 04/11) : le crochet tourne avec
        CLAUDE_PLUGIN_DATA, le shell de l'agent sans. Le laissez-passer posé à la
        main finissait dans `~/.claude`, le garde le cherchait ailleurs."""
        sans = {k: v for k, v in os.environ.items() if k != "CLAUDE_PLUGIN_DATA"}
        with mock.patch.dict(os.environ, sans, clear=True):
            self.assertEqual(self.passe(self.ops, "l'humain : « oui »"), 0)
        self.assertIn("CLAUDE_PLUGIN_DATA", os.environ)
        self.assertIsNone(self.juge(self.ops, "vercel --prod"))

    def test_l_outil_powershell_ne_contourne_pas(self):
        def ps(agent, cmd):
            with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": agent}):
                return production.juge({"tool_name": "PowerShell", "cwd": agent,
                                        "tool_input": {"command": cmd}})
        for cmd in (r'& "C:\Program Files\nodejs\vercel.cmd" --prod', r"C:\outils\vercel.exe deploy --prod",
                    "npx vercel --prod; Write-Output fini", "vercel promote dpl_1"):
            self.assertIsNotNone(ps(self.ops, cmd), cmd)
        self.assertIsNone(ps(self.ops, r"C:\outils\vercel.exe -p site"))
        self.assertEqual(self.passe(self.ops), 0)
        self.assertIsNone(ps(self.ops, "npx vercel --prod"))

    def test_le_hook_refuse_vercel(self):
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": self.ops}), contextlib.redirect_stdout(out):
            production.main(json.dumps({"tool_name": "Bash", "cwd": self.ops,
                                        "tool_input": {"command": "npx vercel deploy --prod"}}))
        self.assertEqual(json.loads(out.getvalue())["hookSpecificOutput"]["permissionDecision"], "deny")


class Lignes(unittest.TestCase):
    """17/12/2026 : la deuxième ligne d'une commande échappait au garde."""

    def test_chaque_ligne_est_jugee(self):
        import production
        for cmd in ("git status\ngit push origin main", "git fetch\ngh pr merge 3",
                    "vercel ls\nvercel --prod", "echo l'été\ngit push origin main"):
            self.assertIsNotNone(production.pousse_vers_la_production(cmd, "/p", {"main"}, {"vercel"}), cmd)
        for cmd in ("git status\ngit push origin feat", 'git commit -m "a\ngit push origin main"',
                    "vercel ls\nvercel inspect x"):
            self.assertIsNone(production.pousse_vers_la_production(cmd, "/p", {"main"}, {"vercel"}), cmd)

    def test_les_signes_colles_et_les_commandes_imbriquees(self):
        import envoi
        import production
        feat = (lambda d: "feat")
        for cmd in ("git log $(cat n); git push origin main", "echo l'essai;git push origin main",
                    "(git push origin main)", "echo `git push origin main`", 'x="$(git push origin main 2>&1)"',
                    "bash -lc 'git push origin main'", "gh pr -R o/r merge 36", "gh -R o/r pr merge 36",
                    "gh api -X PUT repos/o/r/pulls/3/merge", "gh api -X PATCH repos/o/r/git/refs/heads/main -f sha=x",
                    "gh api graphql -f query='mutation{mergePullRequest(input:{})}'",
                    "gh api graphql -f query='mutation{updateRef(input:{})}'"):
            self.assertIsNotNone(production.pousse_vers_la_production(cmd, "/p", {"main"}), cmd)
            self.assertIsNotNone(envoi.a_envoyer(cmd, "/p", feat, feat, cible_pr=lambda *a: "main"), cmd)
        for cmd in ("git log $(cat n); git push origin feat 2>&1", "gh -R o/r pr view 36",
                    "gh api repos/o/r/pulls/3", "gh api graphql -f query='{viewer{login}}'",
                    "git commit -m 'git push origin main'",
                    "git commit -m \"$(cat <<'X'\nrefuse git push origin main\nX\n)\""):
            self.assertIsNone(production.pousse_vers_la_production(cmd, "/p", {"main"}), cmd)
            self.assertIsNone(envoi.a_envoyer(cmd, "/p", feat, feat, cible_pr=lambda *a: "main"), cmd)

    def test_les_detours_des_audits(self):
        # CTO, 22/12/2026 : un programme dans une variable, un alias git en ligne, un
        # interprète qui lance git : la Production et les envois passaient.
        import envoi
        import production
        feat = (lambda d: "feat")
        for cmd in ("G=git; $G push origin main", "G=git && \"$G\" push origin main",
                    "G=git; ${G} push origin main",
                    "git -c alias.p=push p origin main", "git -c alias.envoie='push -f' envoie origin main",
                    "python -c \"import subprocess; subprocess.run(['git','push','origin','main'])\"",
                    "python3 -c 'import os; os.system(\"git push origin main\")'",
                    "python - <<'EOF'\nimport subprocess\nsubprocess.check_call(['git', 'push', 'origin', 'main'])\nEOF",
                    "node -e \"require('child_process').execSync('git push origin main')\"",
                    "$G push origin main"):
            with self.subTest(cmd=cmd):
                self.assertIsNotNone(production.pousse_vers_la_production(cmd, "/p", {"main"}), cmd)
                self.assertIsNotNone(envoi.a_envoyer(cmd, "/p", feat, feat, cible_pr=lambda *a: "main"), cmd)
        for cmd in ("G=git; $G push origin feat", "git -c alias.p=push p origin feat",
                    "git -c alias.st=status st", "python -c \"import subprocess; subprocess.run(['git','status'])\"",
                    "python -c \"print('git push origin main')\"", "G=git; $G status"):
            with self.subTest(cmd=cmd):
                self.assertIsNone(production.pousse_vers_la_production(cmd, "/p", {"main"}), cmd)
                self.assertIsNone(envoi.a_envoyer(cmd, "/p", feat, feat, cible_pr=lambda *a: "main"), cmd)


class SansReglage(Base):
    def test_rien_n_est_ferme_sans_reglage(self):
        """TÉMOIN de tout le reste : une équipe sans agent OPS ne ferme rien."""
        x = self.equipe()
        self.assertIsNone(self.juge(os.path.join(x, "agents", "PO"), "git push origin main"))


class Seul(Base):
    def test_un_projet_seul_se_ferme_par_ses_regles(self):
        p = os.path.join(self.h, "Mono")
        os.makedirs(p)
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=p, check=True)
        muet(adopte.main, [p, "--go"])
        self.assertIsNone(self.juge(p, "git push origin main"), "pas de réglage : ouvert")
        f = os.path.join(p, "brain", "fact", "rules.md")
        t = "# Règles — Solo\n\n- une règle\n"      # plus de gabarit posé (lot 3.1)
        with open(f, "w", encoding="utf-8") as h:
            h.write("---\nproduction: main\n---\n" + t)
        self.assertIsNotNone(self.juge(p, "git push origin main"))
        self.assertEqual(self.passe(p), 0)
        self.assertIsNone(self.juge(p, "git push origin main"))

    def test_un_projet_seul_qui_se_nomme_obtient_son_laissez_passer(self):
        """0.19.8 (relevé par un agent seul le 04/11) : `production-agent:` au nom du
        projet refusait tout le monde, l'agent seul compris (« tu es « ? » »)."""
        p = os.path.join(self.h, "Solo")
        os.makedirs(p)
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=p, check=True)
        muet(adopte.main, [p, "--go"])
        f = os.path.join(p, "brain", "fact", "rules.md")
        t = "# Règles — Solo\n\n- une règle\n"      # plus de gabarit posé (lot 3.1)
        with open(f, "w", encoding="utf-8") as h:
            h.write("---\nproduction-commandes: vercel\nproduction-agent: Solo\n---\n" + t)
        self.assertEqual(production.agent_appelant(p), "Solo")
        self.assertEqual(production.agent_appelant(os.path.join(p, "brain")), "Solo")
        self.assertIsNotNone(self.juge(p, "vercel --prod"))
        self.assertEqual(self.passe(p), 0)
        self.assertIsNone(self.juge(p, "vercel --prod"))
        # TÉMOIN : un autre nom reste refusé, même dans un projet seul.
        with open(f, "w", encoding="utf-8") as h:
            h.write("---\nproduction-commandes: vercel\nproduction-agent: OPS\n---\n" + t)
        self.assertEqual(self.passe(p), 1)
        self.assertIn("OPS", self.juge(p, "vercel --prod"))


class Libre(Base):
    """0.19.29 (décision du 05/12) : un projet peut mettre en ligne sans le oui de
    l'humain (`production-oui: non`) ; chaque geste est journalisé, et un agent
    autre que l'agent nommé reste refusé."""

    def mono(self, entete):
        p = os.path.join(self.h, "Solo")
        if not os.path.isdir(os.path.join(p, ".git")):
            os.makedirs(p, exist_ok=True)
            subprocess.run(["git", "init", "-q", "-b", "main"], cwd=p, check=True)
            muet(adopte.main, [p, "--go"])
            self.corps = "# Règles — Solo\n\n- une règle\n"      # plus de gabarit posé (lot 3.1)
        with open(os.path.join(p, "brain", "fact", "rules.md"), "w", encoding="utf-8") as h:
            h.write("---\n" + entete + "---\n" + self.corps)
        return p

    def journal(self, p):
        _, log = production._fichiers(production.reglage(p)[0])
        try:
            with open(log, encoding="utf-8") as h:
                return h.read()
        except OSError:
            return ""

    def hook(self, p, cmd):
        out = io.StringIO()
        entree = json.dumps({"tool_name": "Bash", "cwd": p, "tool_input": {"command": cmd}})
        with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": p}), contextlib.redirect_stdout(out):
            production.main(entree)
        return out.getvalue()

    def test_sans_oui_la_mise_en_ligne_passe_et_se_journalise(self):
        p = self.mono("production: main\nproduction-oui: non\n")
        self.assertIsNone(self.juge(p, "git push origin main"))
        j = self.journal(p)
        self.assertIn("libre", j)
        self.assertIn("git push origin main", j)
        self.assertIn("Solo", j)

    def test_temoin_par_defaut_le_oui_reste_exige(self):
        p = self.mono("production: main\n")
        self.assertIn("oui de l'humain", self.juge(p, "git push origin main"))
        p = self.mono("production: main\nproduction-oui: oui\n")
        self.assertIn("oui de l'humain", self.juge(p, "git push origin main"))
        self.assertEqual(self.journal(p), "")

    def test_hors_production_rien_n_est_journalise(self):
        p = self.mono("production: main\nproduction-oui: non\n")
        self.assertIsNone(self.juge(p, "git push origin dev"))
        self.assertIsNone(self.juge(p, "git status"))
        self.assertEqual(self.journal(p), "")

    def test_un_autre_agent_reste_refuse(self):
        x = self.equipe("--modeles", "ops,po")
        f = os.path.join(x, "fact", "rules.md")
        with open(f, encoding="utf-8") as h:
            t = h.read()
        self.assertIn("production-agent:", t)
        with open(f, "w", encoding="utf-8") as h:
            h.write(t.replace("production-agent:", "production-oui: non\nproduction-agent:", 1))
        self.assertIn("OPS", self.juge(os.path.join(x, "agents", "PO"), "git push origin main"))
        self.assertIsNone(self.juge(os.path.join(x, "agents", "OPS"), "git push origin main"))

    def test_une_commande_declaree_quelconque_est_une_mise_en_ligne(self):
        """Un projet qui publie par un script : son nom déclaré suffit à le reconnaître."""
        p = self.mono("production-commandes: deployer.sh\n")
        for cmd in ("bash app/deployer.sh", "./app/deployer.sh --go", "cd site && sh deployer.sh",
                    "C:/x/app/DEPLOYER.SH"):
            self.assertIsNotNone(self.juge(p, cmd), cmd)
        # TÉMOINS : un autre script, ou un nom voisin, ne publient pas.
        self.assertIsNone(self.juge(p, "bash app/verifier.sh"))
        self.assertIsNone(self.juge(p, "cat app/deployer.sh.bak"))
        self.assertIsNone(self.juge(p, "cat app/deployer.sh"))
        self.assertIsNone(self.juge(p, "git add app/deployer.sh"))
        p = self.mono("production-commandes: deployer.sh\nproduction-oui: non\n")
        self.assertIsNone(self.juge(p, "bash app/deployer.sh"))
        self.assertIn("deployer.sh", self.journal(p))

    def test_le_hook_suit_le_reglage_pour_un_script_declare(self):
        p = self.mono("production-commandes: deployer.sh\n")
        sortie = self.hook(p, "bash app/deployer.sh")
        self.assertEqual(json.loads(sortie)["hookSpecificOutput"]["permissionDecision"], "deny")
        p = self.mono("production-commandes: deployer.sh\nproduction-oui: non\n")
        self.assertEqual(self.hook(p, "bash app/deployer.sh"), "")
        self.assertIn("deployer.sh", self.journal(p))


if __name__ == "__main__":
    unittest.main()
