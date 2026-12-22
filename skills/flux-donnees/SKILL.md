---
name: flux-donnees
description: >
  Un flux de données de A à Z : le parcours qu'un agent suit pour construire ou changer
  une extraction, une transformation ou un chargement — contrat, inventaire, extraction,
  transformation, chargement, reprise, contre-expertise, remise — une étape à la fois,
  chacune avec son critère de sortie, son contrôle et son savoir-faire. Ses étapes
  forment la section « Parcours » de la todo. Trigger: /flux-donnees, « nouveau flux »,
  « charger ces données », « alimenter la table », « refaire l'extraction », « le
  chargement est faux ».
---

# Un flux de données de A à Z

Un flux se construit en huit étapes, **une à la fois**. Une étape n'est finie que
quand son **contrôle** passe : `harnais parcours controle` le joue et écrit la preuve.
Trois étapes s'arrêtent sur le **oui de l'humain** (⏸) : poser la question aux
boutons, finir le tour, attendre.

## Le parcours dans la todo

```markdown
## Parcours — Flux : <la source> vers <la cible>

- [ ] 1. Contrat ⏸ — sortie : le contrat validé par l'humain — contrôle : aucun (oui de l'humain)
- [ ] 2. Inventaire — sortie : schéma, clés et volumes de la source relevés, en lecture seule — contrôle : `<la requête de profil, qui échoue si la source manque>`
- [ ] 3. Extraction — sortie : l'essai d'extraction vert sur un jour réel — contrôle : `<la commande d'essais de l'extraction>` — savoir-faire : test-driven-development
- [ ] 4. Transformation — sortie : les règles du contrat vérifiées par des essais (clé unique, pas de vide où il est interdit) — contrôle : `<la commande d'essais des règles>` — savoir-faire : test-driven-development
- [ ] 5. Chargement — sortie : rapprochement source / cible à écart nul (lignes, totaux, clés) — contrôle : `<le script de rapprochement, code non nul sur un écart>`
- [ ] 6. Reprise — sortie : un même jour rejoué deux fois donne le même état ; un retard se voit — contrôle : `<l'essai de rejeu>`
- [ ] 7. Contre-expertise — sortie : relecture à contexte neuf confirmée, retours traités — contrôle : `harnais relis --base <la branche de départ>` — savoir-faire : code-review-and-quality
- [ ] 8. Remise ⏸ — sortie : le oui de l'humain — contrôle : aucun (oui de l'humain)
```

Les `<…>` se remplacent par les vraies commandes du projet **avant de commencer
l'étape** : une fois l'étape commencée, son contrôle ne se change plus (la garde des
contournements refuse). Un contrôle qui ne prouve rien (`true`, un simple `echo`)
est refusé à l'écriture.

## Les règles

- **Lecture seule par défaut.** Écrire dans une base de production, vider ou
  recharger une table partagée : sur le oui de l'humain seulement, en le citant.
- **Les valeurs sont des données.** Elles ne vont ni dans la mémoire, ni dans un
  compte rendu, ni dans un commit : on compare par écart (une colonne de différence
  qui doit valoir zéro) et on rapporte « écart nul » ou « écart sur N lignes ».
- **Un contrôle échoue quand la sortie n'est pas atteinte.** Un script de
  rapprochement qui affiche l'écart et sort en 0 ne prouve rien : il sort en non nul.
- Les accès (bases, comptes, secrets) se lisent dans les faits du projet ; aucun
  secret n'est écrit, ni en clair ni dans un essai.

## Les étapes

### 1. Contrat ⏸
La source, la cible, le grain (une ligne = quoi), les clés, les colonnes
obligatoires, la fraîcheur attendue, l'ordre de grandeur des volumes, ce qu'on fait
d'une ligne rejetée. Une question à la fois ; ne jamais inventer une règle métier :
proposer deux ou trois lectures et laisser l'humain choisir.
**Sortie :** le contrat écrit dans le projet, validé par l'humain.

### 2. Inventaire
Le schéma réel de la source, ses clés (unicité prouvée par une requête), ses vides,
ses volumes par jour ; la cible si elle existe. Découvrir avant de demander.
**Sortie :** le relevé dans le journal ; ce qui contredit le contrat remonte à
l'humain avant l'étape 3.

### 3. Extraction
Une extraction bornée (un jour, une partition), rejouable, qui ne lit que ce que le
contrat demande. L'essai d'abord, sur un échantillon réel en lecture seule.
**Sortie :** l'essai vert.

### 4. Transformation
Chaque règle du contrat devient un essai : clé unique, colonnes obligatoires pleines,
types, cas limites (vide, doublon, date hors bornes, caractère inattendu).
**Sortie :** les essais des règles verts.

### 5. Chargement
Le chargement d'un jour, puis le rapprochement : nombre de lignes, totaux des
colonnes de montant, clés présentes des deux côtés.
**Sortie :** écart nul, prouvé par le script de rapprochement.

### 6. Reprise
Rejouer un jour ne double rien (idempotence) ; un jour manquant ou en retard se voit
(une alerte, une ligne de contrôle). Ce qui se passe en cas d'échec à mi-chemin.
**Sortie :** l'essai de rejeu vert.

### 7. Contre-expertise
Une relecture à contexte neuf (un relecteur qui n'a pas écrit le flux) sur le code,
les essais et le contrat : `harnais relis --base <la branche de départ>`, lancé par
`harnais parcours controle`, écrit la preuve si le juge confirme. Le contrat se
relit avec le diff s'il est versionné. Ses retours sont traités ou refusés avec
leur raison ; un CONTREDIT se corrige, puis se relit.
**Sortie :** la relecture confirmée, ses retours notés.

### 8. Remise ⏸
Le compte rendu : ce qui est livré, le tableau bon / mauvais / pas mesuré avec ses
preuves, ce qui n'est pas testé, les hypothèses. La mise en production attend le
oui de l'humain.
**Sortie :** le oui de l'humain ; `harnais parcours range --go` sort le parcours fini.
