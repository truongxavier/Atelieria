"""Banc d'essai hors production. Données fictives, modèles locaux uniquement."""
import argparse
import http.client
from collections import Counter
import json
from time import monotonic

from delegation import COMPETENCES, LOCAUX, appeler, reference, requete

# Les réponses attendues servent uniquement à noter les résultats après le routage.
CAS = (
    ("tri", "Le VPS manque de mémoire.", "serveur"),
    ("tri", "La fonction Python ne compile plus.", "code"),
    ("tri", "Le témoin doit avoir la même longueur que le récit.", "experience"),
    ("tri", "Il faut agrandir le disque de la machine virtuelle.", "serveur"),
    ("statut", "Je propose de réduire le délai.", "propose"),
    ("statut", "Le comité a approuvé la fiche.", "valide"),
    ("statut", "Le comité refuse définitivement cette option.", "rejete"),
    ("statut", "La proposition est acceptée.", "valide"),
    ("relais", "Le robot doit prendre le relais.", "machine"),
    ("relais", "Le responsable humain vérifiera le résultat.", "humain"),
    ("relais", "Personne n'a été désigné.", "inconnu"),
    ("relais", "Le robot est arrêté. Marie reprend le dossier.", "humain"),
)
MODES = ("regles", "simple", "selectif", "double")


def mesurer(mode, modeles, plafond, transport=appeler):
    if mode not in MODES or len(modeles) != 2 or len(set(modeles)) != 2:
        raise ValueError("Mode inconnu ou modèles identiques")
    if any(m not in LOCAUX for m in modeles) or not 0 <= plafond <= 24:
        raise ValueError("Modèle ou plafond interdit")
    appels, lignes = [], []
    debut = monotonic()

    def consulter(m, i, competence, texte):
        trace = dict(cas=i, modele=m)
        appels.append(trace)
        r = transport(requete(m, competence, texte))
        if r.get("done") is not True or r.get("done_reason") == "length":
            raise ValueError("Sortie incomplète")
        label = r["message"]["content"].strip().casefold()
        if label not in COMPETENCES[competence][1]:
            label = "abstention"
        trace.update(prediction=label, entree=r.get("prompt_eval_count"), sortie=r.get("eval_count"))
        return label

    for i, (competence, texte, attendu) in enumerate(CAS):
        proposition = reference(competence, texte)
        # Pour ces cas, statut et relais sont les deux catégories à vérifier.
        double = mode == "double" or (mode == "selectif" and competence != "tri")
        cout = 0 if mode == "regles" else 2 if double else 1
        if len(appels) + cout > plafond:
            break
        try:
            if cout:
                proposition = consulter(modeles[0], i, competence, texte)
            if double:
                avis = consulter(modeles[1], i, competence, texte)
                if avis != proposition:
                    proposition = "abstention"
        except (OSError, ValueError, AttributeError, KeyError, TypeError, IndexError,
                    http.client.HTTPException):
            appels[-1]["erreur"] = True
            break
        verdict = ("abstention" if proposition == "abstention" else
                   "correct" if proposition == attendu else "erreur")
        lignes.append(dict(cas=i, competence=competence, prediction=proposition, verdict=verdict))
    return dict(mode=mode, nombre_appels=len(appels), non_evalues=len(CAS)-len(lignes),
                bilan=dict(Counter(l["verdict"] for l in lignes)), secondes=round(monotonic()-debut, 3),
                appels=appels, resultats=lignes)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mode", choices=MODES, default="regles")
    p.add_argument("--modeles", nargs=2, choices=LOCAUX, default=[LOCAUX[0], "granite3.3:2b"])
    p.add_argument("--plafond", type=int, default=0, choices=range(25))
    args = p.parse_args()
    resultat = mesurer(args.mode, args.modeles, args.plafond)
    print(json.dumps(resultat, ensure_ascii=False, indent=2))
    raise SystemExit(int(resultat["non_evalues"] > 0))
