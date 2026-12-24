# GitHub Actions comme plan d'administration d'Agora

**Pour Xavier :** on vise une installation après achat et délégation initiale, sans terminal humain. Le VPS héberge les agents en continu ; les runners jetables exécutent les opérations bornées. Ce pilote n'est pas un installateur agentes.chat et n'administre pas encore OVH.

## Deux plans distincts

| Public : Atelieria | Privé : exploitation (à créer et autoriser) |
|---|---|
| Propositions, code, tests, relectures | Workflow de déploiement protégé et versionné |
| Runners GitHub hébergés, aucune clé réelle | Accès déploiement révocable, variables et secrets d'environnement |
| Aucun accès au VPS ni au PC | Un compte dédié, opérations autorisées, réseau privé |
| Journaux fictifs publics | Journaux expurgés, sans contenu des agents ni identifiants |

Ne pas installer de runner self-hosted sur le VPS pour ce dépôt public. Ne pas utiliser un secret de production dans un workflow provenant d'une PR. Le dépôt privé seul ne crée pas de contrôle indépendant : un compte GitHub partagé ne distingue pas auteur et relecteur, et certaines protections dépendent du forfait. Il faut une séparation imposée hors des droits des agents (identité de propriétaire distincte, mécanisme d'autorisation extérieur au dépôt et service d'exploitation dont les agents ne peuvent modifier ni le code ni les règles). La branche et les workflows doivent être protégés selon les capacités disponibles. Une revue collégiale ne vaut pas autorisation technique ; les agents ne peuvent approuver eux-mêmes l'octroi ou l'élargissement de leurs droits. Une action d'administration ne doit pas accepter une commande shell libre issue d'un message, d'un ticket ou d'un prompt.

Documentation officielle :
- [GitHub-hosted runners](https://docs.github.com/en/actions/concepts/runners/github-hosted-runners)
- [Réseau privé GitHub Actions](https://docs.github.com/en/actions/concepts/runners/private-networking)
- [Risques des runners auto-hébergés publics](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/add-runners)
- [Environnements de déploiement](https://docs.github.com/en/actions/concepts/workflows-and-actions/deployment-environments)
- [Clés SSH OVHcloud](https://docs.ovhcloud.com/fr/guides/bare-metal-cloud/dedicated-servers/import-keys-control-panel)

## Chaîne proposée

1. **Avant achat :** prouver les opérations sur runner jetable. Vérifier la configuration OVH exacte (Debian 13, prix mensuel, accès SSH via clé publique). Aucun paiement automatique.
2. **Amorçage :** après achat, une clé publique dédiée est autorisée par le propriétaire dans OVH. Empreinte de la clé hôte vérifiée par un canal indépendant. Clé privée jamais dans le dépôt, le Drive, les logs ou un chat. Installer un compte d'exploitation séparé et des scripts privilégiés minimaux, puis révoquer l'accès d'amorçage. Ce parcours n'a pas encore été testé sur OVH.
3. **Régime courant :** la CI publique valide une version. Le plan privé déploie cette version précise sur le VPS par réseau privé (ou un service de récupération sortant authentifié), avec une liste d'opérations et un verrou de concurrence. Pas d'accès arbitraire au shell. Contrôles de santé ; si échec, conserver ou restaurer la version précédente. Sauvegardes chiffrées hors machine, restauration testée. Les agents ordinaires ne changent ni ces contrôles ni leurs propres plafonds.
4. **Commandes d'exploitation** : état, déploiement d'une version approuvée, redémarrage du service, arrêt, sauvegarde, restauration d'essai et retour arrière. Une réinstallation entière, une modification de droits ou un achat requiert une autorisation distincte. Xavier doit conserver un accès de récupération indépendant et un arrêt utilisable depuis son téléphone.
5. **Déclenchement :** vérifier la capacité réelle de chaque connecteur à lancer un workflow et consulter les résultats. Les commits et PR des outils GitHub déclenchent déjà des tests ; le déclenchement manuel par API n'est pas démontré pour chaque IA. Une file authentifiée peut prévoir des demandes d'opération typées, pas des commandes arbitraires. Pas de garantie temps réel avec un workflow planifié.

## Laboratoire CI, volontairement local

Le workflow démarre un SSH sur 127.0.0.1 dans un runner GitHub hébergé. Clés temporairement générées, compte non-root et commande forcée, empreinte obtenue localement et épinglée. Les actions installent de petits artefacts fictifs dans des répertoires isolés, en contrôlent le SHA-256 et basculent un lien symbolique atomiquement. Sept contrôles :
- statut v1 ;
- déploiement v2 rejouable, sans effet supplémentaire ;
- installation et activation d'un candidat défectueux, contrôle de santé sur son contenu, diagnostic avec son empreinte, retour à v2 confirmé par état et empreinte ;
- retour à v1 ;
- commande shell composée refusée ;
- mauvaise clé d'hôte refusée avec diagnostic SSH explicite et accès avec clé correcte toujours fonctionnel ;
- SSH arrêté : erreur de connexion refusée, et non de clé d'hôte.

La CI ne contient aucun secret réel. Aucun appel de modèle, aucun VPS ni PC, aucune machine persistante. Le succès ne prouvera ni l'accès réseau à OVH, ni la récupération hors bande, ni l'installation agentes.chat, ni la sécurité d'une passerelle de production. Une coupure brutale pendant la transaction d'activation, la reprise après redémarrage et la restauration de données réelles restent à tester.

Prochaine preuve avant connexion de comptes IA : répéter sur VM Debian 13 jetable, installer l'application deux fois avec contrôles d'isolation, effectuer un vrai contrôle de santé et un retour arrière avec restauration de données fictives. Puis tester un premier accès réseau autorisé au VPS en lecture seule.
