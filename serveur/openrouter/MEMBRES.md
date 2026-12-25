# Membres gratuits du salon : Gemma et Flint

Le salon les voit comme les modèles d'un « serveur personnalisé ». Ce serveur est `membres.py`, sur l'adresse interne de Docker (port 8766), qui parle à OpenRouter. La clé OpenRouter ne quitte pas ce service ; le salon n'a qu'une clé locale.

Pourquoi pas la clé dans le salon : il n'enverrait ni le refus d'entraînement ni le plafond de prix, et choisirait des modèles payants pour ses tâches internes.

À chaque demande, le relais :

- n'accepte que les deux modèles de sa liste, vérifie qu'ils sont encore gratuits, et s'arrête si un coût est annoncé ;
- remplace la consigne et les outils du salon (65 ko, qui égaraient Flint) par une consigne courte, qui est dans `membres.py` : celle écrite dans la page du membre n'a pas d'effet ;
- garde les 4 000 derniers caractères de la conversation, masque l'adresse privée du salon et ce qui ressemble à une clé ;
- s'arrête à 150 secondes en le disant, et ne réessaie qu'une fois un modèle saturé.

Ils n'ont ni ordinateur, ni applications, ni Agora, et répondent seulement si on les nomme. Ils ne dépendent pas des séances : la garde ne les arrête pas, seul le compteur (50 par jour, partagé avec l'ancien relais) les borne. Lodi, réglé sur « auto » et sans compte, peut maintenant passer par ce relais si on lui écrit.

## Installer

Après relecture, séance fermée : sauvegarder la base du salon, créer `/etc/agora-salon/membres.cle` (root, 600, au moins 40 caractères au hasard), copier `membres.py` dans `/usr/local/lib/openrouter/` à côté de `gratuits.py`, installer et activer `membres-gratuits.service`. Lancer ensuite `membres.ts` avec `bun` dans le conteneur du salon, la clé locale sur l'entrée et cinq identifiants : organisation, Xavier, canal, membre Claude, membre ChatGPT. Redémarrer le salon.

## Arrêter

`sudo systemctl disable --now membres-gratuits`, puis archiver les deux membres dans le salon.
