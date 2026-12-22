#!/bin/bash
# LE DERNIER PROGRAMME QUI PARLAIT AUX RAPPELS, ressorti de l'histoire du dépôt.
#
#     source controles/ancien-harnais.sh   →   $ANCIEN (chemin d'un exécutable)
#                                              $ANCIEN_TOURNE (1 s'il s'exécute ici)
#                                              sonde_piege <faux-bin> (0 si le piège voit)
#
# Le témoin négatif des contrôles « plus rien vers les Rappels » (08/10/2026).
# Un piège qui ne journalise rien ne prouve rien tant qu'on ne l'a pas vu
# prendre : on lui présente donc la 0.12.6 — macOS, enregistrée au commit
# d3167ea —, qui DOIT s'y faire prendre. Si elle ne s'y prend pas, c'est le
# piège qui est aveugle, et le vert du programme neuf ne vaut rien.
#
# HORS DE macOS arm64 (mesuré le 20/12/2026 sous Windows) : la 0.12.6 se
# ressort et se LIT — ses octets restent un témoin de la recherche à l'octet —,
# mais elle ne s'exécute pas. Ce qui ne s'éprouve qu'en la lançant se dit alors
# « pas mesuré ici », jamais « bon ». Le gabarit de `mktemp` porte ses X : GNU
# les exige, BSD les accepte.
ANCIEN="$(mktemp "${TMPDIR:-/tmp}/harnais-0.12.6.XXXXXX")" \
  && git -C "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)" show d3167ea:bin/harnais-darwin-arm64 > "$ANCIEN" \
  && chmod 755 "$ANCIEN" || { echo "témoin introuvable : la 0.12.6 n'a pas pu être ressortie"; ANCIEN=""; }
# 126 : le système refuse le format ; 127 : introuvable. Tout autre code veut
# dire qu'elle a tourné — `version` ne touche à rien.
ANCIEN_TOURNE=0
if [ -n "$ANCIEN" ]; then
  "$ANCIEN" version > /dev/null 2>&1 < /dev/null; [ $? -lt 126 ] && ANCIEN_TOURNE=1
fi

# LE PIÈGE VOIT-IL UN PROGRAMME DE CE SYSTÈME ? Le faux `osascript` est un
# script sans extension : sous Windows, un programme natif ne peut pas le
# lancer (mesuré le 20/12/2026 : Python rend « fichier introuvable », rien
# n'est journalisé). Zéro appel ne vaut alors rien. La sonde est un programme
# Python qui appelle `osascript` comme le faisait l'ancien code, avec le même
# chemin que le banc, et son propre journal : elle ne touche pas au compte des
# programmes jugés.
sonde_piege() {  # <dossier du faux osascript> → 0 si l'appel a été journalisé
  local d; d="$(mktemp -d)" || return 1
  printf '{}' > "$d/rappels.json"; : > "$d/journal.log"
  PATH="$1:$PATH" FAUX_RAPPELS="$d/rappels.json" FAUX_JOURNAL="$d/journal.log" python3 -c '
import subprocess
try:
    subprocess.run(["osascript", "-"], input=b"sonde", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
except OSError:
    pass' > /dev/null 2>&1
  local n; n=$(awk 'END{print NR}' "$d/journal.log" 2>/dev/null); rm -rf "$d"
  [ "${n:-0}" -gt 0 ]
}
