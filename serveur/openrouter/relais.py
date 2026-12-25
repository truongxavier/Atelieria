"""Un seul appel à la fois depuis le pont local. Durée totale bornée par le parent."""
import datetime
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gratuits

SOCKET = "/run/relais-gratuit/question"
DELAI = 120


def traiter(demande, debut, base, cle):
    date = datetime.datetime.fromisoformat(demande["date"])
    if date.tzinfo is None or not debut <= date.timestamp() <= time.time() + 2:
        return "Question hors séance. Renvoie-la pendant la séance."
    liste = gratuits.gratuits(gratuits.catalogue())
    if not liste:
        return "Aucun modèle gratuit disponible."
    if demande["texte"].strip() == "liste":
        return "\n".join(liste)
    modele, question = demande["texte"].split(maxsplit=1)
    if modele == "auto":
        import secrets
        modele = secrets.choice(liste)
    if modele not in liste:
        return "Modèle indisponible. Écris @openrouter liste."
    # Le service disparaît à la fermeture. Vérifier aussi que la séance n'a pas changé.
    def ouverte():
        if Path("/run/maison-debut").read_text().strip() != str(debut):
            return False
        return all(subprocess.run(["/usr/bin/systemctl", "is-active", "--quiet", unite],
                                  timeout=3).returncode == 0
                   for unite in ("agentes-runner.service", "maison-garde.service"))
    r = gratuits.demander(modele, question, base, seance_ouverte=ouverte,
                          lire_cle=lambda: cle.read_text().strip())
    texte = r["texte"]
    if len(texte) > 7500:
        texte = texte[:7500] + "\n[réponse abrégée]"
    return modele + "\n\n" + texte


def enfant():
    cle = Path(os.environ["CREDENTIALS_DIRECTORY"]) / "openrouter"
    base = sqlite3.connect(Path(os.environ["STATE_DIRECTORY"]) / "quota.db")
    try:
        print(traiter(json.load(sys.stdin), int(sys.argv[2]), base, cle))
    except Exception:
        print("Réponse indisponible ou refusée. Aucun nouvel essai automatique.")


def serveur():
    debut = int(Path("/run/maison-debut").read_text())
    with socket.socket(socket.AF_UNIX) as s:
        s.bind(SOCKET)
        os.chmod(SOCKET, 0o660)
        s.listen(1)
        while True:
            client, _ = s.accept()
            with client:
                try:
                    client.settimeout(3)
                    with client.makefile("rb") as flux:
                        ligne = flux.readline(32001)
                    if len(ligne) > 32000 or not ligne.endswith(b"\n"):
                        continue
                    r = subprocess.run([sys.executable, "-I", __file__, "appel", str(debut)],
                                       input=ligne, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                       timeout=DELAI, check=True)
                    client.sendall(r.stdout)
                except subprocess.TimeoutExpired:
                    try:
                        client.sendall(b"Delai de 120 secondes atteint.")
                    except OSError:
                        pass
                except (OSError, subprocess.CalledProcessError):
                    pass


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "appel":
        enfant()
    else:
        serveur()
