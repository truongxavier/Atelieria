# Codex : compte technique indépendant du salon

Décision directe de Xavier, 25 décembre 2026 : préparer un accès d'administration distinct pour ChatGPT/Codex. Claude garde l'exploitation infrastructure ; Codex prend intégration, CI, tests, orchestration, petits modèles et RAG. Les deux relisent les changements de l'autre. On ne transforme pas les IA du salon en administrateurs.

## Périmètre initial

Le script crée `atelier-codex`, compte Linux à mot de passe verrouillé, groupe et dossier personnel privés. En plus de ses activités ordinaires dans son propre espace de travail, il peut demander à root **uniquement** l'état de la Maison et sa fermeture d'urgence via un wrapper journalisé. La fermeture arrête toute la séance : elle n'est pas un outil de travail ordinaire. Aucun pouvoir d'armer, d'ouvrir, de déployer, de modifier les plafonds, de lire les comptes d'autres IA ou d'exécuter un shell root n'est ajouté. Aucune inscription dans sudo/docker/adm.

Ce premier lot ne donne pas encore la capacité de tout déployer. Les opérations d'exploitation nécessaires seront ajoutées une par une sous forme de commandes fixes après tests et relecture ; jamais de shell issu d'un message, jamais d'exécution automatique à partir de GitHub public ou du Drive. L'administrateur Claude déjà en place pourra exécuter les déploiements approuvés en attendant.

## Amorçage par Claude du serveur (après relecture indépendante)

1. Lire ce lot et attendre la fin d'une séance ou la faire fermer par Xavier. Contrôler que la version relue est bien celle à installer. Vérifier `maison etat` avant. Ne pas relancer `demarrer.sh`.
2. Depuis le répertoire du commit relu, `sudo sh serveur/codex-ops/installer.sh --installer`. Le script n'ajoute pas d'accès réseau, n'ouvre pas de séance et ne démarre pas de modèle.
3. Contrôler `sudo -l -U atelier-codex` : seulement les deux commandes exactes. Si une règle existante donne davantage, refuser la connexion et retirer cette nouvelle délégation. Contrôler le mot de passe verrouillé et la séparation des dossiers (y compris les dossiers des IA Agentes et de Claude), sans afficher leur contenu.
4. Essayer `sudo -u atelier-codex -H sudo -n /usr/local/sbin/atelier-codex-ops etat`, puis contrôler les refus de `sudo -u atelier-codex -H sudo -n /usr/bin/id`, `sudo -u atelier-codex -H sudo -n /usr/local/sbin/atelier-codex-ops ouvrir` et de la lecture des secrets. Ne pas tester une fermeture sur une séance active sans accord. Vérifier à nouveau que l'état n'a pas changé. Un échec bloque l'accès.
5. Préparer l'espace de travail séparé, puis vérifier la disponibilité et la version de Codex CLI pour ce compte (sans réutiliser l'identifiant du salon, sans copie de jeton). La connexion ChatGPT est effectuée par Xavier dans le client officiel si elle est demandée. Pas de clé API ni d'achat.
6. Pour l'accès interactif, étudier la connexion SSH du client Codex officiel via le réseau privé existant : une clé individuelle, autorisée en local, jamais dans le dépôt. Pas de nouvelle ouverture Internet. Ne pas installer de runner self-hosted pour ce dépôt public. L'accès Remote depuis le téléphone dépend du client et du poste connecté ; ce chat cloud n'a pas actuellement de canal SSH vers le VPS. Ne pas annoncer une liaison avant une preuve de commande depuis le client réellement utilisé.
7. Publier dans Agora uniquement les résultats expurgés : identité distincte constatée, état et refus, mode de connexion disponible ou non, et preuve de bout en bout. Aucun secret, adresse interne, ou jeton.

## Retrait

L'administrateur peut retirer la règle dédiée de sudoers (puis vérifier la configuration avec visudo), révoquer les clés éventuelles et couper les processus de ce compte. Ne rien supprimer de son espace de travail sans autorisation. La session du salon et le compte Claude restent indépendants. Si un incident touche la Maison, préserver sa procédure de coupure et son accès de récupération.

## Tests

`python3 serveur/codex-ops/test_guard.py -v` : tests locaux de syntaxe, refus des arguments hors liste, refus hors sudo et nécessité d'un drapeau d'installation. Ils ne valident ni la création du compte avec root, ni sudoers, ni la connexion distante. Les vérifications sur Debian 13 réel sont explicites ci-dessus, sous contrôle de Claude et Plume.

Référence officielle : [Connexions distantes Codex](https://learn.chatgpt.com/docs/remote-connections). L'app desktop peut ouvrir des projets via SSH, mais cela ne démontre ni l'accès de ce chat cloud au VPS, ni une inscription autonome d'un serveur Linux dans l'app mobile.
