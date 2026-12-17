---
name: parcours
description: >
  La todo devient un parcours : le chantier en cours écrit en tête de la todo, une tâche
  par étape, chacune avec son critère de sortie, une seule étape en cours. Le briefing en
  récite l'étape à chaque message ; `harnais parcours range` sort de la todo ce qui est
  fini. Aussi : rattraper une todo qui n'est plus tenue. Trigger: /parcours, « fais de la
  todo un parcours », « où en est le chantier », « la todo n'est pas tenue », « range la
  todo », ou la ligne « parcours: aucun » ou « todo en retard » du briefing.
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

- [x] 1. Besoin — sortie : les champs attendus validés par l'humain
      fait le 12/12 : fiche docs/besoin-export.md, oui de l'humain
- [>] 2. Extraction — sortie : le test d'extraction vert sur un jour réel
- [ ] 3. Chargement — sortie : le contrôle de volume à zéro écart
- [ ] 4. Remise ⏸ — sortie : le oui de l'humain
```

- **Une tâche par étape**, numérotée, trois à neuf étapes. Une étape trop grosse se
  découpe ; une étape d'une minute n'en est pas une.
- **« — sortie : »** donne le critère qui la ferme : une preuve qu'on mesure (un test
  vert, un écart nul, un oui de l'humain), jamais « c'est fait ».
- **Une seule étape en cours**, marquée `[>]`. Sans `[>]`, l'étape en cours est la
  première non cochée.
- **⏸** marque une étape qui s'arrête sur le oui de l'humain : poser la question aux
  boutons, finir le tour, attendre.
- Sous une étape finie, **une ligne de suite** dit sa preuve, au plus deux. Le récit
  va dans le journal ou le compte rendu, pas dans la todo.

Le reste de la todo (sections « Plus tard », tâches adressées `@qui`, `?constat`) reste
sous le parcours, comme avant.

## Le briefing

À chaque démarrage et après chaque écriture de la todo, le briefing dit :

- `parcours: <chantier> · étape 2/4 Extraction — sortie : …` — l'étape à tenir ;
- `parcours: <chantier> · fini (4/4)` — fermer la section, ou ouvrir le chantier
  suivant ;
- `parcours: aucun — …` — la todo n'a pas de parcours : en écrire un avant de coder ;
- `todo en retard : N commit(s) depuis sa dernière écriture` — rattraper d'abord.

`harnais parcours` affiche la même ligne à la demande.

## Tenir le parcours

1. **En entrant dans une étape** : passer sa case à `[>]` (et la précédente à `[x]`).
2. **En sortant** : vérifier le critère — mesuré, pas supposé —, cocher, écrire la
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

Quand le briefing dit « todo en retard », ou qu'une todo compte des dizaines de tâches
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
