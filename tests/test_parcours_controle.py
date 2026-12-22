# -*- coding: utf-8 -*-
"""`harnais parcours controle` (lot 1.3 et 1.5, 21/12/2026) : le contrôle d'une
étape se joue, et sa preuve s'écrit avec l'empreinte du code."""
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

import parcours


def ecris(base, rel, texte):
    p = os.path.join(base, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="") as h:
        h.write(texte)
    return p


TODO = ("# todo\n\n## Parcours — Essai\n"
        "- [x] 1. Besoin — sortie : le oui — contrôle : aucun (accord de l'humain)\n"
        "- [~] 2. Code — sortie : écrit — contrôle : `test -f ok.txt`\n"
        "- [ ] 3. Relire — sortie : relu\n")


class Base(unittest.TestCase):

    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp(prefix="essai-controle-"))
        self.a = os.path.join(self.d, "Alpha")
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
                   GIT_COMMITTER_EMAIL="t@t")
        subprocess.run(["git", "init", "-q", "-b", "main", self.a], check=True)
        ecris(self.a, ".claude/settings.json", '{"enabledPlugins":{"harnais@atelier":true}}')
        ecris(self.a, "brain/fact/base.md", "---\ncap: x\n---\n")
        ecris(self.a, "brain/mind/state.md", "---\nmaj: 2026-12-21\n---\n")
        self.todo = ecris(self.a, "brain/mind/todo.md", TODO)
        ecris(self.a, "src/a.py", "x = 1\n")
        subprocess.run(["git", "-C", self.a, "add", "-A"], check=True, env=env, capture_output=True)
        subprocess.run(["git", "-C", self.a, "commit", "-qm", "un"], check=True, env=env, capture_output=True)
        self.env = mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": self.a,
                                               "CLAUDE_PLUGIN_DATA": os.path.join(self.d, "data")})
        self.env.start()
        self.cwd = os.getcwd()
        os.chdir(self.a)

    def tearDown(self):
        os.chdir(self.cwd)
        self.env.stop()
        shutil.rmtree(self.d, ignore_errors=True)

    def joue(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch("sys.stdout", out), mock.patch("sys.stderr", err):
            code = parcours.main(["controle"] + list(args))
        return code, out.getvalue() + err.getvalue()


class Controle(Base):

    def test_reussi_la_preuve_est_ecrite_avec_l_empreinte(self):
        ecris(self.a, "ok.txt", "")
        code, out = self.joue()
        self.assertEqual(code, 0, out)
        self.assertIn("RÉUSSI", out)
        p = parcours.preuve(self.a, "Code", "test -f ok.txt")
        self.assertIsNotNone(p, "la preuve est écrite")
        self.assertEqual(p["code"], 0)
        self.assertEqual(p["empreinte"], parcours.empreinte(self.a))
        self.assertLessEqual(abs(p["quand"] - time.time()), 60)

    def test_echec_pas_de_preuve_et_deux_echecs_demandent_une_question(self):
        code, out = self.joue()
        self.assertEqual(code, 1, out)
        self.assertIn("ÉCHEC", out)
        self.assertIsNone(parcours.preuve(self.a, "Code", "test -f ok.txt"))
        self.assertNotIn("boutons", out, "TÉMOIN : un seul échec ne demande rien")
        code, out = self.joue()
        self.assertEqual(code, 1)
        self.assertIn("2 échecs", out)
        self.assertIn("AskUserQuestion", out)
        self.assertEqual(parcours.echecs(self.a, "Code", "test -f ok.txt"), 2)
        # Une réussite efface les échecs, et un échec après une réussite retire la preuve.
        ecris(self.a, "ok.txt", "")
        self.assertEqual(self.joue()[0], 0)
        self.assertEqual(parcours.echecs(self.a, "Code", "test -f ok.txt"), 0)
        os.remove(os.path.join(self.a, "ok.txt"))
        self.assertEqual(self.joue()[0], 1)
        self.assertIsNone(parcours.preuve(self.a, "Code", "test -f ok.txt"))

    def test_un_tube_ne_masque_pas_l_echec(self):
        # Audit du CTO (22/12) : sans `pipefail`, `pytest | tail` rendait le code de
        # `tail`, et une étape aux essais rouges était notée réussie.
        ecris(self.a, "brain/mind/todo.md", TODO.replace("`test -f ok.txt`", "`test -f ok.txt | cat`"))
        code, out = self.joue()
        self.assertEqual(code, 1, out)
        self.assertIsNone(parcours.preuve(self.a, "Code", "test -f ok.txt | cat"))
        ecris(self.a, "ok.txt", "")
        self.assertEqual(self.joue()[0], 0, "TÉMOIN : le même tube, sans échec, réussit")

    def test_l_empreinte_suit_le_code_pas_la_memoire(self):
        e0 = parcours.empreinte(self.a)
        self.assertRegex(e0 or "", r"^[0-9a-f]{40}$")
        # Cocher l'étape, écrire l'état ou une décision : la preuve tient.
        ecris(self.a, "brain/mind/todo.md", TODO.replace("[~] 2.", "[x] 2."))
        ecris(self.a, "brain/mind/state.md", "---\nmaj: 2026-12-22\n---\n")
        ecris(self.a, "docs/decisions.md", "- une\n")
        self.assertEqual(parcours.empreinte(self.a), e0)
        # Le code change (suivi, puis nouveau fichier, puis son contenu) : elle change.
        ecris(self.a, "src/a.py", "x = 2\n")
        e1 = parcours.empreinte(self.a)
        self.assertNotEqual(e1, e0)
        ecris(self.a, "src/b.py", "y = 1\n")
        e2 = parcours.empreinte(self.a)
        self.assertNotEqual(e2, e1)
        t = time.time() + 5
        ecris(self.a, "src/b.py", "y = 22\n")
        os.utime(os.path.join(self.a, "src", "b.py"), (t, t))
        self.assertNotEqual(parcours.empreinte(self.a), e2)
        # Une copie de code `code*/` à elle : comptée.
        c = os.path.join(self.a, "code-x")
        subprocess.run(["git", "init", "-q", "-b", "main", c], check=True)
        e3 = parcours.empreinte(self.a)
        ecris(c, "m.py", "z = 1\n")
        self.assertNotEqual(parcours.empreinte(self.a), e3)

    def test_etape_sans_controle_ou_de_jugement(self):
        ecris(self.a, "brain/mind/todo.md", TODO.replace("[~] 2.", "[x] 2.").replace("[ ] 3.", "[~] 3."))
        code, out = self.joue()
        self.assertEqual(code, 2, out)
        self.assertIn("pas de contrôle", out)
        self.assertIn("— contrôle : aucun (", out, "elle dit comment l'écrire")
        code, out = self.joue("--etape", "1")
        self.assertEqual(code, 0, out)
        self.assertIn("jugement", out)
        self.assertIsNone(parcours.preuve(self.a, "Besoin", None))

    def test_une_etape_designee_par_son_numero(self):
        ecris(self.a, "brain/mind/todo.md", TODO.replace("[~] 2.", "[x] 2.").replace("[ ] 3.", "[~] 3."))
        ecris(self.a, "ok.txt", "")
        code, out = self.joue("--etape", "2")
        self.assertEqual(code, 0, out)
        self.assertIsNotNone(parcours.preuve(self.a, "Code", "test -f ok.txt"))
        self.assertEqual(self.joue("--etape", "9")[0], 2)

    def test_la_sortie_de_la_commande_est_montree_sa_fin_seulement(self):
        ecris(self.a, "brain/mind/todo.md",
              TODO.replace("`test -f ok.txt`", "`for i in $(seq 1 200); do echo ligne$i; done; exit 3`"))
        code, out = self.joue()
        self.assertEqual(code, 1)
        self.assertIn("ligne200", out)
        self.assertNotIn("ligne1\n", out)
        self.assertIn("code 3", out)


class Observation(Base):
    """Lot 1.4 et 1.7 : en fin de tour, une étape qui vient d'être cochée est
    notée selon sa preuve — en OBSERVATION (décision de l'humain, 20/12) :
    notée, jamais renvoyée."""

    def coche(self, n):
        t = TODO
        for k in range(1, n + 1):
            t = t.replace("[~] %d." % k, "[x] %d." % k).replace("[ ] %d." % k, "[x] %d." % k)
        ecris(self.a, "brain/mind/todo.md", t)

    def obs(self):
        with open(self.todo, encoding="utf-8") as h:
            return parcours.observe(self.a, h.read())

    def test_la_premiere_fois_tout_ce_qui_est_coche_est_amnistie(self):
        self.assertEqual(self.obs(), [], "l'étape 1, déjà cochée avant la garde, n'est pas jugée")
        self.assertEqual(parcours.clotures(self.a), [])

    def test_cochee_avec_preuve_sans_preuve_perimee_jugement_sans_controle(self):
        self.obs()
        ecris(self.a, "ok.txt", "")
        self.assertEqual(self.joue()[0], 0)
        self.coche(2)
        self.assertEqual([(o["etape"], o["sorte"]) for o in self.obs()], [("Code", "preuve")])
        self.assertEqual(self.obs(), [], "une étape n'est notée qu'une fois")
        # Sans preuve.
        ecris(self.a, "brain/mind/todo.md", TODO)
        self.obs()
        os.remove(os.path.join(self.a, "ok.txt"))
        parcours._ecris_preuves(self.a, dict(parcours._lis_preuves(self.a), preuves={}))
        self.coche(2)
        self.assertEqual([o["sorte"] for o in self.obs()], ["sans-preuve"])
        # Preuve faite, puis le code a bougé avant la coche : périmée.
        ecris(self.a, "brain/mind/todo.md", TODO)
        self.obs()
        ecris(self.a, "ok.txt", "")
        self.assertEqual(self.joue()[0], 0)
        ecris(self.a, "src/a.py", "x = 3\n")
        self.coche(2)
        self.assertEqual([o["sorte"] for o in self.obs()], ["preuve-perimee"])
        # Étape sans contrôle, puis étape de jugement.
        self.coche(3)
        self.assertEqual([o["sorte"] for o in self.obs()], ["sans-controle"])
        ecris(self.a, "brain/mind/todo.md", TODO.replace("[x] 1.", "[ ] 1."))
        self.obs()
        ecris(self.a, "brain/mind/todo.md", TODO)
        self.assertEqual([o["sorte"] for o in self.obs()], ["jugement"])
        sortes = [c["sorte"] for c in parcours.clotures(self.a)]
        self.assertEqual(sortes, ["preuve", "sans-preuve", "preuve-perimee", "sans-controle", "jugement"])

    def test_la_fin_de_tour_note_sans_renvoyer(self):
        import json as _json
        self.obs()
        self.coche(2)
        main = os.path.join(ICI, "..", "py", "main.py")
        r = subprocess.run([sys.executable, main, "attente"], cwd=self.a, capture_output=True,
                           input=_json.dumps({"session_id": "s1", "hook_event_name": "Stop"}).encode(),
                           env=dict(os.environ, PYTHONUTF8="1", CLAUDE_PROJECT_DIR=self.a))
        self.assertNotIn(b"preuve", r.stderr, "observation : aucun renvoi pour le parcours")
        self.assertEqual([c["sorte"] for c in parcours.clotures(self.a)], ["sans-preuve"],
                         r.stderr.decode("utf-8", "replace"))


TODO_SF = ("# todo\n\n## Parcours — Essai\n"
           "- [ ] 1. Code — sortie : écrit — contrôle : aucun (essai) — savoir-faire : `tdd`\n"
           "- [ ] 2. Relire — sortie : relu — contrôle : aucun (essai) — savoir-faire : aucun (rien de neuf)\n"
           "- [ ] 3. Doc — sortie : écrite — contrôle : aucun (essai)\n"
           "- [ ] 4. Prose — sortie : x — contrôle : aucun (essai) — savoir-faire : voir la fiche du profil\n")


class SavoirFaireClos(Base):
    """Lot 2.5 : à la clôture d'une étape qui nomme un savoir-faire, la fin de tour
    note s'il a été ouvert — ou si l'étape dit pourquoi il ne s'applique pas."""

    def setUp(self):
        super().setUp()
        import savoir_faire
        self.tr = os.path.join(self.d, "transcripts")
        self.journaux = os.path.join(self.tr, __import__("socle").cle_memoire(os.path.realpath(self.a)))
        os.makedirs(self.journaux)
        self.env2 = mock.patch.dict(os.environ, {"HARNAIS_TRANSCRIPTS": self.tr})
        self.env2.start()
        self.addCleanup(self.env2.stop)
        ecris(self.a, "brain/mind/todo.md", TODO_SF)
        parcours.observe(self.a, TODO_SF)      # la première fois : amnistie

    def session(self, *blocs, mtime=None):
        p = os.path.join(self.journaux, "s.jsonl")
        with open(p, "w", encoding="utf-8") as h:
            h.write(json.dumps({"type": "user", "message": {"role": "user", "content": "bonjour"}}) + "\n")
            for b in blocs:
                h.write(json.dumps({"type": "assistant", "message": {"role": "assistant",
                                                                    "content": [b]}}) + "\n")
        if mtime:
            os.utime(p, (mtime, mtime))

    def clos(self, *n):
        t = TODO_SF
        for k in n:
            t = t.replace("[ ] %d." % k, "[x] %d." % k)
        return {o["etape"]: o.get("savoir_faire") for o in parcours.observe(self.a, t)}

    def test_ouvert(self):
        self.session({"type": "tool_use", "name": "Skill", "input": {"skill": "harnais:tdd"}})
        self.assertEqual(self.clos(1)["Code"]["sorte"], "ouvert")

    def test_notice_lue_directement(self):
        self.session({"type": "tool_use", "name": "Read",
                      "input": {"file_path": "/x/.claude/skills/tdd/SKILL.md"}})
        self.assertEqual(self.clos(1)["Code"]["sorte"], "ouvert")

    def test_non_ouvert_raison_et_rien(self):
        self.session({"type": "tool_use", "name": "Skill", "input": {"skill": "autre"}})
        c = self.clos(1, 2, 3, 4)
        self.assertIsNone(c["Prose"], "une phrase ne nomme aucun savoir-faire")
        self.assertEqual(c["Code"]["sorte"], "non-ouvert")
        self.assertEqual(c["Code"]["manque"], ["tdd"])
        self.assertEqual(c["Relire"], {"sorte": "raison"})
        self.assertIsNone(c["Doc"], "une étape qui ne nomme rien n'est pas comptée")

    def test_une_vieille_session_ne_compte_pas(self):
        self.session({"type": "tool_use", "name": "Skill", "input": {"skill": "tdd"}},
                     mtime=time.time() - 10 * 86400)
        self.assertEqual(self.clos(1)["Code"]["sorte"], "illisible",
                         "aucune transcription des sept derniers jours")

    def test_par_la_fin_de_tour_avec_le_journal_de_la_session(self):
        import json as _json
        ailleurs = os.path.join(self.d, "ailleurs")
        os.makedirs(ailleurs)
        with open(os.path.join(ailleurs, "s2.jsonl"), "w", encoding="utf-8") as h:
            h.write(_json.dumps({"type": "assistant", "message": {"role": "assistant", "content": [
                {"type": "tool_use", "name": "Skill", "input": {"skill": "tdd"}}]}}) + "\n")
        ecris(self.a, "brain/mind/todo.md", TODO_SF.replace("[ ] 1.", "[x] 1."))
        main = os.path.join(ICI, "..", "py", "main.py")
        r = subprocess.run([sys.executable, main, "attente"], cwd=self.a, capture_output=True,
                           input=_json.dumps({"session_id": "s1", "hook_event_name": "Stop",
                                              "transcript_path": os.path.join(ailleurs, "s2.jsonl")}).encode(),
                           env=dict(os.environ, PYTHONUTF8="1", CLAUDE_PROJECT_DIR=self.a))
        c = parcours.clotures(self.a)
        self.assertEqual([x.get("savoir_faire", {}).get("sorte") for x in c], ["ouvert"],
                         r.stderr.decode("utf-8", "replace"))


TODO_CE = ("# todo\n\n## Parcours — Contre-expertise : la page des retours\n"
           "- [ ] 1. Demande d’origine — sortie : citée — contrôle : aucun (citation)\n"
           "- [ ] 2. Critères — sortie : listés — contrôle : aucun (liste écrite)\n"
           "- [ ] 5. Verdict — sortie : le tableau — contrôle : aucun (jugement)\n")


class DemandeCitee(Base):
    """Lot 4.4 : à la clôture de « Demande d'origine » et de « Verdict » d'une
    contre-expertise, la citation est cherchée dans les mots de l'humain.
    Observation : notée, jamais renvoyée."""

    def setUp(self):
        super().setUp()
        import demandes
        demandes.note(demandes.cle(self.a), "Alpha", "s0",
                      "refais la page des retours COMMANDES avec les filtres en clair", time.time())
        parcours.observe(self.a, TODO_CE)      # la première fois : amnistie

    def clos(self, todo, *lignes):
        t = todo
        for avant, apres in lignes:
            self.assertIn(avant, t)
            t = t.replace(avant, apres)
        # Le libellé garde ce que l'agent écrit après le nom (la citation) : clé = le nom.
        return {o["etape"].split(" — ")[0]: o.get("demande") for o in parcours.observe(self.a, t)}

    def test_citee_introuvable_et_etape_hors_sujet(self):
        c = self.clos(TODO_CE,
                      ("[ ] 1. Demande d’origine — sortie : citée",
                       "[x] 1. Demande d’origine — « la page des retours COMMANDES avec les filtres » (21/12) — sortie : citée"),
                      ("[ ] 2.", "[x] 2."),
                      ("[ ] 5. Verdict — sortie",
                       "[x] 5. Verdict — « une page qui fait tout ce que le plan a prévu » — sortie"))
        self.assertEqual(c["Demande d’origine"]["sorte"], "citee")
        self.assertEqual(c["Demande d’origine"]["agent"], "Alpha")
        self.assertIsNone(c["Critères"], "seules la demande et le verdict sont jugés")
        self.assertEqual(c["Verdict"]["sorte"], "introuvable")

    def test_sans_citation(self):
        c = self.clos(TODO_CE, ("[ ] 1.", "[x] 1."))
        self.assertEqual(c["Demande d’origine"], {"sorte": "sans-citation", "citations": 0})

    def test_un_autre_parcours_n_est_pas_juge(self):
        autre = TODO_CE.replace("Contre-expertise : la page des retours", "Fonctionnalité : la page")
        parcours.observe(self.a, autre)
        c = self.clos(autre, ("[ ] 1.", "[x] 1."))
        self.assertIsNone(c["Demande d’origine"])


class SansEtape(Base):
    """Lot 1.8 (B20-sans-etape) : du code modifié ou commité sans étape de
    parcours en cours renvoie UNE fois par session."""

    def stop(self, session="s1"):
        import json as _json
        main = os.path.join(ICI, "..", "py", "main.py")
        r = subprocess.run([sys.executable, main, "attente"], cwd=self.a, capture_output=True,
                           input=_json.dumps({"session_id": session, "hook_event_name": "Stop"}).encode(),
                           env=dict(os.environ, PYTHONUTF8="1", CLAUDE_PROJECT_DIR=self.a))
        return r.returncode, r.stderr.decode("utf-8", "replace")

    def todo_frais(self, texte):
        ecris(self.a, "brain/mind/todo.md", texte)
        t = time.time() + 30                  # plus récente que le code : B1 se tait
        os.utime(self.todo, (t, t))

    def test_code_modifie_sans_parcours_renvoie_une_fois(self):
        ecris(self.a, "src/a.py", "x = 2\n")
        self.todo_frais("# todo\n\n- [ ] une tâche\n")
        code, err = self.stop()
        self.assertEqual(code, 2, err)
        self.assertIn("sans étape en cours", err)
        self.assertIn("## Parcours", err, "il dit comment l'écrire")
        code, err = self.stop()
        self.assertNotIn("sans étape en cours", err, "une seule fois par session")
        code, err = self.stop("s2")
        self.assertIn("sans étape en cours", err, "une autre session : une fois de plus")

    def test_parcours_fini_aussi(self):
        ecris(self.a, "src/a.py", "x = 2\n")
        self.todo_frais(TODO.replace("[~] 2.", "[x] 2.").replace("[ ] 3.", "[x] 3."))
        self.assertIn("sans étape en cours", self.stop()[1])

    def test_temoins_une_etape_en_cours_ou_rien_de_touche(self):
        ecris(self.a, "src/a.py", "x = 2\n")
        self.todo_frais(TODO)
        self.assertNotIn("sans étape en cours", self.stop()[1])
        subprocess.run(["git", "-C", self.a, "checkout", "-q", "--", "src/a.py"], check=True)
        self.todo_frais("# todo\n\n- [ ] une tâche\n")
        self.assertNotIn("sans étape en cours", self.stop("s3")[1], "aucun code touché")

    def test_un_commit_dans_le_tour_compte(self):
        self.todo_frais("# todo\n\n- [ ] une tâche\n")
        self.assertNotIn("sans étape en cours", self.stop()[1], "TÉMOIN : rien de touché")
        ecris(self.a, "src/a.py", "x = 5\n")
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
                   GIT_COMMITTER_EMAIL="t@t")
        subprocess.run(["git", "-C", self.a, "commit", "-qam", "deux"], check=True, env=env,
                       capture_output=True)
        self.todo_frais("# todo\n\n- [ ] une tâche\n")
        code, err = self.stop()
        self.assertIn("sans étape en cours", err)


class TodoTenue(SansEtape):
    """Lot 5 : « todo en retard » quitte le briefing (redite chaque matin, jamais
    exigée) et devient la garde B1 : un commit du tour plus récent que la todo, qui ne
    la porte pas, renvoie une fois — même avec une étape en cours, que B20 laisse passer."""

    ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
               GIT_COMMITTER_EMAIL="t@t")

    def commit(self, *fichiers):
        for f in fichiers:
            with open(os.path.join(self.a, f), "a", encoding="utf-8") as h:
                h.write("# x\n")
        subprocess.run(["git", "-C", self.a, "add", "--"] + list(fichiers), check=True, env=self.ENV,
                       capture_output=True)
        subprocess.run(["git", "-C", self.a, "commit", "-qm", "c"], check=True, env=self.ENV,
                       capture_output=True)

    def todo_vieille(self, heures=2):
        t = time.time() - heures * 3600
        os.utime(self.todo, (t, t))

    def test_un_commit_sans_la_todo_renvoie_une_fois(self):
        self.todo_vieille()
        code, err = self.stop()
        self.assertNotIn("sans mettre", err, "TÉMOIN : rien de commité dans le tour")
        self.commit("src/a.py")
        code, err = self.stop()
        self.assertEqual(code, 2, err)
        self.assertIn("sans mettre", err)
        self.assertIn("1 commit(s) dans ce tour", err)
        self.assertNotIn("sans étape en cours", err, "une étape est en cours : B20 se tait")
        code, err = self.stop()
        self.assertNotIn("sans mettre", err, "une fois pour le même état")
        self.commit("src/a.py")
        self.assertIn("1 commit(s) dans ce tour", self.stop()[1], "un commit de plus : l'état a changé")

    def test_un_commit_qui_porte_la_todo_ou_qui_la_suit_ne_compte_pas(self):
        self.todo_vieille()
        self.stop()
        self.commit("src/a.py", "brain/mind/todo.md")
        self.todo_vieille()                   # le commit seul la tient, pas sa date
        self.assertNotIn("sans mettre", self.stop()[1], "le commit porte la todo")
        self.todo_vieille(heures=0.2)
        self.commit("src/a.py")
        self.assertNotIn("sans mettre", self.stop()[1], "todo écrite dans la demi-heure d'avant")


if __name__ == "__main__":
    unittest.main()
