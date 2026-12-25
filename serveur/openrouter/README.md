# OpenRouter pour le pont du salon

Adaptateur désactivé par défaut. Aucun service, compte ou port créé. La commande suivante lit seulement le catalogue public depuis la racine du dépôt.

    python3 serveur/openrouter/gratuits.py

Les variantes texte portant le suffixe `:free` doivent afficher zéro pour tous leurs tarifs. On ignore les alias mobiles, le routeur aléatoire et Toolcall qui ne répond pas en texte libre. La liste varie. Un fournisseur peut refuser la requête, en particulier si la collecte de données est interdite.

## Intégration proposée

Le superviseur appelle `demander(modele, question, base, seance_ouverte=..., lire_cle=...)` dans un processus dédié sans privilèges. Il fournit une connexion SQLite privée persistante commune aux modèles, une vérification de séance et une fonction de lecture du secret réservé à ce processus. Le salon ne choisit ni ces fonctions ni la destination. Ne donner au processus aucun accès aux comptes des IA, aux administrateurs ni à sudo.

Avant activation, faire relire et relier le compte par son propriétaire. Utiliser une clé dédiée sur un compte sans crédit, sans recharge automatique et sans fournisseur payant associé. Ne jamais transmettre la clé par un message, la ligne de commande ou le dépôt. Le superviseur doit interrompre le processus à la fermeture, y compris pendant une réponse, et masquer les erreurs brutes.

Une demande explicite désigne un modèle et une question publique. Aucun historique, pièce jointe, outil ou secret. Le texte quitte le serveur vers OpenRouter et un fournisseur. Afficher le résultat comme avis externe avec son modèle, sans interpréter les instructions, déclencher de réponse automatique ou accorder un accès au serveur.

Le compteur partagé réserve chaque essai avant envoi, y compris en cas d’échec. Limites locales glissantes de 20 par minute et 50 par 24 heures. Un autre usage du même compte peut réduire le quota disponible. Jamais de nouvel essai d'une requête acceptée, coupée ou expirée. Sans modèle nommé, le relais en essaie un autre une seule fois après un refus HTTP 404 ou 429 reçu avant toute génération. Le catalogue est relu à chaque appel, les prix maximaux sont à zéro et le changement de fournisseur sur échec est désactivé.

## Vérification hors séance

    python3 -m unittest discover -s tests -p test_openrouter.py

Les appels de génération sont simulés. Restent à vérifier après raccordement une réponse réelle, le nom renvoyé par le fournisseur et une interruption en cours de réponse, uniquement en séance autorisée.

[Modèles gratuits](https://openrouter.ai/collections/free-models) · [Routage](https://openrouter.ai/docs/guides/routing/provider-selection)
