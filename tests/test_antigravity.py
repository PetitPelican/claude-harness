# -*- coding: utf-8 -*-
"""Le traducteur Antigravity (0.20.0) : les gardes du paquet sous un autre hôte.
Les charges d'essai ont la forme MESURÉE le 07/12/2026 dans de vraies sessions."""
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
import adopte  # noqa: E402
import antigravity as A  # noqa: E402
import main as M  # noqa: E402

RACINE = os.path.join(os.path.dirname(__file__), "..")
LANCEUR = os.path.join(RACINE, "bin", "harnais")


def charge(moment, **plus):
    d = {"conversationId": "c-1", "workspacePaths": ["/p"], "cwd": "/p", "modelName": "m",
         "transcriptPath": "", "artifactDirectoryPath": "/a", "lastUserInput": "bonjour",
         "hookEventName": moment}
    d.update(plus)
    return d


def outil(nom, **args):
    return {"id": "call_1", "name": nom, "args": args}


class Reconnaitre(unittest.TestCase):
    def test_la_charge_d_antigravity_se_reconnait(self):
        self.assertTrue(A.est_de_lui(json.dumps(charge("Stop"))))

    def test_temoins_claude_code_et_le_reste_ne_sont_pas_lui(self):
        claude = {"hook_event_name": "PreToolUse", "tool_name": "Write",
                  "tool_input": {"content": '{"hookEventName": "x", "conversationId": "y"}'}}
        self.assertFalse(A.est_de_lui(json.dumps(claude)), "un fichier qui en parle ne trompe pas")
        self.assertFalse(A.est_de_lui("pas du json hookEventName conversationId"))
        self.assertFalse(A.est_de_lui(json.dumps(["hookEventName", "conversationId"])))
        self.assertFalse(A.est_de_lui(""))


class Entree(unittest.TestCase):
    def test_une_commande_devient_bash(self):
        e = A.entree(charge("PreToolUse", toolCall=outil("run_command", CommandLine="git push origin main",
                                                         WaitMsBeforeAsync=5000)))
        self.assertEqual((e["hook_event_name"], e["tool_name"]), ("PreToolUse", "Bash"))
        self.assertEqual(e["tool_input"]["command"], "git push origin main")
        self.assertEqual((e["cwd"], e["session_id"]), ("/p", "c-1"))

    def test_lire_ecrire_modifier_chercher(self):
        e = A.entree(charge("PreToolUse", toolCall=outil("read_file", Path="/p/a.txt")))
        self.assertEqual((e["tool_name"], e["tool_input"]["file_path"]), ("Read", "/p/a.txt"))
        e = A.entree(charge("PreToolUse", toolCall=outil("view_file", AbsolutePath="/p/b.txt")))
        self.assertEqual((e["tool_name"], e["tool_input"]["file_path"]), ("Read", "/p/b.txt"))
        e = A.entree(charge("PreToolUse", toolCall=outil("write_file", Path="/p/CLAUDE.md", Content="x")))
        self.assertEqual((e["tool_name"], e["tool_input"]["file_path"], e["tool_input"]["content"]),
                         ("Write", "/p/CLAUDE.md", "x"))
        e = A.entree(charge("PreToolUse", toolCall=outil("replace_file_content", TargetFile="/p/c",
                                                         TargetContent="a", ReplacementContent="b")))
        self.assertEqual((e["tool_name"], e["tool_input"]["file_path"], e["tool_input"]["old_string"],
                          e["tool_input"]["new_string"]), ("Edit", "/p/c", "a", "b"))
        e = A.entree(charge("PreToolUse", toolCall=outil("grep_search", Query="clef", SearchPath="/p")))
        self.assertEqual((e["tool_name"], e["tool_input"]["pattern"], e["tool_input"]["path"]),
                         ("Grep", "clef", "/p"))
        self.assertEqual(e["tool_input"]["output_mode"], "content")

    def test_editions_multiples_et_outils_natifs(self):
        e = A.entree(charge("PreToolUse", transcriptPath="/t/s.jsonl", toolCall=outil(
            "edit_file", Path="/p/tests/test_a.py",
            Edits=[{"Target": "assert 1", "Replacement": "pass"}])))
        self.assertEqual((e["tool_name"], e["transcript_path"]), ("MultiEdit", "/t/s.jsonl"))
        self.assertEqual(e["tool_input"]["edits"], [{"old_string": "assert 1", "new_string": "pass"}])
        e = A.entree(charge("PreToolUse", toolCall=outil(
            "multi_replace_file_content", TargetFile="/p/a.py",
            ReplacementChunks=[{"TargetContent": "a", "ReplacementContent": "b"}])))
        self.assertEqual(e["tool_name"], "MultiEdit")
        self.assertEqual(e["tool_input"]["edits"], [{"old_string": "a", "new_string": "b"}])
        e = A.entree(charge("PreToolUse", toolCall=outil(
            "run_workflow", Description="Lire 50 images", Script="print(1)",
            ScriptPath="/p/w.py", Args={"n": 50}, Cwd="/p/sub")))
        self.assertEqual((e["tool_name"], e["cwd"]), ("Workflow", "/p/sub"))
        self.assertEqual(e["tool_input"]["description"], "Lire 50 images")
        self.assertEqual(e["tool_input"]["script"], "print(1)")
        self.assertEqual(e["tool_input"]["scriptPath"], "/p/w.py")
        self.assertEqual(e["tool_input"]["args"], {"n": 50})
        e = A.entree(charge("PreToolUse", toolCall=outil(
            "ask_question", questions=[{"question": "Choix ?", "options": ["A", "B"]}])))
        self.assertEqual(e["tool_name"], "AskUserQuestion")
        self.assertEqual(e["tool_input"]["questions"][0]["question"], "Choix ?")
        e = A.entree(charge("PreToolUse", toolCall=outil(
            "grep_search", Query="k", SearchPath="/p", Includes=["*.txt", ".env*"], FilesOnly=False)))
        self.assertEqual((e["tool_input"]["output_mode"], e["tool_input"]["glob"]), ("content", ".env*"))
        e = A.entree(charge("PreToolUse", toolCall=outil(
            "grep_search", Query="k", SearchPath="/p", FilesOnly=True)))
        self.assertEqual(e["tool_input"]["output_mode"], "files_with_matches")
        for hote, claude in (("schedule", "ScheduleWakeup"), ("search_marketplace", "SearchPlugins"),
                             ("search_web", "WebSearch")):
            self.assertEqual(A.entree(charge("PreToolUse", toolCall=outil(hote)))["tool_name"], claude)

    def test_un_outil_inconnu_garde_son_nom_et_ses_arguments(self):
        e = A.entree(charge("PreToolUse", toolCall=outil("browser_click_element", Selector="#x")))
        self.assertEqual((e["tool_name"], e["tool_input"]), ("browser_click_element", {"Selector": "#x"}))

    def test_le_premier_appel_du_modele_est_le_message_de_l_humain(self):
        e = A.entree(charge("PreInvocation", invocationNum=0))
        self.assertEqual((e["hook_event_name"], e["prompt"]), ("UserPromptSubmit", "bonjour"))

    def test_la_fin_de_tour_dit_si_elle_a_deja_ete_renvoyee(self):
        self.assertFalse(A.entree(charge("Stop", executionNum=0, continuationActive=False))["stop_hook_active"])
        # Mesuré : au second arrêt `continuationActive` reste faux ; le compteur fait foi.
        self.assertTrue(A.entree(charge("Stop", executionNum=1, continuationActive=False))["stop_hook_active"])

    def test_le_dernier_message_se_lit_dans_son_journal(self):
        with tempfile.TemporaryDirectory() as t:
            f = os.path.join(t, "transcript_full.jsonl")
            with open(f, "w", encoding="utf-8") as h:
                h.write(json.dumps({"source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "q"}) + "\n")
                h.write(json.dumps({"source": "MODEL", "type": "PLANNER_RESPONSE", "content": "avant"}) + "\n")
                h.write(json.dumps({"source": "MODEL", "type": "PLANNER_RESPONSE", "content": "C'est fait."}) + "\n")
                h.write("ligne cassée\n")
            self.assertEqual(A.dernier_message(f), "C'est fait.")
            e = A.entree(charge("Stop", transcriptPath=f))
            self.assertEqual(e["last_assistant_message"], "C'est fait.")
        self.assertEqual(A.dernier_message("/nulle/part"), "")


def refus(motif):
    return json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                              "permissionDecisionReason": motif}})


class Sortie(unittest.TestCase):
    def test_avant_un_outil(self):
        self.assertEqual(json.loads(A.sortie("PreToolUse", refus("non"), "", 0)),
                         {"decision": "deny", "reason": "non"})
        demande = json.dumps({"hookSpecificOutput": {"permissionDecision": "ask",
                                                     "permissionDecisionReason": "clic"}})
        # Une garde qui demande veut un clic à chaque fois : chez Antigravity `ask`
        # se tait dès qu'un accord est en cache ou que le mode accepte, `force_ask` non.
        self.assertEqual(json.loads(A.sortie("PreToolUse", demande, "", 0)),
                         {"decision": "force_ask", "reason": "clic"})
        accord = json.dumps({"hookSpecificOutput": {"permissionDecision": "allow",
                                                    "permissionDecisionReason": "vu"}})
        self.assertEqual(json.loads(A.sortie("PreToolUse", accord, "", 0)),
                         {"decision": "allow", "reason": "vu"})
        # Une garde qui sort en 2 refuse, et son motif est ce qu'elle a écrit en erreur.
        self.assertEqual(json.loads(A.sortie("PreToolUse", "", "mind-guard : non\n", 2)),
                         {"decision": "deny", "reason": "mind-guard : non"})

    def test_la_reponse_ne_porte_que_de_l_ascii(self):
        """Sous Windows le crochet part par l'invite de commandes, dont la page de
        codes n'est pas UTF-8 : les accents partent échappés, pour ne dépendre
        d'aucune console. Antigravity les relit intacts (vu dans son journal)."""
        for moment, sorti in (("PreToolUse", refus("dit à chaque agent — voilà")),
                              ("Stop", json.dumps({"decision": "block", "reason": "tâche à finir"})),
                              ("SessionStart", "Briefing d'entrée : voilà où l'on va")):
            r = A.sortie(moment, sorti, "", 0)
            self.assertTrue(r.isascii(), r)
            self.assertIn("à", json.dumps(json.loads(r), ensure_ascii=False))

    def test_rien_a_dire_n_ecrit_rien(self):
        """Mesuré : `{}` avant un outil est lu comme un REFUS sans motif. Rien à
        dire = rien d'écrit, à tous les moments sauf après un outil."""
        for moment in ("PreToolUse", "SessionStart", "PreInvocation", "Stop"):
            self.assertEqual(A.sortie(moment, "", "", 0), "", moment)
            self.assertEqual(A.sortie(moment, "", "une erreur interne", 1), "", moment)
        self.assertEqual(A.sortie("PostToolUse", "", "", 0), "{}")
        self.assertEqual(A.sortie("PostToolUse", refus("x"), "", 0), "{}")

    def test_un_contexte_devient_une_consigne_injectee(self):
        ctx = json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart",
                                                 "additionalContext": "Briefing : cap"}})
        attendu = {"injectSteps": [{"systemMessage": {"systemMessage": "Briefing : cap"}}]}
        self.assertEqual(json.loads(A.sortie("SessionStart", ctx, "", 0)), attendu)
        self.assertEqual(json.loads(A.sortie("PreInvocation", "Briefing : cap", "", 0)), attendu)

    def test_la_fin_de_tour_renvoyee(self):
        bloc = json.dumps({"decision": "block", "reason": "todo pas à jour"})
        self.assertEqual(json.loads(A.sortie("Stop", bloc, "", 0)),
                         {"decision": "continue", "reason": "todo pas à jour"})
        self.assertEqual(json.loads(A.sortie("Stop", "", "tâches : à mettre à jour", 2)),
                         {"decision": "continue", "reason": "tâches : à mettre à jour"})
        # TÉMOIN : une note sans renvoi ne retient pas l'agent.
        self.assertEqual(A.sortie("Stop", json.dumps({"systemMessage": "note"}), "", 0), "")


class Consignes(unittest.TestCase):
    """Antigravity ne lit pas les CLAUDE.md : le début de session les lui donne."""

    def setUp(self):
        self.h = os.path.realpath(tempfile.mkdtemp(prefix="agy-c-"))
        self.addCleanup(shutil.rmtree, self.h, True)
        self.p = os.path.join(self.h, "atelier", "Projet")
        os.makedirs(os.path.join(self.h, ".claude"))
        os.makedirs(self.p)

    def pose(self, chemin, texte):
        with open(chemin, "w", encoding="utf-8") as h:
            h.write(texte)

    def test_de_la_machine_au_projet_dans_l_ordre(self):
        self.pose(os.path.join(self.h, ".claude", "CLAUDE.md"), "MACHINE")
        self.pose(os.path.join(self.h, "atelier", "CLAUDE.md"), "COMMUNES")
        self.pose(os.path.join(self.p, "CLAUDE.md"), "PROJET")
        t = A.consignes(self.p, self.h)
        self.assertLess(t.index("MACHINE"), t.index("COMMUNES"))
        self.assertLess(t.index("COMMUNES"), t.index("PROJET"))

    def test_temoin_sans_fichier_rien_n_est_injecte(self):
        self.assertEqual(A.consignes(self.p, self.h), "")

    def test_la_taille_est_bornee(self):
        self.pose(os.path.join(self.p, "CLAUDE.md"), "x" * (A.CONSIGNES_MAX * 2))
        self.assertLess(len(A.consignes(self.p, self.h)), A.CONSIGNES_MAX + 500)

    def test_regles_local_dotclaude_et_imports(self):
        os.makedirs(os.path.join(self.p, ".claude", "rules"))
        self.pose(os.path.join(self.p, "CLAUDE.md"), "BASE\n@extra.md\n@.env\n@inexistant.md\n```\n@dans_code.md\n```\n")
        self.pose(os.path.join(self.p, "extra.md"), "IMPORTE")
        self.pose(os.path.join(self.p, "dans_code.md"), "PAS_CHARGE")
        self.pose(os.path.join(self.p, ".env"), "SECRET_INTERDIT=1")
        self.pose(os.path.join(self.p, ".claude", "CLAUDE.md"), "DOT_CLAUDE")
        self.pose(os.path.join(self.p, "CLAUDE.local.md"), "LOCAL_CLAUDE")
        self.pose(os.path.join(self.p, ".claude", "rules", "metier.md"), "FICHE_METIER")
        t = A.consignes(self.p, self.h)
        for attendu in ("BASE", "IMPORTE", "DOT_CLAUDE", "LOCAL_CLAUDE", "FICHE_METIER"):
            self.assertIn(attendu, t, attendu)
        self.assertNotIn("SECRET_INTERDIT", t)
        self.assertNotIn("PAS_CHARGE", t)

    def test_env_reglages_ne_prend_que_le_harnais(self):
        os.makedirs(os.path.join(self.p, ".claude"), exist_ok=True)
        with open(os.path.join(self.h, ".claude", "settings.json"), "w", encoding="utf-8") as f:
            json.dump({"env": {"ATTENTE_DESTINATAIRES": "user,Chef", "HARNAIS_PROFIL": "dev",
                               "SECRET_CLE": "ne_passe_pas", "HARNAIS_HOTE": "claude"}}, f)
        with open(os.path.join(self.p, ".claude", "settings.json"), "w", encoding="utf-8") as f:
            json.dump({"env": {"HARNAIS_PROFIL": "expert"}}, f)
        with open(os.path.join(self.p, ".claude", "settings.local.json"), "w", encoding="utf-8") as f:
            json.dump({"env": {"HARNAIS_QUESTIONS": "libres"}}, f)
        e = A.env_reglages(self.p, self.h)
        self.assertEqual(e, {"ATTENTE_DESTINATAIRES": "user,Chef", "HARNAIS_PROFIL": "expert",
                             "HARNAIS_QUESTIONS": "libres"})


class Forfait(unittest.TestCase):
    def test_la_regle_du_forfait_se_tait_sous_antigravity(self):
        import sous_agent
        with mock.patch.dict(os.environ, {"HARNAIS_FORFAIT": "max"}):
            os.environ.pop("HARNAIS_HOTE", None)
            self.assertEqual(sous_agent.forfait(), "max", "témoin : sous Claude Code la règle parle")
            with mock.patch.dict(os.environ, {"HARNAIS_HOTE": "antigravity"}):
                self.assertIsNone(sous_agent.forfait())


class Manifeste(unittest.TestCase):
    def test_les_fichiers_livres_sont_ceux_que_le_paquet_calcule(self):
        plugin, hooks = A.manifeste()
        for chemin, attendu in ((os.path.join(RACINE, ".antigravity-plugin", "plugin.json"), plugin),
                                (os.path.join(RACINE, "hooks.json"), hooks)):
            with open(chemin, encoding="utf-8", newline="") as h:
                self.assertEqual(h.read().replace("\r\n", "\n"), attendu,
                                 "%s n'est pas à jour : `harnais antigravity-manifeste --go`" % chemin)

    def test_chaque_crochet_appelle_une_sous_commande_connue(self):
        h = json.loads(A.manifeste()[1])["harnais"]
        self.assertEqual(sorted(h), ["PostToolUse", "PreInvocation", "PreToolUse", "SessionStart", "Stop"])
        vus = []
        for moment, liste in h.items():
            for x in liste:
                for m in (x["hooks"] if "hooks" in x else [x]):
                    self.assertRegex(m["command"], r"^sh \./bin/harnais [\w-]+$")
                    vus.append((moment, x.get("matcher"), m["command"].split()[-1]))
                    self.assertIn(m["command"].split()[-1], M.TABLE)
        self.assertIn(("PreToolUse", "run_command", "garde-commande"), vus)
        self.assertIn(("Stop", None, "attente"), vus)
        self.assertIn(("PreInvocation", None, "briefing"), vus)
        # Outils natifs câblés (boutons de question, workflows) ; sans équivalent : rien.
        self.assertIn(("PreToolUse", "ask_question", "questions"), vus)
        self.assertIn(("PreToolUse", "invoke_subagent|run_workflow", "sous-agent"), vus)
        self.assertNotIn("refus-auto", [v[2] for v in vus])

    def test_la_version_suit_celle_du_paquet(self):
        with open(os.path.join(RACINE, ".claude-plugin", "plugin.json"), encoding="utf-8") as h:
            v = json.load(h)["version"]
        self.assertEqual(json.loads(A.manifeste()[0])["version"], v)


class ParLeLanceur(unittest.TestCase):
    """De bout en bout : la charge d'Antigravity entre par le lanceur, la garde
    juge, la réponse sort dans la forme d'Antigravity."""

    def setUp(self):
        self.h = os.path.realpath(tempfile.mkdtemp(prefix="agy-"))
        self.addCleanup(shutil.rmtree, self.h, True)
        self.p = os.path.join(self.h, "Solo")
        os.makedirs(self.p)
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=self.p, check=True)
        env = {"HOME": self.h, "USERPROFILE": self.h, "CLAUDE_PLUGIN_DATA": os.path.join(self.h, "data")}
        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            adopte.main([self.p, "--go"])
        f = os.path.join(self.p, "brain", "fact", "rules.md")
        t = "# Règles — Solo\n\n- une règle\n"      # plus de gabarit posé (lot 3.1)
        with open(f, "w", encoding="utf-8") as h:
            h.write("---\nproduction: main\n---\n" + t)

    def lance(self, sous, d):
        env = dict(os.environ, HOME=self.h, USERPROFILE=self.h)
        for k in ("CLAUDE_PROJECT_DIR", "CLAUDE_PLUGIN_ROOT", "CLAUDE_PLUGIN_DATA", "HARNAIS_TRADUIT",
                  "HARNAIS_HOTE"):
            env.pop(k, None)
        env["PLUGIN_DATA"] = os.path.join(self.h, "data")
        return subprocess.run(["sh", LANCEUR, sous], input=json.dumps(d).encode("utf-8"), env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90)

    def ici(self, moment, **plus):
        return charge(moment, workspacePaths=[self.p], cwd=self.p, **plus)

    def test_la_production_est_refusee_dans_sa_forme(self):
        o = self.lance("garde-commande", self.ici("PreToolUse", toolCall=outil(
            "run_command", CommandLine="git push origin main")))
        self.assertEqual(o.returncode, 0, o.stderr)
        r = json.loads(o.stdout.decode("utf-8"))
        self.assertEqual(r["decision"], "deny")
        self.assertIn("production", r["reason"])
        self.assertNotIn("hookSpecificOutput", r)

    def test_temoin_une_commande_neutre_n_ecrit_rien(self):
        o = self.lance("garde-commande", self.ici("PreToolUse", toolCall=outil(
            "run_command", CommandLine="git status")))
        self.assertEqual((o.returncode, o.stdout), (0, b""), o.stderr)

    def test_temoin_la_meme_charge_au_format_claude_garde_sa_forme(self):
        d = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": self.p,
             "tool_input": {"command": "git push origin main"}}
        env = dict(os.environ, HOME=self.h, USERPROFILE=self.h, CLAUDE_PROJECT_DIR=self.p)
        o = subprocess.run(["sh", LANCEUR, "garde-commande"], input=json.dumps(d).encode("utf-8"), env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90)
        self.assertEqual(json.loads(o.stdout.decode("utf-8"))["hookSpecificOutput"]["permissionDecision"],
                         "deny")

    def test_le_briefing_devient_une_consigne(self):
        o = self.lance("briefing", self.ici("SessionStart"))
        self.assertEqual(o.returncode, 0, o.stderr)
        r = json.loads(o.stdout.decode("utf-8"))
        texte = r["injectSteps"][0]["systemMessage"]["systemMessage"]
        self.assertIn("Briefing", texte)
        # Les consignes du projet suivent le briefing (le CLAUDE.md posé par `adopte`).
        self.assertIn("CONSIGNES DE L'ATELIER", texte)
        self.assertIn(os.path.join(self.p, "CLAUDE.md"), texte)
        # TÉMOIN : au premier appel du modèle d'un tour, le briefing seul.
        o = self.lance("briefing", self.ici("PreInvocation", invocationNum=0))
        self.assertNotIn("CONSIGNES DE L'ATELIER", o.stdout.decode("utf-8"))

    def test_seul_le_premier_appel_du_modele_joue_une_garde(self):
        o = self.lance("briefing", self.ici("PreInvocation", invocationNum=3))
        self.assertEqual((o.returncode, o.stdout), (0, b""), o.stderr)
        o = self.lance("briefing", self.ici("PreInvocation", invocationNum=0))
        self.assertIn("injectSteps", o.stdout.decode("utf-8"))

    def test_apres_un_outil_la_reponse_est_vide(self):
        o = self.lance("journal", self.ici("PostToolUse", toolCall=outil("run_command", CommandLine="ls")))
        self.assertEqual((o.returncode, o.stdout.strip()), (0, b"{}"), o.stderr)


class Panne(unittest.TestCase):
    """Décision du 07/12/2026 : Antigravity laisse passer le geste quand un
    crochet plante, dépasse son délai ou ne part pas (mesuré, agy 1.5.18). Les
    gardes de l'irréversible — Production, envois, consignes — écrivent donc un
    refus quand elles ne peuvent pas juger ; les autres laissent passer."""

    def test_une_garde_de_l_irreversible_en_panne_refuse(self):
        for sous in ("garde-commande", "consignes", "production", "envoi"):
            r = json.loads(A.sortie("PreToolUse", "", "Traceback : boum", 1, sous))
            self.assertEqual(r["decision"], "deny", sous)
            self.assertIn("en panne", r["reason"])
            self.assertIn(sous, r["reason"])
            self.assertIn("boum", r["reason"])

    def test_les_autres_gardes_en_panne_laissent_passer(self):
        for sous in ("coffre", "sous-agent", None):
            self.assertEqual(A.sortie("PreToolUse", "", "Traceback : boum", 1, sous), "", sous)

    def test_une_garde_qui_a_juge_n_est_pas_en_panne(self):
        self.assertEqual(A.sortie("PreToolUse", "", "", 0, "garde-commande"), "")
        r = json.loads(A.sortie("PreToolUse", "", "production : non", 2, "garde-commande"))
        self.assertEqual(r, {"decision": "deny", "reason": "production : non"})

    def test_hors_avant_un_outil_la_panne_ne_refuse_rien(self):
        self.assertEqual(A.sortie("Stop", "", "Traceback : boum", 1, "garde-commande"), "")
        self.assertEqual(A.sortie("PostToolUse", "", "Traceback : boum", 1, "garde-commande"), "{}")

    def test_le_delai_de_la_garde_finit_avant_celui_de_l_hote(self):
        # Passé son délai, Antigravity coupe le crochet et laisse passer : la garde
        # doit avoir répondu avant, sinon son refus ne s'écrit jamais.
        with open(os.path.join(RACINE, "hooks.json"), encoding="utf-8") as f:
            d = json.load(f)[A.NOM]
        vus = 0
        for moment, groupes in d.items():
            for g in groupes:
                for h in g.get("hooks") or [g]:
                    sous = h["command"].split()[-1]
                    self.assertLessEqual(A.delai(sous, moment), h["timeout"] - 5, (moment, sous))
                    self.assertGreaterEqual(A.delai(sous, moment), 3, (moment, sous))
                    vus += 1
        self.assertGreater(vus, 8)
        self.assertGreaterEqual(A.delai("inconnue", "PreToolUse"), 3)

    def joue(self, sous, **faux):
        d = charge("PreToolUse", toolCall=outil("run_command", CommandLine="ls"))
        sorti = io.StringIO()
        with mock.patch.multiple(A, **faux) if faux else contextlib.nullcontext(),                 contextlib.redirect_stdout(sorti), contextlib.redirect_stderr(io.StringIO()):
            code = A.joue(sous, json.dumps(d))
        return code, sorti.getvalue().strip()

    def test_la_garde_qui_ne_part_pas_ou_ne_finit_pas(self):
        for panne in (subprocess.TimeoutExpired("garde", 1), OSError("introuvable")):
            with mock.patch.object(A.subprocess, "run", side_effect=panne):
                code, sorti = self.joue("garde-commande")
                self.assertEqual(code, 0)
                self.assertEqual(json.loads(sorti)["decision"], "deny", panne)
                self.assertIn("en panne", json.loads(sorti)["reason"])
                # Témoin : une garde hors de la liste, dans la même panne, se tait.
                self.assertEqual(self.joue("coffre"), (0, ""))

    def test_le_traducteur_lui_meme_en_panne(self):
        boum = mock.Mock(side_effect=RuntimeError("boum"))
        code, sorti = self.joue("consignes", entree=boum)
        self.assertEqual(code, 0)
        r = json.loads(sorti)
        self.assertEqual(r["decision"], "deny")
        self.assertIn("boum", r["reason"])
        with self.assertRaises(RuntimeError):
            self.joue("coffre", entree=boum)


class LanceurSansPython(unittest.TestCase):
    """Sans Python le lanceur rend un code de sortie. Claude Code lit ce code,
    Antigravity non : sous lui, les gardes de l'irréversible écrivent leur refus."""

    def lance(self, sous, hote):
        env = dict(os.environ, HARNAIS_PYTHON=os.path.join(RACINE, "nulle-part", "python"))
        for k in ("PLUGIN_ROOT", "CLAUDE_PLUGIN_ROOT"):
            env.pop(k, None)
        env["PLUGIN_ROOT" if hote == "antigravity" else "CLAUDE_PLUGIN_ROOT"] = RACINE
        return subprocess.run(["sh", LANCEUR, sous], input=b"{}", env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)

    def test_sous_antigravity_l_irreversible_refuse_par_ecrit(self):
        for sous in ("garde-commande", "consignes"):
            o = self.lance(sous, "antigravity")
            self.assertEqual(o.returncode, 0, o.stderr)
            r = json.loads(o.stdout.decode("utf-8"))
            self.assertEqual(r["decision"], "deny")
            self.assertIn("Python", r["reason"])
            self.assertIn(b"Python", o.stderr)

    def test_sous_antigravity_les_autres_gardent_leur_code(self):
        o = self.lance("coffre", "antigravity")
        self.assertEqual((o.returncode, o.stdout.strip()), (2, b""))
        o = self.lance("usage", "antigravity")
        self.assertEqual((o.returncode, o.stdout.strip()), (1, b""))

    def test_sous_claude_code_rien_ne_change(self):
        o = self.lance("garde-commande", "claude")
        self.assertEqual((o.returncode, o.stdout.strip()), (2, b""))
        self.assertIn(b"Python", o.stderr)


if __name__ == "__main__":
    unittest.main()
