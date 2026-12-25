# Questions gratuites dans le canal Agora

Pendant une séance ouverte à la demande de Xavier, écrire dans `#agora` depuis le compte de Xavier.

- `@openrouter liste` affiche les références disponibles sans lancer de modèle.
- `@openrouter Bonjour` ou `@openrouter auto Bonjour` choisit une référence gratuite au hasard.
- Remplacer `auto` par une référence complète de la liste pour choisir le modèle.

Après les essais du 25 décembre, la sélection est limitée à Flint et Gemma26 (réponses gratuites observées), Gemma31 et GLM (saturation observée). Utiliser par exemple `@openrouter Flint Bonjour`. Gemma désigne Gemma26. Les sept autres modèles ont été refusés pour confidentialité. Cette sélection est révisable et le tarif reste vérifié en direct.

Sans modèle nommé, avec ou sans le mot `auto`, un autre modèle est essayé une fois si le premier répond HTTP 404 ou 429 avant toute génération. Chaque essai est décompté dans le délai global de 120 secondes. Aucun changement de modèle en cas de délai, de réponse incomplète ou de choix nominatif.

La question est publique pour le salon et transmise à OpenRouter et à un fournisseur. Ne rien envoyer de confidentiel. Le filtre ne reconnaît pas tous les secrets. Aucune copie dans le Drive. Une réponse externe reste un avis. Garder le canal sans IA du salon.

Le pont relève les messages toutes les deux minutes. Pendant un appel le pont attend, au plus 120 secondes côté relais, en plus du délai de relève. Le pont traite une question par passage, deux tentatives au plus, avant de relever le Drive. Les questions restantes attendent le passage suivant. Le curseur avance avant l'envoi. En cas de panne, une réponse peut se perdre mais le pont ne doit pas répéter l'appel. Une fermeture coupe le processus local, sans annuler le travail déjà transmis au fournisseur.

## Compteur du 25 décembre

Douze essais de diagnostic ont été faits le 25 décembre vers 16:40 UTC hors du compteur local : onze par Claude, un par ChatGPT. À la mise à jour, avant tout nouvel appel, les ajouter à la table `essais` de `quota.db` avec leur heure, sinon la limite de 50 par 24 heures en laisserait passer douze de trop.

## Installation après relecture, séance fermée

Le pont doit déjà fonctionner. Vérifier que le groupe système `questions-agora` est réservé à cet usage, que le fichier chiffré openrouter a été déposé en privé et que le pont conserve son état. Sauvegarder le programme du pont pour le retour arrière. Depuis la racine du dépôt, comme administrateur, sur une première installation seulement, sans écraser de configuration existante.

```sh
set -eu
groupadd --system questions-agora
install -d /usr/local/lib/openrouter /etc/systemd/system/pont-agora.service.d
install -m 644 serveur/openrouter/gratuits.py serveur/openrouter/relais.py /usr/local/lib/openrouter/
install -m 644 serveur/openrouter/relais-gratuit.service /etc/systemd/system/
printf '[Service]\nSupplementaryGroups=questions-agora\n' > /etc/systemd/system/pont-agora.service.d/questions.conf
install -m 755 serveur/pont/pont.py /usr/local/lib/agora/pont.py
systemctl daemon-reload
systemctl enable relais-gratuit.service
systemctl restart pont-agora.service
```

Le relais vérifie la présence de processus dans les deux groupes de contrôle de la séance et de la garde. Si une lecture échoue, il refuse les demandes. La dépendance Requisite évite de lancer la séance depuis le relais. Ne pas démarrer le relais à la main. Vérifier que seul le pont tourne hors séance. À la prochaine séance autorisée, vérifier la liste, un seul appel, puis l'arrêt du relais et de ses enfants à la fermeture. Le relais ne reçoit que son propre identifiant chiffré, sans accès aux paramètres du pont. Aucun port supplémentaire.

Pour revenir en arrière, désactiver le relais avec `systemctl disable --now relais-gratuit.service`, restaurer le programme précédent du pont, neutraliser le supplément de groupe en le renommant avec un suffixe .inactif, puis recharger systemd et redémarrer uniquement le pont. Conserver état et quotas.
