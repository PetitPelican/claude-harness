---
name: fonctionnalite
description: >
  Une fonctionnalité d'application ou de site de A à Z : le parcours qu'un agent suit
  pour ajouter ou changer un comportement — besoin, repérage, essai rouge, code, vu en
  vrai, contre-expertise, remise — une étape à la fois, chacune avec son critère de
  sortie, son contrôle et son savoir-faire. Ses étapes forment la section « Parcours »
  de la todo. Trigger: /fonctionnalite, « ajoute un bouton / une page / un écran »,
  « nouvelle fonctionnalité », « change ce comportement », « corrige ce défaut ».
---

# Une fonctionnalité de A à Z

Sept étapes, **une à la fois**. Une étape n'est finie que quand son **contrôle**
passe : `harnais parcours controle` le joue et écrit la preuve. Deux étapes
s'arrêtent sur le **oui de l'humain** (⏸).

## Le parcours dans la todo

```markdown
## Parcours — <la fonctionnalité>

- [ ] 1. Besoin ⏸ — sortie : critères d'acceptation dans les mots de l'humain, validés — contrôle : aucun (oui de l'humain)
- [ ] 2. Repérage — sortie : les fichiers à changer nommés ; la suite d'essais verte au départ — contrôle : `<la suite d'essais du projet>`
- [ ] 3. Essai rouge — sortie : un essai par critère, qui échoue pour la bonne raison — contrôle : aucun (l'échec attendu, noté en ligne de suite) — savoir-faire : test-driven-development
- [ ] 4. Code — sortie : les essais neufs verts, la suite entière verte, le typage vert — contrôle : `<la suite d'essais> && <le typage>` — savoir-faire : test-driven-development
- [ ] 5. Vu en vrai — sortie : chaque critère constaté dans l'application lancée, comme l'humain l'utilisera — contrôle : `<l'essai de bout en bout>` — savoir-faire : verification-before-completion
- [ ] 6. Contre-expertise — sortie : relecture à contexte neuf confirmée, retours traités — contrôle : `harnais relis --base <la branche de départ>` — savoir-faire : code-review-and-quality
- [ ] 7. Remise ⏸ — sortie : le oui de l'humain — contrôle : aucun (oui de l'humain)
```

Un défaut se corrige par le même parcours, l'étape 3 reproduisant le défaut
(savoir-faire : systematic-debugging pour en trouver la cause avant de coder). Une
petite correction tient en trois étapes : essai rouge, code, remise.

Les `<…>` se remplacent par les vraies commandes du projet avant de commencer
l'étape ; une fois commencée, son contrôle ne se change plus.

## Les règles

- **Le critère vient de l'humain**, pas du plan qu'on s'est écrit : le relire à
  l'étape 5, mot pour mot.
- **On n'affaiblit pas un essai pour le faire passer** : la garde des contournements
  le refuse. Un essai faux se corrige en le disant à l'humain.
- **« Vu en vrai » n'est pas « les essais passent ».** Lancer l'application, faire le
  geste, regarder le résultat ; un serveur lancé pour l'occasion est éteint ensuite.
- Pousser, publier, installer : sur le oui de l'humain.

## Les étapes

### 1. Besoin ⏸
Ce que l'humain veut voir changer, en deux à cinq critères observables (« quand je
clique sur…, je vois… »). Une question à la fois.
**Sortie :** les critères écrits dans la todo ou le projet, validés.

### 2. Repérage
Où le comportement vit dans le code ; les essais qui le couvrent déjà ; les
conventions du projet (nommage, structure, bibliothèques déjà là).
**Sortie :** la liste des fichiers à changer ; la suite verte avant de toucher à quoi
que ce soit — sinon, le dire d'abord.

### 3. Essai rouge
Un essai par critère, qui échoue, et pour la raison attendue (pas une faute de
frappe, pas un import manquant).
**Sortie :** les essais écrits, leur échec noté en une ligne de suite.

### 4. Code
Le moins de code qui fait passer les essais, dans le style du projet ; puis la
suite entière et le typage.
**Sortie :** tout vert.

### 5. Vu en vrai
L'application lancée, chaque critère rejoué comme l'humain le fera ; une capture ou
une trace gardée. Ce qui ne peut pas être vu ici se dit « pas mesuré ». Sans essai de
bout en bout dans le projet, l'étape s'écrit « — contrôle : aucun (constat à
l'écran) », avant de la commencer.
**Sortie :** chaque critère constaté, ou dit « pas mesuré » avec sa raison.

### 6. Contre-expertise
Une relecture à contexte neuf du changement entier : `harnais relis --base <la
branche de départ>` fait juger le diff et la section du parcours par un relecteur
qui n'a rien vu de la conversation, sur des critères livrés avec le paquet. Lancé
par `harnais parcours controle`, il écrit la preuve si le juge confirme. Ses retours
sont traités ou refusés avec leur raison ; un CONTREDIT se corrige, puis se relit.
Un diff trop long se relit par morceaux (`-- <dossier>`).
**Sortie :** la relecture confirmée, ses retours notés.

### 7. Remise ⏸
Le compte rendu : ce qui a changé, le tableau bon / mauvais / pas mesuré avec ses
preuves, ce qui n'est pas testé, ce qui a été vu sans être changé.
**Sortie :** le oui de l'humain ; `harnais parcours range --go` sort le parcours fini.
