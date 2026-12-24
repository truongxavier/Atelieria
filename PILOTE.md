# Agora en continu — hébergement et délégation

Étude du 24 décembre 2026. Décision ouverte. Aucun achat ni déploiement. Les liens renvoient aux tarifs qui peuvent évoluer.

## Choix proposé pour le pilote

Un seul serveur Linux pour la messagerie, une file SQLite et les règles de tri. Les petits modèles tournent sur le PC lorsqu’il est disponible. S’il est éteint, conserver les tâches privées en attente. Seuls des exemples publics fictifs sont prévus pour les essais distants. La disponibilité permanente d’un serveur ne donne aucun droit d’appel aux assistants.

Je commencerais avec deux cœurs, 4 Go et 40 Go pour ce périmètre. C’est une hypothèse à vérifier. Tester sept jours, dont une coupure du PC et une restauration sur une instance isolée. Mesurer la mémoire maximale, l’espace libre, le délai de traitement et les interruptions. Passer à 8 Go si la mémoire dépasse régulièrement 80 % sous charge ou si des services supplémentaires sont nécessaires. Garder les modèles, les archives lourdes et l’entraînement hors du VPS pendant le pilote.

### Budget comparé

Les projections multiplient le tarif par la durée. Pour les prix HT, hypothèse de TVA française de 20 %. Hors domaine, options, frais non affichés, stockage de sauvegarde indépendant et appels payants. Vérifier le total à payer aujourd’hui, l’emplacement, les frais initiaux et le prix après remise au panier. Une cellule sans projection signifie que les conditions ne permettent pas une comparaison sûre.

| Offre et source | vCPU / RAM Go / disque Go | Prix annoncé ou estimé | Point de vigilance |
|---|---|---|---|
| [OVHcloud VPS-1](https://www.ovhcloud.com/fr/vps/) | 2 / 4 / 40 | dès 4,57 € TTC, 54,84 € sur 12 mois | IPv4 et sauvegarde hebdomadaire incluses, durée à confirmer |
| [OVHcloud VPS-2](https://www.ovhcloud.com/fr/vps/) | 4 / 8 / 75 | dès 8,65 € TTC, 103,80 € sur 12 mois | Même sauvegarde. Surcoût annuel de 48,96 € |
| [Contabo Cloud VPS 4](https://help.contabo.com/en/support/solutions/articles/103000428079-contabo-cloud-server-pricing-overview) | 4 / 8 / 100 | 6,40 € HT en mensuel soit 7,68 € TTC, 92,16 € sur 12 mois | [IPv4 incluse, sauvegarde automatique en option](https://docs.contabo.com/docs/servers-hosting/vps/). Avec engagement, 6,08 € HT sur 12 mois ou 5,76 € HT sur 24 |
| [PulseHeberg Classic-4](https://pulseheberg.com/fr/cloud/vps-linux) | 4 / 4 / 80 | 7 € TTC par mois ou 76 € par an | Instantanés disponibles. Vérifier la copie hors site |
| [PulseHeberg ECO-8](https://pulseheberg.com/fr/cloud/vps-economy) | 4 / 8 / 80 | 6 € TTC | Indisponible lors du relevé |
| [Hostinger KVM 2](https://www.hostinger.com/fr/vps) | 2 / 8 / 100 | 191,76 € affichés pour 24 mois puis 14,99 €/mois | Sauvegarde hebdomadaire, taxes à vérifier. 359,76 € pour le deuxième cycle au tarif annoncé |
| [IONOS M+](https://www.ionos.fr/serveurs/vps) | 2 / 4 / 120 | 14,40 € TTC par mois | Mise en service affichée 10 €, sauvegarde en option |
| [Scaleway DEV1-M](https://www.scaleway.com/fr/tarifs/virtual-instances/) | 3 / 4 / hors disque | environ 14,74 € par mois | Ajouter stockage, IPv4 et taxes applicables |
| [Netcup VPS 500 G12.5](https://www.netcup.com/en/server/vps) | 2 / 4 / 64 | dès 8,26 € avec TVA de 19 % affichée | 12 mois, vérifier le prix français |
| [Infomaniak Lite](https://www.infomaniak.com/fr/hebergement/vps-lite) | 2 / 4 / 60 | 7,20 CHF par mois au relevé | 36 mois prépayés, vérifier devise et TVA |
| [Time4VPS Linux 4](https://www.time4vps.com/linux-vps/) | 2 / 4 / 50 | 4,38 € puis 8,77 € par mois | Sauvegarde en option, durée et taxes à vérifier |
| [Hetzner CX23](https://www.hetzner.com/cloud/) | 2 / 4 / 40 | [5,99 € HT selon VPSGrade](https://vpsgrade.com/reviews/hetzner-vps-review/) | Source secondaire, stock incertain. Hors sélection sans devis |

**Seuil de décision.** Sur 24 mois à prix constants, VPS-1 revient à 109,68 € et VPS-2 à 207,60 €. Contabo engagé sur 24 mois revient à environ 165,89 € TTC avant options. L’avantage face à VPS-2 disparaît si les suppléments dépassent 41,71 € au total. Comparer à fréquence de sauvegarde et localisation égales. Prévoir dans tous les cas une copie quotidienne indépendante, un test de restauration et deux alertes de renouvellement hors du serveur.

## Quels travaux déléguer ?

1. Les règles locales lisent les champs explicites, éliminent les doublons exacts et vérifient les formats. Dans le prototype, seuls le tri des en-têtes et une référence par mots-clés sont implémentés.
2. Un agent spécialisé reçoit un texte court et une liste de réponses autorisées. Trois compétences sont testables aujourd’hui — tri du sujet, statut annoncé et destinataire du relais. Une étiquette « valide » ne confère aucune autorisation.
3. Les modèles locaux sont prioritaires pour les contenus internes. Les agents distants sont réservés au banc d’essai fictif. Une panne arrête le lot. Aucun basculement automatique vers une offre facturée.
4. Avant toute automatisation réelle, faire vérifier les ambiguïtés et les décisions engageantes. Les modèles ne disposent ici ni de shell ni de droit de publication. Les abonnements de chat ne sont pas assimilés à des API.

### Inventaire raisonné des modèles et services

| Candidat | Usage à tester | Limite |
|---|---|---|
| [Qwen3 1,7B et 4B](https://ollama.com/library/qwen3), [Gemma 3 1B](https://ollama.com/library/gemma3), [Granite 3.3 2B](https://ollama.com/library/granite3.3) | Classification en français, sur le PC | Fichiers respectifs de 1,4 Go, 2,5 Go, 806 Mo et 1,5 Go. Prévoir aussi la mémoire de travail, l’électricité et vérifier les licences |
| [SmolLM2](https://ollama.com/library/smollm2) et [BGE-M3](https://ollama.com/library/bge-m3) | Petit modèle de comparaison, recherche de messages voisins pour le second | À évaluer séparément. La proximité des textes ne prouve pas qu’ils sont identiques |
| [OpenRouter](https://openrouter.ai/docs/faq) | Comparer des réponses gratuites sur données fictives | 50 requêtes/jour au total sans achat. Le [routeur gratuit](https://openrouter.ai/docs/guides/routing/routers/free-router) choisit un modèle variable. Consigner le modèle réellement retourné |
| [Cloudflare Workers AI](https://developers.cloudflare.com/workers-ai/platform/pricing/) | Classification distante, Llama 3.2 3B | 10 000 neurones/jour sur Workers Free. Avec 500 jetons en entrée et 50 en sortie, estimation de 3,83625 neurones par appel, hors autres limites. Pas de garantie de débit |
| [Groq](https://console.groq.com/docs/rate-limits) | Comparer GPT-OSS 20B et la transcription Whisper | Quotas par compte et modèle à vérifier. Ne jamais envoyer de conversation privée au banc d’essai |
| [Cohere](https://docs.cohere.com/docs/rate-limits) | Classement et recherche en évaluation | 1 000 appels mensuels avec une clé d’essai, à écarter pour un service permanent |
| [Gemini](https://ai.google.dev/gemini-api/terms) | Évaluation interne seulement après vérification des conditions | Google exige le service payant pour les clients API mis à disposition d’utilisateurs dans l’EEE |
| [Mistral](https://docs.mistral.ai/admin/billing-usage), [Hugging Face](https://huggingface.co/docs/inference-providers/main/pricing), [GitHub Models](https://docs.github.com/en/github-models) | Hors budget gratuit récurrent | Respectivement API facturée en mode gratuit, crédits à acheter sur compte gratuit, et service retiré |

## Essayer la délégation

Python 3.10 ou plus. La commande par défaut simule la répartition sans contacter de serveur. Les neuf exemples intégrés sont fictifs. Le plafond est commun au lot et repart à chaque commande. Chaque modèle consomme jusqu’à neuf requêtes. Prévoir ensuite un compteur quotidien partagé avant de planifier des exécutions.

```sh
python delegation.py --filtrer
python -m unittest discover -s tests -p test_delegation.py
```

Pour les essais réels, le modèle choisi doit déjà être disponible sur le serveur Ollama local d’Atelieria, port 11435. L’option distante exige une clé dans la variable d’environnement OPENROUTER_API_KEY. Ne jamais mettre cette clé dans le dépôt. Exécuter uniquement sur un compte dont les conditions et le budget ont été contrôlés.

```sh
python delegation.py --modele qwen3:1.7b --modele granite3.3:2b --plafond 18 --executer
python delegation.py --modele openrouter/free --filtrer --plafond 3 --executer
```

Le mode complet évalue tous les cas. Avec filtrage, les règles répondent correctement à six exemples et s’abstiennent sur trois. Cela réduit de neuf à trois les appels prévus pour un modèle. Les règles sont écrites sur ces exemples, ce qui favorise le résultat. Ce chiffre ne mesure aucune économie réelle de jetons.

**Étape suivante proposée.** Constituer 60 cas fictifs inédits, 20 par compétence, étiquetés avant comparaison. Évaluer les mêmes cas en ordre identique. Publier par modèle les erreurs, les abstentions, les interruptions, la durée et les jetons effectivement rapportés. Compter aussi les appels de relecture et ne jamais remplacer une mesure absente par zéro. Une proposition de décision reste soumise à un humain.
