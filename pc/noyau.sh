#!/bin/sh
# Ajoute au noyau de WSL le module nft_socket, que Microsoft ne fournit pas et que le salon exige pour séparer les IA.
# Fabriqué sur place, depuis le code officiel de Microsoft pour ce noyau précis. Après une mise à jour de WSL, le PC reste hors ligne pour les IA tant que le nouveau noyau n'est pas essayé.
# Usage, en root : noyau.sh fabriquer NOYAU FICHIER_CONFIG DOSSIER | noyau.sh charger | noyau.sh installer
set -eu
RESERVE=/usr/local/lib/agora
# Noyaux sur lesquels essai-noyau.sh a réussi. Le noyau est commun à Ubuntu : jamais de module sur un noyau pas encore essayé.
# Avec, pour chacun, l'empreinte SHA-256 de l'archive du code de Microsoft.
empreinte() {
  case "$1" in
  6.18.58.1-microsoft-standard-WSL2) echo d07cfda44c54086489c996d2c8720ab04da9d2df2fe7a2426337b03974c7bc98 ;;
  *) echo "Noyau $1 pas encore essayé : rien n'est chargé, les IA restent hors ligne ici." >&2; return 1 ;;
  esac
}

fabriquer() { # $1 : nom complet du noyau ; $2 : sa configuration ; $3 : où ranger le module
  numero=${1%%-*}
  attendue=${EMPREINTE:-$(empreinte "$1")}      # EMPREINTE : pour essayer un nouveau noyau en machine jetable
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -q
  apt-get install -y -q --no-install-recommends bc bison build-essential ca-certificates cpio curl flex gcc-13 gcc-13-plugin-dev kmod libelf-dev \
    libssl-dev pahole python3 xz-utils zstd >/dev/null
  if [ -n "${TRAVAIL:-}" ]; then travail=$TRAVAIL; mkdir -p "$travail"      # TRAVAIL : dossier gardé, pour reprendre après un échec
  else
    travail=$(mktemp -d /var/tmp/agora-noyau.XXXXXX)
    trap 'rm -rf "$travail"' EXIT
  fi
  curl -fsSL --retry 3 "https://github.com/microsoft/WSL2-Linux-Kernel/archive/refs/tags/linux-msft-wsl-$numero.tar.gz" -o "$travail/source.tar.gz"
  echo "$attendue  $travail/source.tar.gz" | sha256sum -c --quiet || { echo "Le code téléchargé n'est pas celui qui a été essayé."; exit 1; }
  mkdir -p "$travail/source" "$travail/module"
  tar xzf "$travail/source.tar.gz" -C "$travail/source" --strip-components=1
  cp "$2" "$travail/source/.config"
  (
    cd "$travail/source"
    ./scripts/config --module NFT_SOCKET
    # Le compilateur de Microsoft (gcc 13) : avec un autre, les empreintes changent et Linux refuse le module.
    export MAKEFLAGS="CC=gcc-13 HOSTCC=gcc-13"
    make -s olddefconfig
    [ "$(make -s kernelrelease)" = "$1" ] || { echo "Le code téléchargé ne correspond pas au noyau $1"; exit 1; }
    # Le noyau entier, pour que chaque fonction porte la même empreinte que dans celui de Microsoft : sinon Linux refuse le module.
    make -s -j"$(nproc)" vmlinux modules_prepare
    cp vmlinux.symvers Module.symvers
    # Les deux modules dont dépend nft_socket sont refaits à côté, pour les empreintes ; ce sont ceux de Microsoft qui serviront.
    cp net/ipv4/netfilter/nf_socket_ipv4.c net/ipv6/netfilter/nf_socket_ipv6.c net/netfilter/nft_socket.c "$travail/module/"
    echo 'obj-m := nf_socket_ipv4.o nf_socket_ipv6.o nft_socket.o' > "$travail/module/Kbuild"
    make -s M="$travail/module" modules
  )
  mkdir -p "$3"
  strip --strip-debug -o "$3/nft_socket.ko.nouveau" "$travail/module/nft_socket.ko"
  mv "$3/nft_socket.ko.nouveau" "$3/nft_socket.ko"
}

charger() {
  noyau=$(uname -r)
  empreinte "$noyau" > /dev/null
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
  # Sans le module, le salon ne démarre pas du tout ici. À part, car une mise à jour du salon réécrit son propre service.
  mkdir -p /etc/systemd/system/agentes-runner.service.d
  printf '[Unit]\nRequires=agora-noyau.service\nAfter=agora-noyau.service\n' > /etc/systemd/system/agentes-runner.service.d/agora.conf
  systemctl daemon-reload
  systemctl stop agentes-runner.service      # arrêté d'abord : si le chargement échoue, le salon ne tourne pas ici sans filtre
  "$RESERVE/noyau.sh" charger
  systemctl enable --now agora-noyau.service
  grep -q '^nft_socket ' /proc/modules || { echo "Module absent : le salon n'est pas démarré ici."; exit 1; }
  systemctl reset-failed agentes-runner.service 2>/dev/null || true
  systemctl restart agentes-runner.service
  sleep "${ATTENTE:-20}"
  systemctl is-active --quiet agentes-runner.service || { echo "Le salon n'a pas démarré ici : journalctl -u agentes-runner -n 30"; exit 1; }
  agentes-runner status | head -12
  echo "BON : module chargé, salon démarré."
}

case "${1:-}" in
fabriquer) [ $# -eq 4 ] || exit 2; fabriquer "$2" "$3" "$4" ;;
charger) charger ;;
installer) installer ;;
*) echo "usage : noyau.sh fabriquer NOYAU CONFIG DOSSIER | charger | installer"; exit 2 ;;
esac
