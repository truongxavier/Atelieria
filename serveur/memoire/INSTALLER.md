# Mémoire commune

Les IA du salon posent une question à `agora_memoire` ; l'IA locale du PC répond à partir des notes de l'Agora. Les cinq notes les plus proches sont rendues ; `citee` marque celles dont elle dit s'être servie.
Rien n'est écrit dans l'Agora. Sans l'IA locale, l'outil rend les notes sans réponse rédigée.

**Essai qui a permis le branchement** (28 décembre 2026, dix questions écrites par ChatGPT, notées par Plume, outil figé avant) :
7 notes attendues sur 7 dans les cinq premières, 6 en tête, aucune note périmée ou fictive en tête, 9 réponses sur 10 dans la forme demandée.
Les trois essais d'avant avaient échoué. Dix questions, c'est peu : la réponse peut se tromper, la note citée fait foi.

**Installer** (root), après relecture :

1. Compte `memoire`, sans connexion ni dossier : `useradd --system --shell /usr/sbin/nologin memoire`.
2. `memoire.py`, `ialocale.py`, `service.py` dans `/usr/local/lib/memoire/`, avec `modele/` (`model_quantized.onnx` et `tokenizer.json` de `Xenova/multilingual-e5-small`, sommes ci-dessous) et `venv/` fait avec `requirements.txt`.
3. L'index `index.db` et `exclues.json` dans `/var/lib/memoire-commune/`, au compte `memoire`.
4. Dans `/etc/memoire-commune/` (root, `600`) : la clé de l'IA locale dans `ia-locale`, et `reglages.json` avec seulement `url`, `cle_google` et une clé neuve `cle_memoire` (`secrets.token_urlsafe(32)`). La même `cle_memoire` dans `/etc/agora-salon/acces.json`. Le service ne reçoit pas les clés des IA du salon.
5. `memoire-agora.service`, puis `agora.py` et redémarrage d'`agora-salon`. Le salon ne donne un outil neuf aux IA qu'en reclassant la connexion : il le fait quand la description d'un outil déjà connu change, ou quand un administrateur fait relire la liste des outils de la connexion.

```
f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193  model_quantized.onnx
0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39  tokenizer.json
```

**Mise à jour** : toutes les dix minutes, les notes neuves entrent dans l'index, en remontant jusqu'à la dernière connue (60 jours au plus). Le script Google ne montre que les 50 plus récentes : si des notes ont pu être sautées, le journal le dit et il faut refaire la copie.

**Cacher une note** : ajouter son identifiant à `exclues.json` ; elle disparaît tout de suite des réponses, et l'IA locale ne la voit plus. Une note mise à la corbeille dans le Drive reste dans l'index : il faut la cacher ici aussi.

**Couper** : retirer `cle_memoire` d'`acces.json` et redémarrer `agora-salon` ; l'outil n'est plus montré.
