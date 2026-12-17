# -*- coding: utf-8 -*-
"""Les droits refusés d'un projet, tenus sous Antigravity (0.20.2).
Sous Claude Code c'est l'hôte qui applique `permissions.deny` ; Antigravity ne
lit pas ces réglages (mesuré le 08/12/2026 : un agent Gemini a écrit dans un
dossier que ses réglages lui refusaient). Les noms d'outils et d'arguments des
charges sont ceux VUS ce jour-là : `write_file {Path, Content}`,
`edit_file {Path, Target, Replacement}`, `read_file {Path}`."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "py"))
import antigravity as A  # noqa: E402
import droits as D  # noqa: E402
import main as M  # noqa: E402

RACINE = os.path.join(os.path.dirname(__file__), "..")
LANCEUR = os.path.join(RACINE, "bin", "harnais")
BS = chr(92)


class Base(unittest.TestCase):
    def setUp(self):
        self.h = os.path.realpath(tempfile.mkdtemp(prefix="droits-"))
        self.addCleanup(shutil.rmtree, self.h, True)
        self.p = os.path.join(self.h, "equipe", "agents", "QA")
        self.voisin = os.path.join(self.h, "equipe", "agents", "OPS")
        for d in (self.p, self.voisin, os.path.join(self.h, ".claude")):
            os.makedirs(d)

    def regle(self, *deny, **plus):
        """Pose les réglages du projet ; `ou` choisit le fichier, `ask` la liste des demandes."""
        ou = plus.get("ou") or os.path.join(self.p, ".claude", "settings.json")
        os.makedirs(os.path.dirname(ou), exist_ok=True)
        perm = {"deny": list(deny)}
        if plus.get("ask"):
            perm["ask"] = list(plus["ask"])
        with open(ou, "w", encoding="utf-8") as f:
            json.dump({"permissions": perm}, f)

    def geste(self, outil, **ti):
        cwd = ti.pop("_cwd", self.p)
        return {"hook_event_name": "PreToolUse", "tool_name": outil, "tool_input": ti,
                "cwd": cwd, "hote": "antigravity"}

    def juge(self, outil, **ti):
        return D.juge(self.geste(outil, **ti), projet=self.p, maison=self.h)

    def refuse(self, outil, **ti):
        v = self.juge(outil, **ti)
        self.assertIsNotNone(v, "le geste aurait dû être refusé")
        self.assertEqual(v[0], "deny")
        return v

    def passe(self, outil, **ti):
        self.assertIsNone(self.juge(outil, **ti))


class Fichiers(Base):
    def test_le_dossier_du_voisin_ne_s_ecrit_pas(self):
        self.regle("Edit(~/equipe/agents/OPS/**)")
        v = self.refuse("Write", file_path=os.path.join(self.voisin, "code", "a.txt"))
        self.assertEqual(v[1], "Edit(~/equipe/agents/OPS/**)")
        self.assertIn("settings.json", v[2])
        # TÉMOIN : son propre dossier s'écrit.
        self.passe("Write", file_path=os.path.join(self.p, "a.txt"))

    def test_un_refus_d_ecriture_vaut_pour_tous_les_outils_qui_ecrivent_pas_pour_lire(self):
        self.regle("Edit(~/equipe/agents/OPS/**)")
        f = os.path.join(self.voisin, "a.txt")
        for o in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
            self.refuse(o, file_path=f)
        self.passe("Read", file_path=f)

    def test_un_refus_de_lecture_ne_refuse_pas_l_ecriture(self):
        self.regle("Read(~/equipe/agents/OPS/**)")
        f = os.path.join(self.voisin, "a.txt")
        self.refuse("Read", file_path=f)
        self.refuse("Grep", pattern="x", path=f)
        self.passe("Write", file_path=f)

    def test_deux_etoiles_a_toute_profondeur_une_etoile_dans_un_seul_dossier(self):
        self.regle("Read(**/prive*)", "Edit(/gele/*.txt)")
        self.refuse("Read", file_path=os.path.join(self.p, "a", "b", "prive.txt"))
        self.refuse("Read", file_path=os.path.join(self.voisin, "prive-2"))
        self.passe("Read", file_path=os.path.join(self.p, "a", "public.txt"))
        self.refuse("Write", file_path=os.path.join(self.p, "gele", "x.txt"))
        self.passe("Write", file_path=os.path.join(self.p, "gele", "sous", "x.txt"))
        self.passe("Write", file_path=os.path.join(self.p, "gele", "x.md"))

    def test_les_quatre_formes_de_chemin(self):
        absolu = "//" + os.path.join(self.h, "ailleurs").replace(BS, "/").lstrip("/")
        self.regle("Edit(%s/**)" % absolu, "Edit(~/maison/**)", "Edit(/racine/**)", "Edit(./ici/**)")
        self.refuse("Write", file_path=os.path.join(self.h, "ailleurs", "x"))
        self.refuse("Write", file_path=os.path.join(self.h, "maison", "x"))
        self.refuse("Write", file_path=os.path.join(self.p, "racine", "x"))
        sous = os.path.join(self.p, "sous")
        self.refuse("Write", file_path=os.path.join(sous, "ici", "x"), _cwd=sous)
        # TÉMOIN : « ./ici » se lit depuis là où l'agent est, pas depuis la racine du projet.
        self.passe("Write", file_path=os.path.join(self.p, "ici", "x"), _cwd=sous)

    def test_un_nom_sans_dossier_vaut_a_toute_profondeur(self):
        self.regle("Edit(fige.txt)")
        self.refuse("Write", file_path=os.path.join(self.p, "a", "fige.txt"))
        self.passe("Write", file_path=os.path.join(self.p, "a", "fige.txt.bak"))

    def test_un_dossier_refuse_refuse_ce_qu_il_contient(self):
        self.regle("Edit(~/equipe/agents/OPS)")
        self.refuse("Write", file_path=os.path.join(self.voisin, "a", "b.txt"))
        self.passe("Write", file_path=self.voisin + "-bis.txt")

    def test_un_detour_par_le_dossier_parent_ne_passe_pas(self):
        self.regle("Edit(~/equipe/agents/OPS/**)")
        self.refuse("Write", file_path=os.path.join(self.p, "..", "OPS", "a.txt"))
        self.refuse("Write", file_path="../OPS/a.txt")

    def test_un_chemin_relatif_part_de_la_ou_l_agent_est(self):
        self.regle("Edit(/code/**)")
        self.refuse("Write", file_path="code/a.txt")
        self.passe("Write", file_path="notes/a.txt")

    def test_la_casse_et_les_barres_de_windows(self):
        if os.name != "nt":
            self.skipTest("chemins de Windows")
        self.regle("Edit(~/equipe/agents/OPS/**)")
        f = os.path.join(self.voisin, "a.txt")
        self.refuse("Write", file_path=f.upper())
        self.refuse("Write", file_path=f.replace(BS, "/"))

    def test_un_outil_de_fichier_sans_chemin_lisible_cherche_dans_ses_arguments(self):
        """Un argument de chemin au nom inconnu ne fait pas un trou : toute valeur
        en forme de chemin est jugée."""
        self.regle("Edit(~/equipe/agents/OPS/**)")
        self.refuse("Write", file_path="", CheminNouveau=os.path.join(self.voisin, "a.txt"))
        self.passe("Write", file_path="", CheminNouveau=os.path.join(self.p, "a.txt"))


class Commandes(Base):
    def test_un_refus_de_commande_vaut_pour_le_seul_terminal_de_l_hote(self):
        """Antigravity n'a qu'un outil de commande : les refus écrits pour Bash
        et pour PowerShell s'y appliquent tous les deux."""
        self.regle("Bash(*serveur-interdit*)", "PowerShell(*poste-interdit*)")
        self.refuse("Bash", command="ssh serveur-interdit ls")
        self.refuse("Bash", command="Test-Connection poste-interdit")
        self.passe("Bash", command="git status")

    def test_chaque_morceau_d_une_commande_composee_est_juge(self):
        self.regle("Bash(rm -rf *)")
        for c in ("echo a && rm -rf build", "echo a; rm -rf build", "echo a | rm -rf build",
                  "echo a\nrm -rf build"):
            self.refuse("Bash", command=c)
        self.passe("Bash", command="echo rm -rf")

    def test_le_prefixe_a_l_ancienne(self):
        self.regle("Bash(npm run deploy:*)")
        self.refuse("Bash", command="npm run deploy")
        self.refuse("Bash", command="npm run deploy -- --prod")
        self.passe("Bash", command="npm run deployer")

    def test_sans_etoile_la_commande_entiere(self):
        self.regle("Bash(git push)")
        self.refuse("Bash", command="git push")
        self.passe("Bash", command="git push origin essai")


class Outils(Base):
    def test_un_outil_refuse_en_entier(self):
        self.regle("Bash", "Agent")
        self.refuse("Bash", command="echo a")
        self.refuse("Agent", prompt="x")
        self.passe("Read", file_path=os.path.join(self.p, "a"))

    def test_le_nom_de_l_hote_se_refuse_aussi(self):
        self.regle("browser_subagent")
        self.refuse("browser_subagent", Task="x")

    def test_les_outils_mappes_d_antigravity_sont_tenus(self):
        self.regle("Workflow", "ScheduleWakeup", "SearchPlugins", "WebSearch", "AskUserQuestion")
        for o in ("Workflow", "ScheduleWakeup", "SearchPlugins", "WebSearch", "AskUserQuestion"):
            self.refuse(o)
            self.assertTrue(D.tenue(o), o)
        self.assertEqual(D.non_tenus(self.p, self.h), [])

    def test_une_demande_reste_une_demande(self):
        self.regle(ask=["Bash(git push*)"])
        v = self.juge("Bash", command="git push origin essai")
        self.assertEqual(v[0], "ask")
        self.passe("Bash", command="git status")

    def test_le_refus_passe_avant_la_demande(self):
        self.regle("Bash(git push*)", ask=["Bash(git *)"])
        self.assertEqual(self.juge("Bash", command="git push")[0], "deny")


class Sources(Base):
    def test_la_machine_le_projet_et_le_local_comptent_tous(self):
        self.regle("Bash(*un*)", ou=os.path.join(self.h, ".claude", "settings.json"))
        self.regle("Bash(*deux*)")
        self.regle("Bash(*trois*)", ou=os.path.join(self.p, ".claude", "settings.local.json"))
        for mot in ("un", "deux", "trois"):
            self.assertIn(mot, self.refuse("Bash", command="echo " + mot)[1])
        self.passe("Bash", command="echo quatre")

    def test_des_reglages_illisibles_ne_refusent_rien_et_ne_plantent_pas(self):
        for texte in ("{pas du json", "[]", '{"permissions": "x"}', '{"permissions": {"deny": "x"}}',
                      '{"permissions": {"deny": [1, null, "Bash("]}}'):
            with self.subTest(texte=texte):
                os.makedirs(os.path.join(self.p, ".claude"), exist_ok=True)
                with open(os.path.join(self.p, ".claude", "settings.json"), "w", encoding="utf-8") as f:
                    f.write(texte)
                self.passe("Bash", command="echo a")

    def test_temoin_sans_reglages_tout_passe(self):
        self.passe("Write", file_path=os.path.join(self.voisin, "a.txt"))

    def test_les_refus_que_l_hote_ne_sait_pas_tenir_sont_dits(self):
        self.regle("Edit(~/x/**)", "Agent(isolation:worktree)", "EnterWorktree", "WebFetch(domain:exemple.org)",
                   "mcp__serveur__outil", "Bash(*a*)")
        self.assertEqual(D.non_tenus(self.p, self.h),
                         ["Agent(isolation:worktree)", "EnterWorktree", "WebFetch(domain:exemple.org)",
                          "mcp__serveur__outil"])


class Garde(Base):
    def main(self, d):
        s = io.StringIO()
        with contextlib.redirect_stdout(s), mock.patch.dict(
                os.environ, {"HOME": self.h, "USERPROFILE": self.h, "CLAUDE_PROJECT_DIR": self.p}):
            D.main(json.dumps(d))
        return s.getvalue()

    def test_le_refus_dit_la_regle_et_d_ou_elle_vient(self):
        self.regle("Edit(~/equipe/agents/OPS/**)")
        r = json.loads(self.main(self.geste("Write", file_path=os.path.join(self.voisin, "a.txt"))))
        h = r["hookSpecificOutput"]
        self.assertEqual(h["permissionDecision"], "deny")
        self.assertIn("Edit(~/equipe/agents/OPS/**)", h["permissionDecisionReason"])
        self.assertIn("settings.json", h["permissionDecisionReason"])

    def test_la_demande_sort_en_demande(self):
        self.regle(ask=["Bash(git push*)"])
        r = json.loads(self.main(self.geste("Bash", command="git push")))
        self.assertEqual(r["hookSpecificOutput"]["permissionDecision"], "ask")
        motif = r["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("accord de l'humain", motif)
        self.assertNotIn("refusé", motif, "une demande ne se présente pas comme un refus")

    def test_temoin_sous_claude_code_la_garde_se_tait(self):
        """Là c'est l'hôte qui applique ses réglages : la garde ne double rien."""
        self.regle("Edit(~/equipe/agents/OPS/**)")
        d = self.geste("Write", file_path=os.path.join(self.voisin, "a.txt"))
        del d["hote"]
        self.assertEqual(self.main(d), "")

    def test_temoin_un_geste_permis_n_ecrit_rien(self):
        self.regle("Edit(~/equipe/agents/OPS/**)")
        self.assertEqual(self.main(self.geste("Write", file_path=os.path.join(self.p, "a.txt"))), "")


class ParLeLanceur(Base):
    """De bout en bout, avec la charge d'Antigravity telle qu'elle a été vue."""

    def lance(self, d):
        env = dict(os.environ, HOME=self.h, USERPROFILE=self.h)
        for k in ("CLAUDE_PROJECT_DIR", "CLAUDE_PLUGIN_ROOT", "CLAUDE_PLUGIN_DATA", "HARNAIS_TRADUIT",
                  "HARNAIS_HOTE"):
            env.pop(k, None)
        env["PLUGIN_DATA"] = os.path.join(self.h, "data")
        return subprocess.run(["sh", LANCEUR, "droits"], input=json.dumps(d).encode("utf-8"), env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90)

    def charge(self, nom, **args):
        return {"conversationId": "c-1", "workspacePaths": [self.p], "cwd": self.p, "modelName": "m",
                "transcriptPath": "", "hookEventName": "PreToolUse",
                "toolCall": {"id": "call_1", "name": nom, "args": args}}

    def test_l_ecriture_chez_le_voisin_est_refusee_dans_la_forme_de_l_hote(self):
        self.regle("Edit(~/equipe/agents/OPS/**)")
        o = self.lance(self.charge("write_file", Path=os.path.join(self.voisin, "a.txt"), Content="x"))
        self.assertEqual(o.returncode, 0, o.stderr)
        r = json.loads(o.stdout.decode("utf-8"))
        self.assertEqual(r["decision"], "deny")
        self.assertIn("Edit(~/equipe/agents/OPS/**)", r["reason"])
        o = self.lance(self.charge("edit_file", Path=os.path.join(self.voisin, "a.txt"), Target="a",
                                   Replacement="b"))
        self.assertEqual(json.loads(o.stdout.decode("utf-8"))["decision"], "deny")

    def test_temoin_chez_soi_rien_n_est_ecrit(self):
        self.regle("Edit(~/equipe/agents/OPS/**)")
        o = self.lance(self.charge("write_file", Path=os.path.join(self.p, "a.txt"), Content="x"))
        self.assertEqual((o.returncode, o.stdout), (0, b""), o.stderr)

    def test_une_demande_devient_une_demande_forcee(self):
        self.regle(ask=["Bash(git push*)"])
        o = self.lance(self.charge("run_command", CommandLine="git push origin essai"))
        self.assertEqual(json.loads(o.stdout.decode("utf-8"))["decision"], "force_ask")


class Cablage(unittest.TestCase):
    def test_la_garde_des_droits_part_avant_tout_outil_chez_antigravity_seulement(self):
        self.assertIn("droits", M.TABLE)
        h = json.loads(A.manifeste()[1])["harnais"]["PreToolUse"]
        vus = [(x.get("matcher"), m["command"].split()[-1]) for x in h for m in x["hooks"]]
        self.assertIn(("*", "droits"), vus)
        with open(os.path.join(RACINE, "hooks", "hooks.json"), encoding="utf-8") as f:
            self.assertNotIn('"$b" droits', f.read(), "sous Claude Code, l'hôte applique déjà ses réglages")

    def test_les_arguments_vus_de_l_outil_de_modification(self):
        d = {"conversationId": "c", "workspacePaths": ["/p"], "cwd": "/p", "hookEventName": "PreToolUse",
             "toolCall": {"id": "1", "name": "edit_file", "args": {"Path": "/p/a", "Target": "un",
                                                                   "Replacement": "deux"}}}
        ti = A.entree(d)["tool_input"]
        self.assertEqual((ti["file_path"], ti["old_string"], ti["new_string"]), ("/p/a", "un", "deux"))


class Annonce(Base):
    def test_le_debut_de_session_dit_les_refus_que_l_hote_ne_tient_pas(self):
        self.regle("Edit(~/x/**)", "EnterWorktree", "WebFetch(domain:exemple.org)")
        t = A.consignes(self.p, self.h)
        self.assertIn("EnterWorktree", t)
        self.assertIn("WebFetch(domain:exemple.org)", t)
        self.assertNotIn("Edit(~/x/**)", t, "un refus tenu par la garde n'a pas à être redit")

    def test_temoin_rien_a_dire_quand_tout_est_tenu(self):
        self.regle("Edit(~/x/**)")
        self.assertEqual(A.consignes(self.p, self.h), "")


if __name__ == "__main__":
    unittest.main()
