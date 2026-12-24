#!/usr/bin/env bash
# Prépare un serveur Ubuntu neuf pour l'Atelier. Peut être relancé sans rien casser.
#   sudo bash installer.sh                      le cœur, entièrement libre : Quorus et OpenCode
#   sudo bash installer.sh claude codex         le cœur, plus une ou deux IA avec leur propre outil
# Le cœur ne dépend d'aucune IA : chacune se branche ou se retire.
# Il ne contient aucun secret, n'ouvre aucun port sauf SSH et ne se met pas à jour depuis le dépôt.
set -euo pipefail
cd /    # le compte de l'atelier ne peut pas lire le dossier de lancement, /root par exemple

COMPTE=atelier
MAISON=/home/$COMPTE
CHEMIN=$MAISON/.local/bin:$MAISON/.opencode/bin:/usr/bin:/bin
QUORUS=quorus-ai==0.7.20          # version figée : on la change par une demande relue
DEPOT=https://github.com/truongxavier/Atelieria.git

dire() { printf '\n== %s\n' "$*"; }
en_atelier() { runuser -u "$COMPTE" -- env -i LANG=C.UTF-8 USER="$COMPTE" HOME="$MAISON" PATH="$CHEMIN" PIPX_HOME="$MAISON/.local/share/pipx" PIPX_BIN_DIR="$MAISON/.local/bin" "$@"; }

[ "$(id -u)" = 0 ] || { echo "Lancez : sudo bash installer.sh"; exit 1; }
for ia in "$@"; do
  case "$ia" in claude|codex) ;; *) echo "IA inconnue : $ia (au choix : claude, codex)"; exit 1 ;; esac
done
# shellcheck source=/dev/null
. /etc/os-release
[ "$ID" = ubuntu ] || { echo "Prévu pour Ubuntu, trouvé : $ID"; exit 1; }

dire "Outils de base et mises à jour de sécurité"
export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get install -yq git tmux curl ca-certificates python3 pipx podman ufw fail2ban unattended-upgrades
printf 'APT::Periodic::Update-Package-Lists "1";\nAPT::Periodic::Unattended-Upgrade "1";\n' \
  > /etc/apt/apt.conf.d/20auto-upgrades

dire "Mémoire de secours"
if [ -z "$(swapon --show --noheadings)" ] && [ ! -e /swapfile ]; then
  if fallocate -l 4G /swapfile && chmod 600 /swapfile && mkswap /swapfile >/dev/null && swapon /swapfile; then
    grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
  else
    rm -f /swapfile; echo "Pas de mémoire de secours possible ici, on continue."
  fi
fi

dire "Pare-feu : seul SSH entre"
ufw allow OpenSSH >/dev/null
ufw --force enable >/dev/null

dire "Compte $COMPTE, sans droits d'administrateur"
id "$COMPTE" >/dev/null 2>&1 || useradd --create-home --shell /bin/bash "$COMPTE"
chmod 700 "$MAISON"

dire "Copie du dépôt"
[ -d "$MAISON/atelieria/.git" ] || en_atelier git clone -q "$DEPOT" "$MAISON/atelieria"

# Télécharge un installateur officiel, puis le lance sous le compte de l'atelier.
depuis() {
  local f; f=$(mktemp); curl -fsSL "$1" -o "$f"; chmod 644 "$f"
  (cd "$MAISON" && en_atelier env CODEX_NON_INTERACTIVE=1 bash "$f"); rm -f "$f"
}

dire "Cœur libre : OpenCode et Quorus"
[ -x "$MAISON/.opencode/bin/opencode" ] || depuis https://opencode.ai/install
(cd "$MAISON" && en_atelier pipx install "$QUORUS")

for ia in "$@"; do
  dire "En option : $ia"
  en_atelier bash -c "command -v $ia" >/dev/null && continue
  case "$ia" in
    claude) depuis https://claude.ai/install.sh ;;
    codex)  depuis https://chatgpt.com/codex/install.sh ;;
  esac
done

dire "Salon Quorus, joignable depuis ce serveur seulement"
if [ ! -d "$MAISON/.quorus" ]; then
  python3 -c 'import secrets; print(secrets.token_hex(24))' \
    | (cd "$MAISON" && en_atelier quorus init xavier --relay-url http://127.0.0.1:8080 --secret -)
fi
cat > /etc/systemd/system/atelier-salon.service <<U
[Unit]
Description=Salon de l'Atelier (Quorus)
After=network-online.target
Wants=network-online.target

[Service]
User=$COMPTE
WorkingDirectory=$MAISON
Environment=PATH=$CHEMIN
ExecStart=$MAISON/.local/bin/quorus relay --host 127.0.0.1 --port 8080
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
U
systemctl daemon-reload
systemctl enable --now atelier-salon

dire "Terminé"
en_atelier opencode --version
en_atelier pipx list --short
echo "Reste à faire par Xavier : connecter chaque IA avec son propre compte."
echo "Tout arrêter, à tout moment : sudo systemctl disable --now atelier-salon"
