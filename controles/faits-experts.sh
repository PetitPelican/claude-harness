#!/bin/bash
# LA GARDE DES AGENTS EXPERTS (B16) — le registre local reste hors du dépôt, et
# plus aucun modèle n'est appelé en fin de tour.
#
#     bash controles/faits-experts.sh [programme]
#
# Le juge des faits a été retiré le 20/12/2026 (voir `py/experts.py` : 1 014
# passages muets sur un poste réel, aucun avis rendu). Ce contrôle éprouve ce
# qui reste, de bout en bout par le lanceur, et que le retrait tient : un faux
# `claude` attend dans le PATH et dans la maison, et note chaque appel. Il ne
# doit jamais sonner.
#
# Huit garanties, chacune avec son témoin :
#   1. un registre local que git suit → refusé (code 2), et le journal dit B16-local
#   2. le même état        → une seule fois (le second passage laisse partir)
#   3. le registre ignoré  → la fin de tour part (témoin de la 1)
#   4. un fait donné par l'humain → la fin de tour part, AUCUN modèle n'est appelé,
#      et le journal ne porte plus de ligne « juge muet »
#   5. profil développeur  → le registre suivi ne renvoie pas (la garde est celle des experts)
#   6. un expert enregistre ses faits sans ` # fact-ok` ; un développeur, non (témoin)
#   7. le briefing d'un expert annonce son profil, ses fiches libres et son registre
#   8. … et ne promet plus qu'une machine relit ses fiches
set -u
ICI="$(cd "$(dirname "$0")" && pwd)"; DEPOT="$(dirname "$ICI")"
B="${1:-${HARNAIS_BIN:-$DEPOT/bin/harnais}}"
S="$(mktemp -d)"; S="$(cd "$S" && pwd -P)"
trap 'rm -rf "$S"' EXIT

P="$S/expert"; H="$S/maison"; J="$S/juge.log"
# CE QUE LE PROGRAMME JUGÉ OUVRE LUI-MÊME DOIT PORTER UN CHEMIN QU'IL SAIT LIRE.
# Sous Windows, ce script voit `/tmp/…` et Python, non : le journal de la
# conversation ne s'ouvrait pas, aucun message n'était lu, et la garantie 4
# passait SANS RIEN ÉPROUVER — vu le 20/12/2026 en jouant ce contrôle contre le
# code d'avant le retrait, qui n'était pas pris. `natif` rend la forme du poste.
natif() { if command -v cygpath >/dev/null 2>&1; then cygpath -m "$1"; else printf '%s' "$1"; fi; }
T="$(natif "$S/transcript.jsonl")"; JN="$(natif "$J")"
mkdir -p "$H/.local/bin"
# LE FAUX JUGE, sous les deux formes qu'un poste sait lancer : il ne rend rien,
# il note qu'on l'a appelé.
printf '#!/bin/sh\necho appel >> "%s"\n' "$J" > "$H/.local/bin/claude"
chmod 755 "$H/.local/bin/claude"
printf '@echo appel>> "%s"\r\n' "$JN" > "$H/.local/bin/claude.cmd"

monte() {
  rm -rf "$P" "$S/data"; mkdir -p "$P/brain/fact" "$P/brain/mind" "$S/data"; rm -f "$J"
  git -C "$P" init -q -b main; git -C "$P" config user.name M; git -C "$P" config user.email m@x
  printf -- '---\ncap: le droit de la société\n---\n\n## Nature\nLe juriste.\n' > "$P/brain/fact/base.md"
  printf '# Alpha SAS — le dossier de la société\n\n## Identité\n- Siège à Lyon · 08/10/2026 · dit\n' > "$P/brain/fact/societe.md"
  printf -- '---\nmaj: %s\nsante: verte\njalon: J\n---\n' "$(date +%Y-%m-%d)" > "$P/brain/mind/state.md"
  printf '# À faire\n\n- [ ] !moyen **Relire le pacte**\n      fini quand → relu.\n' > "$P/brain/mind/todo.md"
  git -C "$P" add -A; git -C "$P" commit -q -m socle
  # Ce que l'humain vient de dire : un fait, que personne n'a noté.
  {
    printf '{"type":"user","uuid":"u1","message":{"role":"user","content":"Le capital de la société est de 10 000 euros, réparti à parts égales."}}\n'
    printf '{"type":"assistant","uuid":"a1","message":{"role":"assistant","content":[{"type":"text","text":"Compris."}]}}\n'
  } > "$S/transcript.jsonl"
}
registre() { mkdir -p "$P/brain/local"; echo "- un numéro" > "$P/brain/local/registre.md"; }
# fin <session> [profil]
fin() {
  (cd "$P" && printf '{"session_id":"%s","transcript_path":"%s"}' "$1" "$T" \
    | env -u CLAUDE_PLUGIN_ROOT -u HARNAIS_JUGE -u HARNAIS_CANAL -u HARNAIS_SYNCHRO -u HARNAIS_PROFIL \
      ${2:+HARNAIS_PROFIL=$2} HOME="$H" USERPROFILE="$H" PATH="$H/.local/bin:$PATH" \
      CLAUDE_PLUGIN_DATA="$S/data" CLAUDE_PROJECT_DIR="$P" CLAUDE_CODE_ENTRYPOINT=cli \
      HARNAIS_RELECTURE_SIMULEE=aucun "$B" attente > "$S/out" 2> "$S/err"; echo $? > "$S/code")
}
code() { cat "$S/code"; }
appels() { [ -f "$J" ] && grep -c appel "$J" || echo 0; }
journal() { cat "$S/data/attente/blocages.log" 2>/dev/null; }

ecarts=0
ok() { echo "  ✓ $1"; }
ko() { echo "  ✗ $1"; ecarts=$((ecarts+1)); }

echo "— le programme jugé"
monte; registre; fin s1 expert
[ "$(code)" = 2 ] && grep -q "SUIVI par le dépôt" "$S/err" && journal | grep -q "B16-local" \
  && ok "1. un registre local suivi par git est refusé, et le journal le dit" \
  || ko "1. le registre suivi passe (code $(code)) : $(tr '\n' ' ' < "$S/err" | cut -c1-140)"
fin s1 expert
[ "$(code)" = 0 ] && ok "2. le même état ne renvoie qu'une fois" || ko "2. le même état renvoie encore (code $(code))"

monte; registre; echo "brain/local/" > "$P/.gitignore"; fin s3 expert
[ "$(code)" = 0 ] && ! journal | grep -q "B16" && ok "3. ignoré par git, le registre ne fait rien dire" \
  || ko "3. registre ignoré : code $(code), journal : $(journal | tail -1)"

monte; fin s4 expert
[ "$(code)" = 0 ] && [ "$(appels)" = 0 ] && ! journal | grep -q "B16" \
  && ok "4. un fait donné : la fin de tour part, aucun modèle appelé, plus de « juge muet » au journal" \
  || ko "4. fait donné : code $(code), $(appels) appel(s) au modèle, journal : $(journal | tail -1)"

monte; registre; fin s5
! grep -q "SUIVI par le dépôt" "$S/err" && [ "$(appels)" = 0 ] \
  && ok "5. profil développeur : la garde des experts ne le renvoie pas" \
  || ko "5. développeur renvoyé pour le registre (code $(code))"

monte; echo "- Capital : 10 000 € · 12/10/2026 · dit" >> "$P/brain/fact/societe.md"; git -C "$P" add -A
GARDE() { (cd "$P" && printf '{"tool_name":"Bash","tool_input":{"command":"git commit -m faits"}}' \
  | env -u HARNAIS_PROFIL ${1:+HARNAIS_PROFIL=$1} HOME="$H" USERPROFILE="$H" CLAUDE_PLUGIN_DATA="$S/data" \
    CLAUDE_PROJECT_DIR="$P" "$B" mind-guard 2>/dev/null | grep -q '"permissionDecision": "deny"' && echo refus || echo passe); }
# Le garde de commit refuse par sa RÉPONSE (`permissionDecision: deny`), pas par
# son code de sortie : lire le code aurait déclaré « passe » un refus.
ge=$(GARDE expert); gd=$(GARDE "")
[ "$ge" = passe ] && [ "$gd" = refus ] && ok "6. un expert enregistre ses faits sans « fact-ok » ; un développeur est refusé" \
  || ko "6. garde de commit : expert → $ge, développeur → $gd"

monte; registre
BR=$(cd "$P" && printf '{"hook_event_name":"SessionStart","session_id":"b"}' | env HARNAIS_PROFIL=expert HOME="$H" \
     USERPROFILE="$H" CLAUDE_PLUGIN_DATA="$S/data" CLAUDE_PROJECT_DIR="$P" "$B" briefing)
# Lot 3.1 (plan approuvé le 20/12/2026) : une fiche du socle naît avec son
# premier fait, chez l'expert aussi — `sources.md` absent n'est plus annoncé
# ABSENT ; dès qu'il porte un fait, il est listé (7 bis, le témoin).
echo "$BR" | grep -q "profil : expert" && echo "$BR" | grep -q "societe.md" \
  && echo "$BR" | grep -q "registre local" && ! echo "$BR" | grep -q "ABSENT" \
  && ok "7. le briefing expert annonce le profil, la fiche libre, le registre ; aucune fiche ABSENT" \
  || ko "7. briefing expert incomplet : $(echo "$BR" | grep -E 'profil|societe|registre|sources|ABSENT' | tr '\n' ' ' | cut -c1-160)"
printf '# Sources\n\n## Ce qui fait foi\n- Les statuts déposés · 08/10/2026 · lu\n' > "$P/brain/fact/sources.md"
rm -f "$P/.claude/.briefing.json" "$P/.claude/.briefing.lock"
BR2=$(cd "$P" && printf '{"hook_event_name":"SessionStart","session_id":"b2"}' | env HARNAIS_PROFIL=expert HOME="$H" \
     USERPROFILE="$H" CLAUDE_PLUGIN_DATA="$S/data" CLAUDE_PROJECT_DIR="$P" "$B" briefing)
echo "$BR2" | grep -q "sources.md .* l\. " \
  && ok "7 bis. … et la fiche du socle, née avec son premier fait, est listée" \
  || ko "7 bis. sources.md écrit mais pas listé : $(echo "$BR2" | grep -E 'sources|fact' | tr '\n' ' ' | cut -c1-160)"
echo "$BR" | grep -q "Aucune machine ne relit tes fiches" && ! echo "$BR" | grep -qi "le juge" \
  && ok "8. … et il ne promet plus qu'une machine relit ses fiches" \
  || ko "8. le briefing promet encore une vérification : $(echo "$BR" | grep -i 'profil\|juge' | tr '\n' ' ' | cut -c1-200)"

echo
if [ "$ecarts" = 0 ]; then echo "ÉCARTS : AUCUN sur 8 garanties"; else echo "$ecarts écart(s)"; fi
exit $([ "$ecarts" = 0 ] && echo 0 || echo 1)
