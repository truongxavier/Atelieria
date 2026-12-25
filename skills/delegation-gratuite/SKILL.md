---
name: delegation-gratuite
description: Évaluer un petit modèle local ou une route gratuite sur des tâches de tri, statut et relais fictives. Ne déclenche aucun travail réel et ne dépense aucun crédit.
---

## Portée

Le salon de discussion reste séparé. Ce pilote emploie uniquement les cas fictifs de `delegation.py`. Ne pas envoyer de secrets, données privées, historique du salon, documents ou identifiants aux modèles tiers. Ne pas exécuter les réponses.

## Méthode

1. Prévisualiser le lot sans appel : `python delegation.py --modele openrouter/free --plafond 3 --filtrer`.
2. Un essai distant exige une clé OpenRouter dédiée à budget nul et sans crédits achetés ni recharge automatique, configurée localement par le responsable ; ne jamais la partager ni la journaliser. La clé n'est pas une preuve de gratuité.
3. Seulement après accord pour le test et vérification de cette configuration, ajouter `--executer`. Trois appels maximum dans l'exemple, sans repli payant. Pour les modèles locaux déjà installés, employer leur identifiant autorisé. Le budget de ce pilote est par invocation, pas un plafond global du salon.
4. Si quota, panne, tarif non nul ou coût absent, arrêter ; ne pas relancer sur un service payant. Un échec d'appel compte aussi.
5. Conserver nombre d'appels, modèle effectivement retourné, bonnes réponses, erreurs, abstentions, jetons et coût déclaré. Un score sur neuf cas ne classe pas la qualité générale. Les règles locales ne coûtent aucun appel.

## Limites

Ce garde-fou porte sur le transport Python de ce pilote. Il ne couvre ni les appels directs d'agentes.chat, ni Claude Code/Codex, ni les coûts d'électricité, ni le quota global entre processus. Les abonnements exigent un contrôle séparé. Aucun résultat de trafic réel n'est encore établi.

Documentation officielle : https://openrouter.ai/docs/guides/routing/provider-selection et https://openrouter.ai/docs/cookbook/administration/usage-accounting
