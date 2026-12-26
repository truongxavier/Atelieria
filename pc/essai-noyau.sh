#!/bin/bash
# Fabrique le module dans un Debian 13, puis démarre le vrai noyau de Microsoft (WSL $1) dans une machine jetable et l'y charge.
set -euo pipefail
version=$1
ici=$(cd "$(dirname "$0")" && pwd)
t=$(mktemp -d /var/tmp/essai-noyau.XXXXXX); cd "$t"
trap 'mountpoint -q "$t/m" && sudo umount "$t/m"; sudo rm -rf "$t"' EXIT
read -ra limites <<< "${LIMITES:-}"      # par exemple : --memory=2300m --cpuset-cpus=1-3
docker=(docker); docker info > /dev/null 2>&1 || docker=(sudo docker)
"${docker[@]}" build -q -t essai-outils - > /dev/null <<'FIN'
FROM debian:13
RUN apt-get update -q && apt-get install -y -q --no-install-recommends binutils file msitools python3 qemu-system-x86 qemu-utils xz-utils zstd
FIN
outil() { "${docker[@]}" run --rm "${limites[@]}" --device /dev/kvm -v "$t:$t" -w "$t" essai-outils "$@"; }
curl -fsSL "https://github.com/microsoft/WSL/releases/download/$version/wsl.$version.0.x64.msi" -o wsl.msi
outil msiextract -C msi wsl.msi > /dev/null
noyau=$(find msi -type f -name kernel | head -1); disque=$(find msi -type f -name artifacts.vhd | head -1)
ls -l "$noyau" "$disque"
curl -fsSL https://raw.githubusercontent.com/torvalds/linux/v6.18/scripts/extract-ikconfig -o extract-ikconfig
outil sh extract-ikconfig "$noyau" > config
curl -fsSL https://raw.githubusercontent.com/torvalds/linux/v6.18/scripts/extract-vmlinux -o extract-vmlinux
outil sh extract-vmlinux "$noyau" > vmlinux
nom=$(outil strings vmlinux | sed -n 's/^Linux version \([^ ]*\) .*/\1/p' | sed -n 1p)
echo "noyau $nom"
mkdir -p sortie
if [ -n "${MODULE:-}" ]; then cp "$MODULE" sortie/nft_socket.ko; else      # MODULE : un module déjà fabriqué par ce script
  "${docker[@]}" run --rm "${limites[@]}" -e EMPREINTE="${EMPREINTE:-}" -v "$ici:/pc:ro" -v "$t:/t" debian:13 sh /pc/noyau.sh fabriquer "$nom" /t/config /t/sortie
fi
outil qemu-img convert -O raw "$disque" modules.raw
mkdir -p m racine
sudo mount -o loop,ro modules.raw m
dossier=$(dirname "$(sudo find m -name modules.dep | sed -n 1p)")
# Une petite racine Debian 13 avec nft, les modules officiels et le nôtre.
"${docker[@]}" build -q -t essai-noyau - > /dev/null <<'FIN'
FROM debian:13
RUN apt-get update -q && apt-get install -y -q --no-install-recommends nftables kmod iproute2
FIN
boite=$("${docker[@]}" create essai-noyau)
"${docker[@]}" export "$boite" | sudo tar x -C racine
"${docker[@]}" rm "$boite" > /dev/null
sudo mkdir -p "racine/lib/modules/$nom"
sudo cp -a "$dossier/." "racine/lib/modules/$nom/"
sudo cp sortie/nft_socket.ko racine/nft_socket.ko
sudo tee racine/init > /dev/null <<'FIN'
#!/bin/sh
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
mount -t devtmpfs dev /dev; exec > /dev/console 2>&1      # sinon rien ne s'affiche
mount -t proc proc /proc; mount -t sysfs sys /sys; mount -t cgroup2 cg /sys/fs/cgroup
mkdir -p /sys/fs/cgroup/agents.slice
cat > /regle <<'R'
table inet essai {
  chain output {
    type filter hook output priority filter; policy accept;
    ct state { new, untracked } socket cgroupv2 level 1 "agents.slice" reject
  }
}
R
uname -r
modprobe -a nft_ct nft_reject_inet nf_socket_ipv4 nf_socket_ipv6
if nft -f /regle 2>/dev/null; then echo "ESSAI sans module : regle acceptee"; else echo "ESSAI sans module : regle refusee"; fi
insmod /nft_socket.ko && echo "ESSAI module charge"
nft -f /regle && echo "ESSAI avec module : regle acceptee"
ip link set lo up
perl -MIO::Socket::INET -e '$s = IO::Socket::INET->new(LocalAddr => "127.0.0.1", LocalPort => 1234, Listen => 9, ReuseAddr => 1) or die; while ($c = $s->accept) { close $c }' &
sleep 1
joint='exec 3<>/dev/tcp/127.0.0.1/1234'
if bash -c "$joint" 2>/dev/null; then echo "ESSAI autre compte : passe"; else echo "ESSAI autre compte : bloque"; fi
if sh -c 'echo $$ > /sys/fs/cgroup/agents.slice/cgroup.procs; exec bash -c "$1"' x "$joint" 2>/dev/null; then echo "ESSAI IA : passe"; else echo "ESSAI IA : bloque"; fi
nft flush ruleset
if sh -c 'echo $$ > /sys/fs/cgroup/agents.slice/cgroup.procs; exec bash -c "$1"' x "$joint" 2>/dev/null; then echo "ESSAI IA sans regle : passe"; else echo "ESSAI IA sans regle : bloque"; fi
nft -f /regle
nft list table inet essai
dmesg | grep -iE 'nft_socket|disagrees|taint|BUG|Oops' || true
echo "ESSAI fini"
echo o > /proc/sysrq-trigger; sleep 5
FIN
sudo chmod 755 racine/init
(cd racine && sudo find . | sudo cpio -o -H newc 2>/dev/null | gzip -1) > racine.gz
outil timeout 300 qemu-system-x86_64 -enable-kvm -cpu host -m "${MEMOIRE:-4096}" -nographic -no-reboot -kernel "$noyau" -initrd racine.gz \
  -append "console=ttyS0 panic=1 rdinit=/init" | tee journal.txt | tail -60
grep -q 'ESSAI sans module : regle refusee' journal.txt
grep -q 'ESSAI module charge' journal.txt
grep -q 'ESSAI avec module : regle acceptee' journal.txt
grep -q 'ESSAI autre compte : passe' journal.txt
grep -q 'ESSAI IA : bloque' journal.txt
grep -q 'ESSAI IA sans regle : passe' journal.txt      # témoin : c'est bien la règle qui bloque
if grep -qE 'disagrees|BUG:|Oops' journal.txt; then exit 1; fi
echo "BON : le module marche dans le noyau de WSL $version"
