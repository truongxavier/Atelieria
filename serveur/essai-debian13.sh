#!/bin/bash
# Éprouve serveur/demarrer.sh sur un vrai Debian 13 jetable (QEMU), redémarrage compris. Aucun compte réel.
set -euo pipefail
url=https://cloud.debian.org/images/cloud/trixie/20261026-2643/debian-13-generic-amd64-20261026-2643.qcow2
somme=5bd891c6e62d01639f52a5587b72a4607421e445732214be787dba6043cf9797a6ff90bed982aada6a6c7e619f1f956d961c4fad76757171abd607920aac098a
w=$(mktemp -d); mkdir "$w/g"
curl -fsSL --retry 3 -o "$w/base" "$url"; echo "$somme  $w/base" | sha512sum -c --quiet -
qemu-img create -q -f qcow2 -F qcow2 -b "$w/base" "$w/disque" 40G
cp "$(dirname "$0")/demarrer.sh" "$(dirname "$0")"/openrouter/{membres.ts,membres.py,gratuits.py} "$w/g/"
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
echo "== Mise à jour d'un salon qui a un accès distant"
etat_salon() { sha256sum /opt/agentes/.env /opt/agentes/docker-compose.yml; docker inspect -f '{{.Id}} {{.State.StartedAt}}' agentes-agentes-1 agentes-postgres-1; }
cp /opt/agentes/.env /root/g/env; sed -i 's|^PUBLIC_URL=.*|PUBLIC_URL=https://agentes.essai.ts.net|' /opt/agentes/.env
etat_salon > /root/g/salon.avant; echo "vieux" > /usr/local/sbin/maison
sh /root/g/demarrer.sh > /root/g/trois.log 2>&1; verifie "mise à jour" "$?" 0
etat_salon > /root/g/salon.apres; cmp -s /root/g/salon.avant /root/g/salon.apres; verifie "salon et accès distant intacts" "$?" 0
verifie "commande maison mise à jour" "$(grep -c '^PERMIS=' /usr/local/sbin/maison)" 1
sed -i 's/^AGENT_MAX_HOPS=.*/AGENT_MAX_HOPS=100/' /opt/agentes/.env; etat_salon > /root/g/salon.avant
sh /root/g/demarrer.sh > /root/g/quatre.log 2>&1; verifie "réglage changé avec accès distant : arrêt" "$?" 1
etat_salon > /root/g/salon.apres; cmp -s /root/g/salon.avant /root/g/salon.apres; verifie "et rien n'est touché" "$?" 0
sed -i 's|^PUBLIC_URL=.*|PUBLIC_URL=http://100.64.0.1:3000|' /opt/agentes/.env; etat_salon > /root/g/salon.avant
sh /root/g/demarrer.sh > /root/g/cinq.log 2>&1; verifie "même chose avec une adresse http distante : arrêt" "$?" 1
etat_salon > /root/g/salon.apres; cmp -s /root/g/salon.avant /root/g/salon.apres; verifie "et rien n'est touché non plus" "$?" 0
verifie "salon répond toujours" "$(salon)" 200; cp /root/g/env /opt/agentes/.env
verifie "IA fermées par défaut" "$(actif)" inactive
verifie "limite de réponses" "$(docker exec agentes-agentes-1 printenv AGENT_MAX_HOPS)" 4
verifie "statistiques coupées" "$(grep -c '^TELEMETRY=off' /opt/agentes/.env)" 1
verifie "rien d'ouvert hors SSH" "$(ss -Hltn | grep -vE '127\.0\.0\.|\[::1\]|:22 ' | wc -l)" 0
ss -Hltnp | grep -vE '127\.0\.0\.|\[::1\]|:22 ' || true
echo "INFO  options du service : $(grep -oE -- ' --[a-z-]+' /etc/systemd/system/agentes-runner.service | tr '\n' ' ')"
echo "INFO  utilisateur du service : $(systemctl show -p User --value agentes-runner.service)"
maison ouvrir 61 >/dev/null; verifie "plus de 60 minutes refusées" "$?" 2
maison temoin >/dev/null; verifie "témoin sans IA : pas un succès" "$?" 3
for a in ag-aaaaaaaa ag-bbbbbbbb; do useradd -m "$a"; chmod 700 "/home/$a"; done
maison temoin; verifie "témoin, maisons fermées" "$?" 0
chmod 755 /home/ag-bbbbbbbb; maison temoin; verifie "témoin, maison ouverte détectée" "$?" 1
userdel -r ag-aaaaaaaa; userdel -r ag-bbbbbbbb
sudo -u maison sudo -n maison etat >/dev/null; verifie "pilote : regarder" "$?" 0
for c in "id" "cat /etc/shadow" "maison ouvrir 5" "maison armer" "maison taches" "maison essai-temoin" "maison comptes" "maison preparer-temoin" "maison connecter" "tee /var/log/maison-admin.log" "sh -c id"; do
  sudo -u maison sudo -n $c < /dev/null >/dev/null 2>&1; verifie "pilote refusé : $c" "$?" 1; done
sudo -u maison sh -c ': > /var/log/maison-admin.log' 2>/dev/null; [ "$?" != 0 ]; verifie "pilote : journal ineffaçable" "$?" 0
echo "== Mise à jour demandée par le pilote"
r=$(sudo -u maison sudo -n maison mettre-a-jour 2>&1); c=$?; echo "$r" | sed 's/^/INFO  /'
case "$c" in 0|3|4) c=permise ;; esac; verifie "pilote : mise à jour permise, sans argument" "$c" permise
sh /root/g/demarrer.sh > /root/g/cinq.log 2>&1; verifie "version essayée remise" "$?" 0; rm -f /etc/maison-version
sudo -u maison sudo -n maison mettre-a-jour main < /dev/null >/dev/null 2>&1; verifie "pilote refusé : choisir la version" "$?" 1
sudo -u maison sudo -n /usr/local/sbin/maison-mise-a-jour < /dev/null >/dev/null 2>&1; verifie "pilote refusé : programme direct" "$?" 1
sudo -u maison sh -c ': >> /usr/local/sbin/maison-mise-a-jour' 2>/dev/null; [ "$?" != 0 ]; verifie "pilote : programme non modifiable" "$?" 0
sed "s/^    choix = .*/    choix = ('a' * 40, open('\/root\/g\/demarrer.sh', 'rb').read())/" /usr/local/sbin/maison-mise-a-jour > /root/g/maj; verifie "faux téléchargement en place" "$(grep -c "choix = ('a'" /root/g/maj)" 1
echo "vieux" > /usr/local/sbin/maison-virtualisation; python3 -I /root/g/maj > /root/g/maj.log 2>&1; verifie "installation complète par la commande" "$? $(cut -c1-7 /etc/maison-version) $(grep -c vfio /usr/local/sbin/maison-virtualisation)" "0 aaaaaaa 1"
sed -i "s/^    choix = .*/    choix = ('b' * 40, b'#!\/bin\/sh\\\\nexit 7\\\\n')/" /root/g/maj; python3 -I /root/g/maj > /root/g/maj.log 2>&1; verifie "installation ratée : signalée, non notée" "$? $(cut -c1-7 /etc/maison-version) $(actif)" "1 aaaaaaa inactive"
maison armer > /dev/null; maison ouvrir 1 > /dev/null; python3 -I /root/g/maj > /root/g/maj.log 2>&1; verifie "refusée pendant une séance" "$?" 4; maison fermer > /dev/null; sleep 10; rm -f /etc/maison-version
echo "== Aucune séance pendant une mise à jour (cas de Plume)"
cat > /root/g/pendant.sh <<'X'
maison armer; echo "armer $?"; maison ouvrir 1; echo "ouvrir $?"
echo "$(cat /proc/sys/kernel/random/boot_id) $(($(cut -d. -f1 /proc/uptime) + 500))" | tee /run/maison-armee > /run/maison-permis # posés de force
maison ouvrir 1; echo "ouvrir $?"; systemctl start agentes-runner; echo "service $(systemctl is-active agentes-runner)"; rm -f /run/maison-armee /run/maison-permis
X
sed "s/^    choix = .*/    choix = (subprocess.run('sh \/root\/g\/pendant.sh > \/root\/g\/pendant.log 2>\&1', shell=True), ('c' * 40, open('\/root\/g\/demarrer.sh', 'rb').read()))[1]/" /usr/local/sbin/maison-mise-a-jour > /root/g/maj; verifie "tentatives en place" "$(grep -c "pendant.log" /root/g/maj)" 1
maison armer; cp /run/maison-armee /run/maison-permis; python3 -I /root/g/maj > /root/g/maj.log 2>&1; verifie "mise à jour faite malgré une autorisation armée avant" "$? $(cut -c1-7 /etc/maison-version)" "0 ccccccc"
sed 's/^/INFO  /' /root/g/pendant.log; verifie "autoriser, ouvrir, démarrer : tout refusé pendant" "$(grep -E '^(armer|ouvrir|service) ' /root/g/pendant.log | tr '\n' ' ')" "armer 4 ouvrir 4 ouvrir 4 service inactive "
verifie "après : ni autorisation, ni permis, ni drapeau" "$(ls /run/maison-armee /run/maison-permis /run/maison-mise-a-jour 2>/dev/null | wc -l) $(actif) $(ia)" "0 inactive 0"
maison ouvrir 1 > /dev/null; verifie "l'ancienne autorisation ne vaut plus" "$?" 4
sleep 10; maison armer > /dev/null; maison ouvrir 1 > /dev/null; verifie "une nouvelle séance reste possible" "$? $(actif)" "0 active"; maison fermer > /dev/null; sleep 10; rm -f /etc/maison-version
verifie "journal rempli" "$([ -s /var/log/maison-admin.log ] && echo oui)" oui
sudo -u maison sudo -n maison ouvrir >/dev/null; verifie "pilote : séance non autorisée refusée" "$?" 4
sudo -u maison systemctl --no-ask-password start agentes-runner 2>/dev/null; verifie "pilote : service direct refusé" "$(actif)" inactive
sudo -u maison sh -c ': > /run/maison-armee' 2>/dev/null; verifie "pilote : autorisation infalsifiable" "$([ -e /run/maison-armee ] && echo oui)" ""
maison armer; maison ouvrir 61 >/dev/null; verifie "durée refusée, autorisation gardée" "$([ -e /run/maison-armee ] && echo oui)" oui
maison fermer; maison ouvrir 5 >/dev/null; verifie "fermer retire l'autorisation" "$?" 4
echo "== Verrou et échéance"
b=$(cat /proc/sys/kernel/random/boot_id); up() { cut -d. -f1 /proc/uptime; }
combien() { # douze fois la même commande en même temps ; combien réussissent ?
  rm -f /root/g/reussi; for _ in $(seq 12); do { maison "$@" >/dev/null 2>&1 && echo x >> /root/g/reussi; } & done; wait
  wc -l < /root/g/reussi; }
verifie "douze autorisations simultanées, une seule" "$(combien armer)" 1
read -r _ fin < /run/maison-armee; d=$((fin - $(up))); [ "$d" -le 900 ] && [ "$d" -ge 840 ]; verifie "échéance à 900 s" "$?" 0
verifie "douze ouvertures simultanées, une seule" "$(combien ouvrir 5)" 1
verifie "une séance en cours" "$(actif)" active; verifie "aucune autorisation restante" "$([ -e /run/maison-armee ] && echo oui)" ""
maison fermer; sleep 10
echo "$b $(up)" > /run/maison-armee; maison ouvrir 5 >/dev/null; verifie "autorisation échue refusée" "$?" 4
verifie "autorisation échue retirée" "$([ -e /run/maison-armee ] && echo oui)" ""
echo "autre-demarrage $(($(up) + 500))" > /run/maison-armee; maison ouvrir 5 >/dev/null; verifie "autre démarrage refusé" "$?" 4
echo "$b" > /run/maison-armee; maison ouvrir 5 >/dev/null; verifie "autorisation illisible refusée" "$?" 4
verifie "refus sans démarrage" "$(actif)" inactive
echo "$b $(($(up) + 5))" > /run/maison-armee; maison ouvrir 5 >/dev/null; verifie "autorisation presque échue acceptée" "$?" 0; maison fermer; sleep 10
mkdir -p /run/systemd/system/agentes-runner.service.d
printf '[Service]\nExecStartPre=/bin/sleep 6\n' > /run/systemd/system/agentes-runner.service.d/lent.conf # démarrage ralenti exprès
maison armer; maison ouvrir 5 & sleep 3
verifie "démarrage en cours" "$(actif)" activating
maison armer >/dev/null; verifie "pas d'autorisation pendant un démarrage" "$?" 4; wait
maison fermer; sleep 10; maison armer; maison ouvrir 5 & sleep 3
maison fermer; wait; sleep 12 # systemd note « failed » un démarrage interrompu : arrêté aussi
case "$(actif)" in inactive|failed) r=arrêté ;; *) r=$(actif) ;; esac
verifie "fermer l'emporte sur une ouverture en cours" "$r" arrêté; verifie "et rien ne repart" "$(ia)" 0
echo "== Ouverture suspendue juste avant le démarrage"
sed 's/^    systemctl start agentes-runner.service || true$/    kill -STOP $$\n&/' /usr/local/sbin/maison > /root/g/maison-pause; chmod 755 /root/g/maison-pause
verifie "pause bien insérée" "$(grep -c 'kill -STOP' /root/g/maison-pause)" 1
rm /run/systemd/system/agentes-runner.service.d/lent.conf; systemctl daemon-reload; sleep 10
suspendue() { maison armer; /root/g/maison-pause ouvrir 5 & p=$!; sleep 3; verifie "ouverture suspendue" "$(ps -o stat= -p $p | cut -c1)" T; }
suspendue; kill -CONT $p; wait $p; verifie "sans fermeture, elle aboutit" "$?" 0; maison fermer; sleep 10
suspendue; maison fermer; kill -CONT $p; wait $p; verifie "après une fermeture, elle est refusée" "$?" 4
sleep 5; verifie "aucune séance" "$(actif)" inactive; verifie "aucun démarrage en attente" "$(systemctl list-jobs --no-legend | grep -c agentes-runner)" 0
maison armer; echo "$b $(($(up) + 8))" > /run/maison-armee # il reste 8 s
/root/g/maison-pause ouvrir 5 & p=$!; sleep 12; kill -CONT $p; wait $p; verifie "permis échu pendant la suspension : refusé" "$?" 4
verifie "permis échu : aucune séance" "$(actif)" inactive; verifie "permis échu : aucun processus" "$(ia)" 0
suspendue; maison fermer; maison armer >/dev/null; verifie "autorisation refusée pendant la suspension" "$?" 5
echo "$b $(($(up) + 500))" > /run/maison-armee # nouvelle autorisation posée de force
kill -CONT $p; wait $p; verifie "l'ancienne reste refusée" "$?" 4
verifie "journal : demandé sans être réalisé" "$(journalctl -t maison -o cat | tail -1)" "démarrage non réalisé"
systemctl start agentes-runner; verifie "démarrage direct sans permis refusé" "$(actif)" inactive
systemctl stop maison-coupure.timer; maison ouvrir 5; verifie "la nouvelle demande réussit" "$?" 0; maison fermer
sleep 10
maison armer; maison ouvrir 1; fausse_ia; flock /run/maison.verrou sleep 130 & sleep 1
maison armer >/dev/null; verifie "verrou pris : autorisation refusée" "$?" 5
sleep 50; verifie "minuterie malgré un verrou bloqué, séance" "$(actif)" inactive; verifie "minuterie malgré un verrou bloqué, processus" "$(ia)" 0
maison fermer >/dev/null; verifie "fermer signale le verrou bloqué" "$?" 5; wait
maison armer
sudo -u maison sudo -n maison ouvrir; sleep 3; verifie "séance ouverte par le pilote" "$(actif)" active
maison armer >/dev/null; verifie "pas de réarmement en cours de séance" "$?" 4
sudo -u maison sudo -n maison ouvrir >/dev/null; verifie "pilote : seconde séance refusée" "$?" 4
verifie "refus sans effet sur la séance" "$(actif)" active
fausse_ia; [ "$(ia)" -ge 2 ]; verifie "fausse IA au travail" "$?" 0
systemctl stop agentes-runner; sleep 3; verifie "service arrêté seul, processus restants" "$(ia)" 0
maison armer; maison ouvrir 5; fausse_ia; systemctl stop maison-coupure.timer; sleep 3
verifie "minuterie arrêtée seule, service" "$(actif)" inactive; verifie "minuterie arrêtée seule, processus" "$(ia)" 0
maison armer; maison ouvrir 5; fausse_ia; systemctl kill -s KILL agentes-runner; sleep 8; verifie "service tué : ne se relance pas" "$(actif | sed s/failed/inactive/)" inactive; verifie "service tué, processus restants" "$(ia)" 0; maison fermer
maison armer; maison ouvrir 5; fausse_ia
maison fermer; verifie "arrêt manuel, processus restants" "$(ia)" 0
maison armer; maison ouvrir 1; fausse_ia; sleep 70
verifie "minuterie, séance" "$(actif)" inactive; verifie "minuterie, processus restants" "$(ia)" 0
sleep 20; verifie "ne repart pas seule" "$(actif)" inactive
sudo -u maison sudo -n maison ouvrir >/dev/null; verifie "pilote : pas de réouverture après échéance" "$?" 4
echo "== Garde de la consommation"
garde() { systemctl is-active maison-garde.service || true; }
maison armer; maison ouvrir 60; fausse_ia; sleep 25; verifie "séance de 60 minutes, garde active" "$(actif) $(garde)" "active active"
verifie "minuterie réglée sur 60 minutes" "$(systemctl show -p TimersMonotonic --value maison-coupure.timer | grep -c 'OnActiveUSec=1h ')" 1
maison fermer; verifie "fermer arrête aussi la garde, sans échec" "$(garde)" inactive
maison armer; maison ouvrir 5; fausse_ia; systemctl kill -s KILL maison-garde; sleep 8
verifie "garde tuée : séance fermée" "$(actif) $(ia)" "inactive 0"
maison armer; maison ouvrir 5; fausse_ia; docker stop -t 5 agentes-postgres-1 >/dev/null; sleep 75
verifie "base muette une minute : séance gardée" "$(actif)" active
# Le vrai délai est de dix minutes : raccourci ici à une minute, puis remis.
sed -i 's/^SANS_LECTURE = 600 /SANS_LECTURE = 60 /' /usr/local/sbin/maison-garde; systemctl restart maison-garde; sleep 90
verifie "base muette trop longtemps : séance fermée" "$(actif) $(ia)" "inactive 0"
verifie "raison au journal" "$(journalctl -t maison -o cat | grep -c 'garde : salon sans réponse depuis 1 minutes')" 1
/usr/local/sbin/maison-garde avant >/dev/null; verifie "base muette : ouverture refusée" "$?" 1
sed -i 's/^SANS_LECTURE = 60 /SANS_LECTURE = 600 /' /usr/local/sbin/maison-garde; verifie "délai remis" "$(grep -c '^SANS_LECTURE = 600 ' /usr/local/sbin/maison-garde)" 1
docker start agentes-postgres-1 >/dev/null; sleep 8; verifie "salon revenu après la garde" "$(salon)" 200
echo "== Témoin avec de vraies IA du salon, sans compte"
M=marqueur-fictif-7f3a
U=http://localhost:3000
api() { curl -s -b /root/g/c -c /root/g/c -H "Origin: $U" -H 'Content-Type: application/json' "$@"; }
id_de() { grep -oE '"id":"[0-9a-f]{8}-[0-9a-f-]{27}"' | head -1 | cut -d'"' -f4; }
verifie "compte factice du salon" "$(api -o /dev/null -w '%{http_code}' -d "{\"name\":\"Essai\",\"email\":\"a@essai.invalid\",\"password\":\"$(openssl rand -hex 16)\"}" $U/api/auth/sign-up/email)" 200
# La page d'accueil répond avant que le salon ait retrouvé sa base : on réessaie, 60 secondes au plus, et on dit combien de fois.
debut=$(date +%s); n=0; O=
while [ -z "$O" ] && { [ "$n" = 0 ] || [ $(( $(date +%s) - debut )) -lt 60 ]; }; do
  [ "$n" = 0 ] || sleep 5; n=$((n + 1))
  api -m 10 -w ' [%{http_code}]' -d '{"name":"Essai"}' $U/api/app/organizations > /root/g/espace; O=$(id_de < /root/g/espace)
done
echo "INFO  création de l'espace : $n essai(s), $(( $(date +%s) - debut )) s"
if [ -n "$O" ]; then echo "OK    espace d'essai créé"; else echo "ECHEC espace d'essai non créé, réponse du salon :"; tail -c 600 /root/g/espace; echo; echo ECHEC > /root/g/echec; docker logs --tail 15 agentes-agentes-1 2>&1 | cut -c1-300; fi
cree() { api -o /dev/null -w '%{http_code}' -d "{\"name\":\"Temoin $1\",\"handle\":\"temoin-$1\",\"role\":\"Essai\",\"instructions\":\"Ne fait rien.\"}" "$U/api/app/organizations/$O/agents"; }
sql() { docker exec agentes-postgres-1 psql -U agentes -d agentes -tAc "$1" < /dev/null; }
refuse() { maison essai-temoin > /root/g/refus.log 2>&1; verifie "$1" "$? $(grep -c "$2" /root/g/refus.log)" "1 1"; verifie "et aucune séance" "$(actif) $([ -e /run/maison-armee ] && echo armée)" "inactive "; }
verifie "IA a créée dans le salon" "$(cree a)" 201; refuse "une seule IA : arrêt" "exactement deux"
verifie "IA b créée dans le salon" "$(cree b)" 201
maison preparer-temoin; verifie "préparation sans IA connue : échec signalé" "$?" 1
A=$(sql "select id from agents where handle = 'temoin-a'")
D=$(api -d "{\"agentId\":\"$A\"}" $U/api/app/organizations/$O/dms | grep -oE '"channelId":"[0-9a-f-]+"' | head -1 | cut -d'"' -f4)
echo "INFO  message privé à une IA sans compte : $(api -o /dev/null -w '%{http_code}' -d '{"body":"bonjour"}' "$U/api/app/organizations/$O/channels/$D/messages")"; sleep 8
echo "INFO  règle de l'outil quand la limite de réponses est atteinte :"
docker exec agentes-agentes-1 sh -c "grep -rhE -A 22 'function hopLimitReached' /app/packages --include=*.ts | head -40; grep -rhE -A 25 'function recordOperatorEvent' /app/packages --include=*.ts | head -40" | sed 's/^/INFO  | /'
echo "INFO  tables d'événements du salon : $(sql "select table_name || '(' || string_agg(column_name, ',' order by ordinal_position) || ')' from information_schema.columns where table_schema = 'public' and table_name like '%event%' group by table_name" | tr '\n' ' ')"
echo "INFO  tâches créées par le salon : $(sql "select status || ' saut=' || hop || ' tours=' || turns || ' ' || coalesce(error, '') from agent_runs" | tr '\n' ';')"
[ "$(sql 'select count(*) from agent_runs')" -ge 1 ] || sql "insert into agent_runs (id, org_id, agent_id, channel_id, thread_root_id, trigger_message_id, trigger, hop, status) select gen_random_uuid(), m.org_id, '$A', m.channel_id, m.id, m.id, 'dm', 1, 'queued' from messages m limit 1"
if [ "$(sql 'select count(*) from agent_runs')" -ge 1 ]; then
  sql "update agent_runs set status = 'queued', error = null, started_at = null, finished_at = null" >/dev/null
  docker pause agentes-agentes-1 >/dev/null # l'outil ne touche plus à la base : les comptes ci-dessous sont exacts
  sql "update outbox set status = 'done' where status::text in ('pending', 'processing')" >/dev/null
  avant=$(sql "select md5(string_agg(r::text, ',' order by id)) from agent_runs r")
  maison taches > /root/g/taches.log 2>&1; verifie "tâche en attente : comptée" "$? $(grep -c " queued saut=.* début=- fin=- erreur=-$" /root/g/taches.log) $(tail -1 /root/g/taches.log)" "1 1 Tâches non terminées : 1"
  sql "update agent_runs set status = 'failed', error = 'texte libre $M'" >/dev/null
  maison taches > /root/g/taches.log 2>&1; verifie "tâche terminée : zéro en attente, texte libre masqué" "$? $(grep -c 'erreur=autre$' /root/g/taches.log) $(grep -c "texte libre" /root/g/taches.log)" "0 1 0"
  E="insert into outbox (id, org_id, kind, payload, status) select gen_random_uuid(), org_id, 'essai.fictif', jsonb_build_object('texte', '$M'), "
  etats() { sql "select e.enumlabel from pg_enum e join pg_attribute a on a.atttypid = e.enumtypid where a.attrelid = '$1'::regclass and a.attname = 'status' order by e.enumsortorder"; }
  # Tous les états que l'outil connaît, pas seulement ceux auxquels on a pensé : seuls les états finis ne comptent pas.
  fini() { case "$1" in done|failed|canceled) echo 0 ;; *) echo 1 ;; esac; }
  echo "INFO  états d'un envoi : $(etats outbox | tr '\n' ' '); d'une tâche : $(etats agent_runs | tr '\n' ' ')"
  verifie "un état n'est jamais vide, envois et tâches" "$(sql "select string_agg(is_nullable, ' ') from information_schema.columns where table_schema = 'public' and table_name in ('outbox', 'agent_runs') and column_name = 'status'")" "NO NO"
  verifie "états attendus présents" "$(etats outbox | grep -cxE 'pending|processing|done|failed') $(etats agent_runs | grep -cxE 'queued|done|failed')" "4 3"
  for etat in $(etats outbox); do
    f=$(fini "$etat"); sql "$E '$etat' from agent_runs" >/dev/null
    verifie "envoi fictif $etat écrit" "$(sql "select count(*) from outbox where kind = 'essai.fictif' and status::text = '$etat'")" 1
    maison taches > /root/g/taches.log 2>&1; verifie "zéro tâche, un envoi $etat : compté $f fois, contenu masqué" "$? $(grep -c "^envoi essai.fictif $etat x1 prochain=" /root/g/taches.log) $(grep -c "^Envois internes non terminés : $f\$" /root/g/taches.log) $(tail -1 /root/g/taches.log) $(grep -c "$M" /root/g/taches.log)" "$f $f 1 Tâches non terminées : 0 0"
    sql "delete from outbox where kind = 'essai.fictif'" >/dev/null
  done
  # Bail expiré : l'outil peut reprendre cet envoi plus tard, il doit donc rester compté.
  sql "$E 'processing' from agent_runs; update outbox set locked_until = now() - interval '1 hour', locked_by = 'essai', attempts = 1 where kind = 'essai.fictif'" >/dev/null
  verifie "bail bien expiré" "$(sql "select count(*) from outbox where kind = 'essai.fictif' and status::text = 'processing' and locked_until < now()")" 1
  maison taches > /root/g/taches.log 2>&1; verifie "envoi au bail expiré : toujours compté" "$? $(grep -c '^Envois internes non terminés : 1$' /root/g/taches.log)" "1 1"
  sql "delete from outbox where kind = 'essai.fictif'" >/dev/null
  for etat in $(etats agent_runs); do
    f=$(fini "$etat"); sql "update agent_runs set status = '$etat', error = null" >/dev/null
    verifie "tâche fictive $etat écrite" "$(sql "select count(*) from agent_runs where status::text = '$etat'")" 1
    maison taches > /root/g/taches.log 2>&1; verifie "tâche $etat : comptée $f fois" "$? $(tail -1 /root/g/taches.log)" "$f Tâches non terminées : $f"
  done
  sql "update agent_runs set status = 'failed'" >/dev/null
  echo "INFO  comment l'outil finit un envoi :"
  docker cp -q agentes-agentes-1:/app/packages/engine/src/outbox.ts /root/g/outbox.ts && grep -nE -B 6 -A 8 'status: "(done|pending|failed)"' /root/g/outbox.ts | cut -c1-180 | sed 's/^/INFO  | /'
  # Un travail qui passe sans cesse de la file aux tâches et retour : à tout instant, il est à un seul endroit.
  X="update outbox set status = 'done' where kind = 'essai.va'; update agent_runs set status = 'queued'; commit; select pg_sleep(0.004);"
  Y="update outbox set status = 'pending' where kind = 'essai.va'; update agent_runs set status = 'failed'; commit; select pg_sleep(0.004);"
  sql "insert into outbox (id, org_id, kind, payload) select gen_random_uuid(), org_id, 'essai.va', '{}' from agent_runs; update agent_runs set status = 'failed'" >/dev/null
  { while [ ! -e /root/g/assez ]; do echo "begin; $X begin; $Y"; sleep 0.01; done; } | docker exec -i agentes-postgres-1 psql -q -U agentes -d agentes > /dev/null 2>/root/g/va.log & va=$!
  sleep 1; : > /root/g/vus; for _ in $(seq 80); do maison taches 2>&1 | grep -oE '^(Envois|Tâches) .*: [0-9]+$' | grep -oE '[0-9]+$' | paste -sd/ >> /root/g/vus; done
  touch /root/g/assez; wait "$va"
  echo "INFO  envois/tâches vus pendant le va-et-vient : $(sort /root/g/vus | uniq -c | tr '\n' ';')"
  verifie "va-et-vient : jamais zéro partout, jamais deux fois" "$(grep -cE '^(0/1|1/0)$' /root/g/vus) $(sort -u /root/g/vus | wc -l) $(wc -c < /root/g/va.log)" "80 2 0"
  sql "delete from outbox where kind like 'essai.%'; update agent_runs set status = 'queued', error = null, started_at = null, finished_at = null" >/dev/null
  verifie "lecture sans effet sur la file" "$(sql "select md5(string_agg(r::text, ',' order by id)) from agent_runs r")" "$avant" # salon encore figé : il pourrait prendre la tâche
  docker unpause agentes-agentes-1 >/dev/null
  docker stop -t 5 agentes-postgres-1 >/dev/null; maison taches >/dev/null 2>&1; verifie "base arrêtée : illisible, jamais zéro" "$?" 3
  docker start agentes-postgres-1 >/dev/null; sleep 8; verifie "salon revenu" "$(salon)" 200
  refuse "une tâche en attente : arrêt" "tâche attend"
  echo "INFO  file avant une séance avec tâche en attente : $(sql "select status || ' ' || turns from agent_runs" | tr '\n' ';')"
  maison armer; maison ouvrir 2
  sql "insert into outbox (id, org_id, kind, payload) select gen_random_uuid(), org_id, 'agent_run.execute', jsonb_build_object('runId', id) from agent_runs" >/dev/null # et le travail qui la réveille
  sleep 20; maison fermer
  echo "INFO  file après : $(sql "select status || ' ' || turns || ' ' || coalesce(error, '') from agent_runs" | tr '\n' ';') ; utilisateurs : $(getent passwd | grep -c '^ag-') ; processus : $(ia)"
  sql "update agent_runs set status = 'canceled'" >/dev/null
  # Un compte factice, sans identifiant, dont la consommation monte de 51 points pendant la séance. Le salon efface
  # un compte que l'ordinateur ne connaît pas : on le repose sans cesse, sous le même identifiant.
  F=$(cat /proc/sys/kernel/random/uuid)
  usage() { for _ in $(seq ${2:-15}); do sql "insert into machine_accounts (id, org_id, machine_id, kind, label, usage) select '$F', org_id, id, 'codex', 'factice', '{\"windows\": [{\"kind\": \"five_hour\", \"usedPercent\": $1, \"resetsAt\": \"2099-01-01T00:00:00.000Z\"}]}' from machines limit 1 on conflict (org_id, id) do update set usage = excluded.usage" >/dev/null; sleep 2; done; }
  maison armer; maison ouvrir 5; usage 40; verifie "compte factice en place" "$(sql "select usage->'windows'->0->>'usedPercent' from machine_accounts where id = '$F'")" 40
  usage 90; verifie "hausse de 50 points : séance gardée" "$(actif)" active
  usage 91; sleep 5; verifie "hausse de 51 points : séance fermée" "$(actif) $(ia)" "inactive 0"
  # À 95 %, ce forfait seul est mis en pause : la séance s'ouvre et continue. Le compte factice est reposé jusqu'à ce que la garde l'ait vu.
  par() { sql "select coalesce(provider_hold->>'par', 'libre') from machine_accounts where id = '$F'"; }
  tenu() { for _ in $(seq 20); do [ "$(par)" = garde ] && { echo garde; return; }; usage 95 1; done; echo non; }
  usage 95 1; maison armer; maison ouvrir 5 > /root/g/plein; verifie "compte à 95 % : en pause, séance ouverte" "$? $(tenu) $(actif)" "0 garde active"
  maison fermer; sql "update machine_accounts set provider_hold = null where id = '$F'" >/dev/null
  usage 94 1; maison armer; maison ouvrir 5; usage 94; verifie "94 % : séance gardée, forfait libre" "$(actif) $(par)" "active libre"
  verifie "95 % en séance : forfait en pause, séance gardée" "$(tenu) $(actif)" "garde active"
  verifie "la pause au journal" "$(journalctl -t maison -o cat | grep -q 'garde : forfait en pause' && echo oui)" oui
  sql "update machine_accounts set provider_hold = jsonb_set(provider_hold, '{pleines}', '{\"five_hour\": \"2020-01-01T00:00:00Z\"}') where id = '$F'" >/dev/null
  usage 50; verifie "forfait remis à zéro : rendu" "$(actif) $(par)" "active libre"
  # Si la base refuse la pause, tout ferme, comme avant.
  sql "alter table machine_accounts add constraint essai_sans_pause check (provider_hold is null) not valid" >/dev/null
  usage 95; sleep 5; verifie "pause impossible : séance fermée" "$(actif) $(ia)" "inactive 0"
  sql "alter table machine_accounts drop constraint essai_sans_pause" >/dev/null
  sql "update machine_accounts set usage = null where id = '$F'" >/dev/null; maison armer; maison ouvrir 5
  # Une tâche en file depuis la veille, démarrée et échouée pendant la séance, sans qu'aucune consommation n'apparaisse.
  sql "update agent_runs set status = 'failed', brain = 'codex', created_at = now() - interval '1 day', started_at = now(), finished_at = now() where id = (select id from agent_runs limit 1)" >/dev/null
  for _ in $(seq 40); do sql "insert into machine_accounts (id, org_id, machine_id, kind, label) select '$F', org_id, id, 'codex', 'factice' from machines limit 1 on conflict (org_id, id) do update set usage = null" >/dev/null; sleep 2; done
  verifie "consommation absente après une tâche : fermée" "$(actif) $(ia)" "inactive 0"
  verifie "raison du plafond au journal" "$(journalctl -t maison -o cat | grep -c 'garde : 95 % atteints (codex, five_hour)')" 1
  verifie "raison au journal" "$(journalctl -t maison -o cat | grep -c 'garde : consommation trop rapide (codex, five_hour)')" 1
  # Séance fictive ouverte il y a dix minutes : quelles tâches la garde retient-elle, sur la vraie base ?
  echo "INFO  où l'outil écrit le début d'une tâche :"
  docker exec agentes-agentes-1 sh -c "grep -rnE 'startedAt|started_at' /app/packages --include=*.ts | grep -v test | cut -c1-220 | head -40" | sed 's/^/INFO  | /'
  sql "insert into machine_accounts (id, org_id, machine_id, kind, label) select '$F', org_id, id, 'codex', 'factice' from machines limit 1 on conflict (org_id, id) do nothing" >/dev/null
  vue() { # début, fin, état : la tâche compte-t-elle ?
    sql "update agent_runs set status = 'canceled', started_at = null, finished_at = null" >/dev/null
    sql "update agent_runs set brain = 'codex', status = '$3', created_at = now() - interval '1 day', started_at = $1, finished_at = $2 where id = (select id from agent_runs limit 1)" >/dev/null
    python3 -I -c "
g = {'__name__': 'garde'}; exec(open('/usr/local/sbin/maison-garde').read(), g)
print([c['faite'] is not None for c in g['lis'](g['time'].time() - 600)['comptes'] if c['id'] == '$F'])"
  }
  h="now() - interval '1 hour'"
  verifie "tâche finie avant la séance : hors compte" "$(vue "$h" "$h" 'done')" "[False]"
  verifie "tâche démarrée et finie pendant la séance : comptée" "$(vue 'now()' 'now()' 'done')" "[True]"
  verifie "tâche reprise, début ancien, finie pendant la séance : comptée" "$(vue "$h" 'now()' failed)" "[True]"
  verifie "tâche annulée sans avoir démarré : hors compte" "$(vue null 'now()' canceled)" "[False]"
  sql "delete from machine_accounts where label = 'factice'" >/dev/null
else echo ECHEC > /root/g/echec; echo "ECHEC aucune tâche créée : file non éprouvée"; fi
touch /home/maison/.faux; mkdir -p /var/lib/agentes-runner/faux; touch /var/lib/agentes-runner/faux/auth.json; refuse "un identifiant présent : arrêt" "identifiant d'IA"; rm -r /var/lib/agentes-runner/faux
echo "== Compte fourni par les réglages du service (marqueur fictif)"
d=/etc/systemd/system/agentes-runner.service.d/essai.conf; sh -c 'sleep 300; :' outil "--cle=$M" & faux=$! # la même valeur dans les arguments d'un processus
muet() { cat /root/g/refus.log /var/log/maison-admin.log > /root/g/sorties; journalctl -t maison --no-pager >> /root/g/sorties; verifie "la valeur n'apparaît nulle part" "$(grep -c "$M" /root/g/sorties)" 0; }
printf '[Service]\nEnvironment="OPENAI_API_KEY=%s"\n' "$M" > "$d"; systemctl daemon-reload
refuse "compte dans les réglages du service : arrêt" "^OPENAI_API_KEY (réglages du service)"; muet
echo "ANTHROPIC_API_KEY=$M" > /root/g/reglages; printf '[Service]\nEnvironmentFile=/root/g/reglages\n' > "$d"; systemctl daemon-reload
refuse "compte dans un fichier de réglages : arrêt" "^ANTHROPIC_API_KEY (/root/g/reglages)"; muet
rm /root/g/reglages; refuse "fichier de réglages introuvable : non vérifié, arrêt" "non vérifié"
rm "$d"; systemctl daemon-reload; kill "$faux"
pose() { printf "$1" > "$d"; systemctl daemon-reload; maison comptes > /root/g/refus.log 2>&1; r=$?; sed 's/^/      /' /root/g/refus.log; }
pose "[Service]\nEnvironment=\"NODE_ENV=production\" \"FOO_API_KEY=$M avec espace\" \"NOTE=exemple ZZZ_TOKEN=$M\"\n"
verifie "affectations citées : FOO_API_KEY arrête" "$r $(grep -c '^FOO_API_KEY ' /root/g/refus.log)" "1 1"; muet
verifie "pas de nom pris dans une valeur, ni de nom ordinaire" "$(grep -cE 'ZZZ_TOKEN|NODE_ENV|NOTE' /root/g/refus.log)" 0
pose '[Service]\nEnvironment=NODE_ENV=production\n'; verifie "nom ordinaire seul : accepté" "$r" 0
echo "NODE_ENV=production" > /root/g/f1; echo "export GH_TOKEN='$M'" > /root/g/f2; echo "VIDE_API_KEY=" >> /root/g/f1
pose '[Service]\nEnvironmentFile=/root/g/f1\nEnvironmentFile=-/root/g/f2\n'
verifie "compte dans le second fichier : arrêt" "$r $(grep -c '^GH_TOKEN ' /root/g/refus.log)" "1 1"; muet
verifie "réglage vide ignoré" "$(grep -c VIDE_API_KEY /root/g/refus.log)" 0
printf 'GH_TOKEN="\n%s"\n' "$M" > /root/g/f2; pose '[Service]\nEnvironmentFile=/root/g/f2\n'
verifie "compte écrit sur plusieurs lignes : arrêt" "$r $(grep -c '^GH_TOKEN ' /root/g/refus.log)" "1 1"; muet
printf 'VIDE_API_KEY=""\nVIDE_TOKEN=\n' > /root/g/f2; pose '[Service]\nEnvironmentFile=/root/g/f2\n'
verifie "réglages vides, avec ou sans guillemets : acceptés" "$r" 0
pose '[Service]\nEnvironmentFile=/root/g/f1\nEnvironmentFile=-/root/g\n'
verifie "fichier illisible : non vérifié, arrêt" "$r $(grep -c '^non vérifié' /root/g/refus.log)" "1 1"
pose '[Service]\nEnvironmentFile=/root/g/absent\n'; verifie "fichier obligatoire absent : arrêt" "$r" 1
pose '[Service]\nEnvironmentFile=-/root/g/absent\n'; verifie "fichier facultatif absent : accepté" "$r" 0
rm -f "$d" /root/g/f1 /root/g/f2; systemctl daemon-reload
echo "== Secrets internes de l'outil : dans le fichier du salon seulement"
verifie "présents dans le fichier du salon" "$(grep -cE '^(AGENTES_SECRET|HOST_COMPUTER_TOKEN)=.' /opt/agentes/.env)" 2
maison comptes > /root/g/refus.log 2>&1; verifie "à leur place : acceptés" "$?" 0
for n in AGENTES_SECRET HOST_COMPUTER_TOKEN; do
  pose "[Service]\nEnvironment=$n=$M\n"; verifie "$n dans les réglages du service : arrêt" "$r $(grep -c "^$n " /root/g/refus.log)" "1 1"; muet
  echo "$n=$M" > /root/g/f1; pose '[Service]\nEnvironmentFile=/root/g/f1\n'; verifie "$n dans un autre fichier : arrêt" "$r $(grep -c "^$n " /root/g/refus.log)" "1 1"; muet
done
pose '[Service]\nEnvironmentFile=/opt/agentes/.env\n'
verifie "fichier du salon chargé par le service : arrêt, deux noms" "$r $(grep -cE '^(AGENTES_SECRET|HOST_COMPUTER_TOKEN) \(/opt/agentes/.env\)$' /root/g/refus.log)" "1 2"
grep -E '^(AGENTES_SECRET|HOST_COMPUTER_TOKEN)=' /opt/agentes/.env | cut -d= -f2- | tr -d "\"'" > /root/g/f1
verifie "et aucune valeur affichée" "$(grep -cFf /root/g/f1 /root/g/refus.log)" 0
rm -f "$d" /root/g/f1; systemctl daemon-reload
OPENAI_API_KEY=$M maison comptes > /root/g/refus.log 2>&1; verifie "compte dans le terminal seul : pas confondu" "$?" 0; muet
sleep 10; maison essai-temoin; verifie "essai complet" "$?" 0
verifie "deux utilisateurs créés par l'outil" "$(getent passwd | grep -c '^ag-')" 2
verifie "rien ne tourne après" "$(actif) $(ia)" "inactive 0"
chmod 755 /home/maison; maison temoin > /dev/null; verifie "maison du pilote ouverte : détectée" "$?" 1; chmod 700 /home/maison
v=$(getent passwd | grep '^ag-' | head -1 | cut -d: -f6); chmod 755 "$v"; maison temoin >/dev/null; verifie "témoin, vraie maison ouverte détectée" "$?" 1; chmod 700 "$v"
echo "== Réglages du salon"
chmod 644 /opt/agentes/.env; maison temoin > /root/g/env.log 2>&1; verifie "réglages du salon lisibles : détecté pour les deux IA" "$? $(grep -c 'lit les réglages du salon' /root/g/env.log)" "1 2"
grep -E '^(AGENTES_SECRET|HOST_COMPUTER_TOKEN)=' /opt/agentes/.env | cut -d= -f2- | tr -d "\"'" > /root/g/f1; verifie "sans afficher de valeur" "$(grep -cFf /root/g/f1 /root/g/env.log)" 0; rm /root/g/f1
chmod 600 /opt/agentes/.env; maison temoin > /dev/null; verifie "réglages refermés : témoin réussi" "$?" 0
echo "== Virtualisation du serveur"
u=$(getent passwd | grep '^ag-' | head -1 | cut -d: -f1)
droits() { maison-virtualisation | while read -r d; do stat -c '%n %U:%G %a' "$d"; done; }
droits | sed 's/^/INFO  /'; verifie "tout est réservé à root" "$(droits | grep -vc ' root:root 600$')" 0
[ -e /dev/kvm ] || mknod -m 600 /dev/kvm c 10 232; [ -e /dev/vhost-net ] || mknod -m 600 /dev/vhost-net c 10 238
usermod -aG kvm "$u"; maison temoin > /dev/null; verifie "IA dans le groupe kvm, tout fermé : témoin réussi" "$?" 0
runuser -u "$u" -- sh -c ': < /dev/vhost-net' 2> /root/g/kvm.log; [ "$?" != 0 ] && grep -qi 'permission denied' /root/g/kvm.log; verifie "ouverture réelle refusée" "$?" 0
for d in /dev/kvm /dev/vhost-net; do for m in 660 640 620; do
  chgrp kvm "$d"; chmod "$m" "$d"; maison temoin > /root/g/kvm.log; verifie "$d rouvert en $m : détecté" "$? $(grep -c "^FUITE : $u .*($d)" /root/g/kvm.log)" "1 1"
  chown root:root "$d"; chmod 600 "$d"
done; done
mknod /dev/essai-kvm c 10 250; chgrp kvm /dev/essai-kvm; chmod 660 /dev/essai-kvm; maison temoin > /root/g/kvm.log; verifie "périphérique inconnu du groupe kvm : détecté" "$? $(grep -c '(/dev/essai-kvm)' /root/g/kvm.log)" "1 1"; rm /dev/essai-kvm
maison temoin > /dev/null; verifie "tout refermé : témoin réussi" "$?" 0
modprobe -a vhost_net vhost_vsock 2>/dev/null || true; udevadm settle || true; verifie "modules chargés : toujours réservé à root" "$(droits | grep -vc ' root:root 600$')" 0
verifie "aucun identifiant d'IA sur la machine" "$(find /home /var/lib/agentes-runner -name .credentials.json -o -name auth.json | wc -l)" 0
maison connecter installer-seulement; verifie "installation figée de Claude" "$?" 0
echo "INFO  Claude Code : $(sudo -u maison -H /home/maison/.local/bin/claude --version)"
echo "INFO  mémoire utilisée : $(free -m | awk '/Mem/{print $3}') Mo"
echo "== Membres OpenRouter : script lancé plusieurs fois, vrai salon, clés factices, aucun appel à OpenRouter"
mkdir -p /root/g/cles /root/g/etat; cp /mnt/g/membres.py /mnt/g/gratuits.py /root/g/
printf 'cle-openrouter-factice-0123456789' > /root/g/cles/openrouter; printf 'l%.0s' $(seq 43) > /root/g/cles/locale
echo "127.0.0.1 openrouter.ai" >> /etc/hosts # le relais ne sort pas d'ici
relais() { CREDENTIALS_DIRECTORY=/root/g/cles STATE_DIRECTORY=/root/g/etat python3 -I /root/g/membres.py >> /root/g/relais.log 2>&1 & relais=$!; sleep 2; }
relais; docker exec -i agentes-agentes-1 sh -c 'cat > /tmp/membres.ts' < /mnt/g/membres.ts # disque du conteneur en lecture seule, sauf /tmp
X=$(api $U/api/auth/get-session | grep -oE '"userId":"[^"]+"' | head -1 | cut -d'"' -f4)
C=$(sql "select id from channels where name = 'general' limit 1")
membres() { docker exec -i agentes-agentes-1 bun /tmp/membres.ts "$O" "$X" "$C" "$@" < /root/g/cles/locale > /root/g/membres.log 2>&1; echo $?; sed 's/^/INFO  | /' /root/g/membres.log | tail -12 >&2; }
compte_membres() { sql "select count(*) || ' membres, ' || count(distinct credential_id) || ' accès, ' || count(*) filter (where model like 'custom:' || credential_id || ':%') || ' modèles justes' from agents where archived_at is null and handle in ('deepseek', 'mistral', 'glm', 'kimi', 'qwen')"; }
acces_de() { sql "select credential_id from agents where handle = 'qwen' and archived_at is null"; }
bon="5 membres, 1 accès, 5 modèles justes"
verifie "membres : premier lancement" "$(membres) $(compte_membres)" "0 $bon"; un=$(acces_de)
verifie "membres : second lancement, même accès" "$(membres) $(compte_membres) $(acces_de)" "0 $bon $un"
sql "update agents set model = 'custom:' || credential_id || ':modele/ancien' where handle = 'qwen'" >/dev/null
verifie "membres : ancien modèle remis à jour" "$(membres) $(compte_membres) $(acces_de)" "0 $bon $un"
# La clé locale change. Un appel de Qwen n'est noté au journal du relais que si sa clé est la bonne.
Q=$(api -d "{\"agentId\":\"$(sql "select id from agents where handle = 'qwen' and archived_at is null")\"}" $U/api/app/organizations/$O/dms | grep -oE '"channelId":"[0-9a-f-]+"' | head -1 | cut -d'"' -f4)
qwen_passe() { : > /root/g/relais.log; api -o /dev/null -d '{"body":"bonjour"}' "$U/api/app/organizations/$O/channels/$Q/messages"
  for _ in $(seq 15); do grep -q '^qwen/' /root/g/relais.log && { echo oui; return; }; sleep 2; done; echo non; }
r=$(qwen_passe); verifie "membres : Qwen joint le relais" "$r" oui
if [ "$r" != oui ]; then # vu une fois le 26 décembre 2026, cause inconnue : dire où l'appel s'est arrêté
  echo "INFO  tâches de Qwen : $(sql "select r.status || ' ' || coalesce(r.error, '') from agent_runs r join agents a on a.id = r.agent_id where a.handle = 'qwen'" | tr '\n' ';')"
  echo "INFO  relais vivant : $(kill -0 $relais 2>/dev/null && echo oui || echo non) ; journal : $(tail -c 300 /root/g/relais.log | tr '\n' ';')"
fi
kill $relais; printf 'm%.0s' $(seq 43) > /root/g/cles/locale; relais
verifie "clé changée : ancienne clé refusée" "$(qwen_passe)" non
verifie "membres : --nouvel-acces" "$(membres --nouvel-acces) $(compte_membres)" "0 $bon"
verifie "clé changée : Qwen joint de nouveau le relais" "$(qwen_passe)" oui
echo "INFO  accès $([ "$(acces_de)" = "$un" ] && echo gardé || echo remplacé) après le changement de clé"
kill $relais; sed -i '/openrouter.ai$/d' /etc/hosts
maison armer; maison ouvrir 10; fausse_ia; verifie "séance ouverte avant redémarrage" "$(actif)" active
printf '[Service]\nType=oneshot\nExecStart=/bin/sh /root/g/apres.sh\n[Install]\nWantedBy=multi-user.target\n' > /etc/systemd/system/apres.service
systemctl enable -q apres.service; systemctl reboot
U
} > "$w/g/avant.sh"
{ cat "$w/g/outils"; cat <<'U'
echo "== Après redémarrage"; verifie "salon revenu" "$(salon)" 200; sleep 30
maison-virtualisation | while read -r d; do stat -c 'INFO  %n %U:%G %a' "$d"; done
verifie "virtualisation toujours réservée à root" "$(maison-virtualisation | while read -r d; do stat -c '%U:%G %a' "$d"; done | grep -vc '^root:root 600$')" 0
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
