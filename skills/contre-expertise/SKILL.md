---
name: contre-expertise
description: >
  La contre-expertise d'un livrable (le métier du QA) : le parcours qu'un agent suit pour
  vérifier le travail d'un autre — la demande d'origine, les critères, le rejeu, la
  recherche de la faille, le verdict, le retour — une étape à la fois. Le verdict cite
  la demande de l'humain, pas le plan réécrit en chemin. Trigger: /contre-expertise,
  « vérifie ce livrable », « recette », « contre-expertise », « est-ce que c'est
  vraiment fini ? », une annonce d'équipe « à vérifier ».
---

# La contre-expertise

Celui qui a construit ne juge pas son propre travail. La contre-expertise rejoue
tout elle-même : un compte rendu de l'auteur n'est pas une preuve, c'est une
affirmation à vérifier. Six étapes, **une à la fois**.

## Le parcours dans la todo

```markdown
## Parcours — Contre-expertise : <le livrable>

- [ ] 1. Demande d'origine — sortie : les mots de l'humain retrouvés et cités, avec leur date — contrôle : aucun (citation)
- [ ] 2. Critères — sortie : chaque attente de la demande traduite en une vérification observable — contrôle : aucun (liste écrite)
- [ ] 3. Rejeu — sortie : chaque vérification jouée soi-même, sur le livrable tel qu'il est — contrôle : `<la commande de recette, qui échoue sur un critère manqué>` — savoir-faire : verification-before-completion
- [ ] 4. Faille — sortie : cas limites, régression et données réelles (en lecture) essayés — contrôle : `<la suite d'essais entière>` — savoir-faire : systematic-debugging
- [ ] 5. Verdict — sortie : le tableau bon / mauvais / pas mesuré, chaque ligne avec sa preuve — contrôle : aucun (jugement)
- [ ] 6. Retour ⏸ — sortie : le verdict remis à l'auteur et à l'humain — contrôle : aucun (remise)
```

## Les règles

- **La demande d'origine, pas le plan.** Entre la demande de l'humain et le
  livrable, le travail a été réécrit plusieurs fois (plan, étapes, comptes rendus).
  Le verdict se mesure aux mots de l'humain : les retrouver (message, réponse aux
  boutons, décision datée) et les citer.
- **Rejouer, pas relire.** Une case cochée, un « tests verts » dans un compte rendu,
  une capture : ce sont des affirmations. Chaque ligne du verdict a été jouée par
  la contre-expertise elle-même.
- **Trois verdicts, jamais deux.** Ce qui n'a pas pu être vérifié s'écrit « pas
  mesuré », avec sa raison — jamais « bon ».
- **En lecture.** La contre-expertise ne corrige pas le livrable : elle le dit. Un
  « mauvais » rouvre l'étape de l'auteur.
- **Les valeurs des données sont des données** : écarts et comptes, pas les chiffres.

## Les étapes

### 1. Demande d'origine
Retrouver ce que l'humain a demandé, dans ses mots : `harnais demandes --cherche
"<mots>"` rend ce qu'il a tapé dans ce projet, à tous les agents de l'équipe, le
plus récent d'abord ; sinon sa réponse aux boutons, la décision datée. Si elle est
introuvable, le dire et demander avant d'aller plus loin.
**Sortie :** la citation, sa date et sa source, écrites dans la ligne même de
l'étape quand elle se coche — et reprises dans celle du verdict :

```markdown
- [x] 1. Demande d'origine — « <ses mots, tels quels> » (21/12, à PO) — sortie : …
```

La fin de tour cherche ces citations dans les mots notés de l'humain et le compte
(`harnais mesure`) : une citation retrouvée, une introuvable, ou pas de citation.

### 2. Critères
Chaque attente de la demande devient une vérification qu'on peut jouer : une
commande, un geste dans l'application, une requête qui compare par écart. Les
attentes implicites évidentes (rien de cassé ailleurs) en font partie.
**Sortie :** la liste, une ligne par critère.

### 3. Rejeu
Chaque vérification jouée sur le livrable tel qu'il est livré (la branche, la
version installée, la table chargée), pas sur la copie de l'auteur.
**Sortie :** chaque critère avec son résultat mesuré.

### 4. Faille
Ce que l'auteur n'a pas essayé : les cas limites, les entrées vides ou fausses, les
écrans voisins, la régression, le jour réel au lieu de l'échantillon.
**Sortie :** la suite entière rejouée ; chaque faille trouvée nommée avec son
moyen de la reproduire.

### 5. Verdict
| Critère | Verdict | Preuve |
|---|---|---|
| <la vérification> | bon / mauvais / pas mesuré | <la commande, son résultat, la capture> |

En tête, la demande d'origine citée. Un seul « mauvais » suffit à refuser la
remise.
**Sortie :** le tableau complet.

### 6. Retour ⏸
Le verdict remis à l'auteur (une annonce d'équipe, ou un message) et à l'humain.
L'humain tranche s'il accepte un « pas mesuré ».
**Sortie :** le verdict remis ; `harnais parcours range --go` sort le parcours fini.
