#!/bin/bash
# Machine jetable : deux IA sans compte, utilisateurs créés par le vrai chemin de l'outil.
U=http://localhost:3000; J=/tmp/c
api() { curl -s -b $J -c $J -H "Origin: $U" -H 'Content-Type: application/json' "$@"; }
api -o /dev/null -w 'inscription %{http_code}\n' -d "{\"name\":\"Essai\",\"email\":\"a@essai.invalid\",\"password\":\"$(openssl rand -hex 16)\"}" $U/api/auth/sign-up/email
O=$(api -d '{"name":"Essai"}' $U/api/app/organizations | jq -r '.id // .organization.id'); echo "org ${#O}"
api $U/api/app/organizations/$O/agents | jq -c '(.agents // .)[]|{name,handle,builtin,machineId,computer}' | head
for n in "Temoin A" "Temoin B"; do api -d "{\"name\":\"$n\",\"role\":\"Essai\",\"instructions\":\"Ne fait rien.\"}" $U/api/app/organizations/$O/agents | jq -c '(.agent // .)|{name,handle,machineId,error,message,issues}' ; done
api $U/api/app/organizations/$O/machines | jq -c . | cut -c1-900
systemctl cat agentes-runner | grep -E 'ExecStart|Environment'
sudo maison armer; sudo maison ouvrir 3; sleep 40
for h in $(sudo find / -name machine-agents.json -not -path '/proc/*' 2>/dev/null); do echo "$h"; sudo cat $h | jq -c '.[]|{name,handle}'; done
echo "utilisateurs, séance ouverte : $(getent passwd | grep -c '^ag-')"
sudo journalctl -u agentes-runner --no-pager -o cat | tail -15
sudo maison fermer
