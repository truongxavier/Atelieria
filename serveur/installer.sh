#!/usr/bin/env bash
# Prépare un serveur Ubuntu neuf pour l'Atelier. Peut être relancé sans rien casser.
#   sudo bash installer.sh      puis      sudo atelier-connecter
# Il ne contient aucun secret, n'ouvre aucun port sauf SSH et ne se met pas à jour depuis le dépôt.
set -euo pipefail

COMPTE=atelier
MAISON=/home/$COMPTE
DEPOT=https://github.com/truongxavier/Atelieria.git

dire() { printf '\n== %s\n' "$*"; }
en_atelier() { runuser -u "$COMPTE" -- env HOME="$MAISON" PATH="$MAISON/.local/bin:/usr/bin:/bin" "$@"; }

[ "$(id -u)" = 0 ] || { echo "Lancez : sudo bash installer.sh"; exit 1; }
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

dire "Claude Code"
if [ ! -x "$MAISON/.local/bin/claude" ]; then
  en_atelier bash -c 'cd && curl -fsSL https://claude.ai/install.sh -o .installer-claude.sh && bash .installer-claude.sh; e=$?; rm -f .installer-claude.sh; exit $e'
fi

dire "Démarrage automatique"
cat > /etc/systemd/system/atelier-claude.service <<U
[Unit]
Description=Claude Code de l'Atelier, pilotable depuis l'application Claude
After=network-online.target
Wants=network-online.target
# Tant que Xavier ne s'est pas connecté, il n'y a rien à lancer.
ConditionPathExists=$MAISON/.claude/.credentials.json

[Service]
Type=forking
User=$COMPTE
WorkingDirectory=$MAISON/atelieria
Environment=PATH=$MAISON/.local/bin:/usr/bin:/bin
ExecStart=/usr/bin/tmux new-session -d -s claude 'while true; do claude remote-control --name Atelier; sleep 30; done'
ExecStop=/usr/bin/tmux kill-session -t claude
Restart=on-failure
RestartSec=30

[Install]
WantedBy=multi-user.target
U
cat > /usr/local/bin/atelier-connecter <<U
#!/usr/bin/env bash
# À lancer une fois par Xavier : lui seul saisit son accès.
set -e
[ "\$(id -u)" = 0 ] || { echo "Lancez : sudo atelier-connecter"; exit 1; }
runuser -l $COMPTE -c 'export PATH=\$HOME/.local/bin:\$PATH; claude auth login'
systemctl restart atelier-claude
echo "Claude demande s'il peut travailler dans ce dossier : répondez y. Pour sortir ensuite : Ctrl+B puis D."
sleep 4
runuser -l $COMPTE -c 'tmux attach -t claude'
U
chmod 755 /usr/local/bin/atelier-connecter
systemctl daemon-reload
systemctl enable atelier-claude >/dev/null 2>&1

dire "Terminé"
en_atelier claude --version
echo "Dernier geste : sudo atelier-connecter"
echo "Tout arrêter, à tout moment : sudo systemctl disable --now atelier-claude"
