#!/bin/sh
# Prépare le serveur d'essai de la maison commune, sur Debian 13, en administrateur.
# On peut le relancer sans risque. Il ne demande et ne contient aucun secret.
#
# Après lui : le salon agentes.chat tourne, fermé à Internet ; aucune IA ne peut
# travailler tant qu'une séance n'est pas ouverte par « maison ouvrir ».
set -eu
export DEBIAN_FRONTEND=noninteractive
umask 022

EMPREINTE=bd64223bac091c54c808884d18e894a3356f92c05101ca28fdda6b6b1a010499
IMAGE=ghcr.io/agentes-chat/agentes@sha256:44c7356a546b13fa8bc1b6f85e594075a9b44a233af07b35c208f8defccbc02f # 0.1.35

[ "$(id -u)" = 0 ] || { echo "À lancer avec sudo."; exit 1; }
. /etc/os-release
[ "$ID" = debian ] && [ "$VERSION_ID" = 13 ] || { echo "Prévu pour Debian 13, trouvé : $PRETTY_NAME"; exit 1; }
cd /

apt-get -qq -o DPkg::Lock::Timeout=300 update
apt-get -qq -o DPkg::Lock::Timeout=300 install -y ca-certificates curl sudo unzip >/dev/null

# Debian annonce la machine à ses voisins de réseau (port 5355) : inutile ici.
if systemctl is-active -q systemd-resolved; then
  mkdir -p /etc/systemd/resolved.conf.d
  printf '[Resolve]\nLLMNR=no\nMulticastDNS=no\n' > /etc/systemd/resolved.conf.d/maison.conf
  systemctl restart systemd-resolved
fi

# 1. La coupure, posée avant toute installation.
cat > /usr/local/sbin/maison <<'M'
#!/bin/sh
# maison ouvrir [minutes] | fermer | etat | connecter
set -eu
[ "$(id -u)" = 0 ] || exec sudo "$0" "$@"
case "${1:-etat}" in
  ouvrir)
    m=${2:-10}
    case "$m" in ''|*[!0-9]*) echo "Nombre de minutes attendu."; exit 2;; esac
    [ "$m" -ge 1 ] && [ "$m" -le 480 ] || { echo "Entre 1 et 480 minutes."; exit 2; }
    /usr/local/sbin/maison fermer >/dev/null
    mkdir -p /run/systemd/system/maison-coupure.timer.d
    printf '[Timer]\nOnActiveSec=\nOnActiveSec=%smin\n' "$m" > /run/systemd/system/maison-coupure.timer.d/duree.conf
    systemctl daemon-reload
    systemctl start agentes-runner.service
    echo "Séance ouverte pour $m minutes." ;;
  fermer)
    systemctl stop agentes-runner.service 2>/dev/null || true
    # Les IA vivent hors du service : arrêter le service seul les laisserait travailler.
    systemctl stop agents.slice 2>/dev/null || true
    systemctl stop maison-coupure.timer 2>/dev/null || true
    echo "Séance fermée." ;;
  etat)
    printf 'Séance : '; systemctl is-active agentes-runner.service || true
    printf 'Processus des IA : '
    if [ -d /sys/fs/cgroup/agents.slice ]; then
      find /sys/fs/cgroup/agents.slice -name cgroup.procs -exec cat {} + 2>/dev/null | wc -l
    else echo 0; fi
    printf 'Salon : '; curl -s -o /dev/null -m 5 -w '%{http_code}\n' http://127.0.0.1:3000/ || true ;;
  connecter)
    # Une seule fois : lien et code à recopier, puis accord pour le pilotage par l'appli Claude.
    cd /srv/maison
    sudo -u maison -H /home/maison/.local/bin/claude auth login
    echo "Réponds y aux questions ; la suite se fait seule après une minute."
    sudo -u maison -H timeout --foreground 60 /home/maison/.local/bin/claude remote-control || true
    systemctl enable --now maison-claude.service
    echo "Ouvre l'appli Claude : le serveur doit apparaître dans la partie Code." ;;
  *) echo "maison ouvrir [minutes] | fermer | etat | connecter"; exit 2 ;;
esac
M
chmod 755 /usr/local/sbin/maison

cat > /etc/systemd/system/maison-coupure.service <<'U'
[Unit]
Description=Ferme la séance des IA
[Service]
Type=oneshot
ExecStart=/usr/local/sbin/maison fermer
U
cat > /etc/systemd/system/maison-coupure.timer <<'U'
[Unit]
Description=Durée maximale d'une séance
[Timer]
OnActiveSec=10min
AccuracySec=1s
U
# Le service des IA ne démarre jamais sans sa minuterie, et tombe avec elle.
mkdir -p /etc/systemd/system/agentes-runner.service.d
printf '[Unit]\nRequires=maison-coupure.timer\nAfter=maison-coupure.timer\n' > /etc/systemd/system/agentes-runner.service.d/maison.conf
systemctl daemon-reload

# 2. Le salon, version figée, sans statistiques, quatre réponses de suite au plus.
mkdir -p /opt/agentes
chmod 755 /opt/agentes
touch /opt/agentes/.env
chmod 600 /opt/agentes/.env
grep -q '^AGENTES_IMAGE=' /opt/agentes/.env || echo "AGENTES_IMAGE=$IMAGE" >> /opt/agentes/.env
grep -q '^AGENT_MAX_HOPS=' /opt/agentes/.env || echo 'AGENT_MAX_HOPS=4' >> /opt/agentes/.env
t=$(mktemp -d)
trap 'rm -rf "$t"' EXIT
curl -fsSL --proto =https --retry 3 https://agentes.chat/install -o "$t/install.sh"
echo "$EMPREINTE  $t/install.sh" | sha256sum -c --quiet - || { echo "L'installateur a changé depuis sa relecture : arrêt."; exit 1; }
sh "$t/install.sh" --yes --network local --email skip --computer yes --requirements claude,codex --telemetry off | tee "$t/sortie"
if grep -q 'simple mode' "$t/sortie"; then echo "Les IA partageraient un seul compte : arrêt."; /usr/local/sbin/maison fermer; exit 1; fi
grep -q 'agentes.chat is up' "$t/sortie" || { echo "Le salon n'a pas démarré : arrêt."; exit 1; }

# L'installateur active les IA au démarrage : on l'annule.
systemctl disable agentes-runner.service 2>/dev/null || true
/usr/local/sbin/maison fermer

# 3. Le compte d'administration, distinct des comptes des IA.
id maison >/dev/null 2>&1 || useradd -m -s /bin/bash -G adm maison
chmod 700 /home/maison
install -d -o maison -g maison -m 750 /srv/maison
install -m 640 -g adm /dev/null "$t/journal"
[ -e /var/log/maison-admin.log ] || cp -p "$t/journal" /var/log/maison-admin.log
printf 'maison ALL=(ALL) NOPASSWD: ALL\nDefaults:maison logfile=/var/log/maison-admin.log\n' > "$t/sudo"
visudo -cqf "$t/sudo"
install -m 440 "$t/sudo" /etc/sudoers.d/maison
[ -x /home/maison/.local/bin/claude ] || sudo -u maison -H sh -c 'cd && curl -fsSL https://claude.ai/install.sh | bash'
cat > /etc/systemd/system/maison-claude.service <<'U'
[Unit]
Description=Claude, pilotable depuis l'appli
After=network-online.target
Wants=network-online.target
[Service]
User=maison
WorkingDirectory=/srv/maison
ExecStart=/home/maison/.local/bin/claude remote-control
Restart=on-failure
RestartSec=30
[Install]
WantedBy=multi-user.target
U
systemctl daemon-reload

echo
/usr/local/sbin/maison etat
echo "Prêt. Dernière étape : sudo maison connecter"
