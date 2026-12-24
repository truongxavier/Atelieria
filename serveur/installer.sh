#!/usr/bin/env bash
# Prépare un serveur Ubuntu neuf pour l'Atelier. Relançable sans rien casser.
#   sudo bash installer.sh              cœur libre : salon Quorus + compte OpenCode
#   sudo bash installer.sh claude codex cœur + outils Claude / Codex, comptes séparés
#
# Identités distinctes, jamais un compte commun pour les IA :
#   atelier-salon  service Quorus seul, aucun shell de connexion
#   ia-opencode    OpenCode
#   ia-claude      Claude Code (si demandé)
#   ia-codex       Codex (si demandé)
# Chaque maison est en 700 : une IA ne lit ni les identifiants ni le secret
# d'une autre. Le seul espace commun est /srv/atelieria (groupe
# atelier-partage, setgid), qui ne doit contenir aucun secret.
# Aucun port entrant sauf le port SSH réellement configuré, détecté avant
# d'activer le pare-feu pour ne jamais enfermer Xavier dehors.
set -euo pipefail
cd /

QUORUS=quorus-ai==0.7.20
DEPOT=https://github.com/truongxavier/Atelieria.git
PARTAGE=/srv/atelieria
GROUPE=atelier-partage

dire() { printf '\n== %s\n' "$*"; }
maison() { getent passwd "$1" | cut -d: -f6; }
en_compte() {
  local compte=$1; shift
  local home; home=$(maison "$compte")
  runuser -u "$compte" -- env -i LANG=C.UTF-8 USER="$compte" HOME="$home" \
    PATH="$home/.local/bin:$home/.opencode/bin:/usr/bin:/bin" \
    PIPX_HOME="$home/.local/share/pipx" PIPX_BIN_DIR="$home/.local/bin" "$@"
}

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
apt-get install -yq git tmux curl ca-certificates python3 pipx podman ufw fail2ban unattended-upgrades openssh-server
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

dire "Pare-feu : seul le port SSH configuré entre"
# Détecter le(s) port(s) SSH effectif(s) AVANT d'activer ufw : un SSH sur
# port non standard ne doit pas être coupé par notre propre pare-feu.
ports_ssh=$(sshd -T 2>/dev/null | awk '$1=="port"{print $2}' | sort -u)
[ -n "$ports_ssh" ] || ports_ssh=22
for p in $ports_ssh; do ufw allow "$p/tcp" >/dev/null; echo "SSH autorisé : port $p"; done
ufw --force enable >/dev/null

dire "Comptes séparés, sans droits d'administrateur"
getent group "$GROUPE" >/dev/null || groupadd "$GROUPE"
creer_compte() { # nom, shell
  id "$1" >/dev/null 2>&1 || useradd --create-home --shell "$2" "$1"
  usermod -aG "$GROUPE" "$1"
  chmod 700 "$(maison "$1")"
}
creer_compte atelier-salon /usr/sbin/nologin
creer_compte ia-opencode /bin/bash
for ia in "$@"; do creer_compte "ia-$ia" /bin/bash; done

dire "Espace commun $PARTAGE (aucun secret dedans)"
install -d -o root -g "$GROUPE" -m 2770 "$PARTAGE"
if [ ! -d "$PARTAGE/atelieria/.git" ]; then
  # Clone par le compte OpenCode, puis droits de groupe en écriture.
  en_compte ia-opencode git clone -q "$DEPOT" "$PARTAGE/atelieria"
  chgrp -R "$GROUPE" "$PARTAGE/atelieria"
  chmod -R g+rwX "$PARTAGE/atelieria"
  find "$PARTAGE/atelieria" -type d -exec chmod g+s {} +
  # Dépôt partagé entre comptes distincts : git doit l'accepter pour chacun.
  for c in ia-opencode ia-claude ia-codex; do
    id "$c" >/dev/null 2>&1 && en_compte "$c" git config --global --add safe.directory "$PARTAGE/atelieria" || true
  done
fi

# Télécharge un installateur officiel, journalise son empreinte, puis le
# lance sous le compte de l'IA concernée, jamais sous un compte commun.
# Limite assumée : ces installateurs ne sont pas épinglés par l'amont ;
# l'empreinte journalisée permet au moins de savoir ce qui a tourné.
depuis() { # compte, url
  local compte=$1 url=$2 f
  f=$(mktemp); curl -fsSL "$url" -o "$f"; chmod 644 "$f"
  echo "Installateur $url sha256=$(sha256sum "$f" | cut -d' ' -f1)"
  (cd "$(maison "$compte")" && en_compte "$compte" env CODEX_NON_INTERACTIVE=1 bash "$f")
  rm -f "$f"
}

dire "Cœur libre : OpenCode (ia-opencode) et Quorus (atelier-salon)"
[ -x "$(maison ia-opencode)/.opencode/bin/opencode" ] || depuis ia-opencode https://opencode.ai/install
(cd "$(maison atelier-salon)" && en_compte atelier-salon pipx install "$QUORUS")

for ia in "$@"; do
  dire "En option : $ia (compte ia-$ia)"
  en_compte "ia-$ia" bash -c "command -v $ia" >/dev/null && continue
  case "$ia" in
    claude) depuis ia-claude https://claude.ai/install.sh ;;
    codex)  depuis ia-codex https://chatgpt.com/codex/install.sh ;;
  esac
done

dire "Salon Quorus, joignable depuis ce serveur seulement"
SALON_HOME=$(maison atelier-salon)
if [ ! -d "$SALON_HOME/.quorus" ]; then
  python3 -c 'import secrets; print(secrets.token_hex(24))' \
    | (cd "$SALON_HOME" && en_compte atelier-salon quorus init xavier --relay-url http://127.0.0.1:8080 --secret -)
fi
chmod 700 "$SALON_HOME"
cat > /etc/systemd/system/atelier-salon.service <<U
[Unit]
Description=Salon de l'Atelier (Quorus)
After=network-online.target
Wants=network-online.target

[Service]
User=atelier-salon
Group=atelier-salon
WorkingDirectory=$SALON_HOME
Environment=PATH=$SALON_HOME/.local/bin:/usr/bin:/bin
ExecStart=$SALON_HOME/.local/bin/quorus relay --host 127.0.0.1 --port 8080
Restart=always
RestartSec=10
# Limites : une boucle entre IA ne doit ni saturer la machine ni durer.
MemoryMax=1G
CPUQuota=100%
TasksMax=128
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=tmpfs
BindPaths=$SALON_HOME
ReadWritePaths=$SALON_HOME

[Install]
WantedBy=multi-user.target
U
systemctl daemon-reload
systemctl enable --now atelier-salon

dire "Terminé"
en_compte ia-opencode opencode --version || true
en_compte atelier-salon pipx list --short || true
echo "Comptes : atelier-salon (service), ia-opencode$([ $# -gt 0 ] && printf ', ia-%s' "$@")"
echo "Espace commun sans secret : $PARTAGE/atelieria"
echo "Reste à faire par Xavier : connecter chaque IA sous son propre compte."
echo "Tout arrêter, à tout moment : sudo systemctl disable --now atelier-salon"
