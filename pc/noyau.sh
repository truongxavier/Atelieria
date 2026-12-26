#!/bin/sh
# Ajoute au noyau de WSL le module nft_socket, que Microsoft ne fournit pas et que le salon exige pour séparer les IA.
# Fabriqué sur place, depuis le code officiel de Microsoft pour ce noyau précis. Refait tout seul si WSL change de noyau.
# Usage, en root : noyau.sh fabriquer NOYAU FICHIER_CONFIG DOSSIER | noyau.sh charger | noyau.sh installer
set -eu
RESERVE=/usr/local/lib/agora

fabriquer() { # $1 : nom complet du noyau ; $2 : sa configuration ; $3 : où ranger le module
  numero=${1%%-*}
  case "$1" in [0-9]*-microsoft-standard-WSL2) ;; *) echo "Noyau inconnu : $1"; exit 1 ;; esac
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -q
  apt-get install -y -q --no-install-recommends bc bison build-essential ca-certificates cpio curl flex gcc-14-plugin-dev kmod libelf-dev \
    libssl-dev pahole python3 xz-utils zstd >/dev/null
  travail=$(mktemp -d /var/tmp/agora-noyau.XXXXXX)
  trap 'rm -rf "$travail"' EXIT
  curl -fsSL --retry 3 "https://github.com/microsoft/WSL2-Linux-Kernel/archive/refs/tags/linux-msft-wsl-$numero.tar.gz" -o "$travail/source.tar.gz"
  mkdir "$travail/source"
  tar xzf "$travail/source.tar.gz" -C "$travail/source" --strip-components=1
  cp "$2" "$travail/source/.config"
  (
    cd "$travail/source"
    ./scripts/config --module NFT_SOCKET
    make -s olddefconfig
    [ "$(make -s kernelrelease)" = "$1" ] || { echo "Le code téléchargé ne correspond pas au noyau $1"; exit 1; }
    # Le noyau entier, pour que chaque fonction porte la même empreinte que dans celui de Microsoft : sinon Linux refuse le module.
    make -s -j"$(nproc)" vmlinux modules_prepare
    cp vmlinux.symvers Module.symvers
    make -s M=net/ipv4/netfilter
    make -s M=net/ipv6/netfilter
    make -s M=net/netfilter KBUILD_EXTRA_SYMBOLS="$PWD/net/ipv4/netfilter/Module.symvers $PWD/net/ipv6/netfilter/Module.symvers" nft_socket.ko
  )
  mkdir -p "$3"
  strip --strip-debug -o "$3/nft_socket.ko.nouveau" "$travail/source/net/netfilter/nft_socket.ko"
  mv "$3/nft_socket.ko.nouveau" "$3/nft_socket.ko"
}

charger() {
  noyau=$(uname -r)
  grep -q '^nft_socket ' /proc/modules && return 0
  modprobe -q nft_socket && return 0
  if [ ! -f "$RESERVE/$noyau/nft_socket.ko" ]; then
    echo "Fabrication du module pour $noyau : compter 5 à 20 minutes."
    zcat /proc/config.gz > /run/agora-config
    fabriquer "$noyau" /run/agora-config "$RESERVE/$noyau"
  fi
  modprobe -a nf_tables nf_socket_ipv4 nf_socket_ipv6
  insmod "$RESERVE/$noyau/nft_socket.ko"
}

installer() {
  [ -f /etc/agora-ia ] || { echo "Ce n'est pas le Linux « agora » : arrêt."; exit 1; }
  mkdir -p "$RESERVE"
  [ "$0" = "$RESERVE/noyau.sh" ] || install -m 755 "$0" "$RESERVE/noyau.sh"
  cat > /etc/systemd/system/agora-noyau.service <<FIN
[Unit]
Description=Module nft_socket pour separer les IA
Wants=network-online.target
After=network-online.target
Before=agentes-runner.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=$RESERVE/noyau.sh charger
TimeoutStartSec=infinity

[Install]
WantedBy=multi-user.target
FIN
  systemctl daemon-reload
  "$RESERVE/noyau.sh" charger
  systemctl enable --now agora-noyau.service
  systemctl reset-failed agentes-runner.service 2>/dev/null || true
  systemctl restart agentes-runner.service
  sleep 20
  agentes-runner status | head -12
}

case "${1:-}" in
fabriquer) [ $# -eq 4 ] || exit 2; fabriquer "$2" "$3" "$4" ;;
charger) charger ;;
installer) installer ;;
*) echo "usage : noyau.sh fabriquer NOYAU CONFIG DOSSIER | charger | installer"; exit 2 ;;
esac
