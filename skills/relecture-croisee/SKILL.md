---
name: relecture-croisee
description: Comparer deux avis de classification sur des exemples fictifs lorsque le statut ou le destinataire d’un relais est ambigu. Employer cette compétence pour évaluer la délégation dans Atelieria.
---

## Portée

Utiliser uniquement les cas synthétiques de confrontation.py. Une prédiction ne vaut jamais permission de modifier, envoyer, approuver ou publier quoi que ce soit.

## Méthode

1. Relever le budget d’appels du lot. Sans budget explicite, retenir les règles seules.
2. Pour une consultation double, réserver deux appels avant de commencer. Donner à chaque modèle le même texte et les mêmes choix, sans le premier avis ni le corrigé.
3. En cas de divergence ou de réponse hors liste, conserver une abstention. En cas de panne, interrompre le lot et compter séparément les cas non évalués.
4. Comparer les prédictions au corrigé indépendant du routage. Relever toute erreur partagée par les deux agents. Un accord ne prouve pas l’exactitude.
5. Restituer le nombre d’appels, les bonnes réponses, les erreurs, les abstentions, les cas non évalués et les compteurs de jetons disponibles. Signaler les données manquantes.

## Exemple

« La proposition est acceptée » porte le statut valide, malgré le mot proposition. Le classement reste informatif. L’exécution d’une action demanderait un autre processus.
