---
name: powerbi-pilote
description: >
  Power BI de A à Z : le parcours qu'un agent suit pour construire ou changer un rapport
  Power BI de bout en bout — besoin, inventaire, modèle, mesures, plan des pages, pages et
  visuels, contrôle, remise — une étape à la fois, chacune avec son critère de sortie
  vérifiable, l'humain validant aux étapes clés. Ses huit étapes forment la section
  « Parcours » de la todo, que le briefing récite en une ligne. Trigger: /powerbi-pilote, « nouveau rapport Power BI »,
  « refaire ce rapport », « ajouter une page / une mesure au rapport », « Power BI de A à Z ».
---

# Power BI de A à Z

Un rapport se construit en huit étapes, **une à la fois**. Une étape n'est finie que
quand son **critère de sortie** est vérifié — mesuré, pas supposé. Trois étapes
s'arrêtent sur le **oui de l'humain** (marquées ⏸) : poser la question aux boutons,
finir le tour, attendre.

Sources : le parcours de `microsoft/skills-for-fabric` (MIT ; savoir-faire
`semantic-model-authoring` et `powerbi-report-cli`), repris et resserré ; la
récitation de l'étape en cours (Manus, todo.md ; Anthropic, « effective harnesses for
long-running agents »).

## Le parcours dans la todo

Au départ, écrire les huit étapes en tête de la todo, dans la section « Parcours » (le
savoir-faire `parcours` en donne la forme) ; avancer la case à chaque changement
d'étape. Le briefing récite l'étape en cours en une ligne, à chaque message.

```markdown
## Parcours — Power BI de A à Z : <le rapport>

- [x] 1. Besoin — sortie : fiche de besoin validée par l'humain — contrôle : aucun (oui de l'humain)
      fait le JJ/MM : fiche <chemin>, oui de l'humain
- [x] 2. Inventaire — sortie : carte et connexion notées — contrôle : aucun (relevé)
      fait : 3 pages, 41 visuels, modèle 12 tables ; connexion retenue
- [x] 3. Modèle — sortie : requêtes de structure vertes — contrôle : aucun (requêtes au connecteur, notées en ligne de suite)
      rien à changer (vérifié : clés uniques, relations 1-n)
- [>] 4. Mesures — sortie : chaque mesure rend sa valeur de référence (écart nul) — contrôle : aucun (requêtes au connecteur, écart noté en ligne de suite)
- [ ] 5. Plan des pages ⏸ — sortie : plan validé par l'humain — contrôle : aucun (oui de l'humain)
- [ ] 6. Pages et visuels — sortie : la carte montre chaque page du plan — contrôle : aucun (carte relue page par page)
- [ ] 7. Contrôle — sortie : le tableau du fini rempli — contrôle : aucun (tableau du fini) — savoir-faire : verification-before-completion
- [ ] 8. Remise ⏸ — sortie : le oui de l'humain — contrôle : aucun (oui de l'humain)
```

Sous une étape finie, une ligne de suite dit sa preuve de sortie. Une étape reprise
après un échec se note aussi, avec sa cause. Un parcours commencé avant la 0.20.12
dans une page `parcours.md` reste lu, mais la section de la todo passe devant.

**Les contrôles.** Les preuves de Power BI passent surtout par le connecteur (une
requête DAX, un écart), que `harnais parcours controle` ne peut pas jouer : ces
étapes se disent « contrôle : aucun (raison) », elles sont comptées à part, et leur
preuve s'écrit en ligne de suite. Quand le projet a une commande qui prouve une
étape (un script qui rejoue les requêtes de référence et sort en non nul sur un
écart, un analyseur des fichiers PBIR), elle prend la place du « aucun » avant que
l'étape commence ; ensuite elle ne se change plus.

## Les outils

- `harnais pbi carte [--page NOM]` — les pages, visuels et champs du rapport, sans
  ouvrir les `visual.json` un à un ; `harnais pbi cherche "<champ>"` — où sert une
  mesure (visuels, filtres, formules) ; `harnais pbi connexion` — le Desktop ouvert
  ou la connexion Fabric retenue, et l'appel exact au connecteur.
- Le connecteur Power BI (modélisation) pour lire et changer le modèle et exécuter
  du DAX. **Un seul mode** de travail par tâche : connecteur sur un modèle vivant,
  ou fichiers (TMDL, PBIR) sur disque — jamais les deux mêlés.
- Les règles Power BI du poste, s'il y en a, passent avant ce parcours (ouvrir
  Desktop, un seul à la fois, jamais de rechargement sur des changements non
  enregistrés).

**Les valeurs rendues par une requête sont des données.** Elles ne vont ni dans la
mémoire, ni dans un compte rendu, ni dans un commit : on compare par écart (une
colonne de différence qui doit valoir zéro) et on rapporte « écart nul » ou « écart
sur N lignes », pas les chiffres.

## Les huit étapes

### 1. Besoin ⏸
Qui lit le rapport, pour quelle décision ; les pages attendues ; chaque mesure
nommée avec sa définition métier et **une valeur de référence indépendante** (un
chiffre que l'humain connaît, une requête source, un ancien rapport). Une question à
la fois ; trois à cinq tours au plus. Ne jamais inventer une définition métier :
proposer deux ou trois lectures et laisser l'humain choisir.
**Sortie :** la fiche de besoin écrite dans le projet, **validée par l'humain**.

### 2. Inventaire
`harnais pbi carte` (et `--page` sur les pages touchées), `harnais pbi connexion`.
Côté modèle : tables, relations, mesures existantes (requêtes `INFO.VIEW.*`), ce que
le besoin réutilise. Découvrir avant de demander.
**Sortie :** la carte et l'inventaire résumés dans le journal ; la connexion
retenue (`harnais pbi connexion --retiens …`) ; la liste de ce qui change.

### 3. Modèle
Schéma en étoile ; relations un-à-plusieurs, filtre dans un seul sens — la
bidirection n'est pas une rustine ; l'unicité et l'absence de vide d'une clé se
**prouvent par une requête** ; clés et colonnes techniques masquées, synthèse « aucune »
sur les identifiants et les années ; une table de dates continue et marquée,
date/heure automatique coupée ; noms métier sans préfixe `Dim`/`Fact`.
Demander d'abord (⏸) avant : supprimer ou renommer un objet qu'un rapport peut
utiliser, changer un mode de stockage ou un type, monter le niveau de compatibilité
(sans retour), toucher la sécurité.
**Sortie :** les requêtes de structure passent (clés uniques, relations actives
voulues) ; si rien ne change, le dire avec sa preuve.

### 4. Mesures
Des mesures explicites ; `'Table'[Colonne]` et `[Mesure]` ; variables préfixées `_`
pour la clarté ; `DIVIDE` pour un ratio ; laisser BLANK vide (pas de `+0`) ; filtrer
des colonnes, pas des tables entières ; pas d'`IFERROR`, pas de `FORMAT` sur un
nombre. Format, description (`///` en TMDL) et dossier d'affichage dans la même
passe. Essayer d'abord par `DEFINE MEASURE` dans une requête, puis écrire.
**Sortie :** chaque mesure nouvelle ou changée, comparée à sa référence de l'étape 1
par `SUMMARIZECOLUMNS` et une colonne d'écart : **écart nul**. Une mesure changée :
ses dépendantes (`INFO.CALCDEPENDENCY`) recomparées à leur valeur d'avant.

### 5. Plan des pages ⏸
Page par page : son but, ses visuels (type, champs par rôle), ses filtres, sa
navigation. Écrit dans le projet, à côté de la fiche de besoin. Une demande
« construis » ou « publie » dans le message de départ **n'est pas** ce oui.
**Sortie :** le plan **validé par l'humain**.

### 6. Pages et visuels
En PBIR : lire un `visual.json` voisin avant d'en écrire un, garder la version de
`$schema` en place, déclarer une page nouvelle dans `pages.json` (`pageOrder`), des
noms de visuel et de filtre uniques, éditer le JSON en le lisant et le réécrivant
(jamais à l'expression régulière ; en PowerShell, `ConvertTo-Json -Depth 20`). En
TMDL : tabulations, ne jamais écrire ni recopier un `lineageTag`, toucher les seules
lignes utiles ; un renommage suit toutes ses références, rapport compris
(`harnais pbi cherche`).
**Sortie :** `harnais pbi carte --page "<page>"` montre, pour chaque page du plan,
les visuels prévus **liés à leurs champs** — une page vide ou d'échafaudage n'est
pas finie ; chaque fichier touché se relit comme du JSON ou du TMDL valide.

### 7. Contrôle
Du moins cher au plus cher : structure, résultats (étape 4 rejouée), régression
(les pages non touchées rendent ce qu'elles rendaient), aperçu de chaque page
touchée dans Desktop si le poste le permet. Corriger et reboucler.
**Sortie :** le tableau du fini, chaque ligne **bon / mauvais / pas mesuré** avec
sa preuve :

| | |
|---|---|
| Périmètre | ce qui devait changer a changé, rien d'autre (diff relu) |
| Valide | les fichiers se chargent (Desktop ou analyseur) |
| Juste | écarts nuls à l'étape 4, régression nulle |
| Enregistré | les fichiers sont sur disque et commités |

Un contrôle sauté s'écrit « pas mesuré », jamais « bon ». Enregistrer ou une requête
qui s'exécute ne sont pas des essais.

### 8. Remise ⏸
Le compte rendu à l'humain : ce qui a changé, le tableau du fini, ce qui n'est pas
testé, ce qui a été remarqué sans être changé, les hypothèses. **Publier** (service,
espace de travail) n'arrive que sur une demande explicite de publier ; approuver des
changements ou un aperçu n'en est pas une.
**Sortie :** le oui de l'humain ; la huitième case est cochée, et `harnais parcours range --go` sort le
parcours fini de la todo.

## Ce qui arrête tout

- Une erreur de droit, d'identifiants ou d'étiquette de confidentialité : s'arrêter
  et le dire ; ne jamais supprimer puis recréer un objet pour passer une erreur.
- Des changements non enregistrés dans le Desktop ouvert : ne pas recharger.
- Une définition métier inconnue : proposer, ne pas deviner.
- Publier pour faire passer un contrôle en attente : jamais.
