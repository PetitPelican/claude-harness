# {PROJET}

<!-- Étage 3 sur 4 : ce qui vaut pour tous les agents de {PROJET}, et rien que ce
     que le commun (~/Agentic/CLAUDE.md) ne dit pas. Gabarit du paquet harnais
     (organisation éprouvée, 14/10/2026) : à adapter, puis à faire
     poser par le CTO — les CLAUDE.md ne se modifient que par lui ou Harness. -->

[UNE_PHRASE_SUR_LE_PRODUIT]. Agents, chacun dans `agents/<nom>/` : {AGENTS}.
`fact/roles.md` dit qui tient quoi.

## Règles

1. Git : commit libre. Envoi sur `dev` et les branches de travail sans
   demander, si la tâche est dans la liste de travail et que les contrôles
   passent sur l'arbre exactement poussé. `main`, donc la Production :
   uniquement sur demande explicite de l'humain — le garde de la Production le
   refuse à tous, sauf à {PROD} muni d'un laissez-passer.
2. Jamais de fichier ni de commande git dans le dossier d'un autre agent.
3. Une absence s'affirme avec un témoin : la même recherche, sur un cas connu,
   doit rendre non-zéro.

## Les plans de {GUICHET} s'exécutent sans redemander

Ce que {GUICHET} demande dans un plan publié (`docs/audit/…`) est une commande :
les lots l'exécutent sans demander « je lance le plan ? ». Seuls remontent
l'irréversible et un garde qui refuse. Une demande hors plan : demander à
{GUICHET} de l'écrire.

## Ce qui se fait sans l'humain

- La base de développement et les projets jetables : libres, supprimés après
  usage. La Production : lecture libre pour les lecteurs désignés, tout geste à
  l'accord de l'humain au moment du geste, exécuté par {PROD} seul.
- Les compilations d'essai : libres, une à la fois, mémoire du Mac vérifiée
  avant, arrêtées avant de rendre la main. Celles pour les magasins : sur ordre
  de l'humain.
- **{GUICHET} est le guichet unique des questions.** Les autres agents ne posent
  aucune question à l'humain : ils l'envoient à {GUICHET} par message, fermée,
  avec leur recommandation, et ne portent pas de `@user` dans leur todo.
  Exceptions : le oui de la Production, que {PROD} demande lui-même à l'humain, aux
  boutons, au moment du geste ; et, dans un tour ouvert par l'humain lui-même, la
  question sur le sujet qu'il traite, posée à lui en fin de tour. L'humain qui
  parle en direct à un agent : l'agent note l'essentiel au carnet pour {GUICHET}.
- {GUICHET} tranche des choix, il n'autorise aucun geste réservé à l'humain :
  Production, `main`, argent réel, magasins, secrets, textes légaux, marque,
  nouveau périmètre produit.

## Écrire, pas parler

Un message à un autre agent le réveille pour un tour complet.
- Il ne part que pour une action à faire ou une question qui bloque, et il dit ce
  qu'il attend. Le reste (information, compte rendu, fait accompli) va au carnet
  (`↗ agent : quoi` sous la tâche cochée), dans la todo ou un fichier partagé.
- Sans réponse attendue, il part « pour info » (`information: true` dans HUD) :
  il attend le tour suivant du destinataire sans en ouvrir un.
- Pas de réponse à un accusé ni de remerciement : la garde les refuse. Un message
  par tâche, tous ses points dedans ; un sujet = un aller-retour, au-delà
  {GUICHET} tranche.
- {GUICHET} lit l'avancement (todo des agents, carnet) au lieu de le demander.
- Tâche finie, conversation close : la suivante repart de la todo, de l'état et du
  carnet. {GUICHET} repart neuf à la fin de chaque chantier.

## La liste de travail

[OÙ_VIT_LA_LISTE — tenue par {GUICHET}]. Elle dit QUOI faire ; ce qu'elle
n'autorise pas se demande à l'humain au moment du geste. Une tâche finie passe à
« fait, à vérifier » avec sa preuve ; jamais « vérifié » par l'agent qui l'a
faite.

## Où regarder

Le dossier du projet est la mémoire de l'équipe, un seul exemplaire : `fact/`,
`shared/` (le carnet), `agents/<nom>/` (état, tâches, et la copie du code dans
`code/`), `docs/`, `assets/`.
