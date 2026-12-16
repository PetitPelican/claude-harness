# -*- coding: utf-8 -*-
"""Un agent bloqué devant une fenêtre le dit au guichet (14/12/2026)."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "py"))
import blocage  # noqa: E402

LANCEUR = os.path.join(os.path.dirname(__file__), "..", "bin", "harnais")

VEILLE = ("  Agents   3 éveillés · 1 endormis\n"
          "    \x1b[32m●\x1b[0m QA              \x1b[2m~/Agentic/Alpha/agents/Alpha QA\x1b[0magents:alpha-qa\n"
          "  ▸ ● OPS Pro         ~/Agentic/Alpha/agents/Alpha OPSalpha:alpha-ops-pro occupé\n"
          "    ○ PO              ~/Agentic/Alpha/agents/Alpha POios:alpha-po    depuis 216 h\n")


def conversation(dossier, commande):
    t = os.path.join(dossier, "conv.jsonl")
    with open(t, "w", encoding="utf-8") as f:
        f.write(json.dumps({"type": "user", "message": {"content": "pousse"}}) + "\n")
        f.write(json.dumps({"type": "assistant", "message": {"content": [
            {"type": "text", "text": "je pousse"},
            {"type": "tool_use", "id": "toolu_1", "name": "Bash", "input": {"command": commande}}]}}) + "\n")
    return t


def evenement(transcript, genre="permission_prompt", session="s1"):
    return {"session_id": session, "transcript_path": transcript, "cwd": "/x",
            "hook_event_name": "Notification", "message": "Claude needs your permission",
            "notification_type": genre}


class Ligne(unittest.TestCase):
    def test_dit_qui_quoi_depuis_quand(self):
        with tempfile.TemporaryDirectory() as d:
            t = conversation(d, "for b in x y; do git push origin $b; done")
            texte, cle = blocage.ligne(evenement(t), "OPS Pro", maintenant=time.mktime((2026, 12, 14, 14, 16, 0, 0, 0, -1)))
            self.assertIn("OPS Pro", texte)
            self.assertIn("14:16", texte)
            self.assertIn("Bash for b in x y; do git push origin $b; done", texte)
            self.assertEqual(cle, "s1|toolu_1|permission_prompt")

    def test_une_question_aux_boutons_se_lit_en_clair(self):
        with tempfile.TemporaryDirectory() as d:
            c = os.path.join(d, "conv.jsonl")
            with open(c, "w", encoding="utf-8") as f:
                f.write(json.dumps({"type": "assistant", "message": {"content": [
                    {"type": "tool_use", "id": "toolu_q", "name": "AskUserQuestion", "input": {"questions": [
                        {"question": "Motif → production. Je déploie ?", "options": []}]}}]}}) + "\n")
            texte, cle = blocage.ligne(evenement(c), "PO Pro")
            self.assertIn("question aux boutons : Motif → production. Je déploie ?", texte)
            self.assertEqual(cle, "s1|toolu_q|permission_prompt")

    def test_la_fin_de_tour_ordinaire_n_est_pas_un_blocage(self):
        with tempfile.TemporaryDirectory() as d:
            t = conversation(d, "ls")
            for genre in ("idle_prompt", "auth_success", None):
                self.assertEqual(blocage.ligne(evenement(t, genre), "OPS Pro"), (None, None))

    def test_saisie_mcp(self):
        texte, _ = blocage.ligne(evenement("/nulle/part", "elicitation_dialog"), "PO Pro")
        self.assertIn("Claude needs your permission", texte)

    def test_conversation_illisible(self):
        texte, _ = blocage.ligne(evenement("/nulle/part"), "PO Pro")
        self.assertIn("Claude needs your permission", texte)


class Eveille(unittest.TestCase):
    def test_eveille_ou_endormi(self):
        self.assertTrue(blocage.eveille(VEILLE, "QA"))
        self.assertTrue(blocage.eveille(VEILLE, "ops pro"))
        self.assertFalse(blocage.eveille(VEILLE, "PO"))      # endormi : on ne réveille pas
        self.assertFalse(blocage.eveille(VEILLE, "Q"))       # pas un préfixe
        self.assertFalse(blocage.eveille("", "QA"))


class Hook(unittest.TestCase):
    """Par le lanceur, avec un faux outil des sessions qui note ce qu'on lui demande."""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.note = os.path.join(self.d, "appels.txt")
        self.faux = os.path.join(self.d, "agents")
        with open(self.faux, "w") as f:
            f.write("#!/bin/sh\nif [ \"$1\" = veille ]; then printf '%%s' \"$VEILLE\"; exit 0; fi\n"
                    "printf '%%s\\n' \"$@\" >> %s\n" % self.note)
        os.chmod(self.faux, 0o755)
        self.t = conversation(self.d, "git push origin $BRANCHE")

    def lance(self, guichet="QA", session=None, genre="permission_prompt", projet=None, veille=VEILLE):
        env = dict(os.environ, HARNAIS_AGENTS_BIN=self.faux, VEILLE=veille,
                   CLAUDE_PLUGIN_DATA=os.path.join(self.d, "data"),
                   CLAUDE_PROJECT_DIR=projet or os.path.join(self.d, "Alpha", "agents", "Alpha OPS"))
        env.pop("HARNAIS_GUICHET", None)
        if guichet:
            env["HARNAIS_GUICHET"] = guichet
        ev = evenement(self.t, genre, session or str(time.time()))
        r = subprocess.run(["sh", LANCEUR, "blocage"], input=json.dumps(ev).encode(), env=env,
                           capture_output=True, timeout=20)
        time.sleep(0.4)
        return r

    def appels(self):
        try:
            return open(self.note).read()
        except OSError:
            return ""

    def test_mord_une_fenetre_va_au_guichet(self):
        r = self.lance()
        self.assertEqual(r.returncode, 0, r.stderr)
        a = self.appels()
        self.assertTrue(a.startswith("dis\nQA\n[blocage] "), a)
        self.assertIn("git push origin $BRANCHE", a)

    def test_une_fenetre_ne_part_qu_une_fois(self):
        self.lance(session="meme")
        self.lance(session="meme")
        self.assertEqual(self.appels().count("[blocage]"), 1)

    def test_temoins_rien_ne_part(self):
        self.lance(guichet="")                                  # pas de guichet déclaré
        self.lance(genre="idle_prompt")                          # fin de tour ordinaire
        self.lance(guichet="PO")                                 # guichet endormi : pas de réveil
        self.lance(projet=os.path.join(self.d, "Alpha", "agents", "QA"))   # le guichet lui-même
        self.assertEqual(self.appels(), "")


if __name__ == "__main__":
    unittest.main()
