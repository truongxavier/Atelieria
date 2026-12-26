#!/bin/sh
# Lancé par preparer.ps1, en root, dans le Linux « agora » du PC. Peut être relancé sans risque.
set -eu
[ -n "${WSL_DISTRO_NAME:-}" ] && [ "$WSL_DISTRO_NAME" != agora ] && { echo "Ce n'est pas le Linux « agora » : arrêt."; exit 1; }

case "$1" in
installer)
  # Marque lue par preparer.ps1 : un autre Linux du même nom n'est jamais modifié.
  touch /etc/agora-ia
  # Ni disques, ni programmes, ni affichage (donc presse-papiers) Windows dans ce Linux ; la carte graphique reste.
  cat > /etc/wsl.conf <<'FIN'
[general]
guiApplications=false
[boot]
systemd=true
[automount]
enabled=false
mountFsTab=false
[interop]
enabled=false
appendWindowsPath=false
[gpu]
enabled=true
[user]
default=root
FIN
  echo /usr/lib/wsl/lib > /etc/ld.so.conf.d/carte-graphique.conf
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -q
  apt-get install -y -q --no-install-recommends ca-certificates curl git jq make nodejs npm procps python3 python3-pip \
    python3-pytest python3-venv ripgrep shellcheck systemd systemd-sysv dbus
  ;;
verifier)
  defaut=0
  dit() { if [ "$1" -eq 0 ]; then echo "  bon     $2"; else echo "  DEFAUT  $2"; defaut=1; fi; }
  sans_droits() { setpriv --reuid=65534 --regid=65534 --clear-groups "$@"; }
  i=0
  while [ "$i" -lt 30 ]; do
    case "$(systemctl is-system-running 2>/dev/null || true)" in running|degraded) break ;; esac
    i=$((i + 1)); sleep 1
  done
  r=0; [ "$i" -lt 30 ] || r=1; dit $r "services de Linux démarrés"
  r=0; VERSION_ID=$(sed -n 's/^VERSION_ID="\(.*\)"/\1/p' /etc/os-release); [ "$VERSION_ID" = 13 ] || r=1; dit $r "Debian 13 (trouvé : $VERSION_ID)"
  r=0; systemctl --version | grep -q +BPF_FRAMEWORK || r=1; dit $r "un compte séparé par IA possible"
  # La séparation repose sur ce filtre : on constate qu'il refuse vraiment, et que la même commande passe sans lui.
  ouvre="import socket; socket.socket().bind(('127.0.0.1', 0))"
  r=0; systemd-run -q --wait --pipe -p User=nobody python3 -c "$ouvre" >/dev/null 2>&1 || r=1
  dit $r "commande lancée dans un compte sans droits"
  r=0; if systemd-run -q --wait --pipe -p User=nobody -p SocketBindDeny=any python3 -c "$ouvre" >/dev/null 2>&1; then r=1; fi
  dit $r "filtre du réseau entre IA"
  r=0; if grep -qE ' (9p|drvfs|virtiofs) .*(drvfs|[A-Za-z]:)' /proc/mounts; then r=1; fi; dit $r "disques Windows absents"
  r=0; if ls /mnt/[a-z]/Windows >/dev/null 2>&1; then r=1; fi; dit $r "dossiers Windows illisibles"
  # hostname.exe, envoyé par preparer.ps1, écrirait le nom du PC si les programmes Windows marchaient.
  r=0; [ "$(head -c 2 /root/essai.exe 2>/dev/null)" = MZ ] || r=1; dit $r "programme Windows d'essai reçu"
  # Un programme Linux passe d'abord par le même chemin : un refus ne peut pas venir d'une copie ratée.
  r=0; { install -m 755 /bin/true /tmp/essai.exe && sans_droits /tmp/essai.exe && install -m 755 /root/essai.exe /tmp/essai.exe &&
    cmp -s /root/essai.exe /tmp/essai.exe; } || r=1
  dit $r "programme d'essai copié et lançable"
  r=0; sortie=$(sans_droits timeout 20 /tmp/essai.exe 2>/dev/null) && r=1; [ -z "$sortie" ] || r=1
  rm -f /tmp/essai.exe /root/essai.exe; dit $r "programmes Windows refusés"
  # L'affichage d'un autre Linux ouvert (Ubuntu) passe par le réseau commun : on frappe à toutes les portes connues.
  r=0; sans_droits python3 - <<'FIN' || r=1
import glob, socket, struct, sys
portes = [("x11", "\0/tmp/.X11-unix/X%d" % n) for n in range(3)] + [("x11", p) for p in glob.glob("/tmp/.X11-unix/X*") + glob.glob("/mnt/wslg/.X11-unix/X*")]
portes += [("wayland", p) for p in glob.glob("/mnt/wslg/runtime-dir/wayland-?")]
for genre, porte in portes:
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(5)
    try:
        s.connect(porte)
        if genre == "wayland":
            sys.exit(1)
        s.sendall(struct.pack("<cxHHHHxx", b"l", 11, 0, 0, 0))
        if s.recv(1) == b"\x01":
            sys.exit(1)
    except OSError:
        pass
FIN
  dit $r "affichage et presse-papiers Windows hors de portée"
  ldconfig
  r=0; carte=$(sans_droits /usr/lib/wsl/lib/nvidia-smi --query-gpu=name,memory.total --format=csv,noheader 2>/dev/null) || r=1
  dit $r "carte graphique : ${carte:-non trouvée}"
  exit $defaut
  ;;
*) echo "usage : preparer.sh installer|verifier"; exit 2 ;;
esac
