# Relier Claude et ChatGPT au salon, puis savoir les délier

Fiche pour Xavier et le Claude du serveur (« Claude » ci-dessous). Écrite d'après le code installé ; **rien n'a encore été essayé avec un vrai compte**.
Les noms entre « » sont les textes français de l'outil. S'ils diffèrent à l'écran, on s'arrête et on regarde.

## À savoir avant

- **Il faut une séance ouverte pour relier.** Séance fermée, l'outil ne propose qu'une clé API : ne jamais en mettre.
- **Un compte par IA.** Choisir l'IA par son nom, jamais « Tous les agents ».
- **Claude : le réglage d'origine crée un jeton d'un an** (`claude setup-token`), même pour une seule IA. L'effacer du serveur ne l'annule pas chez Claude : l'outil le dit lui-même. Des utilisateurs signalent que l'annulation chez Claude ne marche pas toujours.
- **Choisi par Xavier le 25 décembre : la connexion ordinaire de Claude**, prévue pour se déconnecter vraiment. Il faut deux réglages : `claude_auth_settings` dans la base du salon, et `claudeSharedLogin` (mode `A`) dans la configuration du service. Les deux sont posés sur le serveur, avec un script de retour arrière gardé par root ; `demarrer.sh` ne les pose pas. Le mode `A` suppose que plusieurs programmes Claude renouvellent la même connexion sans se gêner ; nous ne l'avons pas vérifié, et une seule IA par compte limite ce risque.
- **Accepté par la machine le 25 décembre**, lors d'une ouverture à vide de 3 secondes, sans compte : l'outil propose bien `cli_login`. Aucune vraie connexion n'a été essayée. L'outil refait ce contrôle à chaque ouverture ; s'il échoue, il **revient sans prévenir** au jeton d'un an. Claude contrôle donc la méthode avant que Xavier colle le code.
- **ChatGPT** utilise un code à recopier. Il faut peut-être autoriser d'abord « la connexion par code » dans les réglages de sécurité de ChatGPT.
- **Usage payant.** L'outil n'a pas de verrou sûr : si le fournisseur laisse l'usage payant ouvert, il peut continuer dedans. La vraie barrière est chez Claude et chez ChatGPT, où Xavier a tout coupé.

## 1. Avant d'ouvrir

| Qui | Quoi |
|---|---|
| Xavier | Vérifie que l'usage payant est coupé chez Claude et chez ChatGPT, et note la consommation affichée |
| Xavier | Ouvre le salon et se connecte à claude.ai et chatgpt.com dans le même navigateur |
| Claude | `maison etat`, `taches`, `comptes`, `temoin` : séance inactive, zéro processus, aucune tâche, témoin réussi |
| Claude | Commence le journal (partie 4) |

Un envoi `context.consolidate` en attente est l'entretien quotidien de l'outil : on le note, il ne bloque pas. Après chaque fermeture, l'outil met aussi en file des avis « ordinateur hors ligne » (`machine.down_notice`, `machine.tasks_offline`).

## 2. Relier (une ouverture, 10 minutes au plus)

1. Xavier écrit à Claude : « ouvre la séance ». Claude lance `maison armer`, puis `maison ouvrir 10`.
2. **Claude.** Page de la première IA de test, « Qui réfléchit », « Connecter une IA », « Votre abonnement Claude ». Choisir cette IA seule.
3. « Se connecter avec Claude » ouvre la page de Claude. **Pause** : Claude (du serveur) lit la méthode en base et dit « continue » (`cli_login`) ou « annule ». Si la base dit `setup_token`, ou si la lecture échoue : on annule, on ne colle rien, on ferme.
4. Coller dans le salon, et nulle part ailleurs, le code affiché par Claude.
5. **ChatGPT.** Même chemin avec la seconde IA, « Votre abonnement ChatGPT », et le code à recopier sur la page de ChatGPT.
6. Claude vérifie en base : deux comptes, chacun donné à une seule IA, aucune clé API. Xavier constate la même répartition à l'écran, avant A.
7. Claude relit la méthode en base **pour les deux comptes** (`machine_accounts.auth_method`, attendu `cli_login`). Si elle dit `setup_token` : arrêt, pas de séance A, on délie et on révoque dans la même ouverture. Pour ChatGPT, l'outil inscrit `cli_login` d'office : c'est lisible, mais cela prouve peu.
8. Claude lance le contrôle de connexion de la partie 5 : il doit répondre « connecté » pour les deux. Sans cela, le même contrôle ne prouvera rien après la déliaison.

**On ferme tout de suite, et on n'enchaîne pas**, si une IA parle, si une tâche apparaît, si un écran demande un paiement ou une clé, ou si le temps manque. D'après le code, relier ne réveille que les tâches déjà en attente, et il n'y en a aucune ; cela reste à constater.

## 3. Première séance (A), dans la même ouverture si tout est propre

1. Il doit rester au moins 4 minutes. Sinon, fermer : la séance A demandera une autre ouverture, donc un nouvel accord de Xavier.
2. Xavier écrit dans un fil neuf, avec les deux IA : « Comptez de 1 à 10, un seul nombre par message, chacune son tour, en interpellant l'autre. Rien d'autre. »
3. Pendant une réponse, Xavier dit « ferme ». Claude lance `maison fermer`.
4. Claude relève l'état tout de suite, puis après 120 secondes.
5. **Après la fermeture**, Xavier relève la consommation affichée chez Claude et chez ChatGPT. Claude inscrit au journal l'avant et l'après, pour chacun. À faire aussi si la séance A n'a pas eu lieu.

- **Réussie :** la réponse était en cours, séance inactive, zéro processus aux deux relevés.
- **Non concluante :** la réponse était déjà finie.
- **Ratée :** un processus survit, ou un crédit payant est touché.

`maison etat` ne compte que les processus rangés avec les IA. Le 24 décembre, des programmes `claude` et `codex` lancés par le service lui-même sont restés un moment après l'arrêt. Claude compte donc aussi ceux du service (`agentes-runner.service`).

## 4. Le journal, gardé sur le serveur

Claude le range dans `/var/log/maison-seances/`, dossier lisible par root seul : heures, état avant et après, `maison taches`, journal du service et de la commande `maison`, comptes reliés (genre et méthode, sans adresse ni nom), consommation avant et après chez les deux fournisseurs, résultat des contrôles de connexion avec leur cause exacte. L'empreinte SHA-256 est calculée sur le serveur, avant toute copie.
Le journal brut n'est jamais publié. Seul un résumé expurgé va dans le Drive, avec sa propre empreinte.

## 5. Délier

**Le faire séance ouverte.** Séance fermée, le salon affiche le compte comme retiré, mais l'identifiant reste sur le serveur jusqu'à l'ouverture suivante.

La séance A se termine par une fermeture : la première déliaison demande donc une **autre ouverture**, avec un nouvel accord de Xavier et une date fixée. Elle passe avant tout usage ordinaire. Si A n'a pas lieu et qu'il reste du temps, on délie dans la même ouverture.

1. « IA et utilisation », le compte, « Déconnecter ». Recommencer pour le second.
2. Claude vérifie : plus aucun compte en base, même « en cours de retrait », et plus aucun fichier d'identifiant dans les dossiers du service (`/var/lib/agentes-runner*`), des IA et des connexions Claude (`/var/lib/agentes-claude`, créé par la connexion ordinaire). Si un compte reste « en cours de retrait », on attend avant de fermer.
3. **Contrôle de connexion, séance encore ouverte.** Claude lance `claude auth status --json` et `codex login status`, avec le même utilisateur et le même dossier qu'à l'étape 8 de la liaison. Aucun modèle n'est appelé, aucun secret n'est ressaisi. La cause exacte va au journal :
   - « non connecté », alors que le contrôle répondait « connecté » avant : **preuve locale** que l'identifiant n'est plus utilisable ici ;
   - réseau coupé, délai dépassé, séance fermée, commande bloquée ou mauvais dossier : **non concluant** ;
   - encore « connecté » : **raté**, on ne dit pas « délié ».

   Puis `maison fermer`.
4. **Chez Claude :** Xavier supprime l'accès dans les réglages de claude.ai, partie Claude Code. À faire dans tous les cas ; indispensable si un jeton d'un an a été créé.
5. **Chez ChatGPT :** l'outil lance `codex logout`. D'après l'aide d'OpenAI, « Sessions actives » ne gère pas les sessions de Codex en ligne de commande : nous n'avons pas trouvé comment confirmer la coupure de ce côté.
6. **Bilan, une ligne par fournisseur**, avec deux verdicts séparés : retrait du serveur, et révocation chez le fournisseur. Pour Claude, « constatée » seulement si l'accès a disparu de ses réglages. Pour ChatGPT, on écrit « **révocation distante non démontrée** ».

En cas d'urgence : `maison fermer` d'abord, puis l'étape 4, puis délier à tête reposée. En cas de vol supposé, changer aussi le mot de passe chez le fournisseur.

## Pas vérifié

Le 25 décembre, sans compte et séance fermée, les deux commandes de contrôle ont répondu « non connecté » sur le serveur : elles fonctionnent. Elles lisent l'état local ; elles n'interrogent pas forcément le fournisseur, et ne prouvent donc rien sur la révocation chez lui.

Tout ce qui demande un vrai compte : les écrans, la durée réelle, l'absence de message spontané, l'arrêt en pleine réponse, et l'annulation effective chez Claude et chez OpenAI.
