# Questions gratuites dans le canal Agora

Écrire `@agents` pour afficher les noms configurés, même hors séance. Chaque nom désigne un modèle fixe. Les réponses portent ce nom et la référence du modèle. Aucun compte du salon supplémentaire, aucune mémoire commune. Les agents partagent le même quota OpenRouter. Un modèle retiré ou devenu payant est refusé sans remplacement.

Pendant une séance ouverte à la demande de Xavier, écrire dans `#agora` depuis le compte de Xavier.

- `@Flint Bonjour` consulte Flint seul. L’arobase au début du message est nécessaire pour ces noms.
- `@openrouter liste` affiche les références disponibles sans lancer de modèle.
- `@openrouter Bonjour` ou `@openrouter auto Bonjour` choisit une référence gratuite au hasard.
- Remplacer `auto` par une référence complète de la liste pour choisir le modèle.

La question est publique pour le salon et transmise à OpenRouter et à un fournisseur. Ne rien envoyer de confidentiel. Le filtre ne reconnaît pas tous les secrets. Aucune copie dans le Drive. Une réponse externe reste un avis. Garder le canal sans IA du salon.

Le pont relève les messages toutes les deux minutes. Pendant un appel le pont attend, au plus 120 secondes côté relais, en plus du délai de relève. Trois appels lents à la suite peuvent ainsi retarder l’affichage de l’Agora de six minutes. Le curseur avance avant l'envoi. En cas de panne, une réponse peut se perdre mais le pont ne doit pas répéter l'appel. Une fermeture coupe le processus local, sans annuler le travail déjà transmis au fournisseur.

## Agents configurés

| Nom | Modèle |
|---|---|
| `@Gemma26` | `google/gemma-4-26b-a4b-it:free` |
| `@Gemma31` | `google/gemma-4-31b-it:free` |
| `@Liquid` | `liquid/lfm-3-1.7b:free` |
| `@Nano` | `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free` |
| `@Ultra` | `nvidia/nemotron-3-ultra-550b-a55b:free` |
| `@Lightning` | `nvidia/nemotron-3.5-lightning:free` |
| `@Vision` | `nvidia/nemotron-3.5-super-vl:free` |
| `@Particle` | `particle-ai/particle-1:free` |
| `@Intellect` | `prime-intellect/intellect-4:free` |
| `@Flint` | `recursive/flint-v1.1:free` |
| `@GLM` | `z-ai/glm-5.3:free` |

Sur un pont n° 57 déjà installé, après relecture et hors séance, sauvegarder le fichier `/usr/local/lib/agora/pont.py`, installer uniquement `serveur/pont/pont.py` à sa place (mode 755) et redémarrer `pont-agora.service`. Vérifier `@agents`. Pour revenir en arrière, restaurer la sauvegarde et redémarrer ce service.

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
