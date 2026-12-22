# -*- coding: utf-8 -*-
"""LE CATALOGUE DU PAQUET — `harnais catalogue [--json]` (22/12/2026).

HUD tenait en dur la liste des commandes et des savoir-faire du paquet : elle
vieillissait à chaque version. Le catalogue est tiré des deux sources que le
paquet tient déjà, pour n'en avoir qu'une : le texte d'aide (`main.AIDE`) et
l'en-tête de chaque `skills/*/SKILL.md`. Lecture seule.
"""
import json
import os
import re
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)

# Le nom : un mot, ou deux quand le second est une sous-commande suivie d'un double
# blanc (`etat range  …`) ; l'aide suit après un ou plusieurs blancs.
_ENTREE = re.compile(r"^  (\S+(?: [a-z-]+(?=\s{2}))?)(?:\s+(.*))?$")
_SUITE = re.compile(r"^\s{4,}(\S.*)$")


def commandes(aide):
    """[{section, nom, aide}] tirés du texte d'aide : une entrée commence par deux
    espaces, son nom est un mot (ou deux, sous-commande) ; une suite est plus indentée."""
    out, section = [], ""
    for l in aide.splitlines():
        if not l.strip():
            continue
        if not l.startswith(" "):
            section = l.strip().rstrip(":").strip()
            continue
        s = _SUITE.match(l)
        if s:
            if out:
                out[-1]["aide"] = (out[-1]["aide"] + " " + s.group(1)).strip()
            continue
        m = _ENTREE.match(l)
        if m:
            out.append({"section": section, "nom": m.group(1).strip(), "aide": (m.group(2) or "").strip()})
    return out


def _entete(p):
    try:
        with open(p, encoding="utf-8") as h:
            t = h.read()
    except (OSError, UnicodeDecodeError):
        return {}
    if not t.startswith("---"):
        return {}
    fin = t.find("\n---", 3)
    v = {}
    for l in t[3:fin if fin > 0 else 0].splitlines():
        k, s, val = l.partition(":")
        if s and not l.startswith(" "):
            v[k.strip()] = val.strip().strip("\"'")
    return v


def savoir_faire(racine=RACINE):
    d = os.path.join(racine, "skills")
    out = []
    for n in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        e = _entete(os.path.join(d, n, "SKILL.md"))
        if e:
            out.append({"nom": e.get("name") or n, "description": e.get("description", "")})
    return out


def version(racine=RACINE):
    try:
        with open(os.path.join(racine, ".claude-plugin", "plugin.json"), encoding="utf-8") as h:
            return json.load(h).get("version")
    except (OSError, ValueError):
        return None


def catalogue():
    import main
    return {"version": version(), "commandes": commandes(main.AIDE), "savoir_faire": savoir_faire()}


def main(args):
    c = catalogue()
    if "--json" in args:
        sys.stdout.write(json.dumps(c, ensure_ascii=False) + "\n")
        return 0
    sys.stdout.write("harnais %s · %d commandes · %d savoir-faire\n" % (
        c["version"], len(c["commandes"]), len(c["savoir_faire"])))
    for x in c["commandes"]:
        sys.stdout.write("  %-16s %s\n" % (x["nom"], x["aide"][:90]))
    for x in c["savoir_faire"]:
        sys.stdout.write("  /%-15s %s\n" % (x["nom"], x["description"][:90]))
    return 0
