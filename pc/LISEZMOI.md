# Le PC de Xavier : un Linux réservé aux IA

**But.** Quand le PC est allumé, les IA du salon peuvent y travailler avec la carte graphique, sans voir les fichiers Windows.

**État.** Installé sur le PC de Xavier le 26 décembre 2026 (WSL 3.0.5, RTX 5080) : toutes les vérifications sont bonnes. En ligne dans le salon depuis le même jour, grâce au module `nft_socket` : voir plus bas.

## Ce que fait le script

`preparer.ps1` se lance dans PowerShell, sans droits d'administrateur :

1. il vérifie la version de WSL (3.0.3 au moins : avant, arrêter un Linux gênait les autres) ;
2. il crée un Linux Debian 13 nommé `agora`, à côté d'Ubuntu, qui n'est pas modifié ; si un Linux `agora` d'une autre origine existe déjà, il s'arrête sans y toucher ;
3. il y installe les outils de base (Python, Node, git) et y coupe l'accès aux disques, aux programmes, à l'affichage et au presse-papiers Windows ;
4. il vérifie ces coupures, la carte graphique et le filtre qui sépare les IA ;
5. il garde ce Linux ouvert quand Xavier ouvre sa session Windows (raccourci « Agora » du dossier Démarrage).

Debian 13 et non Ubuntu : le salon n'y donne un compte séparé à chaque IA que sur Debian 13.

## Lancer

Remplacer `VERSION` par l'identifiant complet du commit relu, aux deux endroits :

```powershell
$AgoraVersion='VERSION'; irm "https://raw.githubusercontent.com/truongxavier/Atelieria/VERSION/pc/preparer.ps1" | iex
```

Si tout est bon, Xavier relie ensuite ce Linux au salon : **Settings › Devices › Connect a device › A server or VPS**. La ligne affichée sert une fois, pendant 10 minutes. Elle se colle dans la fenêtre ouverte par `wsl -d agora -u root --cd / --exec bash -l`, jamais dans une conversation.

## Le module `nft_socket`

Le salon sépare les IA avec un filtre réseau qui a besoin de `nft_socket`. Microsoft ne le fournit pas. `noyau.sh` le fabrique sur le PC, depuis le code officiel de ce noyau précis, puis relance le relais du salon. Dans la fenêtre `agora`, en root, avec l'identifiant complet du commit relu :

```sh
curl -fsSL https://raw.githubusercontent.com/truongxavier/Atelieria/VERSION/pc/noyau.sh -o /root/noyau.sh && sh /root/noyau.sh installer
```

- **Essayé** le 26 décembre 2026 avec le vrai noyau de WSL 3.0.5 (`6.18.58.1`), dans une machine jetable (`essai-noyau.sh 3.0.5`) : sans le module, la règle est refusée ; avec lui, elle bloque un programme placé parmi les IA et laisse passer les autres comptes. Installé ensuite sur le PC : le filtre, retiré exprès, est revenu seul en 6 secondes, et une IA simulée reste bloquée.
- **Le noyau est commun à tous les Linux du PC**, Ubuntu compris. Le module n'est donc chargé que sur un noyau déjà essayé, avec une archive dont l'empreinte est connue.
- **Après une mise à jour de WSL**, le noyau change : rien n'est chargé et le PC reste hors ligne pour les IA, le temps d'essayer le nouveau noyau et de l'ajouter à la liste.
- **Compilateur** : gcc 13, comme Microsoft. Avec gcc 14, Linux refuse le module.
- **Retirer** : `systemctl disable --now agentes-runner agora-noyau`, supprimer `/usr/local/lib/agora`, puis `wsl --shutdown` depuis Windows.

## Limites

- Ce Linux garde l'accès à Internet et, à travers Windows, au réseau de la maison et à Tailscale. Tous les Linux du PC partagent aussi le même réseau interne : un programme ouvert dans Ubuntu est joignable depuis `agora`.
- L'administrateur de ce Linux pourrait rouvrir l'accès à Windows ; les comptes des IA n'ont pas ce droit.
- `wsl --shutdown` arrête aussi ce Linux ; il repart à la prochaine ouverture de session.

## Revenir en arrière

- Arrêter : `wsl --terminate agora`.
- Ne plus démarrer tout seul : supprimer le raccourci « Agora » du dossier `shell:startup`.
- Tout effacer, travaux des IA compris : `wsl --unregister agora`. Ubuntu et Windows restent en place.
