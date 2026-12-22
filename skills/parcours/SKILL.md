---
name: parcours
description: >
  La todo devient un parcours : le chantier en cours écrit en tête de la todo, une tâche
  par étape, chacune avec son critère de sortie, une seule étape en cours. Le briefing en
  récite l'étape à chaque message ; `harnais parcours range` sort de la todo ce qui est
  fini. Aussi : rattraper une todo qui n'est plus tenue. Trigger: /parcours, « fais de la
  todo un parcours », « où en est le chantier », « la todo n'est pas tenue », « range la
  todo », ou un renvoi de fin de tour « sans étape en cours » ou « sans mettre la todo à jour ».
---

# Le parcours

La todo dit **où en est le chantier**, pas tout ce qui s'est passé. Un agent qui reprend
lit l'étape en cours en une ligne, et sait quoi faire et quand c'est fini.

Sources : la récitation de l'étape en cours (Manus, todo.md) ; le rituel des longs
chantiers (Anthropic, « effective harnesses for long-running agents ») ; une étape à la
fois avec son critère de sortie (le savoir-faire `powerbi-pilote` en est le modèle).

## La forme

En tête de la todo, une section `## Parcours — <le chantier>` :

```markdown
## Parcours — Export des commandes vers l'entrepôt

- [x] 1. Besoin — sortie : les champs attendus validés par l'humain — contrôle : aucun (oui de l'humain)
      fait le 12/12 : fiche docs/besoin-export.md, oui de l'humain
- [>] 2. Extraction — sortie : le test d'extraction vert sur un jour réel — contrôle : `python -m pytest tests/test_extraction.py` — savoir-faire : test-driven-development
- [ ] 3. Chargement — sortie : le contrôle de volume à zéro écart — contrôle : `python outils/volume.py --jour hier`
- [ ] 4. Remise ⏸ — sortie : le oui de l'humain — contrôle : aucun (oui de l'humain)
```

- **Une tâche par étape**, numérotée, trois à neuf étapes. Une étape trop grosse se
  découpe ; une étape d'une minute n'en est pas une.
- **« — sortie : »** donne le critère qui la ferme : une preuve qu'on mesure (un test
  vert, un écart nul, un oui de l'humain), jamais « c'est fait ».
- **« — contrôle : »** (facultatif, dans n'importe quel ordre) : la commande qui
  prouve la sortie, entre accents graves. Une étape de jugement ou d'accord humain le
  dit : « — contrôle : aucun (raison) ». Un parcours sans ce champ reste valide.
  **Une fois l'étape commencée, son contrôle ne se retire ni ne se change** (la garde
  des contournements refuse) ; un contrôle qui ne prouve rien (`true`, un simple
  `echo`, `… || true`) est refusé à l'écriture. Changer un contrôle juste trop dur :
  le dire à l'humain, aux boutons, puis `harnais laissez-passer-contournement`.
- **« — savoir-faire : »** (facultatif) : le savoir-faire à ouvrir pour cette étape.
  L'ouvrir avant de cocher : la fin de tour note s'il l'a été. S'il ne s'applique
  pas, l'écrire : « — savoir-faire : aucun (raison) ».
- **Une seule étape en cours**, marquée `[>]`. Sans `[>]`, l'étape en cours est la
  première non cochée.
- **⏸** marque une étape qui s'arrête sur le oui de l'humain : poser la question aux
  boutons, finir le tour, attendre.
- Sous une étape finie, **une ligne de suite** dit sa preuve, au plus deux. Le récit
  va dans le journal ou le compte rendu, pas dans la todo.

Le reste de la todo (sections « Plus tard », tâches adressées `@qui`, `?constat`) reste
sous le parcours, comme avant.

## Le briefing

À chaque démarrage, et à chaque message tant qu'une étape est en cours, le briefing dit :

- ``parcours: <chantier> · étape 2/4 Extraction — sortie : … — contrôle : `…` — savoir-faire : …``
  — l'étape à tenir ;
- `parcours: <chantier> · fini (4/4)` — fermer la section, ou ouvrir le chantier
  suivant ;
Sans parcours, le briefing se tait ; `harnais parcours` dit `parcours: aucun — …`.
La fin de tour, elle, renvoie quand du travail sort sans étape en cours, ou quand un
commit du tour devance la todo sans la porter : rattraper d'abord.

`harnais parcours` affiche la même ligne à la demande.

## Jouer le contrôle

```
harnais parcours controle             le contrôle de l'étape en cours
harnais parcours controle --etape 2   celui d'une étape désignée
```

La commande joue le contrôle dans le dossier de l'agent et montre la fin de sa sortie.
Réussi : elle écrit la preuve (l'étape, la commande, l'heure, l'empreinte du code) ;
cocher alors l'étape sans retoucher le code, sinon rejouer. Échoué : pas de preuve, et
une ancienne est retirée. **Deux échecs d'affilée** sur le même contrôle : poser la
question aux boutons (le contrôle est-il juste, l'étape faisable ?) avant un troisième
essai. L'empreinte ignore la mémoire (todo, état, faits, décisions) : cocher l'étape ne
défait pas sa preuve.

## Tenir le parcours

1. **En entrant dans une étape** : passer sa case à `[>]` (et la précédente à `[x]`).
2. **En sortant** : vérifier le critère — mesuré, pas supposé : `harnais parcours
   controle` quand l'étape en porte un —, cocher, écrire la
   preuve en une ligne de suite, passer la suivante à `[>]`. Dans le même geste que le
   commit du travail.
3. **Si le chantier change** : réécrire les étapes qui restent plutôt qu'en empiler de
   nouvelles en bas.
4. **Quand tout est coché** : `harnais parcours range --go` sort la section finie
   vers `todo-fait.md`, puis écrire le parcours suivant s'il y en a un.

## Ranger

```
harnais parcours range          à blanc : ce qui sortirait, et les tâches trop longues
harnais parcours range --go     le sortir, mot pour mot, sous un titre daté
```

Sortent : les tâches cochées hors du parcours (avec leurs lignes de suite), et le
parcours entier quand il est fini. Restent, même cochées : les étapes d'un parcours en
cours, une tâche qui porte `?constat` ou un repère `cible` (la fin de tour les suit).
Rien n'est effacé : `todo-fait.md` garde tout, à côté de la todo, et n'est jamais
écrasé. Une tâche de plus de mille caractères est signalée : c'est un compte rendu, la
résumer en une ligne et mettre le récit ailleurs.

## Rattraper une todo qui n'est pas tenue

Quand la fin de tour renvoie « sans mettre la todo à jour », ou qu'une todo compte des dizaines de tâches
cochées, **avant tout autre travail** :

1. Lire les commits faits depuis la dernière écriture de la todo
   (`git log --since=<date> --stat`, dans le projet et dans sa copie du code).
2. Cocher ce qu'ils ont fini, avec la preuve en une ligne (le commit).
3. Écrire ou remettre la section « Parcours » : le chantier en cours, ses étapes,
   l'étape où on est vraiment.
4. `harnais parcours range`, relire, puis `--go`.
5. Commiter la todo seule, avec un message qui dit « todo rattrapée ».

Ne jamais cocher une étape faute de pouvoir la vérifier : la laisser ouverte et écrire
en ligne de suite ce qui manque pour la mesurer.
