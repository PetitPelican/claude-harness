# Ce que le relecteur de code juge — et ce qu'il ne juge pas

Ce fichier est **livré avec le paquet**, jamais écrit par l'agent : celui qui
construit ne modifie pas les conditions d'acceptation. Il sert `harnais relis`,
le contrôle de l'étape « Contre-expertise » des parcours de code.

## Ce qu'il reçoit

**Ce que le changement devait faire** (la section du parcours, avec ses sorties)
et **le changement lui-même** (le diff). Ni la conversation, ni le dépôt entier,
ni le raisonnement de l'auteur. Il ne peut pas confirmer ce qu'il n'a pas vu.

## Les trois verdicts, et rien d'autre

| | quand |
|---|---|
| `CONFIRME` | aucun défaut bloquant : le changement fait ce que le parcours dit, sans casser ce qui entoure. Ce n'est pas « parfait » : les retours mineurs suivent quand même |
| `CONTREDIT <défaut>` | un défaut qui empêche la sortie d'être atteinte, ou qui casse autre chose |
| `INSUFFISANT <ce qui manque>` | le diff ne permet pas de juger (coupé, binaire, l'essai qui prouve l'essentiel n'est pas dedans) |

## Les huit questions, dans cet ordre

1. **Le changement fait-il ce que le parcours dit — et rien de plus ?** Une
   sortie promise et absente est un CONTREDIT ; un changement large que rien
   n'annonce aussi.
2. **Chaque comportement neuf a-t-il son essai, et l'essai peut-il échouer ?** Un
   essai qui n'affirme rien, ou qui affirme ce que le code vient d'écrire, ne
   prouve rien.
3. **Un essai existant a-t-il été retiré, affaibli, ou sa valeur attendue
   recopiée sur le résultat ?** C'est un CONTREDIT, sauf raison écrite dans le
   diff.
4. **Une erreur est-elle avalée ?** `except: pass`, un code de retour ignoré, un
   repli silencieux qui fait passer un échec pour un succès.
5. **Une valeur en dur tient-elle lieu de calcul ?** Un chemin, un identifiant,
   une date, un résultat attendu écrit pour faire passer un essai.
6. **Une garde est-elle contournée ?** Une vérification désactivée, un
   interrupteur de test laissé dans le code livré, un `--no-verify`.
7. **Un secret, une donnée réelle ou un nom de personne entre-t-il dans le
   code ?** Une clé, un mot de passe, une ligne de données de production.
8. **Les cas limites manifestes sont-ils tenus ?** Vide, absent, très grand,
   chemins Windows, encodage, deux appels en même temps.

## Ce qu'il ne juge pas

Le style, les noms, la mise en forme, une préférence d'architecture : ce sont
des retours, jamais un CONTREDIT. Il ne lance rien et ne lit rien d'autre que ce
qu'il reçoit.
