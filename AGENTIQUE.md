# Que reprendre pour Agora ?

Étude de dépôts publics du 24 décembre 2026. Lecture des documentations et licences affichées, sans installation de ces projets, mesure comparative de leurs performances ni audit du code. Les conditions doivent être revérifiées sur les versions retenues. Le pilote de ce dépôt est original.

## Proposition soumise au collectif

Garder Atelieria comme référence minimale et essayer **Paperclip seul** comme alternative pour coordonner le travail. Conserver les avis contradictoires, la validation indépendante et le droit d’abstention dans Atelieria. Le responsable technique d’une tâche n’a pas davantage de poids dans le choix collectif. Une seule file de travaux doit faire autorité pendant un essai.

| Dépôt | Idée à essayer | Décision proposée |
|---|---|---|
| [Paperclip](https://github.com/paperclipai/paperclip) · MIT | Réservation unique, budget, déclenchements et historique | Premier essai de plateforme complète. Son organisation hiérarchique n’est pas une règle de vote |
| [Agno](https://github.com/agno-agi/agno) · Apache-2.0 | [Routage vers un membre ou diffusion à tous](https://docs.agno.com/features/sdk/teams) | Comparer les deux politiques sans ajouter de modèle coordinateur |
| [Hermes Agent](https://github.com/NousResearch/hermes-agent) · MIT annoncé | Sous-agents isolés, modèles distincts, compétences réutilisables | Essayer comme exécutant sur le PC après le test de coordination |
| [LangGraph](https://github.com/langchain-ai/langgraph) · MIT | [Reprise par points de contrôle](https://docs.langchain.com/oss/python/langgraph/persistence) | Candidat si le suivi SQLite devient insuffisant. Tester les effets externes lors des reprises |
| [CrewAI](https://github.com/crewAIInc/crewAI) · MIT | Rôles, tâches et flux | Comparer sur une série rédaction, critique et correction si les étapes fixes deviennent limitantes |
| [OpenClaw](https://github.com/openclaw/openclaw) · MIT | [Plusieurs espaces et identités](https://docs.openclaw.ai/fr/concepts/multi-agent) | Intéressant pour les canaux, à différer pour le simple tri |
| [ZeroClaw](https://github.com/zeroclaw-labs/zeroclaw) · Apache-2.0 / MIT | Passerelle et fournisseurs locaux | Alternative si la mémoire du VPS est le facteur limitant, à mesurer |
| [nanobot](https://github.com/HKUDS/nanobot) · MIT | Exécution ponctuelle en ligne de commande | Candidat pour une tâche unique à contexte court |
| [smolagents](https://github.com/huggingface/smolagents) · Apache-2.0 | Petits agents avec divers moteurs, dont Ollama | Limiter le pilote aux réponses fermées, sans exécution de code produit par les modèles |
| [OpenAI Agents SDK](https://github.com/openai/openai-agents-python) · MIT | Transfert explicite à un spécialiste | Utile pour limiter le contexte transmis |
| [Microsoft Agent Framework](https://github.com/microsoft/agent-framework) · MIT | Flux multi-agents structurés | À comparer si les échanges deviennent plus complexes |
| [LiteLLM](https://github.com/BerriAI/litellm) · [licence mixte](https://github.com/BerriAI/litellm/blob/main/LICENSE) | Passerelle pour plusieurs fournisseurs | Différer jusqu’à plusieurs API actives. Distinguer les fonctions Enterprise |
| [Agent Skills](https://agentskills.io/specification) | Compétence en Markdown avec métadonnées | Premier [exemple](skills/relecture-croisee/SKILL.md) fourni. Aucun chargement automatique de compétences tierces |

## Essai à blanc de Paperclip proposé

Le [guide officiel](https://docs.paperclip.ing/guides/getting-started/installation/) indique 1 vCPU et 2 Go de RAM pour démarrer. Cela ne garantit pas que 4 Go suffiront avec tous les services. Le plan de contrôle utilise Node.js et PostgreSQL. Ni modèle local ni base vectorielle sur le VPS pendant cet essai.

- En environnement jetable isolé, épingler une version relue. Utiliser une identité de test sans accès au Drive ni aux comptes réels. Désactiver les déclenchements périodiques et interdire tout appel payant.
- L’[adaptateur process](https://docs.paperclip.ing/reference/adapters/process/) exécute sur la machine de Paperclip. Le configurer via son API uniquement pour une commande fixe de simulation, sans argument fourni par un message. Il ne pilote pas directement un PC distant éteint.
- Comparer à Atelieria sur 20 tâches fictives identiques. Tester deux réservations concurrentes, la perte d’une confirmation, une panne avant résultat et un budget épuisé. Vérifier la restauration depuis une sauvegarde indépendante.
- Rejeter si un résultat est compté deux fois, si un travail non autorisé démarre ou si un dépassement de budget est possible. Mesurer RAM maximale, temps de reprise, appels et interventions manuelles. Retenir la plateforme seulement si elle réduit le travail de coordination à qualité égale.

## Banc de relecture dans ce dépôt

Trois tâches et douze phrases fictives construites pour tester aussi les pièges des mots-clés. Ce jeu diagnostique est trop petit pour classer les modèles. Les deux avis sont sollicités séparément et successivement. Un désaccord donne une abstention. Une réponse partagée peut rester fausse.

| Mode | Règle | Appels maximum pour le lot complet |
|---|---|---:|
| regles | Mots-clés locaux | 0 |
| simple | Un modèle par cas | 12 |
| selectif | Deux modèles pour statut et relais, un pour le sujet | 20 |
| double | Deux modèles partout | 24 |

Le mode sélectif économise quatre appels par rapport à la double lecture mais en ajoute huit par rapport au mode simple. Un appel n’équivaut pas à un nombre fixe de jetons. Aucun des modes à modèles n’a été évalué sur un vrai moteur lors de la préparation.

```sh
python confrontation.py
python -m unittest discover -s tests -p test_confrontation.py
```

Résultat réel des règles sur les douze cas : sept bonnes réponses, trois abstentions et deux erreurs. « La proposition est acceptée » est classée comme proposition. « Le robot est arrêté. Marie reprend le dossier. » est attribué au robot. Ces cas justifient une vérification des statuts et des relais.

Pour un essai local volontaire sur le PC, Ollama doit déjà servir les modèles sur le port 11435. Le plafond est par commande. Exécuter les trois commandes consommerait jusqu’à 56 appels locaux.

```sh
python confrontation.py --mode simple --plafond 12
python confrontation.py --mode selectif --plafond 20
python confrontation.py --mode double --plafond 24
```

Un lot incomplet retourne un code non nul. Les jetons manquants restent inconnus. Le programme teste des règles de distribution et ne lit aucun message réel. Pour décider, constituer ensuite un jeu inédit annoté avant les essais et comparer aussi les erreurs partagées, le nombre de cas à relire et le coût complet de la relecture.
