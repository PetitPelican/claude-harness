# harnais — le paquet de l'atelier agentique

Ce qui faisait tourner l'atelier vivait dans `~/.claude/hooks` et `~/.local/bin`,
**versionné nulle part**, recopié à la main d'un projet à l'autre. Les copies
dérivaient en silence : une correction faite ici n'atteignait jamais les autres.

Un paquet règle les trois : une version, une commande pour installer, un chemin
de mise à jour. Pour comprendre ce qu'il fait et pourquoi, lire
[`COMMENT-CA-MARCHE.md`](COMMENT-CA-MARCHE.md).

> **Vous découvrez le harnais ?** Commencez par [`DEMARRER.md`](DEMARRER.md) : de
> l'installation de l'app Claude à une équipe de trois agents, pas à pas, avec les
> messages à copier-coller.

## Ce qu'il embarque

| | |
|---|---|
| `hooks/hooks.json` | les dix-sept déclencheurs — briefing d'entrée (deux), garde de commit, garde de la Production, verrou des consignes, garde du coffre et son témoin, garde des sous-agents, garde de l'ouverture de session, garde des questions, garde des envois, journal, compteur d'usage de la mémoire (deux), la note d'un refus du mode auto, la fin de tour qui porte les vingt gardes, et celle des tâches Notion (éteinte sauf réglage). Chacun lance le lanceur, rien d'autre |
| `bin/harnais` | le lanceur, un script `sh` : il cherche un vrai Python, lance `py/main.py`, et **dit** quand il n'en trouve pas |
| `py/` | le programme : du Python (3.9 au moins), bibliothèque standard seule, rien à compiler ni à installer d'autre que Python lui-même |
| `skills/` | les compétences : `agentic-adopte`, `agentic-agents`, `agentic-team`, `agentic-clean`, `agentic-init`, `project-init`, `publish-docs`, `caveman`, `powerbi-pilote`, `parcours`, `flux-donnees`, `fonctionnalite`, `contre-expertise` |
| `rechutes.md` | la liste de contrôle rejouée **avant d'affirmer**. C'est une **amorce** : dès que l'agent écrit la sienne, elle vit dans les données et celle-ci n'est plus lue |
| `criteres-*.md` | les critères des deux juges — livrés avec le paquet, pour que l'agent jugé ne puisse pas les changer sans laisser de trace |

Et dans le même dépôt, sans être chargé par les agents : `tests/` (les tests
unitaires, `python3 -m unittest discover tests`), `controles/` (ce qui prouve que
ça marche — voir son [`LISEZMOI.md`](controles/LISEZMOI.md)), `rappels/` (un petit
programme Swift qui écrit dans les Rappels ; le harnais ne s'en sert plus depuis
le 08/10/2026, il reste pour le gardien du poste du CTO). `atelier/` n'est pas au
paquet : ce sont les outils du poste, tenus à part.

## Python, et pourquoi on y est revenu

Le programme a été du Python, puis du Rust jusqu'à la 0.12.8, et **il est de
nouveau du Python depuis le 12/10/2026** (décision du commanditaire). Le Rust ne gagnait que
~20 s par séance (mesuré les 09 et 10/09/2026) ; son coût était ailleurs : la
compilation — à la main, parce que la chaîne GitHub était bloquée — et un poste
Windows resté en 0.11.1. Ce que le Rust achetait, « rien à installer sous
Windows », redevient une précondition.

| | |
|---|---|
| **Ce que ça coûte** | un hook chaud prend 21 ms en Python contre 5 ms en Rust — environ 12 s de plus par séance (mesuré le 12/10/2026) |
| **Ce que ça rapporte** | plus de compilation, plus de chaîne qui construit Mac et Windows, plus de binaire qui peut être en retard sur son source : le programme **est** le source |
| **Ce qu'il faut** | un vrai Python 3.9 au moins sur chaque poste. macOS : `brew install python`. Windows : python.org ou `winget install Python.Python.3.13`, en cochant « Add to PATH ». Éprouvé sous Windows par la CI (3.9 et 3.13) depuis la 0.19.0 ; pas encore sur un vrai poste |
| **Retour arrière** | l'étiquette `v0.12.8` garde la dernière version Rust |

Le lanceur évite deux pièges : le faux `python.exe` du Microsoft Store, qui ouvre
le Store au lieu d'exécuter, et le relais `/usr/bin/python3` des outils Xcode
(62 ms à démarrer contre 14 ms pour un vrai Python, mesuré le 12/10/2026), qu'il
ne prend qu'en dernier recours. Un troisième depuis la 0.20.3, mesuré le
08/12/2026 sur un vrai poste Windows : quand Python y vient de son gestionnaire
d'installation, `python`, `python3` et `py` sont tous des relais — 340 à 400 ms
par démarrage, contre 65 à 85 ms pour l'interpréteur lancé par son chemin. Le
lanceur va donc le chercher là où ce gestionnaire le pose (la version la plus
haute), sans sous-processus, et ne revient à `py -3` que faute de mieux : un
crochet y passe d'environ 550 ms à environ 330 ms. Quand il n'y a aucun Python, il **l'écrit** sur la
sortie d'erreur, avec le code que le hook aurait de toute façon : 2 pour le garde
de commit (qui refuse), 1 pour les autres.

`harnais version` rend deux mots : la version du paquet et l'empreinte de `py/`.

## Monter un atelier sur une machine neuve (Mac ou Windows)

> **À l'agent qui lit ceci sur une machine neuve** : suis ces étapes dans l'ordre ;
> à chacune, dis ce qui est vérifié bon, vérifié mauvais ou pas mesuré, et arrête-toi
> au premier échec pour le rapporter. Ne pose rien avant que le banc (étape 3) soit vert.

1. **Prérequis** — Claude Code connecté ; un vrai Python 3.9 ou plus (sous Windows :
   pas le `python.exe` de `WindowsApps`, qui ouvre le Store) ; Git (sous Windows, Git
   pour Windows : il fournit le `sh` qui lance les hooks) ; l'accès au dépôt du paquet
   (aucun s'il est public).
2. **Le paquet, pour l'utilisateur** :
   ```bash
   claude plugin marketplace add PetitPelican/claude-harness
   claude plugin install harnais@atelier
   ```
   Sa version (`.claude-plugin/plugin.json` du paquet installé) : 0.19.0 ou plus.
3. **Le banc**, avant de rien poser :
   `python <dossier du paquet>/controles/banc-deploiement.py`. Il monte un atelier, un
   projet seul et une équipe dans un dossier jetable et éprouve briefing, verrou des
   consignes et garde de la Production. Attendu : `35 vérification(s), 0 en échec`.
4. **L'atelier**, à blanc puis pour de bon :
   ```bash
   sh <dossier du paquet>/bin/harnais atelier-monte --racine ~/Agentic --utilisateur <Prénom>
   sh <dossier du paquet>/bin/harnais atelier-monte --racine ~/Agentic --utilisateur <Prénom> --go
   ```
   Il pose la machine (`~/.claude/CLAUDE.md`, à remplir), les consignes communes
   (`~/Agentic/CLAUDE.md`) et le poste du CTO (`~/Agentic/CTO`). Il n'écrase rien.
5. **Remplir** l'étage 1 (système, mémoire vive, comment l'humain entre sur la
   machine) et le cap du CTO (`~/Agentic/CTO/brain/fact/base.md`).
6. **Inscrire le paquet dans le dossier du CTO** : dans `~/Agentic/CTO`,
   `claude plugin install harnais@atelier --scope project`.
7. **Rendre la main** : l'humain ouvre une nouvelle session DANS `~/Agentic/CTO` ; la
   preuve est le briefing d'entrée au démarrage. C'est le CTO qui monte ensuite les
   projets (compétences `/agentic-adopte`, `/agentic-agents`).

Le détail est dans la compétence `/agentic-init`.

## Poser le harnais sur un projet

```bash
claude plugin marketplace add <organisation>/<dépôt> --scope project
claude plugin install harnais@atelier --scope project
harnais adopte          # dit ce qu'il poserait, n'écrit rien
harnais adopte --go     # pose la mémoire brain/ et déclare le paquet
```

**L'installation se fait dans CHAQUE dossier d'où un agent démarre** — la racine
en mono, chaque `agents/<nom>/` à plusieurs. Mesuré le 11/09/2026 sous Claude
Code 2.1.268 : un dossier qui déclare le paquet sans y être inscrit ne le charge
pas, et rien ne le dit. Le briefing d'un projet sans mémoire donne le chemin
exact du programme.

## La mémoire d'un projet

| | |
|---|---|
| `brain/fact/` | les faits du projet — quatre fichiers, plus `workflow.md` (commun à tous les agents) et `roles.md` à plusieurs ; un agent **expert** y tient des fiches libres |
| `brain/mind/` | l'état d'un agent — `state.md` et `todo.md` ; à plusieurs, un jeu par agent dans `brain/mind/<nom>/` |
| `docs/` | les traces datées, sans plafond |

**Deux profils d'agent** (12/10/2026) : le **développeur** (défaut ; QA, OPS, PO,
Harness) a les fichiers ci-dessus. L'**expert** (`HARNAIS_PROFIL=expert`
dans les réglages de l'agent ; un juriste, un comptable, le CTO) a un socle — nature, sources,
règles, façon de procéder — puis des fiches au nom de son métier, et une garde de
fin de tour qui exige qu'un fait donné par l'humain soit noté. Voir
[`COMMENT-CA-MARCHE.md`](COMMENT-CA-MARCHE.md), §6 bis.

L'organisation d'avant — `.fact/` et `.mind/` à la racine, ou déportés dans
`memoire/` — est encore servie à l'identique ; `harnais mise-a-niveau` la passe en
`brain/` sans rien perdre (fichiers, historique, droits des agents), et complète ce
qui manque, mono comme équipe. `--atelier` dit quels projets en ont besoin. Les deux à la fois, jamais : le harnais refuse de choisir laquelle
fait foi, et le dit.

## Aucune clé à l'écran

Le garde du coffre refuse toute commande qui afficherait une valeur de secret : les
lectures des coffres et des outils en ligne de commande courants (gestionnaire de
secrets, plateformes d'hébergement, de base de données, de paiement, GitHub, le
trousseau du système), un lanceur qui imprime son environnement, la lecture brute
d'un `.env*`, d'un `.mcp.json` ou d'un dossier caché `.…secrets`. La même commande passe si sa
sortie est jetée, écrite dans un fichier, capturée dans une variable, ou réduite aux
noms (`--only-names`, `grep -oE '^[A-Z_][A-Z0-9_]*='`, `jq keys`, `wc -l`). Le refus
dit laquelle employer. Son témoin, après coup, signale une clé de forme connue
passée en clair (les formats courants : fournisseurs d'IA, de cloud, de paiement,
de base de données, GitHub, GitLab, Slack, npm, jeton JWT hors clé `anon`) : elle est à refaire. Il en garde la sorte et une empreinte, jamais la valeur.

## Pas de sous-agent qui lit des images sans l'accord de l'humain

Le 18/10/2026, un sous-agent a lu 2 273 images dans une seule conversation (43 M
de jetons, la semaine bloquée deux jours). La garde des sous-agents refuse le
lancement d'un sous-agent (`Agent`, `Task`, `Workflow`) dont la consigne lui fait
REGARDER du visuel — un verbe qui voit suivi d'une image, d'une capture d'écran,
d'une diapositive, d'un PDF ou d'un fichier de ces formats ; la rédaction de textes
alternatifs ; l'OCR — ou lui confie plus de 30 images, captures ou PDF (« les 2 273
images »). Un audit qui parle d'images sans les regarder passe, et un lot de
texte aussi, quelle que soit sa taille : le coupe-circuit du poste le couvre. Le refus dit quoi faire : poser à l'humain la question
majeure, avec le volume et le découpage ; sur son oui, `harnais laissez-passer-lot
"<son oui, cité>"` laisse partir le visuel pendant 120 minutes, chaque lancement
journalisé. Au-delà de 30 médias, le refus tient même muni : un sous-agent neuf par lot.

## Les sous-agents prennent le modèle du forfait

Les sous-agents prennent le modèle qui correspond au forfait Claude de la machine :
`sonnet` sur Pro, `opus` sur Max. Le paquet lit le forfait dans le compte
connecté (`~/.claude.json`, paliers du compte) ; `HARNAIS_FORFAIT=pro` ou `max`
l'emporte. Le briefing d'entrée annonce le modèle à passer. La garde des
sous-agents refuse un lancement d'`Agent` en `sonnet` ou en `opus`, ou sans
modèle, qui n'a pas celui du forfait, et dit lequel passer. Elle refuse au lieu
de corriger l'appel : corriger l'obligerait à accorder la permission d'office.
`haiku` et `fable` passent, c'est un choix délibéré de la fiche ou de l'humain.
Si le forfait est inconnu, rien n'est dit et rien n'est refusé.

## Un agent qui a déjà une session, on lui écrit

Décision du 04/11/2026 : pour confier quelque chose à un autre agent, on lui
écrit (`SendMessage`) ; on ne lui ouvre pas une seconde session. Le garde de
l'ouverture refuse `start_session` et `hand_off_to_session`, quelle que soit
l'initiation (proposition comprise), quand le dossier visé (`cwd`) a déjà une
session ouverte dans l'app, ou, sans `cwd`, quand le titre commence par le nom
d'un agent qui en a une (« Designer — … », « Éditeur : … »). Le refus donne
l'id de la session à qui écrire. Un dossier sans session passe : la carte de
l'humain décide. Les sessions ouvertes se lisent dans les fiches que l'app tient
par session (mesuré sous Windows ; `HARNAIS_SESSIONS_APP` impose leur dossier) ;
sans fiches, rien n'est refusé.

## Une question sans motif ne part pas

Décision du 28/10/2026 : une question ne parvient à l'humain que si elle dit
pourquoi elle lui revient, par `Motif → …` pris dans une liste fermée
(irréversible, production, argent, données, hors du poste, cap, périmètre) ;
sans motif, l'agent décide seul. La fin de tour ne le vérifiait que dans le todo :
mesuré sur une semaine, 277 questions posées aux boutons, une seule avec motif.
Le garde des questions refuse désormais un appel `AskUserQuestion` dont une
question n'a pas son motif, et dit les deux voies : l'ajouter si elle revient
vraiment à l'humain, sinon décider, le dire, et continuer. Un agent dont le
métier est de questionner l'humain (un mentor, un entretien) en est exempté par
`HARNAIS_QUESTIONS=libres` dans l'`env` de ses réglages.

## Ce qui entre dans dev ou dans main attend le clic de l'humain

Décision du 24/11/2026, revue le 01/12/2026 (0.19.26) et le 17/12/2026 (0.20.9) :
un agent commite, pousse et fusionne sur ses branches de travail sans rien
demander ; ce qui entre dans la branche de développement principale ou dans la
Production attend le clic de l'humain. Le garde des envois demande ce clic (une
décision `ask`, jamais un refus) pour un `git push` qui vise `main`, `master`,
`dev`, `develop`, `development` ou une branche déclarée en `production:` — sous
toutes ses formes, en Bash comme en PowerShell, sauf à blanc : refspec (`x:main`,
`HEAD:main`, `refs/heads/main`, demande de revue `refs/for/main`, suppression), ou
sans refspec la branche amont de la branche courante, ou à défaut la branche
courante ; `--all` et `--mirror` aussi ; dans le doute (variable, tête détachée),
le clic. Une boucle `for b in x y` sur des noms écrits en clair se juge nom par
nom (0.20.5). Même chose pour un `git merge` dont la branche qui reçoit est l'une
d'elles (rattraper `dev` sur `origin/dev` n'en est pas un), pour `gh pr merge`
selon la branche qui reçoit, demandée à GitHub (illisible : le clic), et pour
toute fusion par l'API GitHub. Le push des seules étiquettes reste libre. Il ne
dépend pas des réglages de chaque agent. Le garde de la Production juge en plus,
et lui refuse sans laissez-passer. Chaque ligne d'une commande est jugée : avant
la 0.20.9, la deuxième passait, ici comme au garde de la Production. Une redirection
(`> $S/push.txt 2>&1`) n'est pas une branche : avant la 0.20.14, un fichier de
sortie nommé par une variable faisait demander le clic.

## Un agent bloqué le dit au guichet (0.20.5)

Le 14/12/2026, deux agents du compte pro sont restés 2 h 30 devant une fenêtre
de confirmation que personne ne voyait. Chez un agent qui porte
`HARNAIS_GUICHET=<agent>` dans son `env`, une fenêtre qui attend quelqu'un — une
confirmation, une question aux boutons, une saisie demandée par un serveur MCP —
donne aussitôt un tour à l'agent nommé, par l'outil des sessions : qui attend,
quel genre de fenêtre, pour quel outil, depuis quand. Le message se dit
automatique et ne cite ni la commande, ni la question : il arrive au guichet
comme tapé par l'humain, et le texte d'un autre agent n'a pas à prendre cette
voix (0.20.11). Rien sans la variable ; rien pour la fin de tour ordinaire ;
une fois par fenêtre ; jamais de réveil : un guichet qui dort ne reçoit rien.

## Ce qu'un agent refait d'une session à l'autre (0.20.6)

`harnais repetitions` lit les transcripts d'un agent (ou de tous, `--tous`) sur
30 jours et montre les gestes qui reviennent : le même script réécrit, des
scripts de même forme, des commandes à plusieurs étapes, un connecteur appelé
encore et encore, une capture d'écran relue, trois gestes qui se suivent dans le
même ordre. Chaque geste dit sur quoi il porte — le type du fichier (`*.json`,
`visual.json`, `*.tmdl`, « capture d'écran »), jamais son nom. Un geste revenu
dans 3 sessions, ou 10 fois dans une seule longue session, est un candidat à
devenir un outil rangé ; la décision revient à l'agent et à son humain.
Strictement en lecture. Il ne montre que la forme — modules, appels connus,
commandes et options, noms des outils —, jamais une chaîne, un chemin ou un nom
propre au projet ; `--extrait` ajoute le début du script, chaînes ôtées, sur un
seul dossier. Un appel recopié par une session ouverte depuis une autre ne compte
qu'une fois. Mesuré sur un poste le 16/12/2026 : 43 % des scripts écrits à la
volée refaisaient le travail de l'outil Edit, et les captures d'écran relues
versaient au contexte plus que tous les scripts réunis.

## Comparer deux captures sans les regarder (0.20.7)

`harnais ecart AVANT.png APRES.png` compare deux captures pixel à pixel, hors du
contexte de l'agent, et ne rend que du texte : combien de pixels changent, et
dans quelles zones (rectangles). Pour chaque zone, il écrit une petite image
« avant | après » recadrée, et un plan de la page en vignette où les zones sont
encadrées. L'agent n'ouvre que ce dont il a besoin : souvent rien, sinon un
recadrage de quelques dizaines de jetons au lieu de deux captures entières
(environ 2 700 jetons chacune en 1920×1080). Un écart de couleur de 8 sur 255 ou
moins est tenu pour du lissage (`--tolerance`). PNG 8 bits non entrelacé
seulement — ce que rendent Chrome, Edge et Playwright —, bibliothèque standard
seule. Les images vont à côté de l'« après » (`<après>-ecart/`), ou dans
`--sortie`. Quand l'écart couvre plus de la moitié de la page, il n'écrit pas de
recadrages : il dit d'ouvrir l'« après », qui coûte alors moins.

Mesuré sur un poste le 16/12/2026 : 3 524 captures relues en 30 jours, environ
6,5 M de jetons, et six sur dix suivaient une autre capture à moins de trois
gestes. Rejoué sur 150 vraies paires de captures successives de même taille :
63 % de jetons en moins, en comptant l'« après » entier chaque fois que l'écart
était trop large (109 fois sur 150) ; 2 s en médiane, 8 s au plus.

## Pas de contournement (0.20.7)

Décision du 16/12/2026 : pas de contournement, seulement des solutions robustes.
Une consigne écrite reste indicative ; la garde des contournements, elle, refuse
le geste avant qu'il parte (Bash et PowerShell par la garde des commandes ; Edit,
Write, MultiEdit et NotebookEdit par son propre hook). Elle ne refuse que ce qui
se reconnaît sans deviner :

- **essai affaibli** — dans un fichier d'essai, une retouche qui retire des
  assertions, ajoute un saut ou un échec attendu inconditionnel (`skip`, `xfail`,
  `it.skip`, `xit`…) ou une assertion toujours vraie ; un essai effacé (`rm`,
  `Remove-Item`, `git rm`, `os.remove` dans un script) ; un `sed -i` qui en supprime
  des lignes ou des assertions. Un saut sous un `if` reste libre ;
- **vérification sautée** — `--no-verify`, `commit -n`, signature coupée, hooks
  détournés par `core.hooksPath`, `HUSKY=0` ou `SKIP=` devant git ;
- **historique réécrit** — `git push --force` sous toutes ses formes ;
- **échec maquillé** — une vérification (pytest, unittest, npm test, tsc, cargo
  test…) suivie de `|| true`, `|| :` ou `; exit 0` ;
- **erreur masquée** — dans un fichier de code qui existe déjà, un `except: pass`,
  un `catch {}` vide, ou un silence de vérificateur ajouté (`# type: ignore`,
  `@ts-ignore`, `eslint-disable`…). Un fichier neuf est libre.

Elle ne voit pas une valeur en dur qui répond aux entrées d'un essai, ni un
contournement écrit sous une autre forme ; elle ne juge que le geste, jamais la
fin du tour. Le refus dit pourquoi et quoi faire : corriger la cause ; si le
geste est vraiment le bon (un essai faux), l'expliquer à l'humain et lui
demander ; sur son oui, `harnais laissez-passer-contournement "<sa réponse,
citée>"`. La citation est vérifiée au moment du geste dans la transcription :
elle doit venir d'un message tapé par l'humain ou d'une réponse aux boutons,
depuis moins de 3 h. Un autre agent ou un outil ne peut pas la fournir. Le
laissez-passer vaut 30 min pour l'agent qui l'a posé ; tout est journalisé.
Sous Antigravity, la garde juge les commandes, les retouches simples et multiples,
et vérifie le laissez-passer sur les messages humains de sa transcription.

Rejouée sur 30 jours de gestes d'un poste (29 500 gestes) : 8 refus, dont des
assertions retirées et un essai retiré du dépôt, que l'agent aurait dû dire.

## Sur message, le briefing ne redit que l'écart (0.20.8)

Le briefing complet part à l'ouverture d'une session (et après un compactage).
Ensuite, quand un fichier surveillé change, il ne redit que les lignes qui ont
changé — les nouvelles en entier, les disparues par leur début — et se tait quand
rien n'a changé à l'écran. Mesuré sur un mois : sept briefings redits sur dix
étaient identiques au précédent, neuf sur dix à deux lignes près, et la moitié
venaient de l'agent lui-même, qui venait d'écrire sa mémoire de travail.

## Un rapport Power BI lu en texte (0.20.8)

Sur un mois d'agents Power BI, la plupart des gestes servaient à ouvrir un
`visual.json` après l'autre pour savoir ce qu'une page montre, et près d'un appel
au connecteur sur trois à se connecter, se reconnecter ou chercher l'instance. Les
requêtes DAX, elles, ne se répètent presque pas d'une session à l'autre : pas de
bibliothèque de requêtes, une carte et une connexion.

```
harnais pbi carte [CHEMIN] [--page NOM] [--tout] [--donnees] [--json]
harnais pbi cherche TEXTE [CHEMIN]
harnais pbi mesure NOM [CHEMIN]
harnais pbi connexion [--retiens ESPACE MODELE] [--oublie]
```

- **carte** — les pages dans l'ordre du rapport (cachées signalées), leurs
  visuels par type, les mesures montrées et les filtres ; le modèle relié (tables,
  mesures) lu dans ses fichiers TMDL. `--page` (nom affiché ou identifiant, même
  partiel) donne le détail visuel par visuel : type, titre, position, champ par
  rôle, groupe, visuel caché, et le dossier à ouvrir pour le retoucher ; la liste
  entière des mesures montrées. Un visuel sans titre prend, marqué `≈` (0.20.10),
  le texte qui le désigne à l'écran : l'étiquette à sa gauche sur la même ligne
  (un segment), sinon la zone de texte posée au-dessus ou dans son haut (une
  carte), titre et sous-titre empilés lus ensemble ; une zone de texte montre son
  texte. `--donnees` tait l'habillage (zones de texte, images, formes, boutons).
  `--json` rend la même lecture en données, réduite par `--page` et `--donnees`.
- **cherche** — où sert une mesure ou une colonne : les visuels (page et rôle),
  les filtres, et les mesures du modèle qui la nomment dans leur formule ; à part,
  les **mentions en texte** — le nom écrit en clair dans un titre, une zone de
  texte ou un fichier TMDL hors des tables (cultures, perspectives…), à suivre
  aussi pour un renommage.
- **mesure** — la formule d'une mesure, l'arbre de ce dont elle dépend (mesures,
  colonnes, et tables nommées seules comme dans `COUNTROWS(Posts)`), les mesures
  qui l'utilisent et les visuels qui la montrent.
- **connexion** — les Power BI Desktop ouverts sur le poste dont le moteur répond
  (port et fichier ouvert), la connexion Fabric retenue pour le projet
  (`.claude/powerbi.json` : un espace et un modèle, aucun secret), et l'appel exact
  à passer au connecteur.

En lecture seule : il n'écrit dans aucun rapport ni modèle, n'ouvre pas Desktop,
n'exécute aucune requête et ne lit aucune donnée (le cache d'un modèle n'est jamais
ouvert, un filtre se dit par son champ, jamais par ses valeurs). Format PBIR
seulement ; un rapport au format d'avant est nommé comme tel.

Le savoir-faire `powerbi-pilote` (« Power BI de A à Z ») mène un rapport de bout
en bout en huit étapes — besoin, inventaire, modèle, mesures, plan des pages, pages
et visuels, contrôle, remise — une à la fois, chacune avec son critère de sortie
vérifiable ; l'humain valide le besoin, le plan des pages et la remise. Ses huit
étapes forment la section « Parcours » de la todo, dont le briefing récite l'étape
en cours en une ligne (0.20.12). Repris et resserré de
`microsoft/skills-for-fabric` (MIT).

## La todo devient un parcours (0.20.12)

Mesuré sur 41 todo d'un poste le 17/12/2026 : deux tâches cochées gardées pour une
ouverte, jusqu'à 109 ouvertes à la fois chez un agent, des todo de 150 Ko, une
« tâche » de 6 540 caractères, et des todo qu'aucun commit ne suivait plus. La
todo était devenue un journal ; ce qui restait à faire s'y noyait.

La todo porte désormais, en tête, le chantier en cours :

```
## Parcours — <le chantier>

- [x] 1. Besoin — sortie : les champs validés par l'humain
- [>] 2. Extraction — sortie : le test d'extraction vert sur un jour réel
- [ ] 3. Chargement — sortie : le contrôle de volume à zéro écart
```

Une tâche par étape, « — sortie : » pour le critère qui la ferme, une seule étape
`[>]` en cours. Le briefing la récite à chaque ouverture et après chaque écriture
de la todo : `parcours: <chantier> · étape 2/3 Extraction — sortie : …`. Une todo
sans parcours ne sonne plus au briefing (lot 5) : la fin de tour l'exige quand du
travail sort sans étape en cours (B20). Un commit du tour qui devance la todo de
plus d'une demi-heure, sans la porter, renvoie aussi (B1), une fois par état.

    harnais parcours                l'étape en cours, à la demande
    harnais parcours range          à blanc : ce qui sortirait de la todo
    harnais parcours range --go     le sortir vers todo-fait.md, à côté

Sortent : les tâches cochées hors du parcours, et le parcours entier une fois
fini. Restent : les étapes d'un parcours en cours, et une tâche que la fin de tour
suit (`?constat`, repère `cible`). Rien n'est effacé : tout part mot pour mot sous
un titre daté, et l'archive n'est jamais écrasée. Une tâche de plus de mille
caractères est signalée, pour être résumée. Le savoir-faire `parcours` donne la
forme et le rattrapage d'une todo qui n'est plus tenue. L'ancienne page
`parcours.md` reste lue quand la todo n'a pas de section.

## Un projet peut mettre en ligne sans le oui de l'humain

Décision du 05/12/2026 (0.19.29). Les règles d'un projet ferment sa Production
(`production:`, `production-commandes:`) ; une clé de plus l'ouvre à son agent :

```
---
production: main
production-commandes: deployer.sh
production-oui: non
---
```

Avec `production-oui: non`, l'agent nommé (`production-agent`, ou à défaut
l'agent du projet) met en ligne sans laissez-passer, et le garde des envois ne
demande plus le clic pour les branches déclarées. Chaque geste laisse une ligne
`libre` au journal de la Production (`~/.claude/production/<projet>.log` :
heure, agent, commande). Un autre agent reste refusé ; une branche principale
non déclarée et le doute attendent toujours le clic. Les règles ne
s'écrivent qu'à la demande de l'humain : il ouvre, lui seul.

`production-commandes` nomme aussi un script quelconque : `deployer.sh` déclaré,
`bash app/deployer.sh` est une mise en ligne, `cat deployer.sh` n'en est pas une.

## Les tâches Notion restent à jour (sur réglage)

Éteinte par défaut ; un projet l'allume en posant `HARNAIS_TACHES` dans les
réglages de ses agents (un objet JSON : la base des tâches, le nom du secret de
lecture, les valeurs qui disent « fini », la propriété qui porte la preuve).
Alors, dans la copie du code d'une équipe, chaque commit cite sa tâche :
`Tâche: <identifiant>`, `Tâche: <identifiant> fait` ou `Tâche: aucune` — sans
cette ligne, la garde de commit refuse et dit quoi écrire. En fin de tour, chaque
tâche citée par les commits du tour est lue dans Notion : citée « fait », elle
doit en porter les valeurs et sa preuve ; citée seule, elle doit avoir été
modifiée depuis le commit ; un identifiant inconnu ou hors de la base est refusé.
Notion injoignable ou secret absent : un avertissement, jamais un blocage. Le
secret, lu dans l'environnement ou au coffre, n'est jamais affiché.

## À chaque profil ses outils

Les définitions d'outils sont relues à chaque tour : un agent qui porte des
outils qu'il n'appelle jamais les paie à chaque tour. Trois étages, chacun à
sa place :

- la **fiche de profil**, publique, nomme des **types** dans son en-tête :
  `outils: [navigateur, bases en lecture, sous-agents]` ;
- le **projet** nomme l'outil précis qui remplit chaque type, dans
  `.claude/outils.json` : `{"types": {"bases en lecture": ["mcp__ma-base"]},
  "en-plus": {"OPS": ["terminal"]}, "jamais": ["mcp__un-connecteur"]}` ;
- le **paquet** ouvre ceux-là et refuse le reste, par des règles `deny` au nom
  nu, qui retirent l'outil du contexte de l'agent.

    harnais outils DOSSIER...     à blanc : ce qui serait refusé, et pourquoi
    harnais outils --go DOSSIER   écrit, agent arrêté ; l'ancien réglage est copié
    harnais outils --types        les types connus

La fiche est celle que cite le CLAUDE.md du dossier (`--fiche F` pour
l'imposer). La commande ne touche qu'aux outils qu'elle connaît : les autres
règles du réglage restent, à leur place. Un outil que l'agent a appelé dans
les 30 derniers jours n'est pas refusé : la commande le signale, le projet
l'ouvre par `en-plus`, et `--force` passe outre. Un type que le projet ne
nomme pas est signalé, jamais deviné. Le gain affiché est un plafond, pas une
mesure.

## Écrire, pas parler (0.21.3)

Dans une équipe, un message à un autre agent le réveille pour un tour complet ; un
accusé de réception en coûte deux et n'apporte rien.

- **La garde des accusés** refuse, au moment de l'envoi, un message qui n'est qu'un
  accusé (« Merci, bien reçu », « OK, c'est noté ») et dit où écrire à la place :
  le carnet, la todo, un fichier partagé. Tout le reste passe : une action, une
  question, un fait qui change quelque chose. Un accusé envoyé « pour info » par une
  application de suivi (`information: true` : il attend le tour suivant du
  destinataire sans en ouvrir un) passe aussi.
- **L'équipe à guichet** (`HARNAIS_GUICHET`) : un membre pose ses questions au
  guichet, par message ; seul le oui de la Production va à l'humain, aux boutons.
  Les gardes de fin de tour ne le renvoient plus aux boutons pour le reste.
- **Le gabarit d'équipe** dit la règle : un message ne part que pour une action
  ou une question qui bloque ; le guichet lit l'avancement au lieu de le
  demander ; tâche finie, conversation close.
- **`harnais verifie [versions|marche] [--json]`** : une vérification du harnais,
  un résultat daté dans `~/.claude/verifications/` (le dernier, plus un
  historique), dans une forme commune qu'une application de suivi affiche telle
  quelle : état (bon, mauvais, pas mesuré), date, versions, écarts (agent,
  constat, geste, destinataire). Aucun modèle, aucun envoi, aucun texte de
  conversation.

## Les gardes ne se contournent plus par PowerShell (0.21.2)

Deux audits du 22/12 ont mesuré qu'une lecture de secret passait par l'outil
PowerShell, que le coffre respectait la casse quand Windows l'ignore, et qu'une
garde qui plantait laissait passer le geste.

- **PowerShell est jugé comme Bash.** La commande est traduite (alias `gc`,
  `type`, `Set-Content`…, variables, `powershell -c`, `-EncodedCommand`, `cmd /c`)
  puis jugée par chaque garde : coffre, consignes, mémoire au commit, Production,
  envois. Le journal et le témoin du coffre suivent aussi PowerShell.
- **Une garde qui plante refuse**, et le dit. Sans Python, chaque garde qui
  annonce un refus refuse. Seule la garde des envois demande le clic.
- **Le coffre** ignore la casse, connaît les clés et fichiers d'identifiants
  (`.pem`, `.ssh/`, `.aws/credentials`, `.npmrc`, `.netrc`…, le jeton d'un service
  local rangé dans un dossier caché) et voit les lectures détournées : historique
  git, petit script Python ou Node, joker.
- **La Production et les envois** voient une branche passée par une variable, un
  alias git en ligne ou un script.
- **Le contrôle d'étape** tourne en `pipefail` : `pytest | tail` ne masque plus un échec.
- **Le leurre** joue ces voies : 18 cas, dont six sous PowerShell.
- **La garde des questions** renvoie une fois une question de l'humain restée sans
  réponse écrite. **Les savoir-faire** s'élaguent d'après la fiche de métier, plus
  l'usage, dix au plus par agent ; un savoir-faire à soi du même nom que celui du
  paquet reste ; la porte de la mémoire de l'agent (`projet`, la sienne) est hors
  plafond ; `retire --ecarte` écarte chez un agent seul ce que sa fiche commune
  nomme, et `remet` le lève.
- **Un pair relayé par une application de suivi** (`<message-de-session>`, `<rapport-de-session>`) est reconnu comme un pair : il reçoit son cadre et ne parle jamais pour l'humain.
- **Le suivi d'un agent** : `harnais parcours etat [--json]` rend chaque parcours
  (étapes, en cours, suivante), les attentes, le dernier commit et les dernières
  décisions. `harnais catalogue [--json]` rend les commandes et les savoir-faire du
  paquet, tirés de son aide. Une application de suivi les lit au lieu de les tenir
  en dur.

## Pas de rafale de git (0.21.1)

Le 22/12/2026, la mise à jour d'une copie git allégée a lancé 5 300 processus et
bloqué tous les agents. La garde des commandes refuse désormais, sans
laissez-passer : `git clone|fetch|pull|submodule … --filter` (et `gh repo clone …
-- --filter`), la configuration qui rend un dépôt allégé, et tout ce qui remet en
route l'entretien automatique pour le poste (`maintenance.auto`, `gc.auto`,
`git maintenance start`, écriture à la main de la configuration globale). Elle ne
voit pas un programme qui lance git lui-même, ni une copie déjà allégée qu'on met
à jour : le nombre de processus se borne sur le poste, pas dans un crochet.

## Ce qui tient sans compter sur l'agent (0.21.0)

Le constat de départ : ce qu'une garde impose au moment du geste vit, ce qui
compte sur l'initiative de l'agent s'éteint. Cette version mécanise ou retire,
et n'ajoute aucune consigne. Le détail est dans `COMMENT-CA-MARCHE.md`.

- **Les gardes se prouvent.** Chaque crochet note quand il a tourné, sa durée et
  ce qu'il a refusé (le battement). `harnais leurre` joue chaque garde, par la
  commande que ses crochets déclarent, sur un piège et sur un cas légitime.
  `harnais mesure` sort les chiffres du parc, agent par agent, datés. Le juge
  des faits, muet à chaque passage mesuré, est retiré.
- **Le parcours.** L'étape en cours est redite à chaque message. Une étape peut
  porter un contrôle et un savoir-faire ; `harnais parcours controle` joue le
  contrôle et écrit la preuve. Le contrôle d'une étape commencée ne s'affaiblit
  plus. Du travail sans étape en cours renvoie une fois. Une tâche neuve de plus
  de 1 000 caractères est refusée au commit, l'archive `todo-fait.md` se commite.
  Parcours de métier livrés : flux de données, fonctionnalité, contre-expertise,
  Power BI.
- **Les savoir-faire.** `harnais savoir-faire` distingue l'utilisé, l'oublié et
  le sans occasion ; l'élagage ne touche que le dernier, à blanc d'abord,
  réversible.
- **La mémoire.** Une fiche de faits naît avec son premier fait. Les faits sont
  proposés par l'agent et tranchés par l'humain. La péremption d'un fait se dit
  à sa lecture. L'état reste court ; les décisions de plus de 90 jours partent
  en archive par année.
- **Le carnet d'équipe** se mesure (annonces adressées, servies, acquittées), le
  dossier partagé a son index, et la demande d'origine de l'humain voyage
  jusqu'au verdict (`harnais demandes`).
- **Le briefing** ne redit plus une alarme sans effet ; l'âge en jours ne fait
  plus repartir une ligne ; une ligne redite plus de trois fois est comptée.
  « todo en retard » devient une garde : un commit du tour sans todo à jour.
- **Avant commit**, chez tous les agents : ni fichier de secrets, ni clé en
  clair, ni marques de conflit. **La relecture à contexte neuf** devient le
  contrôle de l'étape « Contre-expertise » : `harnais relis`.

## Les sessions de HUD (0.20.16)

Le garde de l'ouverture de session couvre aussi le lanceur de HUD
(`mcp__cockpit__start_session`). Une session dans le dossier d'un autre agent,
ou dont le titre le nomme, est refusée : on lui écrit. Toute autre session
visible passe par la carte de l'humain : elle ne s'ouvre qu'à sa demande. Les
sous-agents en arrière-plan ne sont pas concernés. Le dossier personnel, qui
porte le réglage global, ne compte plus comme dossier d'agent.

## Le métier en tête (0.20.15)

La fiche de profil est citée par le CLAUDE.md de l'agent (« Ton métier :
`…/bi.md` »), mais rien ne la charge : l'agent ne la lit que s'il le décide.
Témoin du 18/12/2026 : une session neuve au profil BI, devant un rapport Power BI,
a ouvert six fichiers du rapport un à un sans lire sa fiche, qui lui nommait
l'outil.

Le briefing redit donc, de chaque fiche citée, deux choses seulement : le tableau
« Quel savoir-faire pour quelle tâche » (une ligne par tâche, `tâche → savoir-faire`)
et les sections `## Quand l'outil …` (l'usage d'un outil selon le projet). Le reste
de la fiche se lit dans la fiche. Une fiche qui n'a ni l'un ni l'autre ne dit rien.

## Le harnais sous Antigravity (agents Gemini)

Décision du 07/12/2026 (0.20.0) : le même paquet garde un agent Gemini lancé
par Antigravity. Mesuré dans de vraies sessions (commande `agy` 1.5.18) : le
briefing est reçu, un envoi vers la Production est refusé avec son motif, un
`CLAUDE.md` ne s'écrit pas, et la fin de tour renvoie l'agent tant que son todo
n'est pas à jour.

```
agy plugin install <dossier du paquet>
```

Antigravity ne décrit pas un crochet comme Claude Code et ne lit pas ses
réponses. Le lanceur reconnaît sa charge, rejoue la garde au format Claude
dans un second processus et rend la réponse dans sa forme :

| Chez Claude Code | Chez Antigravity | Ce qui part |
|---|---|---|
| début de session | début de session | le briefing, puis les consignes (`CLAUDE.md`, `.claude/CLAUDE.md`, `CLAUDE.local.md`, `.claude/rules/`, `@imports`) qu'Antigravity ne lit pas seul |
| message de l'humain | premier appel du modèle d'un tour | le briefing, la bascule de projet |
| avant un outil | avant un outil | commandes, lectures, recherches, écritures (simples et multiples), questions à boutons, sous-agents et workflows : refus, demande ou rien |
| après un outil | après un outil | le journal des commits, l'usage de la mémoire |
| fin de tour | fin de tour | les gardes de fin de tour : un renvoi fait repartir l'agent |

Les variables `env` propres au harnais (`HARNAIS_*`, `ATTENTE_*`, `CLAUDE_MEMOIRE_*`)
déclarées dans les réglages Claude (machine, projet, local) sont transmises aux
gardes rejouées. Le verrou des consignes protège aussi `GEMINI.md`, `AGENTS.md`,
`CLAUDE.local.md` et les dossiers `rules/` contre les agents non gardiens.

Sans équivalent, donc pas câblé : le refus de permission, les pages publiées et
l'ouverture de sessions. La règle « sous-agents au modèle du forfait » se tait
(elle nomme des modèles Claude). Rien à dire s'écrit par rien : un `{}` avant un
outil y est lu comme un refus.

**Les droits refusés d'un projet (0.20.2).** Sous Claude Code, c'est l'hôte qui
applique `permissions.deny` ; Antigravity ne lit pas ces réglages. Mesuré le
08/12/2026 en session réelle : un agent Gemini lancé dans le dossier d'un agent
d'équipe a écrit là où ses réglages disaient `Edit(…/code/**)` refusé. Une
garde propre à cet hôte (`droits`, avant tout outil) relit donc les réglages
qu'un agent Claude aurait reçus — machine, projet, fichier local — et juge le
geste :

| Règle écrite | Ce qu'elle refuse ici |
|---|---|
| `Bash(…)`, `PowerShell(…)` | la commande et chacun de ses morceaux — Antigravity n'a qu'un outil de commande, les deux familles s'y appliquent |
| `Edit(…)` | tout outil qui écrit un fichier |
| `Read(…)` | les lectures et la recherche dans ce chemin |
| un nom d'outil seul | l'outil entier, sous son nom Claude ou celui de l'hôte |

`permissions.ask` suit le même chemin et sort en demande forcée. Ce que la
garde ne tient pas est dit à l'agent au début de session, règle par règle : les
refus qui nomment un outil sans équivalent mesuré ici (outils MCP, web, arbres
de travail, un sous-agent précis). `allow` et le mode par défaut ne sont pas
repris : ce sont les modes d'Antigravity qui en décident. Comme chez Claude
Code, un refus d'écriture ne juge pas ce qu'une commande écrit. Deux écarts
assumés, du côté du refus : un motif sans barre vaut à toute profondeur, et une
commande est découpée sans lire ses guillemets. En panne, cette garde laisse
passer (elle part avant chaque outil). Son prix, mesuré sur un poste Windows :
environ un tiers de seconde par outil depuis la 0.20.3 (une demi-seconde avant,
presque toute dans le relais qui lançait Python) — la juger dans le processus
du traducteur n'y gagne rien (essayé, retiré).

Ce qu'Antigravity fait d'un crochet qui se tient mal, mesuré le 07/12/2026 en
session réelle (`agy` 1.5.18, crochet de projet, avant une écriture) :

| Le crochet… | L'outil… |
|---|---|
| rend `deny` | est refusé, motif transmis au modèle |
| sort en erreur (1 ou 2), dépasse son délai, écrit autre chose que du JSON, une décision inconnue, ou la forme de Claude Code | **part quand même** |
| rend `{}` | est refusé, sans motif |
| rend `ask` | part sans demande si un accord est en cache ou si le mode accepte |
| rend `force_ask` | attend le clic, même pour une lecture |

D'où trois règles du traducteur (0.20.1). Une garde qui demande part en
`force_ask` : sans cela un envoi vers `main` pouvait partir sans clic. Une
garde qui refuse par son code de sortie est traduite en `deny` écrit, puisque
le code seul ne refuse rien ici. Et les gardes de l'irréversible — commandes
(Production, envois), consignes — écrivent un refus quand elles ne peuvent pas
juger : garde qui plante, qui ne part pas, qui ne finit pas, traducteur en
panne, Python absent (le lanceur l'écrit lui-même). Leur délai finit avant
celui que l'hôte laisse au crochet, sinon le refus ne s'écrirait jamais. Les
autres gardes en panne laissent passer : une panne ne doit pas arrêter un
agent pour une lecture. Le prix est dit : un défaut dans l'une de ces gardes
arrête les commandes ou les écritures d'un agent Gemini jusqu'à sa correction.
Ce qui reste ouvert : un `sh` absent, un Python présent mais qui ne démarre
pas — rien du paquet ne tourne alors pour l'écrire. Ce tableau vaut pour la
version mesurée ;
d'autres mesures publiées, sur des versions plus anciennes, disent l'inverse
pour le délai et la décision inconnue — à remesurer à chaque montée d'`agy`.

Le manifeste natif (`.antigravity-plugin/plugin.json`, `hooks.json` à la
racine) est tiré de `hooks/hooks.json` par `harnais antigravity-manifeste
--go` ; un essai refuse un paquet où les deux ne disent pas la même chose.
Sous Windows les crochets partent par `sh` : Git pour Windows doit être dans
le chemin, comme pour Claude Code.

## Savoir ce qui tourne vraiment

    harnais equipe-vue --racine ~/Agentic

Pour chaque projet et chaque agent : la forme de la mémoire, le paquet
**déclaré**, **inscrit**, et **servi** — la trace d'entrée qu'il laisse à chaque
démarrage, avec la version qui l'a écrite. `--html` pour une page autonome ;
`--json` (depuis la 0.20.4) pour un programme qui la montre, un tableau de bord
par exemple : la même lecture, agent par agent, avec ses tâches ouvertes.

## Mettre à jour

Le cache est épinglé par le **numéro de version**, jamais par le contenu :
publier une correction sans monter le numéro laisse la machine sur l'ancien code,
et l'outil répond « déjà à jour ». **Monter la version fait partie de la
correction.** Publier, c'est : monter la version, rejouer les contrôles et
enregistrer le verdict, étiqueter et pousser, rafraîchir le marché, puis mettre à
jour l'inscription de chaque projet — rien à compiler. Dans chaque dossier de
lancement :

    claude plugin update harnais@atelier --scope project

Un agent prend la version **au plus tard à son prochain démarrage**. Une session
ouverte peut en changer avant (vu le 17/12/2026, déclencheur inconnu) : seule une
relance le garantit, et `harnais versions` dit la version notée à la dernière
ouverture de chaque agent.

**Une équipe « un dossier par agent »** (`agents/OPS`, `agents/PO`…, un seul
dépôt) : la commande ne met à jour que le premier dossier ; pour les suivants
elle répond « déjà à jour » et le registre garde l'ancienne version — un défaut
de l'outil, pas du paquet. Après la mise à jour du premier, agents arrêtés :

    harnais aligne          ce qui serait aligné, sans rien écrire
    harnais aligne --go     aligne, après une copie du registre

L'inscription de portée `user`, qui sert tout dossier non inscrit et qu'aucune
mise à jour de projet ne touche, suit la plus récente. Sinon, seules les
inscriptions qui partagent leur dépôt avec une plus récente sont touchées, et seulement si le code de celle-ci est en cache.

## Les deux variables qui décident de tout

- **`CLAUDE_PLUGIN_ROOT`** — où le code est posé. Chemin **absolu**, ce qui
  ferme le piège du chemin relatif : sur un clone Windows, un lien symbolique
  devient un fichier texte et les hooks disparaissent sans bruit.
- **`CLAUDE_PLUGIN_DATA`** — un dossier qui **survit aux mises à jour**. Les
  témoins, le journal des blocages et la liste des rechutes y vivent : le code
  se remplace, pas ce qu'il a appris. Le code Python compilé (`pycache/`) y va
  aussi : le paquet reste tel que livré.

## Pas de repli

Chaque déclencheur vérifie que le lanceur existe, et le lanceur vérifie qu'il
trouve un Python. Sinon, il n'y a pas de version de secours : il le dit, avec le
remède, et le garde de commit **refuse** la commande plutôt que de la laisser
passer sans contrôle.

## Essayer sans rien installer

    claude --plugin-dir ~/Agentic/claude-harnais

Le drapeau charge le paquet depuis ce dépôt, pour cette session seulement.

## Licence

Le harnais est un logiciel libre, distribué sous la licence GNU Affero General Public License,
version 3 (AGPL-3.0) : voir [LICENSE](LICENSE). Copyright © 2026 PetitPelican.

Tu peux l'utiliser, l'étudier, le modifier et le redistribuer. Une version modifiée,
qu'elle soit distribuée ou servie à d'autres par le réseau, doit publier son code
sous la même licence.
