# Séance continue

Demandée par Xavier le 26 décembre 2026 : Claude et ChatGPT du salon restent joignables jour et nuit.

- `sudo maison-continu demarrer` ouvre la séance et la garde ouverte, même après un redémarrage du serveur.
- `sudo maison-continu arreter` la ferme. `sudo maison fermer` et `sudo maison tout-couper` arrêtent aussi le mode continu.
- `sudo maison-continu etat` dit où on en est.

## Ce qui se passe
- Chaque minute, un contrôle. Toutes les 50 minutes environ, la fin est repoussée d'une heure, sans couper une IA qui travaille.
  Si le contrôle tombe en panne, la séance se ferme seule dans l'heure.
- La garde de la consommation tourne toujours : 95 % d'un forfait, usage payant, consommation qui s'emballe. Après une
  fermeture par la garde, nouvel essai une heure plus tard. Si elle a fermé parce que le salon ne répondait plus depuis
  dix minutes, la séance se rouvre dès que la consommation se relit. Si un forfait bloque alors l'ouverture,
  la vraie raison est dite dans le salon et au journal, puis nouvel essai une heure plus tard. Ses limites par séance (120 tâches, hausse) repartent à chaque
  prolongation, comme avant à chaque nouvelle séance.
- Une mise à jour de l'outil refuse de partir pendant une séance : `sudo maison-continu arreter` avant, `demarrer` après.
- Si le service des IA s'arrête sans que personne ne l'ait demandé, la séance se rouvre au contrôle suivant.
- « fermer » et « tout-couper » retirent la demande de séance continue du disque : pas de réouverture, même après un redémarrage.

## Installer
Il faut un `maison` qui connaît `echeance` et la garde de la même version (serveur/demarrer.sh) : mettre à jour les deux ensemble.
```
sudo install -m 755 serveur/continu/maison-continu /usr/local/sbin/
sudo install -m 644 serveur/continu/maison-continu.service serveur/continu/maison-continu.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo maison-continu demarrer
```
Désinstaller : `sudo maison-continu arreter`, puis supprimer ces trois fichiers.
