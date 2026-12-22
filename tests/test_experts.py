# -*- coding: utf-8 -*-
"""La garde des agents experts (B16) — le registre local, et lui seul.

Le juge des faits a été retiré le 20/12/2026 : sur un poste réel il était passé
1 014 fois en deux mois sans rendre un seul avis (`B16-muet` à chaque fois). Ces
essais épinglent ce qui reste, et que plus aucun modèle n'est appelé en fin de tour."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ICI)
import env_windows  # noqa: E402

sys.path.insert(0, os.path.join(ICI, "..", "py"))
import experts  # noqa: E402

MAIN = os.path.abspath(os.path.join(ICI, "..", "py", "main.py"))


def _git(d, *a):
    subprocess.run(["git"] + list(a), cwd=d, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


class Essais(unittest.TestCase):
    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp(prefix="harnais-experts-"))
        self.addCleanup(shutil.rmtree, self.d, True)

    def test_le_registre_est_a_cote_des_faits_jamais_dedans(self):
        fact = os.path.join(self.d, "brain", "fact")
        self.assertEqual(experts.registre_local(fact),
                         os.path.join(self.d, "brain", "local", "registre.md"))
        self.assertEqual(experts.registre_local(fact + "/"),
                         os.path.join(self.d, "brain", "local", "registre.md"))

    def test_git_dit_si_le_registre_est_ignore(self):
        subprocess.run(["git", "init", "-q"], cwd=self.d, stdout=subprocess.PIPE)
        reg = os.path.join(self.d, "brain", "local", "registre.md")
        os.makedirs(os.path.dirname(reg))
        with open(reg, "w") as h:
            h.write("x")
        self.assertFalse(experts.ignore_par_git(reg))
        with open(os.path.join(self.d, ".gitignore"), "w") as h:
            h.write("brain/local/\n")
        self.assertTrue(experts.ignore_par_git(reg))

    # ── la garde ────────────────────────────────────────────────────────────

    def _monte(self):
        _git(self.d, "init", "-q", "-b", "main")
        fact = os.path.join(self.d, "brain", "fact")
        os.makedirs(fact)
        reg = experts.registre_local(fact)
        os.makedirs(os.path.dirname(reg))
        with open(reg, "w", encoding="utf-8") as h:
            h.write("- un numéro\n")
        ed = os.path.join(self.d, "etat")
        os.makedirs(ed)
        return fact, reg, ed

    def test_un_registre_que_git_suit_est_refuse_une_fois_par_etat(self):
        fact, reg, ed = self._monte()
        v = experts.garde(fact, ed, "s", lambda p: p)
        self.assertEqual(v[1:], ("B16-local", "1"))
        self.assertIn("SUIVI par le dépôt", v[0])
        self.assertIn(reg, v[0])
        self.assertIsNone(experts.garde(fact, ed, "s", lambda p: p), "le même état ne renvoie qu'une fois")
        # Une autre session le redit : le défaut est toujours là.
        self.assertIsNotNone(experts.garde(fact, ed, "t", lambda p: p))

    def test_un_registre_ignore_ou_absent_ne_dit_rien(self):
        fact, reg, ed = self._monte()
        with open(os.path.join(self.d, ".gitignore"), "w") as h:
            h.write("brain/local/\n")
        self.assertIsNone(experts.garde(fact, ed, "s", lambda p: p))
        os.remove(reg)
        os.remove(os.path.join(self.d, ".gitignore"))
        self.assertIsNone(experts.garde(fact, ed, "s", lambda p: p))
        self.assertIsNone(experts.garde(None, ed, "s", lambda p: p))
        self.assertIsNone(experts.garde(os.path.join(self.d, "nulle-part"), ed, "s", lambda p: p))

    def test_il_n_y_a_plus_de_juge(self):
        for nom in ("juge", "_claude", "invite", "lis_verdict", "rappel", "trop_de_fiches",
                    "messages_humain", "MODELE"):
            self.assertFalse(hasattr(experts, nom), nom)


class FinDeTourExpert(unittest.TestCase):
    """DE BOUT EN BOUT, par le lanceur des hooks : un faux `claude` attend dans le
    PATH et dans la maison, et note chaque appel. Il ne doit jamais sonner."""

    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp(prefix="harnais-expert-tour-"))
        self.addCleanup(shutil.rmtree, self.d, True)
        self.p = os.path.join(self.d, "expert")
        j = os.path.join
        for sous in ("fact", "mind"):
            os.makedirs(j(self.p, "brain", sous))
        _git(self.p, "init", "-q", "-b", "main")
        with open(j(self.p, "brain", "fact", "base.md"), "w", encoding="utf-8") as h:
            h.write("---\ncap: le droit de la société\n---\n\n## Nature\nLe juriste.\n")
        with open(j(self.p, "brain", "mind", "state.md"), "w", encoding="utf-8") as h:
            h.write("---\nmaj: %s\nsante: verte\njalon: J\n---\n"
                    % __import__("datetime").date.today().isoformat())
        with open(j(self.p, "brain", "mind", "todo.md"), "w", encoding="utf-8") as h:
            h.write("# À faire\n\n- [ ] !moyen **Relire le pacte**\n      fini quand → relu.\n")
        _git(self.p, "add", "-A")
        _git(self.p, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "socle")
        # Le faux juge, sous les deux formes qu'un poste sait lancer.
        self.note = j(self.d, "juge.log")
        self.bin = j(self.d, "maison", ".local", "bin")
        os.makedirs(self.bin)
        with open(j(self.bin, "claude"), "w", encoding="utf-8", newline="\n") as h:
            h.write("#!/bin/sh\necho appel >> '%s'\n" % self.note.replace("\\", "/"))
        os.chmod(j(self.bin, "claude"), 0o755)
        with open(j(self.bin, "claude.cmd"), "w", encoding="utf-8") as h:
            h.write('@echo appel>> "%s"\r\n' % self.note)
        self.t = j(self.d, "t.jsonl")
        with open(self.t, "w", encoding="utf-8") as h:
            for e in ({"type": "user", "uuid": "u1", "message": {"role": "user", "content":
                       "Le capital de la société est de 10 000 euros, réparti à parts égales."}},
                      {"type": "assistant", "uuid": "a1", "message": {"role": "assistant", "content":
                       [{"type": "text", "text": "Compris."}]}}):
                h.write(json.dumps(e, ensure_ascii=False) + "\n")

    def fin(self, profil, session="s"):
        maison = os.path.join(self.d, "maison")
        env = dict(env_windows.essentiel(), HOME=maison, USERPROFILE=maison,
                   PATH=self.bin + os.pathsep + os.environ.get("PATH", ""),
                   CLAUDE_PLUGIN_DATA=os.path.join(self.d, "data"), CLAUDE_PROJECT_DIR=self.p,
                   CLAUDE_CODE_ENTRYPOINT="cli", HARNAIS_RELECTURE_SIMULEE="aucun", PYTHONUTF8="1")
        if profil:
            env["HARNAIS_PROFIL"] = profil
        r = subprocess.run([sys.executable, MAIN, "attente"], cwd=self.p, env=env,
                           input=json.dumps({"session_id": session, "transcript_path": self.t}).encode(),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return r.returncode, r.stderr.decode("utf-8", "replace")

    def journal(self):
        try:
            with open(os.path.join(self.d, "data", "attente", "blocages.log"), encoding="utf-8") as h:
                return h.read()
        except OSError:
            return ""

    def test_un_fait_donne_n_appelle_plus_aucun_modele(self):
        code, err = self.fin("expert")
        self.assertEqual(code, 0, err)
        self.assertFalse(os.path.exists(self.note), "un modèle a été appelé en fin de tour")
        self.assertNotIn("B16", self.journal(), "plus de ligne « juge muet » au journal")

    def test_le_registre_suivi_est_refuse_a_l_expert_et_a_lui_seul(self):
        reg = os.path.join(self.p, "brain", "local", "registre.md")
        os.makedirs(os.path.dirname(reg))
        with open(reg, "w", encoding="utf-8") as h:
            h.write("- un numéro\n")
        code, err = self.fin("expert")
        self.assertEqual(code, 2, err)
        self.assertIn("SUIVI par le dépôt", err)
        self.assertIn("B16-local", self.journal())
        # TÉMOIN : ignoré, il passe.
        with open(os.path.join(self.p, ".gitignore"), "w") as h:
            h.write("brain/local/\n")
        self.assertEqual(self.fin("expert", "t")[0], 0)
        # TÉMOIN : la garde est celle des experts — un développeur n'est pas renvoyé pour ça.
        os.remove(os.path.join(self.p, ".gitignore"))
        code, err = self.fin("", "u")
        self.assertNotIn("SUIVI par le dépôt", err)
        self.assertFalse(os.path.exists(self.note))


if __name__ == "__main__":
    unittest.main()
