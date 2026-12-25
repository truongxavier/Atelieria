"""Un seul appel à la fois depuis le pont local. Durée totale bornée par le parent."""
import datetime
import json
import os
from pathlib import Path
import secrets
import socket
import sqlite3
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gratuits

SOCKET = "/run/relais-gratuit/question"
DELAI = 120


DEBUT = Path("/run/maison-debut")
GROUPES = Path("/sys/fs/cgroup/system.slice")


def ouverte(debut):
    try:
        if DEBUT.read_text().strip() != str(debut):
            return False
        return all("populated 1" in (GROUPES / unite / "cgroup.events").read_text().splitlines()
                   for unite in ("agentes-runner.service", "maison-garde.service"))
    except (OSError, UnicodeError):
        return False


# Liste prudente issue des essais du 25 décembre. Le catalogue et les prix
# sont encore vérifiés en direct. Ces noms ne créent aucun compte dans le salon.
MODELES = {
    "flint": "recursive/flint-v1.1:free",
    "gemma26": "google/gemma-4-26b-a4b-it:free",
    "gemma31": "google/gemma-4-31b-it:free",
    "glm": "z-ai/glm-5.3:free",
}


def traiter(demande, debut, base, cle):
    date = datetime.datetime.fromisoformat(demande["date"])
    if date.tzinfo is None or not debut <= date.timestamp() <= time.time() + 2:
        return "Question hors séance. Renvoie-la pendant la séance."
    if not ouverte(debut):
        return "Séance fermée."
    texte = demande["texte"].strip()
    mots = texte.split(maxsplit=1)
    premier = mots[0] if mots else ""
    catalogue_seul = texte.casefold() == "liste"
    nom = premier.casefold().rstrip(",.:;!?")    # la dictée met une virgule après le nom
    if nom == "gemma":
        nom = "gemma26"
    explicite = "/" in premier or nom in MODELES
    if explicite or nom == "auto":
        if len(mots) < 2:
            return "Question absente."
        question = mots[1]
    elif not texte:
        return "Question absente."
    else:
        question = texte
    gratuits_du_jour = gratuits.gratuits(gratuits.catalogue())
    liste = [m for m in MODELES.values() if m in gratuits_du_jour]
    if not liste:
        return "Aucun modèle gratuit compatible disponible."
    if catalogue_seul:
        return "\n".join(liste)
    modele = MODELES.get(nom, premier) if explicite else secrets.choice(liste)
    if modele not in liste:
        return "Modèle hors sélection gratuite et confidentielle. Écris @openrouter liste."
    # Sans modèle nommé, un second essai après un refus HTTP reçu avant toute génération.
    for essai in range(2):
        try:
            r = gratuits.demander(modele, question, base, seance_ouverte=lambda: ouverte(debut),
                                  lire_cle=lambda: cle.read_text().strip())
            break
        except gratuits.Refus as erreur:
            if essai or explicite or erreur.statut not in (404, 429) or len(liste) < 2:
                return str(erreur)
            liste.remove(modele)
            modele = secrets.choice(liste)
        except TimeoutError:
            return "Délai dépassé. Aucun nouvel essai."
        except ValueError as erreur:
            if str(erreur) in ("quota local atteint", "séance fermée", "réponse coupée",
                               "modèle inattendu", "réponse vide", "coût non nul"):
                return str(erreur).capitalize() + "."
            return "Réponse non validée par le relais."
    texte = r["texte"]
    if len(texte) > 7500:
        texte = texte[:7500] + "\n[réponse abrégée]"
    return modele + "\n\n" + texte


def enfant():
    cle = Path(os.environ["CREDENTIALS_DIRECTORY"]) / "openrouter"
    base = sqlite3.connect(Path(os.environ["STATE_DIRECTORY"]) / "quota.db")
    try:
        print(traiter(json.load(sys.stdin), int(sys.argv[2]), base, cle))
    except TimeoutError:
        print("Délai dépassé.")
    except Exception:
        print("Réponse indisponible ou refusée. Aucun nouvel essai automatique.")


def appel(ligne, debut):
    limite = time.monotonic() + DELAI
    with subprocess.Popen([sys.executable, "-I", __file__, "appel", str(debut)],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as enfant:
        try:
            while ouverte(debut):
                restant = limite - time.monotonic()
                if restant <= 0:
                    return f"Délai de {DELAI} secondes atteint.".encode()
                try:
                    sortie, _ = enfant.communicate(ligne, timeout=min(1, restant))
                    return sortie if enfant.returncode == 0 and ouverte(debut) else b""
                except subprocess.TimeoutExpired:
                    ligne = None  # communicate poursuit l'envoi en cours
            return b""
        finally:
            if enfant.poll() is None:
                enfant.kill()


def serveur():
    debut = int(DEBUT.read_text())
    with socket.socket(socket.AF_UNIX) as s:
        s.bind(SOCKET)
        os.chmod(SOCKET, 0o660)
        s.listen(1)
        s.settimeout(1)
        while ouverte(debut):
            try:
                client, _ = s.accept()
            except socket.timeout:
                continue
            with client:
                try:
                    client.settimeout(3)
                    with client.makefile("rb") as flux:
                        ligne = flux.readline(32001)
                    if len(ligne) > 32000 or not ligne.endswith(b"\n"):
                        continue
                    client.sendall(appel(ligne, debut))
                except OSError:
                    pass


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "appel":
        enfant()
    else:
        serveur()
