# -*- coding: utf-8 -*-
"""`harnais accuse` (22/12/2026) : un message à un autre agent qui n'est qu'un accusé
de réception coûte deux tours (le destinataire, puis l'expéditeur qui reçoit son
rapport) et n'apporte rien. Refusé au moment de l'envoi ; tout le reste passe."""
import io
import json
import os
import sys
import unittest
from unittest import mock

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ICI, "..", "py"))

import accuse


def envoi(message, outil="SendMessage"):
    cle = "message"
    return {"hook_event_name": "PreToolUse", "tool_name": outil,
            "tool_input": {"to": "QA", cle: message}}


ACCUSES = [
    "Merci, bien reçu.",
    "Reçu, merci !",
    "Bien noté, merci pour le retour.",
    "OK, c'est noté.",
    "Parfait, merci beaucoup !",
    "Pris en compte.",
    "Merci, je note, rien à ajouter.",
    "Entendu, merci.",
    "Super, merci de ton retour, c'est noté de mon côté.",
    "Thanks, got it.",
]

UTILES = [
    "OK, lance le déploiement sur dev.",
    "Merci. Peux-tu relire la mesure du lot 3 ?",
    "Reçu. Le contrôle des totaux échoue sur la table des ventes : je corrige et je relance.",
    "Bien noté : la recette est verte, la livraison est dans shared/livraison-12.md, à clore.",
    "Pris en compte, mais il manque la colonne date : ajoute-la avant la recette.",
    "Merci ?",
    "Arrête le traitement en cours.",
    "Corrige la mesure Marge, elle compte deux fois les avoirs.",
]


class Juge(unittest.TestCase):

    def test_un_accuse_seul_est_refuse(self):
        for m in ACCUSES:
            with self.subTest(m=m):
                self.assertIsNotNone(accuse.juge(envoi(m)), m)

    def test_une_action_une_question_un_fait_passent(self):
        for m in UTILES:
            with self.subTest(m=m):
                self.assertIsNone(accuse.juge(envoi(m)), m)

    def test_par_hud_aussi(self):
        self.assertIsNotNone(accuse.juge(envoi("Merci, bien reçu.", "mcp__cockpit__send_message")))
        self.assertIsNone(accuse.juge(envoi("Relance la recette.", "mcp__cockpit__send_message")))

    def test_un_accuse_pour_info_par_hud_passe(self):
        """22/12/2026, décision de l'humain : un accusé ne réveille personne s'il part « pour
        info » (`information: true` : il attend le tour suivant du destinataire). C'est la
        voie retenue pour qu'une mère accuse le rapport de sa fille."""
        d = envoi("Merci, bien reçu.", "mcp__cockpit__send_message")
        d["tool_input"]["information"] = True
        self.assertIsNone(accuse.juge(d))
        # TÉMOINS : `information` faux ou en texte ne vaut pas « pour info » ; SendMessage
        # n'a pas ce réglage.
        for v in (False, "true", 1):
            d["tool_input"]["information"] = v
            self.assertIsNotNone(accuse.juge(d), v)
        d = envoi("Merci, bien reçu.")
        d["tool_input"]["information"] = True
        self.assertIsNotNone(accuse.juge(d))

    def test_le_refus_par_hud_propose_le_pour_info(self):
        motif = accuse.juge(envoi("Merci, bien reçu.", "mcp__cockpit__send_message"))
        self.assertIn("information: true", motif)
        self.assertNotIn("information: true", accuse.juge(envoi("Merci, bien reçu.")))

    def test_les_autres_outils_et_les_entrees_illisibles_passent(self):
        self.assertIsNone(accuse.juge({"tool_name": "Bash", "tool_input": {"command": "merci"}}))
        self.assertIsNone(accuse.juge({"tool_name": "SendMessage", "tool_input": "x"}))
        self.assertIsNone(accuse.juge({"tool_name": "SendMessage", "tool_input": {"to": "QA"}}))
        self.assertIsNone(accuse.juge("pas un dict"))

    def test_le_refus_dit_ou_ecrire_a_la_place(self):
        motif = accuse.juge(envoi("Merci, bien reçu."))
        self.assertIn("deux tours", motif)
        self.assertIn("carnet", motif)

    def test_main_ecrit_un_refus_et_reste_muet_sinon(self):
        for m, attendu in (("Reçu, merci !", True), ("Relance la recette.", False)):
            out = io.StringIO()
            with mock.patch("sys.stdout", out):
                accuse.main(json.dumps(envoi(m)))
            if attendu:
                d = json.loads(out.getvalue())
                self.assertEqual(d["hookSpecificOutput"]["permissionDecision"], "deny")
            else:
                self.assertEqual(out.getvalue(), "")
        out = io.StringIO()
        with mock.patch("sys.stdout", out):
            accuse.main("{illisible")
        self.assertEqual(out.getvalue(), "", "fail-open : une entrée illisible laisse partir")


if __name__ == "__main__":
    unittest.main()
