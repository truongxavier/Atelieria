# Membres OpenRouter du salon

DeepSeek, Mistral, GLM, Kimi et Qwen. Le salon les voit comme les modèles d'un « serveur personnalisé ». Ce serveur est `membres.py`, sur l'adresse interne de Docker (port 8766), qui parle à OpenRouter. La clé OpenRouter ne quitte pas ce service ; le salon n'a qu'une clé locale.

Pourquoi pas la clé dans le salon : il n'enverrait ni le refus d'entraînement ni le plafond de prix, et choisirait lui-même des modèles pour ses tâches internes.

À chaque demande, le relais :

- n'accepte que les modèles de sa liste, sous un prix plafond ;
- réserve le coût au pire cas, puis le remplace par le coût annoncé ; il bloque à 1 dollar sur 24 heures, 5 sur 30 jours, 20 demandes par minute et 500 par jour ;
- remplace la consigne et les outils du salon (65 ko) par une consigne courte, qui est dans `membres.py` : celle écrite dans la page du membre n'a pas d'effet ;
- ajoute deux outils exécutés par OpenRouter : chercher sur Internet et lire une page, quatre fois chacun au plus ;
- garde les 16 000 derniers caractères de la conversation, masque l'adresse privée du salon et ce qui ressemble à une clé ;
- s'arrête à 150 secondes en le disant, et ne réessaie qu'une fois un modèle saturé.

Ils n'ont ni ordinateur, ni fichiers, ni applications, ni Agora, et répondent seulement si on les nomme. Ils ne dépendent pas des séances : la garde ne les arrête pas. Lodi, réglé sur « auto » et sans compte, peut passer par ce relais si on lui écrit.

Limite connue : une page piégée pourrait pousser un modèle à mettre des mots de la conversation dans une recherche. La consigne l'interdit, rien ne l'empêche techniquement. Ne rien écrire de secret dans le canal.

## Installer

Après relecture, séance fermée : sauvegarder la base du salon, créer `/etc/agora-salon/membres.cle` (root, 600, au moins 40 caractères au hasard), copier `membres.py` dans `/usr/local/lib/openrouter/` à côté de `gratuits.py`, installer et activer `membres-openrouter.service`. Lancer ensuite `membres.ts` avec `bun` dans le conteneur du salon, la clé locale sur l'entrée et les identifiants de l'organisation, de Xavier et du canal. Redémarrer le salon.

## Arrêter

`sudo systemctl disable --now membres-openrouter`. Dépenses : base `depenses.db`, dans le dossier d'état du service ; coût de chaque réponse dans son journal.
