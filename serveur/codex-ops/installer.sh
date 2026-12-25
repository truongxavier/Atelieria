#!/bin/sh
# Amorçage par l'administrateur existant, après relecture du commit.
# Aucun accès distant nouveau, aucune connexion de compte, aucun service démarré.
set -eu
umask 077
PATH=/usr/sbin:/usr/bin:/sbin:/bin
export PATH
die() { echo "$*" >&2; exit 1; }
acct=atelier-codex
home=/home/atelier-codex
marker=/etc/atelier-codex.uid
wrapper=/usr/local/sbin/atelier-codex-ops
policy=/etc/sudoers.d/atelier-codex
rule='atelier-codex ALL=(root) NOPASSWD: /usr/local/sbin/atelier-codex-ops etat, /usr/local/sbin/atelier-codex-ops fermer'
src=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)/atelier-codex-ops

[ "$#" = 1 ] && [ "$1" = --installer ] || die "Usage : sudo sh installer.sh --installer"
[ "$(id -u)" = 0 ] || die "Administrateur nécessaire"
. /etc/os-release
[ "$ID" = debian ] && [ "$VERSION_ID" = 13 ] || die "Debian 13 attendu"
[ -f "$src" ] || die "Script manquant"
[ -x /usr/local/sbin/maison ] && [ ! -L /usr/local/sbin/maison ] || die "Commande maison manquante ou lien"
[ "$(stat -c '%u' /usr/local/sbin/maison)" = 0 ] || die "maison doit appartenir à root"
[ -z "$(find /usr/local/sbin/maison -perm /022 -print)" ] || die "maison modifiable par un tiers"
command -v visudo >/dev/null || die "sudo absent"
visudo -c >/dev/null || die "Configuration sudo existante invalide"

# Ne reprend jamais un compte ou un fichier préexistant d'origine inconnue.
if getent passwd "$acct" >/dev/null; then
  [ -f "$marker" ] && [ ! -L "$marker" ] && [ "$(stat -c '%u:%a' "$marker")" = 0:600 ] || die "Compte existant sans marqueur fiable"
  [ "$(cat "$marker")" = "$(id -u "$acct")" ] || die "UID incohérent"
else
  [ ! -e "$marker" ] && [ ! -L "$marker" ] || die "Marqueur orphelin : intervention nécessaire"
  [ ! -e "$home" ] && [ ! -L "$home" ] || die "Dossier existant : intervention nécessaire"
  ! getent group "$acct" >/dev/null || die "Groupe existant : intervention nécessaire"
  for f in "$wrapper" "$policy"; do
    [ ! -e "$f" ] && [ ! -L "$f" ] || die "Fichier de délégation préexistant : $f"
  done
  useradd --create-home --home-dir "$home" --shell /bin/bash --user-group "$acct"
  passwd -l "$acct" >/dev/null
  printf '%s\n' "$(id -u "$acct")" > "$marker"
fi
[ "$(getent passwd "$acct" | cut -d: -f6)" = "$home" ] || die "Dossier du compte incohérent"
[ "$(id -Gn "$acct")" = "$acct" ] || die "Groupes supplémentaires : intervention nécessaire"
[ -d "$home" ] && [ ! -L "$home" ] && [ "$(stat -c '%u' "$home")" = "$(id -u "$acct")" ] || die "Dossier du compte non conforme"
# Le compte ne reçoit pas de mot de passe ; clés SSH éventuelles à part.
[ "$(passwd -S "$acct" | awk '{print $2}')" = L ] || die "Mot de passe non verrouillé"
chmod 0700 "$home"

tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT HUP INT TERM
printf '%s\n' "$rule" > "$tmp/policy"
chmod 0440 "$tmp/policy"
visudo -c -f "$tmp/policy" >/dev/null || die "Règle sudo invalide"

# Vérifier les deux destinations avant de modifier quoi que ce soit.
for f in "$wrapper" "$policy"; do
  [ ! -L "$f" ] || die "Destination symbolique : $f"
done
if [ -e "$wrapper" ]; then
  [ -f "$wrapper" ] && [ "$(stat -c '%u:%g:%a' "$wrapper")" = 0:0:755 ] && cmp -s "$src" "$wrapper" || die "Wrapper existant différent : mise à jour manuelle"
fi
if [ -e "$policy" ]; then
  [ -f "$policy" ] && [ "$(stat -c '%u:%g:%a' "$policy")" = 0:0:440 ] && cmp -s "$tmp/policy" "$policy" || die "Règle existante différente : intervention nécessaire"
fi
[ -e "$wrapper" ] || install -o root -g root -m 0755 "$src" "$wrapper"
nouvelle=0
if [ ! -e "$policy" ]; then
  install -o root -g root -m 0440 "$tmp/policy" "$policy"
  nouvelle=1
fi
if ! visudo -c >/dev/null; then
  [ "$nouvelle" = 0 ] || rm -- "$policy"
  die "Règle annulée : vérifier sudo"
fi
echo "Compte dédié préparé. Aucun modèle lancé. Aucun accès réseau ajouté."
echo "Administrateur : contrôler les droits effectifs (sudo -l -U atelier-codex) avant tout accès."
