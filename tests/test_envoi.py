# -*- coding: utf-8 -*-
"""Le garde des envois (0.19.18, revu en 0.19.26) : un commit et le push d'une branche
de travail passent ; un push ou un merge vers la branche principale attend le clic de
l'humain (`ask`, jamais un refus)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "py"))
import envoi  # noqa: E402

LANCEUR = os.path.join(os.path.dirname(__file__), "..", "bin", "harnais")


def sur(branche):
    return lambda dossier: branche


SANS_AMONT = (lambda d: "")


def amont(nom):
    return lambda d: nom


class Push(unittest.TestCase):
    """01/12/2026 (0.19.26) : le push d'une branche de travail part seul ; ce qui
    touche `main` ou `master` attend le clic."""

    def attend(self, cmd, branche="feat", am=SANS_AMONT):
        self.assertIsNotNone(envoi.a_envoyer(cmd, "/p", sur(branche), am), cmd)

    def passe(self, cmd, branche="feat", am=SANS_AMONT):
        self.assertIsNone(envoi.a_envoyer(cmd, "/p", sur(branche), am), cmd)

    def test_branche_de_travail_passe(self):
        for cmd in ("git push", "git push origin feat", "git -C code push origin HEAD",
                    "cd code && git push -u origin x", "echo ok; git push",
                    "env GIT_TRACE=1 git push", "/usr/bin/git push --tags",
                    "git push origin v1.2", "git push origin refs/tags/main",
                    "git push -o ci.skip origin feat", "git push --force-with-lease origin feat"):
            self.passe(cmd)

    def test_vers_main_attend_sous_toutes_ses_formes(self):
        for cmd in ("git push origin main", "git push origin feat:main", "git push origin +feat:main",
                    "git push origin HEAD:refs/heads/main", "git push origin HEAD:refs/for/main",
                    "git push origin :main", "git push origin --delete master",
                    "git -C code push origin main", "cd code && git push origin main",
                    "echo ok; git push origin master", "git push --all", "git push --mirror origin"):
            self.attend(cmd)

    def test_sans_refspec_la_branche_courante_ou_amont(self):
        self.attend("git push", branche="main")
        self.attend("git push -u origin HEAD", branche="main")
        self.attend("git push", branche="feat", am=amont("main"))
        self.passe("git push", branche="main", am=amont("feat"))

    def test_checkout_puis_push_sur_la_meme_ligne(self):
        self.attend("git checkout main && git push", branche="feat")
        self.passe("git switch -c essai && git push -u origin essai", branche="main")

    def test_dans_le_doute_le_clic(self):
        self.attend("git push", branche="")
        self.attend("git push origin $BRANCHE")

    def test_boucle_sur_des_noms_en_clair(self):
        """14/12/2026 : deux agents 2 h 30 devant la fenêtre du doute pour une boucle
        vers des branches de travail. Une liste en clair se lit, nom par nom."""
        for cmd in ('for b in feat/a feat/b; do git push origin "$b"; done',
                    "for b in x y; do git -C code push -u origin ${b}; done",
                    "for b in x y; do git push origin HEAD:refs/heads/$b; done"):
            self.passe(cmd)
        for cmd in ('for b in feat main; do git push origin "$b"; done',
                    "for b in x; do git push origin HEAD:$b; git push origin main; done",
                    "for b in feat/a master; do git push origin ${b}; done"):
            self.attend(cmd)

    def test_boucle_illisible_reste_au_clic(self):
        """Témoins : ce qui ne se lit pas garde le clic."""
        for cmd in ('for b in $(git branch --format=%(refname:short)); do git push origin "$b"; done',
                    'for b in *; do git push origin "$b"; done',
                    'for b in x y; do b=main; git push origin "$b"; done',
                    'for b in x; do git push origin "$c"; done',
                    'for b in x; do git push origin "$bb"; done',
                    'git push origin "$b"'):
            self.attend(cmd)
        # le trou d'avant le 14/12 : `));` collé, le push lu comme un `git branch`
        self.attend("for b in $(git branch --format=%(refname:short)); do git push origin main; done")

    def test_une_ligne_est_une_commande(self):
        # Vérifié mauvais le 17/12/2026 : le retour à la ligne était lu comme une espace.
        for cmd in ("git status\ngit push origin main", "git status\r\ngit push origin main",
                    "git add x\ngit commit -m 'a\nb'\n\ngit push origin main\n",
                    "git push origin feat;\ngit push origin main", "git push origin \\\n  main",
                    "(git fetch)\ngit push origin main", "git checkout main\ngit merge feat",
                    "gh pr view 3\ngh pr merge 3", "echo l'été\ngit push origin main"):
            self.attend(cmd)
        # TÉMOINS : le texte entre guillemets n'est pas une commande, une branche passe.
        for cmd in ('git commit -m "a\ngit push origin main"', "git status\ngit push origin feat",
                    "git push origin feat\necho main", "git checkout main\ngit checkout feat\ngit merge x"):
            self.passe(cmd)

    def test_une_redirection_n_est_pas_une_branche(self):
        """18/12/2026 : DA arrêté devant la fenêtre du doute pour
        `git push -u origin da/x > $S/push.txt 2>&1` : le fichier de sortie,
        nommé par une variable, était lu comme la branche visée."""
        for cmd in ("git push -u origin da/x > $S/push.txt 2>&1",
                    "git push origin da/x >$S/p 2> $E", "git push origin da/x &> $S/p",
                    "git push origin da/x 2>>$S/p", "git push origin da/x < $IN",
                    'R=0; [ $R = 0 ] && { git push -u origin da/x > $S/p.txt 2>&1; echo $?; }'):
            self.passe(cmd)
        # témoins : la redirection ne rachète ni une branche principale ni une variable
        for cmd in ("git push origin main > $S/p 2>&1", "git push origin dev &> $S/p",
                    "git push origin $B > $S/p", "git push > $S/p origin main",
                    "git push origin da/x main 2>$E"):
            self.attend(cmd)

    def test_une_variable_dans_deux_boucles_ne_plante_pas(self):
        # 17/12/2026 : liste illisible puis liste en clair, le garde plantait.
        self.attend('for b in $(ls); do echo $b; done; for b in x y; do git push origin "$b"; done')
        self.passe('for b in x y; do echo $b; done; for b in z; do git push origin "$b"; done')

    def test_a_blanc_passe(self):
        for cmd in ("git push --dry-run origin main", "git push -n"):
            self.assertIsNone(envoi.a_envoyer(cmd, "/p", sur("main"), SANS_AMONT), cmd)

    def test_le_commit_passe(self):
        for cmd in ("git commit -m 'push it'", "git add -A && git commit -m x",
                    "git log --grep=push", "git fetch && git status"):
            self.assertIsNone(envoi.a_envoyer(cmd, "/p", sur("main")), cmd)


class Merge(unittest.TestCase):
    def test_vers_main_attend(self):
        self.assertIsNotNone(envoi.a_envoyer("git merge feat", "/p", sur("main")))
        self.assertIsNotNone(envoi.a_envoyer("git merge --no-ff feat", "/p", sur("master")))

    def test_entre_branches_de_travail_passe(self):
        self.assertIsNone(envoi.a_envoyer("git merge main", "/p", sur("feat")))

    def test_checkout_main_puis_merge_sur_la_meme_ligne(self):
        self.assertIsNotNone(envoi.a_envoyer("git checkout main && git merge feat", "/p", sur("feat")))
        self.assertIsNotNone(envoi.a_envoyer("git switch main; git merge feat", "/p", sur("feat")))
        self.assertIsNone(envoi.a_envoyer("git switch -c essai && git merge feat", "/p", sur("main")))

    def test_le_dossier_vise_compte(self):
        vus = []

        def courante(d):
            vus.append(d)
            return "main" if d.endswith("code") else "feat"
        self.assertIsNotNone(envoi.a_envoyer("git -C code merge feat", "/p", courante))
        self.assertTrue(vus[-1].endswith("code"))

    def test_abandon_passe(self):
        self.assertIsNone(envoi.a_envoyer("git merge --abort", "/p", sur("main")))

    def test_merge_base_n_est_pas_un_merge(self):
        self.assertIsNone(envoi.a_envoyer("git merge-base main feat", "/p", sur("main")))


class Developpement(unittest.TestCase):
    """17/12/2026 (0.20.9) : libre sur ses branches, le clic pour entrer dans `dev`."""

    def juge(self, cmd, branche="feat"):
        return envoi.a_envoyer(cmd, "/p", sur(branche), SANS_AMONT)

    def test_entrer_dans_dev_attend(self):
        for cmd in ("git push origin dev", "git push origin HEAD:dev", "git push origin feat:refs/heads/dev",
                    "git push origin :dev", "git checkout dev && git merge feat"):
            self.assertIsNotNone(self.juge(cmd), cmd)
        self.assertIsNotNone(self.juge("git push", "dev"))
        self.assertIsNotNone(self.juge("git merge origin/feat", "dev"))
        self.assertIsNotNone(self.juge("git merge origin/dev feat", "dev"))

    def test_temoins_ses_branches_restent_libres(self):
        for cmd in ("git push origin feat", "git push origin dev-feat", "git push origin dev/feat",
                    "git merge origin/dev", "git merge dev"):
            self.assertIsNone(self.juge(cmd), cmd)
        self.assertIsNone(self.juge("git merge --ff-only origin/dev", "dev"))


class GitHub(unittest.TestCase):
    def fusion(self, cmd, cible="lot/parent"):
        vus = []

        def lue(dossier, demande, depot):
            vus.append((dossier, demande, depot))
            return cible
        return envoi.a_envoyer(cmd, "/p", sur("feat"), cible_pr=lue), vus

    def test_la_branche_qui_recoit_decide(self):
        for cible in ("main", "master", "dev"):
            self.assertIsNotNone(self.fusion("gh pr merge 12 --squash", cible)[0], cible)
        self.assertIsNone(self.fusion("gh pr merge 12 --squash")[0])
        # Illisible (hors ligne, demande inconnue) : le clic.
        self.assertIn("ne se lit pas", self.fusion("gh pr merge 12", "")[0])

    def test_la_bonne_demande_est_lue(self):
        for cmd, attendu in (("gh pr merge 12 --squash", ("12", "")), ("gh pr merge -b 'x' 12", ("12", "")),
                             ("gh pr merge", ("", "")), ("gh pr -R o/r merge 12", ("12", "o/r")),
                             ("gh pr merge 12 --repo=o/r", ("12", "o/r")),
                             ("git checkout lot && gh pr merge", ("lot", ""))):
            self.assertEqual(self.fusion(cmd)[1][0][1:], attendu, cmd)

    def test_dans_le_doute_le_clic(self):
        for cmd in ('gh pr merge "$n"', "gh pr edit 3 --base main && gh pr merge 3", "GH_REPO=o/r gh pr merge 3",
                    "for n in 1 2 3 4; do gh pr merge $n; done"):
            self.assertIsNotNone(self.fusion(cmd)[0], cmd)
        self.assertIsNone(self.fusion("for n in 1 2; do gh pr merge $n; done")[0])

    def test_gh(self):
        self.assertIsNotNone(envoi.a_envoyer("gh api graphql -f query='mutation{mergePullRequest(x)}'", "/p", sur("feat")))
        self.assertIsNotNone(envoi.a_envoyer("gh api -X PUT repos/o/r/pulls/3/merge", "/p", sur("feat")))
        self.assertIsNone(envoi.a_envoyer("gh pr view 12", "/p", sur("main")))
        self.assertIsNone(envoi.a_envoyer("gh api repos/o/r/pulls/3/merge", "/p", sur("main")))


class Hook(unittest.TestCase):
    def test_powershell(self):
        d = {"tool_name": "PowerShell", "cwd": "C:\\p",
             "tool_input": {"command": "Set-Location C:\\p\\code; git push origin main"}}
        self.assertIsNotNone(envoi.juge(d))
        d["tool_input"]["command"] = "Set-Location C:\\p\\code; git push origin feat"
        self.assertIsNone(envoi.juge(d))

    def test_autre_outil(self):
        self.assertIsNone(envoi.juge({"tool_name": "Read", "tool_input": {"file_path": "push"}}))


class Lanceur(unittest.TestCase):
    def lance(self, cmd, cwd):
        entree = {"tool_name": "Bash", "cwd": cwd, "tool_input": {"command": cmd}}
        return subprocess.run(["sh", LANCEUR, "envoi"], input=json.dumps(entree).encode("utf-8"),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)

    def test_par_le_lanceur(self):
        with tempfile.TemporaryDirectory() as t:
            subprocess.run(["git", "init", "-q", "-b", "main", t], check=True)
            o = self.lance("git merge feat", t)
            self.assertEqual(o.returncode, 0, o.stderr)
            sortie = json.loads(o.stdout.decode("utf-8"))["hookSpecificOutput"]
            self.assertEqual(sortie["permissionDecision"], "ask")
            o = self.lance("git commit -m push", t)
            self.assertEqual((o.returncode, o.stdout), (0, b""), o.stderr)


class Libre(unittest.TestCase):
    """0.19.29 (décision du 05/12) : un projet en mise en ligne libre
    (`production-oui: non`) ne demande plus le clic pour ses branches de production
    déclarées ; la garde de la Production journalise le geste."""

    def setUp(self):
        import shutil
        from unittest import mock
        import adopte
        self.h = os.path.realpath(tempfile.mkdtemp(prefix="envoi-"))
        self.addCleanup(shutil.rmtree, self.h, True)
        env = mock.patch.dict(os.environ, {"HOME": self.h, "USERPROFILE": self.h,
                                           "CLAUDE_PLUGIN_DATA": os.path.join(self.h, "data")})
        env.start()
        self.addCleanup(env.stop)
        self.p = os.path.join(self.h, "Solo")
        os.makedirs(self.p)
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=self.p, check=True)
        with mock.patch("sys.stdout"), mock.patch("sys.stderr"):
            adopte.main([self.p, "--go"])
        with open(os.path.join(self.p, "brain", "fact", "rules.md"), encoding="utf-8") as h:
            self.corps = h.read()

    def regles(self, entete):
        with open(os.path.join(self.p, "brain", "fact", "rules.md"), "w", encoding="utf-8") as h:
            h.write("---\n" + entete + "---\n" + self.corps)

    def juge(self, cmd):
        from unittest import mock
        with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": self.p}):
            return envoi.juge({"tool_name": "Bash", "cwd": self.p, "tool_input": {"command": cmd}})

    def test_la_branche_de_production_libre_part_sans_clic(self):
        self.regles("production: main\nproduction-oui: non\n")
        self.assertIsNone(self.juge("git push origin main"))
        self.assertIsNone(self.juge("git push"))
        self.assertIsNone(self.juge("git merge dev"))
        # TÉMOIN : une branche principale non déclarée attend toujours.
        self.assertIsNotNone(self.juge("git push origin master"))

    def test_une_branche_de_production_declaree_attend(self):
        self.regles("production: live\n")
        self.assertIsNotNone(self.juge("git push origin live"))
        self.assertIsNone(self.juge("git push origin lot"))

    def test_temoins_le_clic_reste_ailleurs(self):
        self.regles("production: main\n")
        self.assertIsNotNone(self.juge("git push origin main"))
        self.regles("production: main\nproduction-oui: non\nproduction-agent: OPS\n")
        self.assertIsNotNone(self.juge("git push origin main"))
        self.regles("production-oui: non\n")
        self.assertIsNotNone(self.juge("git push origin main"))


if __name__ == "__main__":
    unittest.main()
