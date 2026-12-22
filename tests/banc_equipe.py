# -*- coding: utf-8 -*-
"""UNE ÉQUIPE EN MINIATURE, dans la forme « un dossier par agent » (14/10/2026).

    X/                      dépôt de la MÉMOIRE (ignore agents/*/code*/)
      fact/base.md          avec un `cap:`
      shared/
      agents/OPS/           state.md · todo.md · CLAUDE.md
        code/               checkout PRINCIPAL du dépôt du code
      agents/PO/            state.md · todo.md · CLAUDE.md
        code/               worktree du même dépôt, branche `po`

Partagé par les essais de chaque module : une seule construction, la même
partout — sinon chaque fichier de tests épingle sa propre idée de la forme.
"""
import os
import subprocess

# Daté du JOUR : un `maj:` figé fait mordre la garde « état pas à jour » avant
# celle qu'un essai éprouve, deux jours plus tard (mesuré le 16/10/2026).
ETAT = "---\nmaj: %s\nsante: vert\njalon: banc\n---\n" % __import__("datetime").date.today().isoformat()
BASE = "---\ncap: un banc\n---\n# Base\n"


def _git(d, *a):
    subprocess.run(["git"] + list(a), cwd=d, check=True,
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                   env=dict(os.environ, GIT_AUTHOR_NAME="banc", GIT_AUTHOR_EMAIL="banc@x",
                            GIT_COMMITTER_NAME="banc", GIT_COMMITTER_EMAIL="banc@x"))


def _ecris(p, texte):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as h:
        h.write(texte)


def construis(x, agents=("OPS", "PO"), code=True):
    """Construit l'équipe dans le dossier `x` (existant, vide). Rend `x`."""
    j = os.path.join
    _git(x, "init", "-q", "-b", "main")
    _ecris(j(x, ".gitignore"), "agents/*/code*/\n")
    _ecris(j(x, "fact", "base.md"), BASE)
    os.makedirs(j(x, "shared"), exist_ok=True)
    for a in agents:
        _ecris(j(x, "agents", a, "state.md"), ETAT)
        _ecris(j(x, "agents", a, "todo.md"), "# Ce qui attend\n")
        _ecris(j(x, "agents", a, "CLAUDE.md"), "# %s\n" % a)
    _git(x, "add", "-A")
    _git(x, "commit", "-q", "-m", "memoire")
    if code:
        principal = j(x, "agents", agents[0], "code")
        os.makedirs(principal)
        _git(principal, "init", "-q", "-b", "main")
        _ecris(j(principal, "apps", "app.ts"), "export {}\n")
        _git(principal, "add", "-A")
        _git(principal, "commit", "-q", "-m", "code")
        for a in agents[1:]:
            _git(principal, "worktree", "add", "-q", "-b", a.lower(), j(x, "agents", a, "code"))
    return x


def code_d_un_depot_nu(d, x, agents=("OPS", "PO")):
    """Le code de chaque agent : un arbre de travail d'un dépôt NU rangé HORS du
    projet, dans `d/depots/` — la forme de quatre équipes réelles sur cinq
    (mesuré le 20/12/2026). Il n'y a alors AUCUN checkout principal, et tout ce
    qui demandait « la racine du dépôt » depuis `code/` recevait « pas un dépôt »."""
    nom = os.path.basename(x)
    source = os.path.join(d, "source-" + nom)
    os.makedirs(source)
    _git(source, "init", "-q", "-b", "main")
    _ecris(os.path.join(source, "apps", "app.ts"), "export {}\n")
    _git(source, "add", "-A")
    _git(source, "commit", "-q", "-m", "code")
    nu = os.path.join(d, "depots", nom + ".git")
    os.makedirs(os.path.dirname(nu), exist_ok=True)
    _git(d, "clone", "-q", "--bare", source, nu)
    for a in agents:
        _git(nu, "worktree", "add", "-q", "-b", a.lower(), os.path.join(x, "agents", a, "code"))
    return nu
