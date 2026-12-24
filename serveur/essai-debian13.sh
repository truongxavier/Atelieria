#!/bin/bash
# Éprouve serveur/demarrer.sh sur un vrai Debian 13 jetable (QEMU), redémarrage compris. Aucun compte réel.
set -euo pipefail
url=https://cloud.debian.org/images/cloud/trixie/20261026-2643/debian-13-generic-amd64-20261026-2643.qcow2
somme=5bd891c6e62d01639f52a5587b72a4607421e445732214be787dba6043cf9797a6ff90bed982aada6a6c7e619f1f956d961c4fad76757171abd607920aac098a
w=$(mktemp -d); mkdir "$w/g"
curl -fsSL --retry 3 -o "$w/base" "$url"; echo "$somme  $w/base" | sha512sum -c --quiet -
qemu-img create -q -f qcow2 -F qcow2 -b "$w/base" "$w/disque" 40G
cp "$(dirname "$0")/demarrer.sh" "$w/g/"
printf 'instance-id: essai\nlocal-hostname: essai\n' > "$w/g/meta-data"
cat > "$w/g/user-data" <<'U'
#cloud-config
runcmd:
  - mkdir -p /mnt/g /root/g
  - mount -o ro LABEL=cidata /mnt/g
  - cp /mnt/g/demarrer.sh /mnt/g/avant.sh /mnt/g/apres.sh /root/g/
  - sh /root/g/avant.sh
U
cat > "$w/g/outils" <<'U'
exec > /dev/ttyS1 2>&1
verifie() { if [ "$2" = "$3" ]; then echo "OK    $1"; else echo "ECHEC $1 : attendu $3, obtenu $2"; echo ECHEC > /root/g/echec; fi; }
ia() { find /sys/fs/cgroup/agents.slice -name cgroup.procs -exec cat {} + 2>/dev/null | wc -l; }
actif() { systemctl is-active agentes-runner.service || true; }
fausse_ia() { # une tâche longue et son enfant détaché, là où l'outil range les siennes
  id temoin >/dev/null 2>&1 || useradd -m temoin
  systemd-run -q --slice=agents-60001.slice --uid=temoin sh -c 'setsid sleep 3000 & sleep 3000'; sleep 2; }
salon() { for _ in $(seq 60); do c=$(curl -s -o /dev/null -m 5 -w '%{http_code}' http://127.0.0.1:3000/ || true); [ "$c" = 200 ] && break; sleep 3; done; echo "$c"; }
U
{ cat "$w/g/outils"; cat <<'U'
cp /mnt/g/outils /root/g/
echo "== Première installation"; sh /root/g/demarrer.sh > /root/g/un.log 2>&1; verifie "installation" "$?" 0; tail -12 /root/g/un.log
verifie "mode simple refusé" "$(grep -c 'simple mode' /root/g/un.log)" 0
sed -i 's/^AGENT_MAX_HOPS=.*/AGENT_MAX_HOPS=100/; s/^TELEMETRY=.*/TELEMETRY=on/; s/^AGENTES_IMAGE=.*/AGENTES_IMAGE=ghcr.io\/agentes-chat\/agentes:latest/' /opt/agentes/.env # réglages déréglés exprès
sh /root/g/demarrer.sh > /root/g/deux.log 2>&1; verifie "seconde installation" "$?" 0
verifie "image figée rétablie" "$(grep -c '^AGENTES_IMAGE=.*@sha256:' /opt/agentes/.env)" 1
verifie "salon répond" "$(salon)" 200
verifie "IA fermées par défaut" "$(actif)" inactive
verifie "limite de réponses" "$(docker exec agentes-agentes-1 printenv AGENT_MAX_HOPS)" 4
verifie "statistiques coupées" "$(grep -c '^TELEMETRY=off' /opt/agentes/.env)" 1
verifie "rien d'ouvert hors SSH" "$(ss -Hltn | grep -vE '127\.0\.0\.|\[::1\]|:22 ' | wc -l)" 0
ss -Hltnp | grep -vE '127\.0\.0\.|\[::1\]|:22 ' || true
echo "INFO  options du service : $(grep -oE -- ' --[a-z-]+' /etc/systemd/system/agentes-runner.service | tr '\n' ' ')"
echo "INFO  utilisateur du service : $(systemctl show -p User --value agentes-runner.service)"
maison ouvrir 11 >/dev/null; verifie "plus de 10 minutes refusées" "$?" 2
maison temoin >/dev/null; verifie "témoin sans IA : pas un succès" "$?" 3
for a in ag-aaaaaaaa ag-bbbbbbbb; do useradd -m "$a"; chmod 700 "/home/$a"; done
maison temoin; verifie "témoin, maisons fermées" "$?" 0
chmod 755 /home/ag-bbbbbbbb; maison temoin; verifie "témoin, maison ouverte détectée" "$?" 1
userdel -r ag-aaaaaaaa; userdel -r ag-bbbbbbbb
sudo -u maison sudo -n maison etat >/dev/null; verifie "pilote : regarder" "$?" 0
for c in "id" "cat /etc/shadow" "maison ouvrir 5" "maison armer" "maison connecter" "tee /var/log/maison-admin.log" "sh -c id"; do
  sudo -u maison sudo -n $c < /dev/null >/dev/null 2>&1; verifie "pilote refusé : $c" "$?" 1; done
sudo -u maison sh -c ': > /var/log/maison-admin.log' 2>/dev/null; [ "$?" != 0 ]; verifie "pilote : journal ineffaçable" "$?" 0
verifie "journal rempli" "$([ -s /var/log/maison-admin.log ] && echo oui)" oui
sudo -u maison sudo -n maison ouvrir >/dev/null; verifie "pilote : séance non autorisée refusée" "$?" 4
sudo -u maison systemctl --no-ask-password start agentes-runner 2>/dev/null; verifie "pilote : service direct refusé" "$(actif)" inactive
sudo -u maison sh -c ': > /run/maison-armee' 2>/dev/null; verifie "pilote : autorisation infalsifiable" "$([ -e /run/maison-armee ] && echo oui)" ""
maison armer; maison ouvrir 11 >/dev/null; verifie "durée refusée, autorisation gardée" "$([ -e /run/maison-armee ] && echo oui)" oui
maison fermer; maison ouvrir 5 >/dev/null; verifie "fermer retire l'autorisation" "$?" 4
maison armer
sudo -u maison sudo -n maison ouvrir; sleep 3; verifie "séance ouverte par le pilote" "$(actif)" active
maison armer >/dev/null; verifie "pas de réarmement en cours de séance" "$?" 4
sudo -u maison sudo -n maison ouvrir >/dev/null; verifie "pilote : seconde séance refusée" "$?" 4
verifie "refus sans effet sur la séance" "$(actif)" active
fausse_ia; [ "$(ia)" -ge 2 ]; verifie "fausse IA au travail" "$?" 0
systemctl stop agentes-runner; sleep 3; verifie "service arrêté seul, processus restants" "$(ia)" 0
maison armer; maison ouvrir 5; fausse_ia; systemctl stop maison-coupure.timer; sleep 3
verifie "minuterie arrêtée seule, service" "$(actif)" inactive; verifie "minuterie arrêtée seule, processus" "$(ia)" 0
maison armer; maison ouvrir 5; fausse_ia; systemctl kill -s KILL agentes-runner; sleep 8; echo "INFO  service tué : $(actif), processus : $(ia)"; maison fermer
maison armer; maison ouvrir 5; fausse_ia
maison fermer; verifie "arrêt manuel, processus restants" "$(ia)" 0
maison armer; maison ouvrir 1; fausse_ia; sleep 70
verifie "minuterie, séance" "$(actif)" inactive; verifie "minuterie, processus restants" "$(ia)" 0
sleep 20; verifie "ne repart pas seule" "$(actif)" inactive
sudo -u maison sudo -n maison ouvrir >/dev/null; verifie "pilote : pas de réouverture après échéance" "$?" 4
maison connecter installer-seulement; verifie "installation figée de Claude" "$?" 0
echo "INFO  Claude Code : $(sudo -u maison -H /home/maison/.local/bin/claude --version)"
echo "INFO  mémoire utilisée : $(free -m | awk '/Mem/{print $3}') Mo"
maison armer; maison ouvrir 10; fausse_ia; verifie "séance ouverte avant redémarrage" "$(actif)" active
printf '[Service]\nType=oneshot\nExecStart=/bin/sh /root/g/apres.sh\n[Install]\nWantedBy=multi-user.target\n' > /etc/systemd/system/apres.service
systemctl enable -q apres.service; systemctl reboot
U
} > "$w/g/avant.sh"
{ cat "$w/g/outils"; cat <<'U'
echo "== Après redémarrage"; verifie "salon revenu" "$(salon)" 200; sleep 30
verifie "IA toujours fermées" "$(actif)" inactive; verifie "processus d'IA" "$(ia)" 0
maison ouvrir 1 >/dev/null; verifie "séance non autorisée après redémarrage" "$?" 4
maison armer; maison ouvrir 1; verifie "séance rouvrable une fois autorisée" "$(actif)" active; maison fermer
if [ -e /root/g/echec ]; then echo "FIN ECHEC"; else echo "FIN OK"; fi; poweroff
U
} > "$w/g/apres.sh"
genisoimage -quiet -output "$w/g.iso" -volid cidata -rational-rock "$w/g"
a=tcg c=max; [ -e /dev/kvm ] && { sudo chmod 666 /dev/kvm; a=kvm c=host; }
echo "QEMU : $a"
timeout 35m qemu-system-x86_64 -machine "q35,accel=$a" -cpu "$c" -smp 4 -m 8192 \
  -drive "file=$w/disque,if=virtio" -drive "file=$w/g.iso,media=cdrom,readonly=on" \
  -netdev user,id=n -device virtio-net-pci,netdev=n -display none \
  -serial "file:$w/console" -serial stdio < /dev/null | tee "$w/sortie" || true
tr -d '\r' < "$w/sortie" | grep -q '^FIN OK$' || { tail -60 "$w/console"; exit 1; }
