# -*- coding: utf-8 -*-
"""`harnais savoir-faire` (lot 2.1 à 2.3, 21/12/2026) : distinguer un savoir-faire
« oublié » (des occasions, pas d'appel) d'un savoir-faire « sans occasion »."""
import datetime
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ICI = os.path.dirname(os.path.abspath(__file__))
PY = os.path.join(ICI, "..", "py")
sys.path.insert(0, PY)

import savoir_faire  # noqa: E402
import socle  # noqa: E402


def ecris(base, rel, texte):
    p = os.path.join(base, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as h:
        h.write(texte)
    return p


def quand(jours):
    t = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=jours)
    return t.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def humain(texte, jours=1):
    return {"type": "user", "timestamp": quand(jours), "message": {"role": "user", "content": texte}}


def outil(nom, entree, jours=1):
    return {"type": "assistant", "timestamp": quand(jours),
            "message": {"role": "assistant", "content": [{"type": "tool_use", "name": nom, "input": entree}]}}


FICHE = """---
profil: bi
---

## Quel savoir-faire pour quelle tâche

| la tâche | le savoir-faire |
|---|---|
| écrire une requête | `sql-queries` |
| construire ou changer un rapport Power BI | `powerbi-pilote` |
"""


class Rapprochement(unittest.TestCase):

    def table(self, *lignes):
        return [(savoir_faire._racines(t), [n]) for t, n in lignes]

    def test_les_formes_d_un_meme_mot(self):
        r = savoir_faire.racine
        self.assertEqual(r("ecris"), r("ecrire"))
        self.assertEqual(r("compare"), r("comparer"))
        self.assertEqual(r("choisis"), r("choisir"))
        self.assertEqual(r("construis"), r("construire"))
        self.assertEqual(r("verifie"), r("verifier"))
        self.assertEqual(r("modifiee"), r("modifier"))
        for w in ("page", "mode", "note", "ecrit", "ecris", "base"):
            self.assertGreaterEqual(len(r(w)), 4, w)
        self.assertEqual(r("donnees"), r("donnee"))
        self.assertEqual(r("change"), r("changement"))
        self.assertEqual(r("pages"), r("page"))
        self.assertNotEqual(r("changer"), r("chantier"))
        self.assertNotEqual(r("mode"), r("modele"))

    def test_la_moitie_des_mots_et_jamais_moins_de_deux(self):
        t = self.table(("une page", "ui"),
                       ("choisir, construire, comparer la forme des données", "graphe"),
                       ("écrire une requête", "sql"))
        v = savoir_faire.demande_vise
        self.assertEqual(v("refais la page d'accueil", t), [], "une tâche d'un seul mot est trop vague")
        self.assertEqual(v("compare les données", t), [], "deux mots sur six : pas la moitié")
        self.assertEqual(v("choisis la forme et compare les données", t), ["graphe"])
        self.assertEqual(v("écris la requête", t), ["sql"])
        self.assertEqual(v("la requête du chantier", t), [])


class Base(unittest.TestCase):

    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp(prefix="essai-sf-"))
        self.addCleanup(shutil.rmtree, self.d, True)
        self.a = os.path.join(self.d, "Alpha")
        subprocess.run(["git", "init", "-q", "-b", "main", self.a], check=True)
        ecris(self.a, ".claude/settings.json", '{"enabledPlugins":{"harnais@atelier":true}}')
        ecris(self.a, "CLAUDE.md", "# Alpha\n\nTon métier : `profils/bi.md`.\n")
        ecris(self.d, "profils/bi.md", FICHE)
        ecris(self.a, "brain/mind/todo.md",
              "## Parcours — X\n- [x] 1. A — sortie : a — savoir-faire : tdd\n"
              "- [~] 2. B — sortie : b — savoir-faire : relecture\n"
              "- [ ] 3. C — sortie : c — savoir-faire : pas-encore\n"
              "- [x] 4. D — sortie : le champ « — savoir-faire : » ; ancien format intact\n")
        ecris(self.a, "brain/mind/state.md", "---\nmaj: 2026-12-21\n---\n")
        for n in ("sql-queries", "vieux", "tdd"):
            ecris(self.a, ".claude/skills/%s/SKILL.md" % n, "---\nname: %s\n---\n" % n)
        self.tr = os.path.join(self.d, "transcripts")
        self.env = mock.patch.dict(os.environ, {
            "HARNAIS_TRANSCRIPTS": self.tr, "CLAUDE_PLUGIN_DATA": os.path.join(self.d, "data"),
            "HOME": os.path.join(self.d, "maison"), "USERPROFILE": os.path.join(self.d, "maison")})
        self.env.start()
        self.addCleanup(self.env.stop)

    def transcription(self, lignes, nom="s1"):
        d = os.path.join(self.tr, socle.cle_memoire(os.path.realpath(self.a)))
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, nom + ".jsonl"), "w", encoding="utf-8") as h:
            for l in lignes:
                h.write(json.dumps(l, ensure_ascii=False) + "\n")

    def un(self, jours=30):
        r = savoir_faire.releve_agent(self.a, jours)
        return r, {s["nom"]: s for s in r["savoir_faire"]}


class Releve(Base):

    def test_appels_lectures_et_appels_de_l_humain(self):
        self.transcription([
            humain("change le rapport Power BI des ventes"),
            outil("Skill", {"skill": "harnais:powerbi-pilote"}),
            outil("Read", {"file_path": "C:\\x\\.claude\\skills\\tdd\\SKILL.md"}),
            outil("Read", {"file_path": "/home/x/.claude/skills/tdd/SKILL.md"}),
            outil("Read", {"file_path": "/home/x/src/SKILL.md.bak"}),
            outil("Read", {"file_path": "/home/x/.claude/skills/tdd/SKILL.md.bak"}),
            humain("<command-name>/relecture</command-name>\n<command-args></command-args>"),
            {"type": "user", "timestamp": quand(1), "message": {"role": "user", "content": [
                {"type": "tool_result", "content": "ok"},
                {"type": "text", "text": "écrire une requête SQL"}]}},
        ])
        _, s = self.un()
        self.assertEqual(s["powerbi-pilote"]["appels"], 1)
        self.assertEqual(s["tdd"]["lectures"], 2)
        self.assertEqual(s["relecture"]["par_l_humain"], 1)
        self.assertEqual(s["relecture"]["appels"], 0, "un appel de l'humain n'est pas un réflexe")
        self.assertEqual(s["relecture"]["classe"], "utilisé", "appelé par l'humain : pas inutile")
        self.assertEqual(s["relecture"]["reflexe"], 0.0, "mais pas un réflexe de l'agent")
        self.assertEqual(s["sql-queries"]["occasions"]["demandes"], 0,
                         "TÉMOIN : un résultat d'outil n'est pas une demande de l'humain")

    def test_occasions_par_demande_et_par_etape(self):
        self.transcription([
            humain("change le rapport Power BI des ventes"),
            humain("écris une requête pour les commandes d'hier"),
            humain("quelle heure est-il ?"),
            humain("relis le rapport du matin"),         # un seul mot de la tâche : pas une occasion
            humain("écris la requête des retours", jours=45),       # hors fenêtre
        ])
        _, s = self.un()
        self.assertEqual(s["powerbi-pilote"]["occasions"]["demandes"], 1)
        self.assertEqual(s["sql-queries"]["occasions"]["demandes"], 1)
        # Les étapes commencées ou faites qui nomment le savoir-faire ; pas celles à venir.
        self.assertEqual(s["tdd"]["occasions"]["etapes"], 1)
        self.assertEqual(s["relecture"]["occasions"]["etapes"], 1)
        self.assertNotIn("pas-encore", s)
        self.assertNotIn("ancien", s, "une phrase n'est pas un nom de savoir-faire")

    def test_le_classement(self):
        self.transcription([
            humain("change le rapport Power BI des ventes"),
            outil("Skill", {"skill": "powerbi-pilote"}),
            outil("Skill", {"skill": "powerbi-pilote"}),
            humain("écris une requête pour les commandes d'hier"),
        ])
        r, s = self.un()
        self.assertEqual(s["powerbi-pilote"]["classe"], "utilisé")
        self.assertEqual(s["powerbi-pilote"]["reflexe"], 1.0, "deux appels, une occasion : servie une fois")
        self.assertEqual(s["sql-queries"]["classe"], "oublié")
        self.assertEqual(s["sql-queries"]["reflexe"], 0.0)
        self.assertEqual(s["vieux"]["classe"], "sans occasion")
        self.assertIsNone(s["vieux"]["reflexe"], "sans occasion : pas de taux, pas zéro")
        self.assertEqual(s["tdd"]["classe"], "oublié", "une étape le nommait, il n'a pas été ouvert")
        self.assertTrue(s["vieux"]["pose"])
        self.assertFalse(s["powerbi-pilote"]["pose"])
        self.assertIn("signes", " ".join(r["pas_mesure"]))
        self.assertEqual(r["jours"], 30)

    def test_l_archive_compte_dans_la_fenetre(self):
        vieux = (datetime.date.today() - datetime.timedelta(days=90)).isoformat()
        recent = (datetime.date.today() - datetime.timedelta(days=3)).isoformat()
        ecris(self.a, "brain/mind/todo-fait.md",
              "# Fait\n\n## Sorti le %s\n\n- [x] 1. V — savoir-faire : `sql-queries`\n"
              "\n## Sorti le %s\n\n- [x] 4. R — savoir-faire : sql-queries, tdd\n" % (vieux, recent))
        _, s = self.un()
        self.assertEqual(s["sql-queries"]["occasions"]["etapes"], 1, "la section de 90 jours sort")
        self.assertEqual(s["tdd"]["occasions"]["etapes"], 2)

    def test_une_demande_est_servie_dans_son_tour(self):
        self.transcription([
            humain("change le rapport Power BI des ventes"),
            humain("et maintenant ?"),
            outil("Skill", {"skill": "powerbi-pilote"}),
        ])
        _, s = self.un()
        self.assertEqual(s["powerbi-pilote"]["classe"], "utilisé")
        self.assertEqual(s["powerbi-pilote"]["servies"], 0, "ouvert un tour trop tard")
        self.assertEqual(s["powerbi-pilote"]["reflexe"], 0.0)

    def test_l_horizon_lu_est_dit(self):
        r, _ = self.un()
        self.assertIsNone(r["depuis"], "aucune transcription : rien n'a été lu, et c'est dit")
        self.transcription([humain("bonjour", jours=12), humain("encore", jours=2)])
        r, _ = self.un()
        self.assertTrue(r["depuis"].startswith(quand(12)[:10]))

    def test_la_commande(self):
        self.transcription([humain("change le rapport Power BI"), outil("Skill", {"skill": "powerbi-pilote"})])
        main = os.path.join(PY, "main.py")
        o = subprocess.run([sys.executable, main, "savoir-faire", "--racine", self.d, "--json"],
                           capture_output=True, text=True, env=dict(os.environ, PYTHONUTF8="1"))
        self.assertEqual(o.returncode, 0, o.stderr)
        m = json.loads(o.stdout)
        self.assertEqual([a["agent"] for a in m["agents"]], ["Alpha"])
        o = subprocess.run([sys.executable, main, "savoir-faire", "--racine", self.d],
                           capture_output=True, text=True, env=dict(os.environ, PYTHONUTF8="1"))
        self.assertEqual(o.returncode, 0, o.stderr)
        self.assertIn("oublié", o.stdout)
        self.assertIn("PAS MESURÉ", o.stdout)


FICHE_LISTE = FICHE.replace("profil: bi\n", """profil: bi
competences:
  - lib/skills/sql-queries
  - lib/skills/vieux
  - lib/skills/tdd
  - lib/skills/relecture
  - lib/skills/propre
  - lib/skills/fantome   # absent de la bibliothèque
competences-atelier:
  - competences/revue-projet
""")


def lie(vers, lien):
    os.makedirs(os.path.dirname(lien), exist_ok=True)
    savoir_faire.lie(vers, lien)


class Elagage(Base):
    """Lot 2.4, revu le 22/12/2026 sur décision de l'humain : on n'élague plus sur
    l'usage (le peu d'appels pouvait venir du harnais lui-même) ; sortent seuls les
    doublons et les liens cassés, et ce que l'humain a jugé hors métier, nommé un
    par un (`retire`). Rien n'est effacé ; un agent à la fois, arrêté."""

    def setUp(self):
        super().setUp()
        ecris(self.d, "profils/bi.md", FICHE_LISTE)
        ecris(self.d, "profils/competences/revue-projet/SKILL.md", "---\nname: revue-projet\n---\n")
        ecris(self.a, "brain/mind/todo.md",
              "## Parcours — X\n- [x] 1. A — sortie : a — savoir-faire : tdd\n"
              "- [~] 2. B — sortie : b — savoir-faire : relecture, propre\n")
        self.lib = os.path.join(self.d, "maison", ".claude-competences", "lib", "skills")
        for n in ("sql-queries", "vieux", "tdd", "relecture", "propre", "disparu", "ancienne"):
            ecris(self.lib, n + "/SKILL.md", "---\nname: %s\n---\n" % n)
        self.sk = os.path.join(self.a, ".claude", "skills")
        shutil.rmtree(self.sk)
        lie(os.path.join(self.lib, "sql-queries"), os.path.join(self.sk, "sql-queries"))
        lie(os.path.join(self.lib, "sql-queries"), os.path.join(self.sk, "double"))
        lie(os.path.join(self.lib, "vieux"), os.path.join(self.sk, "vieux"))
        lie(os.path.join(self.lib, "disparu"), os.path.join(self.sk, "casse"))
        lie(os.path.join(self.lib, "ancienne"), os.path.join(self.sk, "relecture"))
        shutil.rmtree(os.path.join(self.lib, "disparu"))
        shutil.rmtree(os.path.join(self.lib, "ancienne"))
        ecris(self.sk, "tdd/SKILL.md", "---\nname: tdd\n---\nune vieille copie\n")
        ecris(self.sk, "parcours/SKILL.md", "---\nname: parcours\n---\n")
        self.transcription([humain("bonjour", jours=59),
                            humain("écris une requête pour les commandes d'hier")])

    def plan(self, jours=60):
        r = savoir_faire.releve_agent(self.a, jours)
        p = savoir_faire.plan_elagage(r)
        return p, {g["nom"]: g for g in p["gestes"]}

    def cli(self, *args):
        return subprocess.run([sys.executable, os.path.join(PY, "main.py"), "savoir-faire"] + list(args)
                              + ["--racine", self.d], capture_output=True, text=True,
                              env=dict(os.environ, PYTHONUTF8="1"))

    def test_le_plan(self):
        p, g = self.plan()
        self.assertEqual(g["casse"]["geste"], "retirer")
        self.assertIn("cassé", g["casse"]["raison"])
        self.assertEqual(g["double"]["geste"], "retirer")
        self.assertIn("même cible", g["double"]["raison"])
        self.assertEqual(g["revue-projet"]["geste"], "relier",
                         "`competences-atelier:` se lit à côté de la fiche, pas dans la bibliothèque")
        self.assertEqual(os.path.normcase(g["revue-projet"]["vers"]),
                         os.path.normcase(os.path.join(self.d, "profils", "competences", "revue-projet")))
        self.assertNotIn("sql-queries", g, "c'est le doublon qui sort, pas l'original")
        self.assertEqual(g["parcours"]["geste"], "retirer")
        self.assertIn("paquet", g["parcours"]["raison"])
        self.assertEqual(g["relecture"]["geste"], "réparer")
        self.assertEqual(os.path.normcase(g["relecture"]["vers"]),
                         os.path.normcase(os.path.join(self.lib, "relecture")))
        self.assertEqual(g["tdd"]["geste"], "remplacer", "copie locale d'un savoir-faire du profil")
        self.assertNotIn("vieux", g, "jamais appelé, mais le profil le nomme : il reste (22/12/2026)")
        self.assertEqual(g["propre"]["geste"], "relier", "nommé par le profil")
        self.assertEqual(g["fantome"]["geste"], "profil")
        self.assertEqual(p["gardes"], ["propre", "relecture", "revue-projet", "sql-queries", "tdd", "vieux"])
        self.assertEqual(p["au_dela"], 0)

    def test_un_savoir_faire_a_soi_du_meme_nom_que_celui_du_paquet_reste(self):
        # Vérifié mauvais le 22/12/2026 : un agent a SA contre-expertise (un lien vers
        # son dossier `competences/`), autre que celle du paquet ; le plan la retirait
        # comme « doublon ». Même nom n'est pas même savoir-faire.
        ecris(self.a, "competences/parcours/SKILL.md", "---\nname: parcours\n---\nle mien\n")
        shutil.rmtree(os.path.join(self.sk, "parcours"))
        lie(os.path.join(self.a, "competences", "parcours"), os.path.join(self.sk, "parcours"))
        p, g = self.plan()
        self.assertEqual(g["parcours"]["geste"], "conflit")
        self.assertIn("même nom", g["parcours"]["raison"])
        self.assertIn("parcours", p["gardes"])
        o = self.cli("elague", "--projet", "Alpha", "--go", "--agents-arretes")
        self.assertEqual(o.returncode, 0, o.stderr)
        self.assertTrue(os.path.isfile(os.path.join(self.sk, "parcours", "SKILL.md")),
                        "le lien vers le sien est intact")

    def test_l_usage_ne_fait_plus_rien_sortir(self):
        """Hors du profil et jamais appelé : l'élagage le laisse ; le retirer est un
        jugement de métier, fait par `retire`, nommé un par un."""
        ecris(self.lib, "autre/SKILL.md", "---\nname: autre\n---\n")
        lie(os.path.join(self.lib, "autre"), os.path.join(self.sk, "autre"))
        p, g = self.plan()
        self.assertNotIn("autre", g)
        self.assertIn("autre", p["gardes"])
        self.assertEqual(g["casse"]["geste"], "retirer", "un lien cassé sort toujours")

    def test_retire_un_savoir_faire_nomme(self):
        ecris(self.lib, "autre/SKILL.md", "---\nname: autre\n---\n")
        lie(os.path.join(self.lib, "autre"), os.path.join(self.sk, "autre"))
        o = self.cli("retire", "autre", "--projet", "Alpha", "--raison", "hors métier")
        self.assertEqual(o.returncode, 2, "sans --agents-arretes, rien")
        self.assertTrue(os.path.lexists(os.path.join(self.sk, "autre")))
        o = self.cli("retire", "autre", "--projet", "Alpha", "--agents-arretes")
        self.assertEqual(o.returncode, 2, "sans raison, rien : le journal la garde")
        o = self.cli("retire", "vieux", "--projet", "Alpha", "--agents-arretes", "--raison", "x")
        self.assertEqual(o.returncode, 2, "le profil le nomme : il reviendrait")
        self.assertIn("profil", o.stderr)
        o = self.cli("retire", "absent", "--projet", "Alpha", "--agents-arretes", "--raison", "x")
        self.assertEqual(o.returncode, 1)
        o = self.cli("retire", "autre", "--projet", "Alpha", "--agents-arretes", "--raison", "hors métier")
        self.assertEqual(o.returncode, 0, o.stdout + o.stderr)
        self.assertFalse(os.path.lexists(os.path.join(self.sk, "autre")))
        self.assertTrue(os.path.isdir(os.path.join(self.lib, "autre")), "la bibliothèque est intacte")
        with open(os.path.join(self.a, savoir_faire.JOURNAL), encoding="utf-8") as h:
            self.assertEqual([(e["nom"], e["raison"]) for e in json.load(h)], [("autre", "hors métier")])
        o = self.cli("remet", "autre", "--projet", "Alpha")
        self.assertEqual(o.returncode, 0, o.stderr)
        self.assertTrue(os.path.isfile(os.path.join(self.sk, "autre", "SKILL.md")))

    def test_ecarte_chez_un_seul_agent_ce_que_sa_fiche_commune_nomme(self):
        # 22/12/2026 : une fiche de métier sert plusieurs agents ; la coupe à dix,
        # choisie par l'humain, retire chez UN agent ce que sa fiche nomme. Sans écart
        # noté, l'élagage suivant le relierait : `--ecarte` le note au journal.
        o = self.cli("retire", "vieux", "--projet", "Alpha", "--agents-arretes", "--raison", "coupe")
        self.assertEqual(o.returncode, 2, "sans --ecarte, la fiche l'emporte toujours")
        o = self.cli("retire", "vieux", "--projet", "Alpha", "--agents-arretes", "--raison", "coupe",
                     "--ecarte")
        self.assertEqual(o.returncode, 0, o.stdout + o.stderr)
        self.assertFalse(os.path.lexists(os.path.join(self.sk, "vieux")))
        # Nommé par la fiche mais pas encore posé : l'écart empêche de le relier.
        o = self.cli("retire", "propre", "--projet", "Alpha", "--agents-arretes", "--raison", "coupe",
                     "--ecarte")
        self.assertEqual(o.returncode, 0, o.stdout + o.stderr)
        p, g = self.plan()
        self.assertNotIn("vieux", g)
        self.assertNotIn("propre", g)
        self.assertNotIn("vieux", p["gardes"])
        self.assertNotIn("propre", p["gardes"])
        self.assertEqual(p["ecartes"], ["propre", "vieux"])
        o = self.cli("elague", "--projet", "Alpha", "--go", "--agents-arretes")
        self.assertEqual(o.returncode, 0, o.stderr)
        self.assertFalse(os.path.lexists(os.path.join(self.sk, "vieux")), "l'élagage ne le remet pas")
        self.assertFalse(os.path.lexists(os.path.join(self.sk, "propre")))
        # `remet` lève l'écart : le lien revient, et l'autre se relie à nouveau.
        o = self.cli("remet", "vieux", "--projet", "Alpha")
        self.assertEqual(o.returncode, 0, o.stderr)
        self.assertTrue(os.path.lexists(os.path.join(self.sk, "vieux")))
        o = self.cli("remet", "propre", "--projet", "Alpha")
        self.assertEqual(o.returncode, 0, o.stderr)
        p, g = self.plan()
        self.assertEqual(p["ecartes"], [])
        self.assertEqual(g["propre"]["geste"], "relier")
        self.assertIn("vieux", p["gardes"])

    def test_un_ecart_ne_vaut_que_pour_son_nom(self):
        o = self.cli("retire", "absent", "--projet", "Alpha", "--agents-arretes", "--raison", "x",
                     "--ecarte")
        self.assertEqual(o.returncode, 1, "ni posé ni nommé par la fiche : rien à écarter")
        self.assertFalse(os.path.exists(os.path.join(self.a, savoir_faire.JOURNAL)))

    def test_le_plafond(self):
        # Dix au plus par agent : choix de l'humain le 22/12/2026 (« plafond à 10 »).
        self.assertEqual(savoir_faire.PLAFOND, 10)
        ecris(self.d, "profils/bi.md", FICHE)
        shutil.rmtree(self.sk)
        for k in range(12):
            ecris(self.sk, "k%d/SKILL.md" % k, "x")
        r = {"dossier": self.a, "jours": 60, "depuis": quand(59),
             "savoir_faire": [{"nom": "k%d" % k, "classe": "utilisé"} for k in range(12)]}
        p = savoir_faire.plan_elagage(r)
        self.assertEqual(len(p["gardes"]), 12)
        self.assertEqual(p["au_dela"], 2)
        self.assertFalse([g for g in p["gestes"] if g["nom"].startswith("k")],
                         "au-delà du plafond, rien n'est choisi à la place de l'humain")

    def test_la_porte_de_la_memoire_de_l_agent_est_hors_plafond(self):
        # Choix de l'humain le 22/12/2026 : `projet`, la porte de la mémoire écrite par
        # l'agent lui-même, compte comme ceux du paquet. Seulement le sien : un `projet`
        # pris dans la bibliothèque compte comme les autres.
        ecris(self.d, "profils/bi.md", FICHE)
        shutil.rmtree(self.sk)
        for k in range(10):
            ecris(self.sk, "k%d/SKILL.md" % k, "x")
        ecris(self.a, "competences/projet/SKILL.md", "---\nname: projet\n---\nla mienne\n")
        lie(os.path.join(self.a, "competences", "projet"), os.path.join(self.sk, "projet"))
        r = {"dossier": self.a, "jours": 60, "depuis": quand(59), "savoir_faire": []}
        p = savoir_faire.plan_elagage(r)
        self.assertEqual(len(p["gardes"]), 11)
        self.assertEqual(p["hors_plafond"], ["projet"])
        self.assertEqual(p["au_dela"], 0)
        # La même, prise dans la bibliothèque : elle compte.
        savoir_faire._delie(os.path.join(self.sk, "projet"))
        ecris(self.lib, "projet/SKILL.md", "---\nname: projet\n---\n")
        lie(os.path.join(self.lib, "projet"), os.path.join(self.sk, "projet"))
        p = savoir_faire.plan_elagage(r)
        self.assertEqual(p["hors_plafond"], [])
        self.assertEqual(p["au_dela"], 1)
        # Un autre savoir-faire à soi, lui, compte : seule la porte de la mémoire sort.
        ecris(self.a, "competences/mien/SKILL.md", "---\nname: mien\n---\n")
        lie(os.path.join(self.a, "competences", "mien"), os.path.join(self.sk, "mien"))
        self.assertEqual(savoir_faire.plan_elagage(r)["au_dela"], 2)

    def test_a_blanc_rien_ne_bouge(self):
        avant = sorted(os.listdir(self.sk))
        o = self.cli("elague")
        self.assertEqual(o.returncode, 0, o.stderr)
        self.assertIn("À blanc", o.stdout)
        self.assertEqual(sorted(os.listdir(self.sk)), avant)
        self.assertFalse(os.path.exists(os.path.join(self.a, savoir_faire.JOURNAL)))

    def test_go_exige_des_agents_arretes_et_un_seul(self):
        avant = sorted(os.listdir(self.sk))
        o = self.cli("elague", "--go")
        self.assertEqual(o.returncode, 2)
        self.assertIn("agents-arretes", o.stderr)
        b = os.path.join(self.d, "Beta")
        subprocess.run(["git", "init", "-q", "-b", "main", b], check=True)
        ecris(b, ".claude/settings.json", '{"enabledPlugins":{"harnais@atelier":true}}')
        ecris(b, "brain/mind/state.md", "---\nmaj: 2026-12-21\n---\n")
        o = self.cli("elague", "--go", "--agents-arretes")
        self.assertEqual(o.returncode, 2)
        self.assertIn("un agent à la fois", o.stderr)
        self.assertEqual(sorted(os.listdir(self.sk)), avant)

    def test_go_puis_remet(self):
        o = self.cli("elague", "--go", "--agents-arretes", "--projet", "Alpha")
        self.assertEqual(o.returncode, 0, o.stdout + o.stderr)
        reste = sorted(os.listdir(self.sk))
        self.assertEqual(reste, ["propre", "relecture", "revue-projet", "sql-queries", "tdd", "vieux"])
        self.assertTrue(os.path.isdir(os.path.join(self.lib, "sql-queries")), "la bibliothèque est intacte")
        self.assertEqual(os.path.normcase(os.path.realpath(os.path.join(self.sk, "relecture"))),
                         os.path.normcase(os.path.realpath(os.path.join(self.lib, "relecture"))))
        self.assertIsNotNone(savoir_faire.cible(os.path.join(self.sk, "tdd")), "tdd est un lien")
        jour = datetime.date.today().isoformat()
        with open(os.path.join(self.a, savoir_faire.RANGEMENT, jour, "tdd", "SKILL.md"),
                  encoding="utf-8") as h:
            self.assertIn("vieille copie", h.read(), "la copie est rangée, pas effacée")
        self.assertTrue(os.path.isfile(os.path.join(self.a, savoir_faire.RANGEMENT, jour, "parcours",
                                                    "SKILL.md")))
        with open(os.path.join(self.a, savoir_faire.JOURNAL), encoding="utf-8") as h:
            j = json.load(h)
        self.assertEqual(sorted(e["nom"] for e in j),
                         ["casse", "double", "parcours", "relecture", "tdd"])
        o = self.cli("remet", "double", "--projet", "Alpha")
        self.assertEqual(o.returncode, 0, o.stderr)
        self.assertTrue(os.path.isfile(os.path.join(self.sk, "double", "SKILL.md")))
        o = self.cli("remet", "tdd", "--projet", "Alpha")
        self.assertEqual(o.returncode, 0, o.stderr)
        with open(os.path.join(self.sk, "tdd", "SKILL.md"), encoding="utf-8") as h:
            self.assertIn("vieille copie", h.read())
        o = self.cli("remet", "inconnu", "--projet", "Alpha")
        self.assertEqual(o.returncode, 1)

    def test_remet_defait_le_dernier_retrait(self):
        os.makedirs(os.path.dirname(os.path.join(self.a, savoir_faire.JOURNAL)), exist_ok=True)
        with open(os.path.join(self.a, savoir_faire.JOURNAL), "w", encoding="utf-8") as h:
            json.dump([{"nom": "x", "cible": os.path.join(self.lib, "vieux")},
                       {"nom": "x", "cible": os.path.join(self.lib, "propre")}], h)
        savoir_faire.remet(self.a, "x")
        self.assertEqual(os.path.normcase(os.path.realpath(os.path.join(self.sk, "x"))),
                         os.path.normcase(os.path.realpath(os.path.join(self.lib, "propre"))))


if __name__ == "__main__":
    unittest.main()
