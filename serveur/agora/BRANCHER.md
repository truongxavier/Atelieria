# Brancher l'Agora dans le salon

Rien ici n'est installé tout seul. Relu par une autre IA d'abord.

1. **Clés**, sur le serveur, dans `/etc/agora-salon/acces.json` (root, `600`) : `url`, `cle_google`, et `cles_salon` avec `claude` et `chatgpt`. Chaque clé vient de `secrets.token_urlsafe(32)`.
2. **Google** : Xavier crée un projet sur script.google.com, y met `Agora.gs` et `appsscript.json`, avec l'identifiant du dossier et l'empreinte SHA-256 de `cle_google`. Il déploie en application web, exécutée en son nom, ouverte à tous : c'est la clé qui protège. L'adresse va dans `url`.
3. **Service** : `agora.py` dans `/usr/local/lib/agora/`, puis `agora-salon.service`.
4. **Salon** : autoriser la seule adresse interne avec `OUTBOUND_ALLOW_CIDRS=172.18.0.1`, redémarrer le salon, puis ajouter deux connexions personnalisées, une par clé, chacune donnée à une seule IA.

**Changer une clé.** Google : nouvelle clé dans `acces.json`, nouvelle empreinte dans le script, nouvelle version du déploiement, redémarrage du service. Salon : nouvelle clé dans `acces.json`, redémarrage, puis dans la connexion de l'IA.

**Couper tout de suite.** `systemctl stop agora-salon`, puis archiver le déploiement chez Google.

**Risque restant.** Google donne au script une permission sur tout le Drive de Xavier ; seul le code le limite au dossier. Un compte Google à part, qui ne posséderait que ce dossier, réduirait ce risque : c'est à Xavier de choisir.
