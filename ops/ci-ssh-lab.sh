#!/usr/bin/env bash
# Lab ONLY: a fresh GitHub-hosted Linux runner. No production host, token or account.
set -euo pipefail
[[ "${GITHUB_ACTIONS:-}" == true && "${RUNNER_ENVIRONMENT:-}" == github-hosted ]] || {
  echo "Ce laboratoire est réservé au runner GitHub hébergé et jetable." >&2; exit 1;
}
umask 077
client=$(mktemp -d)
lab=$(sudo mktemp -d /etc/ssh/agora-ci.XXXXXXXX)
sudo chown "$(id -u):$(id -g)" "$lab"
cleanup() {
  rc=$?
  if [[ $rc != 0 ]] && sudo test -f "$lab/sshd.log"; then
    echo 'Diagnostic SSH (laboratoire jetable) :'
    sudo tail -n 40 "$lab/sshd.log"
  fi
  if sudo test -f "$lab/sshd.pid"; then
    sudo kill "$(sudo cat "$lab/sshd.pid")" 2>/dev/null || true
  fi
  sudo rm -rf -- "$lab"
  rm -rf -- "$client"
}
trap cleanup EXIT
command -v ssh-keygen >/dev/null
if ! command -v sshd >/dev/null && [[ ! -x /usr/sbin/sshd ]]; then
  sudo apt-get update -qq
  sudo apt-get install -y --no-install-recommends openssh-server
fi
ssh-keygen -q -t ed25519 -N '' -f "$client/key" </dev/null
ssh-keygen -q -t ed25519 -N '' -f "$lab/host" </dev/null
ssh-keygen -q -t ed25519 -N '' -f "$client/wrong-host" </dev/null
port=22222
# Pin the server public key from the trusted setup, NOT from the network.
printf '[127.0.0.1]:%s %s\n' "$port" "$(cut -d' ' -f1,2 "$lab/host.pub")" > "$client/known_hosts"
printf '[127.0.0.1]:%s %s\n' "$port" "$(cut -d' ' -f1,2 "$client/wrong-host.pub")" > "$client/wrong_hosts"
# Non-root dedicated account. Random discarded password; password login is disabled.
sudo useradd --create-home --shell /bin/bash agora-ci
sudo usermod -p "$(openssl passwd -6 "$(openssl rand -hex 32)")" agora-ci
sudo install -d -o agora-ci -g agora-ci -m 700 /home/agora-ci/demo
sudo -u agora-ci bash -c 'umask 077; printf "v1\n" > /home/agora-ci/demo/active'
cp "$client/key.pub" "$lab/authorized_keys"
cat > "$lab/gate.sh" <<'GATE'
#!/usr/bin/env bash
set -euo pipefail
state=/home/agora-ci/demo
exec 9>"$state/lock"
flock -w 5 9
write_active() {
  local tmp
  tmp=$(mktemp "$state/active.XXXXXXXX")
  printf '%s\n' "$1" > "$tmp"
  mv -f -- "$tmp" "$state/active"
}
# Exact commands only. No shell/eval and no arbitrary release path.
case "${SSH_ORIGINAL_COMMAND:-}" in
  status) cat "$state/active" ;;
  "deploy v2") write_active v2; echo v2 ;;
  "deploy broken") # simulated health check failure; active pointer never changes
    echo "SANTE_ECHEC: version active conservée" >&2; exit 42 ;;
  "rollback v1") write_active v1; echo v1 ;;
  *) echo "REFUS: commande hors liste" >&2; exit 126 ;;
esac
GATE
cat > "$lab/sshd_config" <<EOF
Port $port
ListenAddress 127.0.0.1
HostKey $lab/host
PidFile $lab/sshd.pid
AuthorizedKeysFile $lab/authorized_keys
PubkeyAuthentication yes
AuthenticationMethods publickey
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
LogLevel VERBOSE
AllowUsers agora-ci
PermitTTY no
DisableForwarding yes
PermitUserEnvironment no
UsePAM no
StrictModes yes
ForceCommand $lab/gate.sh
EOF
sudo chown -R root:root "$lab"
sudo chmod 755 "$lab" "$lab/gate.sh"
sudo chmod 644 "$lab/authorized_keys"
sudo chmod 600 "$lab/host" "$lab/sshd_config"
sudo mkdir -p /run/sshd
sudo /usr/sbin/sshd -t -f "$lab/sshd_config"
sudo /usr/sbin/sshd -f "$lab/sshd_config" -E "$lab/sshd.log"
ssh_base=(ssh -F /dev/null -p "$port" -i "$client/key" -o BatchMode=yes -o IdentitiesOnly=yes -o ConnectTimeout=5 -o StrictHostKeyChecking=yes -o GlobalKnownHostsFile=/dev/null)
remote() { "${ssh_base[@]}" -o "UserKnownHostsFile=$client/known_hosts" agora-ci@127.0.0.1 "$@"; }
expect_rc() {
  local expected=$1; shift
  local actual=0
  "$@" || actual=$?
  [[ "$actual" == "$expected" ]] || { echo "EXIT attendu=$expected obtenu=$actual" >&2; exit 1; }
}
[[ "$(remote status)" == v1 ]]
echo "PASS 1 - statut initial"
[[ "$(remote 'deploy v2')" == v2 ]]
[[ "$(remote 'deploy v2')" == v2 && "$(remote status)" == v2 ]]
echo "PASS 2 - déploiement simulé relançable"
expect_rc 42 remote 'deploy broken'
[[ "$(remote status)" == v2 ]]
echo "PASS 3 - version saine préservée après échec simulé"
[[ "$(remote 'rollback v1')" == v1 && "$(remote status)" == v1 ]]
echo "PASS 4 - retour arrière simulé"
expect_rc 126 remote 'status; touch /home/agora-ci/demo/forbidden'
sudo test ! -e /home/agora-ci/demo/forbidden
echo "PASS 5 - injection de commande refusée"
expect_rc 255 "${ssh_base[@]}" -o "UserKnownHostsFile=$client/wrong_hosts" agora-ci@127.0.0.1 status
echo "PASS 6 - fausse clé hôte refusée"
echo "6/6 contrôles réussis, aucune connexion extérieure ni compte réel."
