# Le harnais — comment ça marche

> Pour quelqu'un qui n'a jamais vu ni « boucle agentique » ni « harnais ».
> Tout ce qui est chiffré ici a été mesuré ; ce qui ne l'a pas été est nommé.

---

## 1. Le problème, avant la solution

Un agent de code, c'est un modèle de langage à qui on donne un dossier, des
outils (lire, écrire, exécuter) et un but. Il travaille seul, parfois des
heures.

Trois choses tournent mal, toujours les mêmes :

| | ce qui se passe |
|---|---|
| **Il oublie** | chaque session repart de zéro. Ce qu'il a appris hier n'existe plus. |
| **Il affirme** | il annonce « c'est fait, tout marche » sans avoir vérifié — et personne ne le reprend. |
| **Il garde ses questions** | il bute sur une décision qui appartient à l'humain, et l'enterre dans un paragraphe que personne ne lit. |

La réponse habituelle est de **le lui demander** : « pense à vérifier », « pense
à noter ». Ça ne tient pas. Une consigne dans un prompt part **50 à 80 % du
temps** — le modèle décide s'il s'en souvient.

**Le harnais est la réponse inverse : ne rien demander au modèle, et brancher
des déclencheurs que la machine exécute, qu'il le veuille ou non.**

---

## 2. L'idée en une image

```mermaid
flowchart LR
    H([Humain]) -->|le quoi, le pourquoi| A
    A[Agent] -->|le comment| T[Travail]
    T --> G{{Gardes de fin de tour}}
    G -->|ça passe| H
    G -->|ça bloque| A
    A -.lit.-> M[(Mémoire)]
    T -.écrit.-> M
    G -.pèse.-> M
```

Trois boucles imbriquées :

1. **La boucle courte** — l'agent travaille, les gardes l'arrêtent s'il s'apprête
   à rendre la main dans un mauvais état. Il repart, corrige, revient.
2. **La boucle de mémoire** — ce qu'il lit est noté ; ce qu'il apprend est écrit ;
   ce qui n'a jamais servi s'endort.
3. **La boucle humaine** — ce qui demande une décision remonte, en question
   fermée, posée dans le message de fin de tour et gardée dans le todo de
   l'agent — le seul endroit où elle vit (plus de Rappels depuis le 08/10/2026).

---

## 3. Ce qu'on installe

Un **paquet** (un *plugin*). Ce n'est ni un service, ni une bibliothèque, ni un
serveur d'outils que le modèle appellerait s'il y pense. C'est un dossier avec
cinq choses :

```
harnais/
├── .claude-plugin/plugin.json     le nom et le NUMÉRO DE VERSION
├── hooks/hooks.json               « à tel moment, lance telle chose »
├── bin/harnais                    le lanceur (sh) : trouve Python, lance le programme
├── py/                            le programme : du Python, bibliothèque standard seule
└── skills/                        les procédures que l'agent peut suivre
```

**Il faut un vrai Python (3.9 au moins) sur le poste.** Depuis le 12/10/2026 le
programme n'est plus un binaire compilé : c'est `py/*.py`, lu à chaque lancement
(voir §11 pour le pourquoi et le prix). Le lanceur le cherche lui-même, et s'il
n'en trouve pas il le dit — il ne laisse pas les gardes disparaître en silence.

### Les deux commandes

```bash
claude plugin marketplace add <organisation>/<dépôt> --scope project
claude plugin install harnais@atelier --scope project
```

`--scope project` compte : l'installation ne touche **que ce projet**. Les autres
agents de la machine ne bougent pas. C'est ce qui permet d'essayer sans risque.

**La seconde commande se lance dans CHAQUE dossier d'où un agent démarre** — la
racine du projet s'il est seul, chaque `agents/<nom>/` s'ils sont plusieurs.
Mesuré le 11/09/2026 sous Claude Code 2.1.268 : un dossier qui **déclare** le
paquet sans y être **inscrit** ne le charge pas, et rien ne le dit. Déclarer,
c'est une ligne dans les réglages ; inscrire, c'est cette commande. Il faut les
deux.

Puis la mémoire du projet, en un geste :

```bash
harnais adopte          # dit ce qu'il poserait, n'écrit rien
harnais adopte --go     # pose brain/fact/, brain/mind/, et déclare le paquet
```

Purement additif : un fichier qui existe est laissé tel quel. Et pour savoir, à
tout moment, ce qui tourne vraiment : `harnais equipe-vue` lit chaque projet de
l'atelier et dit, pour chaque agent, si le paquet est déclaré, inscrit, et
**servi** — et en quelle version.

### Ce qui se passe exactement

```mermaid
sequenceDiagram
    participant U as Vous
    participant CC as L'outil (Claude Code)
    participant D as Le dépôt
    participant P as Le poste

    U->>CC: marketplace add
    CC->>D: lit le catalogue
    U->>CC: install harnais@atelier
    CC->>D: télécharge la version annoncée
    CC->>P: dépose dans plugins/cache/<catalogue>/<paquet>/<version>/
    CC->>P: crée plugins/data/<paquet>-<catalogue>/  (l'état, qui SURVIT aux mises à jour)
    CC->>P: écrit .claude/settings.json du projet (2 lignes)
    Note over U,P: redémarrer la session — un paquet se charge au DÉMARRAGE, jamais à chaud
```

Deux dossiers, et la distinction est la plus importante du système :

- **le cache** contient le **code**. Il est remplacé à chaque mise à jour.
- **les données** contiennent l'**expérience** — ce qui est déjà parti vers
  l'humain, ce qui a été relu, ce qui a servi. **Une mise à jour ne l'emporte
  pas.**

> **Le piège numéro un, mesuré :** le cache est épinglé par le **numéro de
> version**, jamais par le contenu. Publier une correction sans monter le numéro
> laisse la machine sur l'ancien code — et l'outil répond « déjà à jour », sur le
> ton du succès. **Monter la version fait partie de la correction.**

---

## 4. Les huit déclencheurs

Un « hook » est un point du cycle de vie où l'outil exécute une commande. Le
paquet en déclare huit. Chacun reçoit un peu de JSON sur son entrée, et **son
code de sortie décide**. Tous passent par le même lanceur : `sh
${CLAUDE_PLUGIN_ROOT}/bin/harnais <sous-commande>`.

```mermaid
flowchart TD
    S([Démarrage de session]) --> B1[briefing]
    B1 --> Q([L'humain écrit un message])
    Q --> B2[briefing]
    B2 --> W{L'agent travaille}
    W -->|va lancer une commande| MG[garde-commande]
    MG -->|autorise| EX[la commande s'exécute]
    MG -->|refuse| W
    EX --> J[journal]
    EX --> U1[compteur d'usage]
    W -->|va lire un fichier| U2[compteur d'usage]
    W --> F([Fin de tour]) --> AT[attente : 20 gardes]
    AT -->|tout va bien| H([La main revient à l'humain])
    AT -->|il manque quelque chose| W
```

| Moment | Ce qui part | Ce qu'il fait |
|---|---|---|
| démarrage de session | `briefing` | sert l'état du projet : où on en est, ce qui attend une décision |
| chaque message | `briefing` | idem, mais muet en régime établi — il ne se répète pas |
| avant une commande shell | `garde-commande` | peut **refuser** la commande (mémoire, Production, coffre, consignes) ou demander le clic de l'humain (envoi) |
| après une commande shell | `journal` | note ce qui a été enregistré |
| après une commande shell | `compteur d'usage` | note qu'une note de mémoire a été lue |
| après une lecture de fichier | `compteur d'usage` | idem, par l'autre porte ; et une fiche de faits périmée ouverte se dit, une fois par session |
| refus du mode auto | `refus-auto` | note le refus ; la fin de tour le rappelle (voir B17) |
| fin de tour | `attente` | les vingt gardes |

**Une seule garde par commande shell (0.19.22).** Jusqu'à 0.19.21, chaque commande
Bash lançait cinq hooks — `mind-guard`, `production`, `coffre`, `consignes`, `envoi` —,
donc cinq Python. Sur une machine chargée, les cinq dépassaient leur délai ensemble,
et Claude Code laissait la commande passer sans contrôle. `garde-commande` lance
Python une fois et appelle les cinq dans cet ordre (PowerShell : `production` puis
`envoi`) ; la première qui décide l'emporte, avec la sortie exacte qu'elle aurait
rendue seule. Une garde qui plante ne fait pas taire les suivantes. Les gardes
séparées restent appelables (`harnais coffre`, …), pour les tests et le banc ; sur
Read, Grep et l'édition, le coffre et le verrou des consignes gardent leur hook.

Le délai : **30 s** pour Claude Code. Au-delà, Claude Code ne bloque rien — un avis,
et la commande passe : aucun réglage du hook ne change ça. D'où une montre interne :
une fois Python démarré, si le jugement n'a pas rendu en **20 s**, la garde refuse
elle-même et dit pourquoi. Il reste 10 s pour démarrer `sh` et Python ; seul un
démarrage plus lent que 30 s laisse encore passer une commande sans contrôle.

**Le code de sortie est tout le pouvoir du dispositif :**

| code | effet |
|---|---|
| `0` | ça passe |
| `2` | **bloqué** — le message écrit revient à l'agent, qui doit traiter |

C'est la différence entre une consigne et une garde. Une consigne suggère ; une
garde **rend la main impossible** tant que le défaut est là.

> **Règle absolue du harnais : on sort en 0 par défaut.** Un harnais qui empêche
> de travailler est un harnais qu'on finit par désarmer. Les seuls blocages sont
> volontaires et nommés — jamais une panne.

---

## 5. Les vingt gardes de fin de tour

C'est le cœur. Au moment où l'agent s'apprête à rendre la main, dix-sept questions
sont posées à l'état du projet. Chacune peut le renvoyer travailler. (Les numéros
sautent : B2 et B3 ont été retirées avec les Rappels, B4 n'en garde que la moitié
`!cible`.)

| | Ce qu'elle refuse |
|---|---|
| **B1** | du code a bougé et le fichier de tâches n'a pas suivi |
| **B4** | une demande faite dans la conversation (`!cible`) n'a pas été prise en compte |
| **B5** | un chantier partagé fini sans une ligne au carnet d'équipe |
| **B6** | un fichier de faits touché sans l'autorisation explicite du commanditaire (levée pour un agent expert : noter les faits est son travail) |
| **B7** | un constat posé sans de quoi le **rejouer** plus tard |
| **B8** | une question mal formée : pas fermée, sans dire ce que chaque réponse déclenche ; ou une question pour l'humain sans `motif →` pris dans une liste fermée (irréversible, production, argent, données, hors du poste, cap, périmètre) — sans motif, l'agent décide seul |
| **B9** | une vérification qui est **tombée** et qu'on s'apprêtait à ignorer |
| **B10** | une liste de contrôle des rechutes non rejouée avant d'affirmer |
| **B11** | de l'acharnement : trois fois la même approche sans changer de méthode |
| **B12** | un relecteur indépendant a **contredit** une affirmation qui part vers l'humain |
| **B13** | une question **nouvelle** pour l'humain est rangée dans la liste sans être posée dans le message de fin de tour |
| **B14** | sur un projet réglé sur Notion (`HARNAIS_CANAL=notion`) : une question pour l'humain sans le lien de sa ligne dans la base Décisions |
| **B15** | sur une mémoire partagée (`HARNAIS_SYNCHRO=git`) : le travail de l'autre poste n'a pas pu être intégré — le même passage modifié des deux côtés. Rien n'est écrasé ni envoyé ; l'agent le pose à son humain |
| **B16** | sur un agent **expert** (`HARNAIS_PROFIL=expert`) : son **registre local** — ce qui identifie quelqu'un — est suivi par le dépôt, donc partirait avec lui. C'est git qui le dit, aucun modèle n'est appelé (§6 bis) |
| **B17** | le message final demande à l'humain de **taper une commande** (une ligne ou un bloc qui commence par `!`) — il n'a pas de terminal, il travaille depuis l'app à distance ; ou le mode auto a refusé un geste pendant le tour et le message ne demande pas de passer au **mode edit**. Une seule fois, sans boucle |
| **B18** | le message final **annonce** une décision attendue de l'humain (« ta réponse est attendue », « attend ta validation », « points à lui poser ») sans la poser — ni aux boutons de l'app, ni en clair avec ses voies numérotées. Une seule fois, sans boucle |
| **B19** | le message final **pose une question en clair** (une question suivie de ses voies numérotées, ou « 1 oui / 2 non » sur sa ligne) sans l'avoir posée aux boutons de l'app (AskUserQuestion) dans le tour — en session interactive seulement : relancée sans personne (`sdk-cli`) ou d'origine inconnue, le clair reste permis. Une seule fois, sans boucle |
| **B20** | du code a bougé (modifié, ou commité pendant la session) alors que la todo n'a **pas d'étape de parcours en cours** — pas de parcours, ou un parcours fini. Le message dit comment écrire le chantier ; une fois par session (§11 ter, le parcours) |
| **B21** | des **faits proposés** par cet agent attendent, le chantier est clos (pas d'étape ouverte) et c'est l'humain qui a ouvert le tour, jamais un pair : une question groupée aux boutons, quatre faits au plus — garder, corriger, rejeter —, puis `harnais faits tranche`. Une fois par session et par lot de faits (§6 bis, les faits proposés) |
| **B22** | le **chantier se clôt** — toutes ses étapes cochées, ou sa section rangée ou remplacée — alors que l'**état** n'a pas bougé depuis le dernier tour où il était ouvert : « on ne ferme pas un chantier sans le dire ». Au-delà de 40 lignes, le message montre `harnais etat range`. Une fois par session, tant que l'état n'a pas bougé ; un chantier déjà clos au premier passage est amnistié (§6 ter, l'état court) |

### La garde B7, pour comprendre l'esprit

Une **tâche** (« construire X ») reste vraie jusqu'à ce qu'on la fasse. Un
**constat** (« X manque ») peut cesser d'être vrai **tout seul**, sans que
personne y touche. Et un constat bien mesuré n'est pas plus durable qu'un
constat bâclé : seulement plus crédible, donc **plus dangereux quand il périme**.

La garde exige donc, sous chaque constat, de quoi le rejouer :

```
- [ ] !haut @user ?constat  **J'ouvre une page de contact ? oui / non**
      oui → tes clients peuvent t'écrire ; 1 h de travail, en ligne demain.
      non → ils n'ont que le téléphone ; on ferme le sujet.
      ↻ service :: curl -s -o /dev/null -w '%{http_code}' https://x/contact :: ^404$
```

La dernière ligne est rejouée **au moment où la question part vers l'humain**,
et elle a trois issues : **TIENT** · **TOMBÉ** (la question disparaît de sa
liste) · **MUET** (la vérification n'a pas abouti). *Un contrôle qui échoue ne se
lit jamais comme un constat confirmé.*

---

## 6. La mémoire — quatre maisons, et ce que chacune refuse

L'erreur classique est un seul dossier « notes » où tout s'entasse. Le même fait
finit à deux endroits, dans deux versions, et plus personne ne sait laquelle est
vraie. D'où quatre maisons, **et chacune déclare ce qui appartient au voisin**.

| dossier | nature | plafond |
|---|---|---|
| `brain/fact/` | les faits du projet, vrais pour tous ses agents | la base à la naissance ; puis `stack`, `rules`, `architecture`, `workflow` (et `roles` en équipe), chacune née avec son premier fait ; un expert : un socle et des fiches libres (§6 bis) |
| `brain/mind/` | l'état d'**un** agent : où il en est, ce qui l'attend | 2 fichiers |
| `docs/` | les traces datées : décisions, journaux | aucun |
| mémoire auto | les **leçons de méthode**, valables hors de ce projet | aucun |

- **`brain/fact/` refuse** ce qui est daté, ce qu'un seul agent tient, et toute
  leçon de méthode.
- **`brain/mind/` refuse** ce qu'un coéquipier doit savoir, et l'historique.
- **`docs/` refuse** ce qui est vrai **maintenant** — un état rangé dans les
  traces se périme sans que personne le voie.
- **La mémoire auto refuse** tout ce qui est propre à un projet. *Test : cette
  phrase resterait-elle utile sur un projet que je n'ai jamais ouvert ?*

**Et si rien ne va, c'est le rangement qui a un trou, pas la phrase.** On la pose
dans `docs/` en le disant, et on le signale.

**L'organisation d'avant se lit toujours.** Avant `brain/`, les faits vivaient
dans `.fact/` et l'état dans `.mind/`, à la racine — ou déportés ensemble dans
un dossier `memoire/`. Le harnais les sert à l'identique, et `harnais
mise-a-niveau` les passe en `brain/` le jour où on le décide — le dossier entier
avec son historique, les droits des agents réécrits vers les nouvelles adresses,
les faits manquants posés ; ce qu'il ne sait pas ranger, il le nomme. Une seule forme
qu'il refuse : **les deux à la fois**, ce qu'une migration interrompue laisse
derrière elle. Servir l'une des deux, ce serait choisir en silence laquelle
fait foi — il ne sert donc aucune mémoire, et le dit.

### Hors mémoire : `assets/`, l'espace des livrables

Ce qu'un agent *produit* — plans, analyses, requêtes, scripts livrés — n'est ni
un fait, ni un état, ni une trace : c'est un **livrable**. Il vit dans `assets/`
(mono-agent) ou `assets/<nom>/` (un dossier par agent), à la racine du projet,
séparé de `docs/` (l'archive) et du code (ce qu'on livre). Le harnais n'y lit
rien ; il sait une seule chose : y modifier un fichier **n'est pas modifier du
code**, donc la garde « du code a bougé sans `todo.md` » ne s'y déclenche pas —
un script SQL livré n'oblige pas à mettre l'état à jour. Seul le dossier de la
racine compte : `src/assets/` d'un site reste du code. Idée née dans le harnais
Copilot (là : `outputs/`) ; le nom `assets/` est celui du commanditaire (12/10/2026).

### Chaque note dit COMMENT elle a été établie

Sur sa première ligne, un mot et un seul :

> **mesuré** · 09/09/2026 — `grep -rc` sur les 34 lignes vivantes de l'atelier

**mesuré** (une commande a rendu ce résultat) · **observé** (vu, sans
instrument) · **lu** (lu dans un document — niveau des experts, depuis le
12/10/2026 ; il part du même poids qu'observé) · **supposé** (déduit, jamais
vérifié) · **dit** (le commanditaire
l'a dit — ça ne se re-mesure pas, ça se re-demande).

**Le troisième champ est le vrai.** Un niveau sans ce qui l'établit est un mot ;
avec, c'est une adresse où retourner voir.

---

## 6 bis. Deux profils d'agent : développeur et expert

Décidé par le commanditaire le 12/10/2026 (« les faits sont différents »). Un développeur
tient les faits d'un projet de code. Un agent qui ne code pas — un juriste, un comptable —
tient le dossier d'un **métier**, et ce dossier n'a pas la forme d'un projet.

| | développeur (le défaut) | expert |
|---|---|---|
| **qui** | QA, OPS, PO, Harness | juriste, comptable, CTO |
| **comment** | rien à déclarer | `HARNAIS_PROFIL=expert` dans les réglages de l'agent, comme `HARNAIS_CANAL` et `HARNAIS_SYNCHRO` |
| **faits** | `base`, `stack`, `rules`, `architecture` (+ `roles` en équipe) | un **socle** : la nature (`base.md`), les sources (`sources.md` : ce qui fait foi, d'où vient le savoir ; `stack.md` en tient lieu chez qui l'a), les règles (`rules.md`) — puis des **fiches libres** au nom du métier (juridique : `societe.md`), sans plafond |
| **commun aux deux** | `workflow.md` — comment procéder : les gestes qu'on ne redécouvre pas | idem |
| **écrire les faits** | à la demande de l'humain : ` # fact-ok` au commit ; un nom nouveau demande ` # fact-neuf` | c'est son travail : la garde de commit et la garde B6 sont levées, et le plafond des noms aussi |
| **fin de tour** | toutes les gardes sauf B16 | toutes, B16 comprise — sauf B6, levée |

**`workflow.md` est le cinquième fichier des faits, pour tous** (12/10/2026) : la
garde de commit l'accepte sans ` # fact-neuf`.

**Une fiche naît avec son premier fait (lot 3.1, plan approuvé le 20/12/2026).**
L'adoption ne pose plus que la base ; en équipe, les rôles, et les règles
seulement quand un OPS ferme la Production — un vrai fait, pas un gabarit. Les
fiches posées en gabarit « À REMPLIR » (39 % du parc) ne disaient rien et
sonnaient « À RENSEIGNER » chaque matin, sans rien faire écrire. Le briefing
liste désormais la base, et chaque autre fiche dès qu'elle porte un fait ; une
fiche absente, vide ou faite des seules lignes d'un gabarit d'adoption n'a pas de
ligne. Une fiche à moitié remplie (un fait, une marque restée) est listée.

`harnais faits vides` relève les fiches jamais remplies du parc, à blanc ;
`--go --agents-arretes --projet P` les retire d'un seul projet. Un seul fait
écrit garde la fiche ; la base et une fiche à en-tête restent toujours.

**Les faits proposés (lot 3.2).** Un fait ne s'écrit plus au fil du travail : l'agent
le **propose** — `harnais faits propose --fiche stack.md --niveau mesuré --source
"<d'où il vient>" "<le fait>"` — et rien n'entre dans la fiche. À la clôture du
chantier, dans un tour ouvert par l'humain, la garde **B21** exige UNE question
groupée aux boutons, quatre faits au plus : garder, corriger, rejeter. L'agent
rapporte la réponse, citée telle quelle : `harnais faits tranche "<sa réponse>"
1=garder 2=rejeter 3=corriger:<texte>`. La citation est retrouvée dans la
transcription (un pair ou un sous-agent ne tranche pas) ; le paquet écrit alors
chaque fait gardé en section datée et sourcée — `> **mesuré** · JJ/MM/AAAA —
source : … ; validé par l'humain.`, la forme que la péremption lit — et une
fiche absente naît là, avec ce premier fait. Un fait rejeté n'est jamais
reproposé, par aucun agent du projet ; les numéros ne sont jamais réutilisés.
Le briefing dit combien attendent (`harnais faits candidats` les liste), la
mesure les compte. Le magasin vit dans `~/.claude/faits/`, un fichier par
dossier de faits, avec le journal des décisions et des mots de l'humain.

**L'état court (lot 3.5).** L'état dit où en est le projet, il est lu à chaque
message : il tient en **40 lignes**. Dans cette version le plafond est en
observation — la mesure le dit (« plafond 40 dépassé »), aucun commit n'est
refusé. `harnais etat range` montre les dernières sections qui partiraient, et
`--go` les archive, datées, dans `docs/etat-archive.md` : rien n'est effacé, et
une première section trop longue ne se coupe pas au milieu, elle se résume à la
main. L'état se met à jour **à la clôture d'un chantier** : la garde **B22**
renvoie quand un parcours se ferme sans que l'état ait bougé. Le briefing ne
dit plus « TIÈDE » ni « PÉRIMÉ » à chaque message — « maj il y a N j », sans
alarme ; un en-tête illisible, lui, reste dit.

**Les décisions archivées par année (lot 3.6).** `docs/decisions.md` ne fait
que grandir. `harnais decisions range` sépare les décisions actives de
l'archive : une entrée dont le titre est daté sans ambiguïté (`## AAAA-MM-JJ —`
ou `## JJ/MM/AAAA —`) et qui a plus de 90 jours part, telle quelle, dans
`docs/decisions-archive-<année>.md` ; une ligne d'index reste, sous « Décisions
archivées (index) ». Une date sans année, impossible ou absente reste. À blanc
par défaut, `--go` pour écrire ; avant d'écrire, le paquet vérifie que chaque
ligne se retrouve une fois, sinon il n'écrit rien. La mesure dit combien
attendent l'archive.

**Une ligne par fait, avec sa date et sa source** : dit (l'humain l'a dit), lu
(dans un document), supposé. Le niveau « lu » est nouveau.

**Le registre local.** Ce qui identifie quelqu'un — numéros, adresses, état
civil, montants payés — ne va jamais dans une fiche partagée : le dépôt part
chez l'autre personne et sur GitHub. Il va dans `brain/local/registre.md`, à
côté des faits et **ignoré par git**. Un registre que git suit n'est pas local :
la garde B16 le refuse en fin de tour.

**Le briefing d'un expert** dit « profil : expert », liste **toutes** ses
fiches avec leurs titres, et son registre — le nombre de lignes seulement, pas
le contenu.

### B16 — le juge des faits, retiré le 20/12/2026

Chez un agent juriste, la règle « un fait donné se note » n'était qu'écrite : associés,
capital, banque, TVA sont restés **quatre jours** dans la seule conversation.
Une règle qu'aucun mécanisme ne porte se lit comme tenue.

Du 12/10 au 20/12/2026, un **juge** — un modèle, appelé en fin de tour — lisait
les messages de l'humain et les fiches, et faisait refuser la fin de tour quand
un fait donné n'était noté nulle part. Il a été retiré, sur une mesure :

- **sur un poste réel, 1 014 passages en deux mois, 1 014 « juge muet », aucun
  avis rendu, aucun renvoi.** Le programme du modèle n'était pas joignable
  depuis le hook, et seul le journal des blocages le disait. La garde se
  croyait active ;
- un modèle appelé dans une fin de tour que l'hôte coupe à 40 s dépend du
  réseau, d'un délai et d'une réponse à relire : ce n'est pas une porte ;
- des mots-clés ne font pas mieux. Mesuré le 12/10/2026 sur les 86 messages de
  l'humain à un agent juriste : un détecteur à chiffres, dates et noms propres
  en signale 47 — plus d'un sur deux — et en rate.

**Ce qui reste de B16** : le registre local, vérifié par `git check-ignore`,
une fois par état. La règle « un fait donné se note le tour même » reste dite
au briefing de l'expert, qui ne promet plus qu'une machine relit ses fiches.

**Prouvé** : `controles/faits-experts.sh` — huit garanties de bout en bout par
le lanceur, dont celle-ci : un faux `claude` attend dans le PATH et dans la
maison, et ne doit jamais être appelé. Joué contre le code d'avant le retrait,
le contrôle le prend en défaut (trois garanties tombent) : il voit.

---

### Un expert, plusieurs projets (`HARNAIS_PROJETS=oui`)

Décidé par le commanditaire le 30/11/2026 : un expert sert plusieurs projets
sans les mélanger, et rien ne se remet à zéro pour rien. Chaque projet a **sa
conversation**, sa fiche (`fiches/<projet>.md`) et son carnet
(`carnets/<projet>.md`), dans le dossier de l'expert ; le modèle est
`expert-plusieurs-projets.md` de la bibliothèque des métiers.

Le déclencheur `projets` (UserPromptSubmit), chez un agent qui porte
`HARNAIS_PROJETS=oui` et a `fiches/` et `carnets/` :

- lit l'en-tête `[de <agent>] <projet> : …` (sans signature : l'humain) ; un
  projet n'existe que s'il a sa fiche ;
- au premier message d'une conversation, **donne la fiche et le carnet lus**
  (mesuré le 30/11 : avec la seule consigne, l'agent d'essai disait « la fiche
  manque » sans l'avoir ouverte, trois fois sur trois) ;
- quand le message nomme un autre projet, l'expert le dit en une ligne et **ne
  bascule jamais lui-même** (0.19.24 : le 30/11, cinq conversations de l'humain
  ont été remises à zéro par des bascules) ; une conversation commencée sans
  projet qui reçoit « <projet> : … » **devient** celle du projet, on ne la
  remplace pas ;
- tient le registre `carnets/.conversations.json` (projet → conversation,
  ouverte par, dernier échange, et la conversation courante), que lit la
  commande de bascule de l'outil des sessions (au CTO) : elle n'envoie rien de
  neuf si l'expert est déjà sur le projet, reprend sinon la conversation du
  projet par son identifiant, et ne coupe pas une conversation où l'humain a
  parlé depuis moins de trente minutes.

Sans la variable, rien ne change : un agent qui a déjà des fiches n'est pas
basculé avant sa migration. Une panne du déclencheur laisse passer le message,
sans contexte.

### Reprendre un artefact plutôt qu'en créer un neuf (garde `artefacts`)

Demandé par l'humain le 30/11/2026 : « je trouve qu'ils font beaucoup trop
d'artefacts claude, quand j'ai une nouvelle demande ou une demande de
modification, au lieu de reprendre et d'améliorer l'artefact qu'ils ont fait,
ils en font un nouveau ». Republier le même fichier ne met l'artefact à jour
que dans la même conversation ; d'une conversation à l'autre, l'agent ne sait
plus ce qu'il a publié, et une publication sans lien en crée un neuf.

- **Après** chaque appel de l'outil Artifact (`artefacts-releve`, PostToolUse),
  une publication s'inscrit au registre de l'agent : lien, titre, chemin, date,
  conversation. Le registre vit dans le dossier d'état du paquet, une clé par
  dossier de lancement, jamais dans le dossier de l'agent.
- **Avant** une création, c'est-à-dire une publication sans `url` (`artefacts`,
  PreToolUse), la garde arrête l'agent **une fois** par conversation et par
  fichier, avec ses 15 derniers artefacts. Si la publication refait ou modifie
  l'un d'eux, l'agent le lit et republie avec son `url` : le lien reste le même
  pour l'humain. Si le sujet est vraiment neuf, il relance la même publication,
  et elle passe.
- Sans registre encore, la garde dit de lister les artefacts du compte.
- Ce qui passe toujours : le même fichier republié dans la même conversation,
  une mise à jour (`url`), une lecture, une liste, un dépôt de fichier.
- Une panne laisse passer.

## 7. La boucle d'apprentissage

C'est ce qui distingue un harnais d'une simple liste de règles. Trois pièces.

```mermaid
flowchart TD
    L[L'agent lit une note] --> R[(Registre de lecture<br/>de CETTE session)]
    T[Le tour se termine] --> V{Verdict}
    V -->|un constat TIENT| P["×1,03 sur les notes lues"]
    V -->|un constat TOMBE| M["×0,90 sur les notes lues"]
    P --> C[(Confiance de chaque note)]
    M --> C
    P --> Z[Le registre est VIDÉ]
    M --> Z
    C --> A["Vieillissement gradué<br/>à la LECTURE, jamais réécrit"]
```

**① Le registre de lecture.** Un déclencheur note chaque note de mémoire
ouverte, et retient **ce qui a été lu depuis le dernier verdict** — pas toute la
mémoire.

**② La rétro-propagation.** Quand un tour finit bien, ce qui a servi en chemin
gagne (`×1,03`). Quand il finit mal, les mêmes perdent (`×0,90`). Puis **le
registre est vidé** : c'est ce vidage qui rend le lien *causal* au lieu de
cumulatif. Sans lui, une note lue il y a trois jours serait punie pour un échec
d'aujourd'hui.

**③ Le vieillissement gradué.** Une note ne s'endort pas au bout d'un temps fixe :

```
demi-vie = base × nature × niveau × (1 + log(lectures)) × (2 si un résultat l'a éprouvée)

nature :  croyance 0,5  ·  fait 1,0  ·  expérience 1,5    (une supposition est une croyance)
niveau :  observé 0,7   ·  mesuré 1,0  ·  lu 1,0  ·  dit 1,5
```

Une intuition jamais vérifiée s'endort **deux fois plus vite** qu'une mesure —
c'est sa NATURE qui le décide depuis le 11/09/2026, plus son niveau. Ce
qui sert beaucoup périme lentement. Ce qui a été mis à l'épreuve dure deux fois
plus longtemps. Et la décote est appliquée **à la lecture, jamais réécrite** —
le chiffre stocké reste celui qu'on a mesuré.

**④ Les trois natures** — fait, croyance, expérience, repris à un harnais de référence le
11/09/2026. Deux axes qui ne font pas le même travail : le **niveau** dit
comment une entrée a été établie et fixe d'où part sa confiance ; la **nature**
dit ce qu'elle est et fixe à quelle vitesse elle vieillit. La nature vient de
la **maison** — les faits du projet et les leçons de méthode tiennent des
faits, le carnet d'équipe des expériences —, une note ne la déclare
(`nature: croyance` dans son en-tête) que pour contredire sa maison, et **une
supposition est une croyance d'office**. Elle multiplie des DURÉES, partout où
quelque chose vieillit : l'endormissement d'une note, l'oubli d'une entrée de
carnet (45 j pour une expérience, 15 pour une supposition), et la péremption
d'un fait — la loi des quatre semaines : une section qui porte sa ligne
d'établissement vieillit depuis ce jour-là, un fichier sans elle depuis son
dernier enregistrement. Toutes ces valeurs vivent dans une seule table du
programme. **Depuis le lot 3.3, la péremption se dit à la lecture** : quand
l'agent ouvre une fiche de faits périmée, le compteur d'usage joint à la
lecture « ce que tu viens d'ouvrir date — stack.md (40 j sans révision) …
revérifie avant de t'appuyer dessus », une fois par session et par fiche. Le
briefing ne dit plus « présumé faux » à chaque message : l'alarme se répétait
sans effet. **Et la lecture se compte (lot 3.4)** : chaque ouverture d'une fiche
de faits est notée, par fiche et par agent, à côté du magasin des faits
proposés (`~/.claude/faits/`). `harnais faits froides` liste les fiches jamais
ouvertes en 60 jours de compte — la base n'en est jamais — et les PROPOSE au
retrait ou à la fusion : la décision reste à l'humain, le paquet ne retire
rien. Avant 60 jours de compte, rien n'est froid : l'absence de mesure n'est
pas une absence de lecture. La mesure (`harnais mesure`) donne, par agent, ses
ouvertures et le nombre de fiches froides.

**Qui fait quoi.** Les pièces ① et ② tournent dans les hooks, à chaque tour. La
pièce ③ est `harnais curateur`, qu'on lance : il calcule ces seuils note par
note, montre les notes dont la confiance est tombée sous son point de départ
(« démenties par un résultat — à rejouer »), et range avec `--appliquer` — il
archive, il n'efface jamais. Jusqu'au 11/09/2026 il vivait dans les outils du
poste, donc sur un seul Mac : ailleurs, la confiance calculée n'avait aucun
lecteur (audit du 11/09).

> **Le piège mesuré :** ce compteur a tourné neuf heures en n'enregistrant
> **rien**. Il écoutait l'outil de lecture, alors que l'agent lisait ses notes
> par le shell. Le mécanisme était juste, déclaré, appelé — sur une porte que
> personne n'empruntait. **Un mécanisme sans appelant se lit comme présent.**

---

## 8. Le relecteur — celui qui n'a pas écrit ce qu'il relit

Le problème est ancien : **celui qui écrit ne peut pas être celui qui juge.**
Un même contexte qui se relit lui-même n'est pas une relecture, c'est un biais de
confirmation avec une commande.

En équipe, on sépare les rôles par **agent**. Seul, on les sépare par
**contexte** :

```mermaid
flowchart LR
    A[L'agent] -->|dépose l'artefact seul| D[(Demande)]
    D --> J["Juge : processus SÉPARÉ<br/>contexte neuf, LECTURE SEULE"]
    J -->|CONFIRME| OK([rien])
    J -->|CONTREDIT motif| B[La garde B12 bloque au tour suivant]
    J -->|INSUFFISANT| B
    A -.->|jamais| J
```

Ce que le juge reçoit : **l'affirmation, ce qui l'accompagne, et de quoi la
vérifier.** Jamais le raisonnement qui y a mené, jamais la conversation.
**Il ne peut pas confirmer ce qu'il n'a pas vu** — c'est l'équivalent d'une
permission refusée, obtenu autrement.

Quatre règles qui ne sont pas décoratives :

1. **Le juge est indépendant** — un processus séparé, en lecture seule : ni
   écriture, ni suppression, ni enregistrement. Un juge qui pourrait réparer ce
   qu'il reproche n'est plus un juge.
2. **Son verdict est un jeu fermé** — `CONFIRME` · `CONTREDIT <motif>` ·
   `INSUFFISANT <ce qui manque>`. Jamais de prose.
3. **L'agent ne peut pas modifier ses critères** — ils vivent dans un fichier
   livré avec le paquet ; les changer laisse une trace dans l'historique.
4. **Un juge muet, coupé ou bavard n'est JAMAIS un accord.** Tout ce qui n'entre
   pas dans le jeu fermé devient « insuffisant ».

Et une porte laissée ouverte : le juge n'a pas raison d'office. Le message de
blocage propose trois issues — *il a raison* · *la mesure est fausse* · *il a
tort et je peux le montrer* — et n'interdit que la quatrième : **passer outre
sans rien écrire.**

---

## 9. Deux formes : un agent, ou une équipe

Le même paquet couvre les deux. Ce n'est pas un autre harnais : c'est le même,
plus une **disposition de contenu**.

```mermaid
flowchart TB
    subgraph mono["Un agent"]
      P1[projet/] --- F1[brain/fact/ · brain/mind/ · docs/]
    end
    subgraph multi["Une équipe"]
      P2[projet/] --- F2["brain/fact/ · docs/ · code<br/>(à personne en particulier)"]
      P2 --- M2["brain/mind/PO/ · QA/ · OPS/<br/>l'état de chaque agent"]
      P2 --- A1["agents/PO/<br/>CLAUDE.md · réglages · périmètre"]
      P2 --- A2["agents/QA/<br/>CLAUDE.md · réglages · périmètre"]
      P2 --- A3["agents/OPS/<br/>CLAUDE.md · réglages · périmètre"]
      P2 --- CA[("brain/workspace/<br/>le carnet d'équipe")]
    end
```

**L'état d'un agent vit dans `brain/mind/<nom>/` ; son dossier `agents/<nom>/`
ne garde que son rôle et ses réglages.** C'est de là qu'il se lance, et ses
réglages ne s'héritent pas : c'est dans CE dossier que le paquet doit être
déclaré et inscrit — ceux de la racine sont inertes.

Une commande convertit l'un en l'autre (`harnais equipe`, ou `/agentic-agents`). Elle déplace l'état de l'agent existant,
crée les autres, pose les frontières, **amorce le carnet d'équipe** — et rien de
plus : elle **ne découpe pas** le fichier de rôle, parce que le nom d'un rôle
façonne le comportement de l'agent qui le porte. Ça ne se génère pas.

**Le carnet se juge sur chiffres (lot 4.2).** `harnais mesure` donne, par agent
d'équipe, les annonces qui lui sont adressées par un autre (`↗ <lui> :` ou
`tous`), celles que son briefing lui a servies, et celles qu'il a acquittées
(`↩ <empreinte>` dans son propre fichier). Après deux semaines : gardé si plus
de la moitié sont acquittées, retiré sinon.

**Le dossier partagé a son index (lot 4.3).** En fin de tour, si un fichier du
dossier partagé est plus récent que `INDEX.md`, le paquet le réécrit : chaque
fichier, son titre (le premier `# ` d'un markdown, dans ses vingt premières
lignes), sa date de modification, le plus récent d'abord, 500 au plus. Les
pages du carnet y tiennent en une ligne ; `.etat/`, les fichiers cachés,
`LISEZMOI.md` et l'index lui-même n'y sont pas. Un texte inchangé n'est pas
réécrit. Jamais de renvoi : l'index est tenu par le paquet, pas par l'agent.
Il n'est pas versionné : exclu de git dans chaque copie, il est régénéré par
chaque poste. Commité, il faisait échouer la fusion de deux postes qui
partagent la mémoire (le banc, « mémoire partagée à deux »).

**Le briefing ne redit plus d'alarme sans effet (lot 5).** Une alarme mène à
une garde ou disparaît. « parcours: aucun » et « todo en retard » ne sonnent plus
au briefing : B20 exige l'étape quand du travail sort sans étape en cours, et B1
compte aussi les commits du tour plus récents que la todo de plus d'une
demi-heure, qui ne la portent pas — une fois par état. L'âge en jours (« maj il
y a 3 j », « non revue depuis 8 j ») sort de la comparaison : une ligne qui ne
change que d'âge ne repart plus chaque matin. Chaque ligne que l'écart redit est
comptée dans `.claude/.briefing.json` (100 au plus) ; `harnais mesure` donne,
par agent, celles redites plus de trois fois.

**La demande d'origine voyage jusqu'au verdict (lot 4.4).** À chaque message que
l'humain tape, le briefing note ses mots dans un registre par projet — un seul
pour toute l'équipe —, rangé dans les données du paquet, jamais dans un dépôt
(500 entrées, 4 000 caractères chacune). Un message de pair, une notification,
une commande « / » seule n'y entrent pas. `harnais demandes [--cherche MOTS]
[--jours N] [--json]` les rend, le plus récent d'abord. Quand une étape « Demande
d'origine » ou « Verdict » d'un parcours de contre-expertise se coche, la fin de
tour cherche les citations de sa ligne (« … », “…”, douze caractères au moins)
dans ce registre, sans casse ni ponctuation : citée, introuvable, sans citation,
ou registre vide. Observation seulement, comme les preuves : `harnais mesure`
en tire la part citée ; rien ne renvoie.

**Trois faits qui coûtent cher si on les ignore**, mesurés :

- la mémoire est classée **par chemin** : déplacer un agent change son adresse et
  perd sa mémoire en silence. La conversion migre, ou elle refuse.
- deux noms qui se réduisent au même identifiant partagent une seule mémoire,
  **sans que rien ne le dise**. La conversion refuse.
- un périmètre s'écrit en **interdiction ancrée sur le chemin absolu**. Un motif
  relatif **ne mord pas**, et une interdiction qui ne mord pas ne dit pas qu'elle
  ne mord pas.

---

### Une équipe à deux personnes : la mémoire partagée

Depuis le 09/10/2026, un agent peut servir **deux personnes, chacune sur sa
machine et avec son compte** — un poste chacun (`agents/Expert A/`,
`agents/Expert B/`), donc un esprit chacun, et le reste en commun.

- le cerveau a **son propre dépôt** (`brain/.git`), doté d'un distant ; le dépôt
  de l'agent l'ignore et ne se synchronise jamais ;
- le projet le demande, poste par poste : `HARNAIS_SYNCHRO=git` dans les
  réglages de chaque agent. Un distant seul ne suffit pas ;
- **au démarrage**, avant le briefing : enregistrer, récupérer, intégrer,
  envoyer ; et une ligne si le dépôt de l'agent a du nouveau sur son distant
  — dit, jamais tiré ;
- **en fin de tour** : enregistrer (jamais les faits), intégrer, envoyer ;
- le même passage modifié des deux côtés **s'arrête** (garde B15) : la fusion
  est annulée, rien n'est écrasé, rien n'est forcé ni envoyé ;
- hors ligne, rien ne bloque, et le retard se redit à chaque message.

Le contrôle `controles/synchro.sh` le joue sur deux copies et un distant nu.

**Le dépôt entier : `HARNAIS_SYNCHRO=git-depot`** (13/10/2026, décision du commanditaire
pour un agent partagé entre deux personnes). Même cycle — récupérer, intégrer, envoyer ; fusion,
jamais rebase ; arrêt B15 sur un passage modifié des deux côtés — mais sur **tout le
dépôt de l'agent** : consignes, réglages, savoir-faire, dossiers et mémoire, qui vit
alors dans ce dépôt (pas de `brain/.git`). **Le risque est accepté** : une consigne ou
un droit changé sur un poste arrive sur l'autre sans relecture.

- **ne part jamais**, même si `.gitignore` l'oublie : un `.env` (et `.env.*`), le
  registre local `brain/local/`, les réglages propres au poste
  (`.claude/settings.local.json`), la trace d'entrée du briefing et son verrou (qui
  existe pendant le démarrage : il faisait un aller-retour par séance) ; ce que
  `.gitignore` couvre (pièces, PDF, la trousse vendor) ne part pas non plus ;
- **un secret déjà suivi par git arrête tout envoi** (garde B15) : une exclusion n'y
  peut plus rien, il partirait avec l'historique ; l'agent le dit à son humain ;
- **l'agent le sait en clair** : à chaque ouverture, le briefing commence par « dépôt
  partagé : ce dépôt est synchronisé avec l'autre poste… » (en `git` : « mémoire
  partagée… ») — il ne l'apprenait avant que par la consigne de son poste ;
- un poste par personne, un esprit chacun : les deux `brain/mind/<agent>/` ne se
  touchent pas ; les faits sont communs, donc peuvent se croiser — et s'arrêter ;
- **conseil** : déclarer `merge=union` dans `.gitattributes` pour les fichiers où
  les deux postes ne font qu'ajouter (`.logs/*.md`, le carnet d'équipe) — sinon deux
  ajouts le même jour se lisent comme un conflit.

Prouvé par `tests/test_synchro.py` (dépôt entier : consigne, réglage et fait
transmis ; fichiers sensibles retenus ; secret suivi qui arrête tout ; conflit sur
une consigne) et par un essai de bout en bout sur les vrais déclencheurs.

---

## 10. Comment on sait que ça marche

C'est la partie qu'on oublie le plus souvent, et c'est celle qui décide.

### Le contrôle avec témoin

Chaque contrôle lance le programme désigné par `HARNAIS_BIN` (par défaut
`bin/harnais`) sur des entrées fabriquées, et compare ce qui sort : code de
sortie, message **caractère par caractère**, appels extérieurs, et chaque fichier
d'état **octet par octet**. Ce à quoi il compare est un **témoin figé** — des
données dans `controles/temoins/`, produites par un programme de référence — et
non un second programme vivant : le jour où le langage change, le juge ne change
pas. C'est ce qui a permis de repasser en Python le 12/10/2026 sans refaire les
preuves.

> **Chaque contrôle porte son témoin.** Deux programmes qui ne font rien se
> comparent égal. Un banc sans contrôle négatif ne se distingue pas d'un banc
> qui regarde ailleurs.

### On compte les chemins TRAVERSÉS, pas les cas joués

Une comparaison a rendu « aucun écart » sur dix-neuf cas — en n'ayant atteint que
**six des onze** sorties bloquantes. Les cinq autres vivent derrière une barrière
qu'aucun cas ne franchissait. Le silence se lisait comme une confirmation.

**Une suite de contrôles doit énumérer les chemins qu'elle traverse, et se
déclarer ratée si l'un manque.**

### La passe mécanique — six questions qu'aucun juge ne peut poser

| | |
|---|---|
| ① | les contrôles passent-ils **depuis un dossier vide** ? |
| ② | le programme livré **répond-il**, et annonce-t-il la version du paquet ? |
| ③ | ce qui a été ajouté **a-t-il un appelant** ? |
| ④ | une déclaration qui ne trouve pas son programme **le dit-elle**, et le garde de commit **refuse-t-il** ? |
| ⑤ | chaque **voie du code** a-t-elle une **déclaration** qui l'alimente ? |
| ⑥ | le **paquet installé** correspond-il au dépôt, version **et** contenu ? |

### Plus de chaîne de construction

Jusqu'à la 0.12.8, les programmes étaient compilés par une chaîne d'intégration
(macOS et Windows), et chacun portait l'empreinte du code qui l'avait produit :
c'était le remède au défaut du compilé, **un programme périmé par rapport à son
source ne se voit jamais**. Cette chaîne et ses binaires sont supprimés avec le
retour en Python. Le défaut disparaît avec elle : le programme **est** le
source, lu à chaque lancement. `harnais version` rend `<version du paquet>
<empreinte de py/>`, calculée à l'appel.

Ce qui reste à mesurer est la panne du lanceur — pas de Python, ou un trop
vieux. Le contrôle « binaire livré » demande donc au lanceur de répondre à
`version` et compare la version annoncée à celle de `.claude-plugin/plugin.json`.

**Ce que la chaîne imposait et qui devient une discipline.** Elle refusait de
construire si le verdict des contrôles manquait ou ne portait pas sur le source.
Plus rien ne le refuse mécaniquement : publier, c'est monter la version, rejouer
**tous** les contrôles, enregistrer le verdict, étiqueter, pousser, rafraîchir le
marché, mettre à jour l'inscription de chaque projet, puis rejouer les contrôles
contre le livré. L'ordre ne tient que si on le tient (dit, pas mesuré).

---

## 11. Pas de repli — et ça s'annonce

Chaque déclencheur passe par une ligne qui vérifie que le lanceur `bin/harnais`
existe, puis par le lanceur, qui cherche un Python : `python3`, `python`, sous
Windows l'interpréteur que le gestionnaire d'installation pose hors du chemin
(0.20.3 : ses trois commandes sont des relais, cinq fois plus lents à démarrer,
mesuré le 08/12/2026), puis `py -3` faute de mieux. Il écarte le faux `python.exe` du Microsoft
Store (il ouvre le Store au lieu d'exécuter) et ne prend `/usr/bin/python3` qu'en
dernier recours : c'est le relais des outils Xcode, 62 ms à démarrer contre 14 ms
pour un vrai Python (mesuré le 12/10/2026). La version (3.9 au moins) est
vérifiée par le programme lui-même, au premier octet.

S'il n'y a aucun Python, il n'y a **pas de repli** : un repli est conçu pour être
invisible — c'est sa qualité quand il est équivalent, et son piège quand il ne
l'est pas : une machine qui y tombe reçoit un harnais dégradé **et lui fait la
confiance de l'original**.

Le lanceur fait donc l'inverse : **il le dit**, sur la sortie d'erreur, avec le
remède (macOS : `brew install python` ; Windows : `winget install
Python.Python.3.13` ou python.org, en cochant « Add to PATH »), et sort avec le
code que le hook aurait de toute façon : **2** pour le garde de commit — qui
refuse la commande plutôt que de la laisser passer sans contrôle —, **1** pour
les autres. `HARNAIS_PYTHON` impose un interpréteur, pour les essais ; absent ou
inutilisable, il le dit au lieu de chercher ailleurs.

### Pourquoi on est revenu à Python

Le programme a été du Python, puis du Rust jusqu'à la 0.12.8, et **il est de
nouveau du Python depuis le 12/10/2026** (décision du commanditaire, qui a posé la
question). Le Rust ne gagnait que ~20 s par séance (mesuré les 09 et 10/09/2026,
non refait). Son coût était la compilation — à la main, la chaîne GitHub étant
bloquée — et un poste Windows resté en 0.11.1.

| | |
|---|---|
| **Le prix** | un hook chaud : 21 ms en Python contre 5 ms en Rust, soit environ 12 s de plus par séance (mesuré le 12/10/2026) |
| **Le gain** | rien à compiler, plus de chaîne, plus de binaire en retard sur son source, un seul code pour Mac et Windows |
| **La précondition** | un vrai Python sur chaque poste — ce que le Rust évitait. **Pas mesuré sur Windows** |
| **Le retour arrière** | l'étiquette `v0.12.8` garde le Rust |

Le code compilé par Python (`pycache`) est rangé dans le dossier de données du
paquet, jamais dans le paquet lui-même ; le lanceur démarre avec `-S -E` (ni
`site-packages`, ni `PYTHONPATH`) : un environnement ne remplace pas un module.

---

## 11 bis. La précondition Windows, et la panne la plus vicieuse

Le lanceur déclaré est du **shell POSIX** — `for … do … done`, `[ -x … ]`,
`command -v`, `exec`. Sur macOS et Linux, la question ne se pose pas. Sur
Windows, elle décide de tout, et depuis le 12/10/2026 elle en porte une seconde :
**un vrai Python doit y être** (pas mesuré sur Windows).

**Mesuré le 10/09/2026 sur un poste Windows 11 natif** — ni WSL, ni couche
d'émulation : l'outil confie bien le lanceur à un shell compatible, et les
hooks partent. Contre-épreuve faite : la même ligne passée à `cmd.exe`
**meurt sur une erreur de syntaxe** — aucune sortie, aucun hook, et pas un mot.

> **C'est la panne la plus vicieuse du dispositif** : tout est installé
> correctement, tout a l'air en place, et rien ne part. Un hook qui ne démarre
> pas ne bloque rien et ne le dit pas.

Ce poste-là portait une variable désignant explicitement le shell à employer.
**Le lien de causalité n'a pas été isolé** — la variable n'a pas été retirée
pour voir les hooks tomber. On ne peut donc pas conclure que le paquet marche
sur *toute* machine Windows : sur un poste neuf, ça reste à mesurer.

**Le remède partiel** : `harnais diagnostic` nomme ce qu'il voit de son shell.
Sous Windows il dit s'il tourne dans un environnement POSIX, et si la variable
est posée. Ça ne répare pas la panne — ça lui donne un nom.

## 11 ter. Le silence n'a pas de sens par défaut

Deux conclusions fausses ont été tirées pendant cette épreuve, et **les deux
pour la même raison** : le harnais ne fait aucun bruit quand il autorise.

- Un module rendait « rien » sur un projet parfaitement en forme. C'était le
  comportement juste — il ne répond que dans un cas particulier — mais un
  « rien » qui veut dire *tout va bien* et un « rien » qui veut dire *je n'ai
  pas trouvé* sont **indiscernables** dans une sortie muette.
- Une garde a laissé passer trois enregistrements d'affilée. Elle n'était pas
  inerte : sa condition n'était pas réunie. Rien ne le disait.

**Un silence ne prouve rien, dans les deux sens.** D'où la sous-commande de
diagnostic, et sa règle : chaque ligne dit ce qui a été **cherché**, ce qui a
été **trouvé**, et quand rien ne l'a été, **pourquoi**. Jamais un blanc.

Corollaire pratique : **pour vérifier une installation, il faut un projet qui a
de la matière.** Sur un dossier vide, tout sort en 0 sans écrire une ligne, et
la mesure ne mesure rien.

### Le battement : chaque crochet dit qu'il a tourné (21/12/2026)

Le silence d'une garde qui ne tourne plus est le même que celui d'une garde qui
laisse passer. Chaque crochet du paquet laisse donc son **battement**, un petit
fichier par agent et par crochet, dans `battement/` du dossier d'état : quand il
a tourné, combien de temps, son code de sortie, ses refus des sept derniers
jours garde par garde, et l'erreur avec son lieu s'il a planté. Une fin de tour de plus de
30 s est comptée : elle frôle les 40 s au-delà desquelles Claude Code la tue
sans un mot.

Un passage ordinaire n'est réécrit qu'une fois par minute ; un refus, une
erreur ou une lenteur, toujours. Le battement ne fait jamais tomber le crochet
qu'il observe : une écriture manquée se voit d'elle-même, par un battement
absent ou vieux. Pour un crochet appelé à chaque lecture de fichier, son coût
mesuré tient dans le bruit (moins d'une milliseconde, aucun import lourd).

### L'essai sur leurre, et la mesure du parc

Le battement dit qu'une garde tourne, pas qu'elle refuse ce qu'elle doit
refuser. `harnais leurre` prend un paquet — celui qui tourne, ou une version
installée (`--paquet`) —, lit ses déclarations de crochets, et joue chaque
garde par la commande déclarée, dans un bac jetable : un cas piégé doit être
refusé (pour la bonne raison), le cas légitime voisin doit passer. Une garde
muette, qui plante, qui n'est plus déclarée ou qui refuse tout est signalée au
premier essai. Ce qui ne peut pas s'essayer sans réseau se dit « pas mesuré ».

`harnais mesure` rend en une commande, agent par agent, ce qui dit si le
harnais tient chez lui : versions déclarée, inscrite et servie, battement de
chaque crochet, renvois des sept derniers jours garde par garde, erreurs, fins
de tour lentes, taille de la mémoire, savoir-faire, étape du parcours, part des
étapes closes avec une preuve machine, et l'essai sur leurre de la version qu'il
sert. `--json` pour un tableau de bord.

### Le parcours tenu par le paquet (21/12/2026)

Une étape de la todo se cochait sur parole : « — sortie : » était du texte que
rien n'exécutait. Le parcours est désormais tenu à quatre endroits.

- **À chaque message**, le briefing redit l'étape en cours en une ligne — pas
  seulement quand elle change : sur une longue tâche, c'est elle qui garde le
  but devant l'agent.
- **Une étape porte son contrôle** : « — contrôle : `commande` », ou « — contrôle :
  aucun (raison) » pour un jugement ou un accord humain, compté à part ; et son
  savoir-faire, « — savoir-faire : nom ». `harnais parcours controle` joue la
  commande dans le dossier de l'agent et écrit la **preuve** : l'étape, la
  commande, l'heure, et l'**empreinte du code** (têtes, écarts et fichiers non
  suivis du dépôt et des copies `code*/`, mémoire exclue). Deux échecs d'affilée :
  la commande demande de poser la question aux boutons.
- **En fin de tour**, une étape qui vient d'être cochée est notée : preuve, preuve
  périmée (le code a bougé depuis), sans preuve, jugement, sans contrôle. C'est
  une **observation**, sans renvoi, le temps de mesurer les fausses alertes ; ce
  qui était coché avant la garde est amnistié. **B20** renvoie une fois par session
  le travail fait sans étape en cours.
- **La garde des contournements** protège les conditions d'acceptation : le
  contrôle d'une étape commencée ne se retire ni ne se change, un parcours
  inachevé ne disparaît pas de la todo, un contrôle neuf vide de sens (`true`, un
  simple `echo`, `… || true`) est refusé.

La todo se range : `harnais parcours range` tient chaque section « Parcours »,
`todo-fait.md` se commite, et une tâche neuve de plus de 1 000 caractères est
refusée au commit. Quatre parcours de métier sont livrés : `powerbi-pilote`,
`flux-donnees`, `fonctionnalite`, `contre-expertise`.

Le suivi d'un agent se lit par `harnais parcours etat [DOSSIER] [--json]` (22/12/2026) :
chaque section « Parcours » de sa todo (étapes, celle en cours, la suivante, faites sur
total), ses tâches ouvertes adressées à quelqu'un, son dernier commit et ses dernières
décisions. Lecture seule, sans modèle : HUD l'affiche au lieu de relire la todo lui-même.
Aucune durée restante n'est estimée.

### Les savoir-faire : inutile ou oublié ? (21/12/2026)

Un savoir-faire jamais appelé peut ne servir à rien, ou être oublié. On ne
l'élague que dans le premier cas. `harnais savoir-faire` le mesure, agent par
agent, dans ses transcriptions (60 jours par défaut, `--jours N`) :

- **ouvert** : un appel de l'agent (l'outil `Skill`) ou une lecture directe de sa
  notice ; les commandes tapées par l'humain sont comptées à part, ce ne sont pas
  des réflexes ;
- **occasions** : une étape commencée ou faite qui nomme le savoir-faire (todo,
  et sections de `todo-fait.md` sorties dans la fenêtre) ; une demande de
  l'humain qui reprend la moitié au moins des mots d'une ligne de la table de
  métier de sa fiche (deux au minimum ; les formes d'un même mot sont
  rapprochées). Les signes dans les gestes ne sont pas encore déclarés : « pas
  mesuré » ;
- **réflexe** : la part des occasions servies — ouvert dans le même tour pour une
  demande, dans la fenêtre pour une étape ;
- **classe** : *utilisé*, *oublié* (des occasions, jamais ouvert), *sans
  occasion*. Seul le dernier s'élague.

L'horizon réellement lu est rendu : une fenêtre de 60 jours sur 12 jours de
transcriptions n'en dit que 12. Un agent sans table de métier ne compte pas ses
demandes, et c'est dit. La fiche se trouve par le `CLAUDE.md` de l'agent, puis
par son `CLAUDE.local.md` : certains agents y citent leur fiche, les imports du
`CLAUDE.md` ne s'y chargeant pas.

`harnais savoir-faire elague` propose, à blanc, ce qui sort — les « sans
occasion » sur un horizon lu d'au moins 90 % de la fenêtre, les doublons (même
cible, ou un savoir-faire que le paquet sert déjà), les liens cassés — et ce qui
se répare : un lien cassé ou absent que le profil nomme, une copie locale
remplacée par le lien de la bibliothèque. Au-delà de huit gardés, la liste est
rendue à l'humain. `--go --agents-arretes` joue les gestes d'un seul agent, sans
rien effacer : chaque retrait est noté dans `.claude/skills-retires.json`, une
copie est rangée sous `.claude/skills-retires/`, et `remet NOM` défait.

À la clôture d'une étape qui nomme un savoir-faire, la fin de tour note s'il a
été ouvert (appel ou notice lue, dans les transcriptions des sept derniers
jours), ou si l'étape a écrit « savoir-faire : aucun (raison) ». Observation
sans renvoi, comme les preuves ; `harnais mesure` en tire le réflexe sur les
étapes.

### Le crochet avant commit commun (lot 6, 21/12/2026)

La garde de commit juge aussi ce que le commit **ferait entrer**, avant les
règles de la mémoire, chez tous les agents — sans crochet git à poser dépôt par
dépôt. Trois refus :

- **un fichier de secrets** (`.env`, `.env.*` sauf les gabarits, `.envrc`, ce
  qui vit sous un dossier `.…secrets/`) : sans échappatoire. `.mcp.json` n'en est
  pas un, il se versionne ; ses clés sont vues comme les autres ;
- **une clé en clair** dans une ligne ajoutée, aux formes que le coffre connaît :
  le refus dit la sorte, le fichier et une empreinte, jamais la valeur.
  ` # cle-publique` l'ouvre, pour une clé faite pour partir dans l'app, sur la
  confirmation de l'humain ;
- **des marques de conflit** : `<<<<<<<` et `>>>>>>>` dans le même fichier. Un
  titre souligné de `=======` n'en est pas un ; ` # conflit-voulu` ouvre un
  fichier qui doit les porter (une doc, un essai).

Ce que le commit retire n'est jamais jugé : retirer une fuite passe toujours.
`git commit -a` fait juger aussi les fichiers suivis non indexés. `mind-ok` ne
lève aucune de ces règles. Pas jugé : les chemins nommés sur la ligne
(`git commit <chemin>`), comme pour le reste de la garde ; la mise en forme du
code, propre à chaque projet. L'essai sur leurre a son cas, `avant-commit`.

### La relecture du code à contexte neuf (lot 6, 21/12/2026)

L'étape « Contre-expertise » des parcours `fonctionnalite` et `flux-donnees`
disait « contrôle : aucun (relecture) ». Elle a maintenant un contrôle :
`harnais relis --base <la branche de départ>`, lancé par `harnais parcours
controle`, qui écrit la preuve si le juge confirme.

Le juge reçoit le diff depuis la base commune (commité ou non), la section du
parcours (ce que le changement devait faire) et ses critères,
`criteres-relecture-code.md`, livrés avec le paquet. Rien de la conversation. Il
tourne dans un dépôt git neuf et vide (sa propre racine, donc sans mémoire), sans
outil, sans serveur MCP, sans les réglages de l'utilisateur, et
`CLAUDE_CODE_DISABLE_CLAUDE_MDS` lui coupe tout `CLAUDE.md` — mesuré le
21/12/2026 : sans ces réglages, il recevait les notes de la machine et une
mémoire. `--bare` couperait tout, mais n'accepte qu'une clé d'API. Il répond CONFIRME (code 0), CONTREDIT ou INSUFFISANT (code 1),
suivis d'au plus dix retours. Rien à relire, diff de plus de 120 000 caractères
(relire par morceaux : `-- <dossier>`), plafond du jour atteint : code 2, rien
n'est relu. Les fichiers non suivis sont nommés, non relus. Chaque relecture
laisse une ligne dans `relecture/relis.log` du dossier d'état : le verdict, jamais
le code.

Le juge de la fin de tour (les lignes `?constat`) n'avait jamais servi sur le
poste (mesuré le 21/12/2026 : aucune ligne `?constat`, aucune demande, aucun
verdict) et n'aurait pas pu démarrer sous Windows. Les deux juges partagent
maintenant le même lancement : le CLI du processus (`CLAUDE_CODE_EXECPATH`), puis
`~/.local/bin/claude`, puis le PATH ; le modèle du forfait ; l'invite par l'entrée
(la ligne de commande de Windows s'arrête à 32 767 caractères) ; 480 s au plus.

## 12. Ce que ça ne fait pas

Dire ce qu'un système ne couvre pas vaut mieux que de le laisser découvrir.

- **Ça ne remplace pas la décision humaine.** Le harnais fait remonter, il ne
  tranche pas. Un agent ne peut jamais en **autoriser** un autre.
- **Ça ne juge pas la qualité du code.** Les gardes portent sur la forme du
  travail et sur ce qui part vers l'humain, pas sur l'architecture.
- **Ça ne rattrape pas un mauvais découpage des rôles.** Un projet mal découpé
  produit trois agents qui se marchent dessus, harnais ou pas.
- **Ça ne tourne pas sans Python.** Le lanceur le dit, mais il ne le remplace
  pas : sans interpréteur, aucune garde ne part (le garde de commit refuse).
- **Ça n'écrit rien hors du projet.** Depuis le 08/10/2026, plus aucune note
  ne part vers les Rappels du commanditaire : B2, B3 et la moitié de B4, qui
  lisaient ses réponses là-bas, sont retirées. Ce qui l'attend vit dans le todo
  de l'agent et se pose dans le message de fin de tour.

---

## 13. Les cinq idées à retenir

1. **Ne rien demander au modèle.** Une consigne part 50 à 80 % du temps ; un
   déclencheur part toujours. Tout ce qui doit arriver à chaque fois est un
   déclencheur, jamais une consigne.
2. **Ne rien voir n'est pas un succès.** Tout compte rendu distingue trois
   états : vérifié bon · vérifié mauvais · **pas mesuré**.
3. **Un mécanisme sans appelant se lit comme présent.** Chercher qui déclenche,
   pas seulement ce qui est écrit.
4. **Celui qui écrit ne peut pas être celui qui juge.** À défaut d'un second
   agent, séparer par le contexte : donner l'artefact, et rien du raisonnement.
5. **Une trace datée a le droit d'être dépassée.** Ce qui est vivant se juge sur
   l'état du jour ; ce qui est figé, sur l'état de son propre moment. Confondre
   les deux transforme chaque correction en faute.
