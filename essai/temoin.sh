#!/bin/bash
# Machine jetable : deux IA sans compte, utilisateurs créés par le vrai chemin de l'outil.
U=http://localhost:3000; J=/tmp/c
api() { curl -s -b $J -c $J -H "Origin: $U" -H 'Content-Type: application/json' "$@"; }
api -o /dev/null -w 'inscription %{http_code}\n' -d "{\"name\":\"Essai\",\"email\":\"a@essai.invalid\",\"password\":\"$(openssl rand -hex 16)\"}" $U/api/auth/sign-up/email
O=$(api -d '{"name":"Essai"}' $U/api/app/organizations | jq -r '.id // .organization.id'); echo "org ${#O}"
api $U/api/app/organizations/$O/agents | jq -c '(.agents // .)[]|{name,handle,builtin,machineId,computer}' | head
M=$(api $U/api/app/organizations/$O/machines | jq -r '.machines[0].id')
for n in a b; do api -d "{\"name\":\"Temoin $n\",\"handle\":\"temoin-$n\",\"role\":\"Essai\",\"instructions\":\"Ne fait rien.\",\"machineId\":\"$M\"}" $U/api/app/organizations/$O/agents | jq -c '(.agent // .)|{name,handle,machineId,provider,model,error}' ; done
systemctl cat agentes-runner | grep -E 'ExecStart|Environment'
sudo maison armer; sudo maison ouvrir 3; sleep 40
for h in $(sudo find / -name machine-agents.json -not -path '/proc/*' 2>/dev/null); do echo "$h"; sudo cat $h | jq -c '.[]|{name,handle}'; done
echo "utilisateurs, séance ouverte : $(getent passwd | grep -c '^ag-')"
sudo journalctl -u agentes-runner --no-pager -o cat | tail -15
sudo maison fermer

K=/var/lib/agentes-runner/orgs/$O; sudo ls $K
for h in lodi temoin-a temoin-b; do echo "== $h"; sudo env AGENTES_RUNNER_HOME=$K /opt/agentes-runner/bin/bun /opt/agentes-runner/agentes-runner.mjs desktop-check --agent $h 2>&1 | tail -6; done
getent passwd | grep '^ag-'
echo "comptes d'IA : $(sudo find /home /var/lib/agentes-runner -name '.credentials.json' -o -name 'auth.json' 2>/dev/null | wc -l)"
sudo maison etat; sudo maison temoin; echo "code $?"
sudo ls -ld /home/ag-*; sudo ls -la /var/lib/agentes-runner/orgs /home | head -20
