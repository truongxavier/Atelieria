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
sudo -u agora-ci mkdir /home/agora-ci/demo/installed
mkdir "$lab/releases"
chmod 755 "$lab/releases"
for version in v1 v2 broken; do
  case "$version" in
    v1|v2) printf 'healthy:%s\n' "$version" > "$lab/releases/$version" ;;
    broken) printf 'unhealthy:%s\n' "$version" > "$lab/releases/$version" ;;
  esac
  chmod 644 "$lab/releases/$version"
done
# Bootstrap one real fixture on the disposable target.
sudo -u agora-ci mkdir /home/agora-ci/demo/installed/v1
# The fixture path is still mode 0700 until the SSH setup is sealed.
sudo install -o agora-ci -g agora-ci -m 600 "$lab/releases/v1" /home/agora-ci/demo/installed/v1/payload
sudo -u agora-ci ln -s installed/v1 /home/agora-ci/demo/active
cp "$client/key.pub" "$lab/authorized_keys"
cat > "$lab/gate.sh" <<'GATE'
#!/usr/bin/env bash
set -euo pipefail
state=/home/agora-ci/demo
fixtures=$(dirname -- "$0")/releases
exec 9>"$state/lock"
flock -w 5 9
active_version() {
  basename -- "$(readlink "$state/active")"
}
digest() {
  sha256sum "$state/active/payload" | cut -d' ' -f1
}
install_fixture() {
  local version=$1 stage
  if [[ ! -d "$state/installed/$version" ]]; then
    stage=$(mktemp -d "$state/installed/.stage.XXXXXX")
    cp -- "$fixtures/$version" "$stage/payload"
    cmp -- "$fixtures/$version" "$stage/payload"
    mv -T -- "$stage" "$state/installed/$version"
  fi
  cmp -- "$fixtures/$version" "$state/installed/$version/payload"
}
switch_active() {
  local version=$1 next
  next=$(mktemp -d "$state/.switch.XXXXXX")
  ln -s "installed/$version" "$next/active"
  mv -Tf -- "$next/active" "$state/active"
  rmdir -- "$next"
}
healthy() {
  local version
  version=$(active_version)
  [[ "$(cat "$state/active/payload")" == "healthy:$version" ]]
}
deploy() {
  local candidate=$1 previous
  previous=$(active_version)
  install_fixture "$candidate"
  switch_active "$candidate"
  # Exercise the actual active fixture, not a hard-coded exit for "broken".
  if healthy; then
    echo "$(active_version)"
  else
    printf 'SANTE_ECHEC active=%s sha256=%s\n' "$(active_version)" "$(digest)" >&2
    switch_active "$previous"
    healthy || { echo "RESTAURATION_ECHEC" >&2; return 43; }
    printf 'RESTAURE active=%s sha256=%s\n' "$(active_version)" "$(digest)" >&2
    return 42
  fi
}
# Exact commands only. No shell/eval and no arbitrary release path.
case "${SSH_ORIGINAL_COMMAND:-}" in
  status) active_version ;;
  digest) digest ;;
  "deploy v2") deploy v2 ;;
  "deploy broken") deploy broken ;;
  "rollback v1") deploy v1 ;;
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
v1_sha=$(sudo sha256sum "$lab/releases/v1" | cut -d' ' -f1)
v2_sha=$(sudo sha256sum "$lab/releases/v2" | cut -d' ' -f1)
bad_sha=$(sudo sha256sum "$lab/releases/broken" | cut -d' ' -f1)
[[ "$(remote status)" == v1 && "$(remote digest)" == "$v1_sha" ]]
echo "PASS 1 - statut initial"
[[ "$(remote 'deploy v2')" == v2 ]]
[[ "$(remote 'deploy v2')" == v2 && "$(remote status)" == v2 && "$(remote digest)" == "$v2_sha" ]]
echo "PASS 2 - déploiement simulé relançable"
expect_rc 42 remote 'deploy broken' >"$client/deploy.out" 2>"$client/deploy.err"
grep -Fx "SANTE_ECHEC active=broken sha256=$bad_sha" "$client/deploy.err"
grep -Fx "RESTAURE active=v2 sha256=$v2_sha" "$client/deploy.err"
[[ "$(remote status)" == v2 && "$(remote digest)" == "$v2_sha" ]]
sudo cmp "$lab/releases/broken" /home/agora-ci/demo/installed/broken/payload
echo "PASS 3 - candidat installé, activé, santé négative, restauration vérifiée"
[[ "$(remote 'rollback v1')" == v1 && "$(remote status)" == v1 && "$(remote digest)" == "$v1_sha" ]]
echo "PASS 4 - retour arrière simulé"
expect_rc 126 remote 'status; touch /home/agora-ci/demo/forbidden'
sudo test ! -e /home/agora-ci/demo/forbidden
echo "PASS 5 - injection de commande refusée"
expect_rc 255 env LC_ALL=C "${ssh_base[@]}" -o "UserKnownHostsFile=$client/wrong_hosts" agora-ci@127.0.0.1 status >"$client/wrong.out" 2>"$client/wrong.err"
grep -F "REMOTE HOST IDENTIFICATION HAS CHANGED" "$client/wrong.err"
grep -F "Host key verification failed" "$client/wrong.err"
[[ "$(remote status)" == v1 ]]
echo "PASS 6 - fausse clé hôte réellement refusée, serveur toujours accessible"
# Negative control: the correct key yields a different diagnostic if SSH is down.
sudo kill "$(sudo cat "$lab/sshd.pid")"
sleep 1
expect_rc 255 env LC_ALL=C "${ssh_base[@]}" -o "UserKnownHostsFile=$client/known_hosts" agora-ci@127.0.0.1 status >"$client/down.out" 2>"$client/down.err"
grep -F "Connection refused" "$client/down.err"
if grep -Fq "Host key verification failed" "$client/down.err"; then
  echo "Diagnostic incohérent pour serveur arrêté" >&2; exit 1
fi
echo "PASS 7 - indisponibilité distincte du refus de clé"
echo "7/7 contrôles réussis, aucune connexion extérieure ni compte réel."
