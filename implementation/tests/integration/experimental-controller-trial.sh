#!/usr/bin/env bash
# Installation/retirement compatibility drill before any image authorization.
set -Eeuo pipefail
umask 077
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
repo=$(cd -- "$here/../../.." && pwd -P)
case "${1:-}" in
  '') [[ $# == 0 ]] || exit 2 ;;
  --retirement-drill) [[ $# == 1 ]] || exit 2 ;;
  *) echo 'Usage: experimental-controller-trial.sh [--retirement-drill]' >&2; exit 2 ;;
esac
if [[ "${GP_RUN_SUPERVISOR_PID:-}" != "$PPID" ]]; then
  parent="$repo/implementation/.tmp/runs"
  [[ "$(realpath -m "$parent")" == "$parent" ]]
  mkdir -p "$parent"
  if [[ "${1:-}" == --retirement-drill ]]; then
    exec python3 "$here/experimental-envelope-retirement.py"
  fi
  exec python3 "$repo/src/evidence-lifecycle.py" supervise --kind delivery --mode development --parent "$parent" -- bash "$here/experimental-controller-trial.sh"
fi
drill=${1:-}
source "$repo/src/run-delivery.sh"
delivery_initialize local --admission-backend experimental-envelope
# The installation-only trial has no workload, product scanner or build. Check
# the tools it actually uses and retain M1 capacity and resource ownership.
for tool in helm kind kubectl docker cosign jq; do need "$tool"; done
[[ -z "$(docker ps -q --filter label=io.x-k8s.kind.cluster)" ]] || fail 'Another kind laboratory is active.'
environment_capacity before-infrastructure
environment_create
environment_namespaces
python3 "$engine_root/envelope-controller.py" install "$state_dir" | tee "$state_dir/envelope-controller-installed.json"
if [[ "$drill" == --retirement-drill ]]; then
  # The fresh shell's EXIT trap must preserve live resource receipts when its
  # Docker connection disappears, even after the original signal stops work.
  [[ ! -e "$private/absent-docker.sock" ]]
  printf 'Controller retirement drill armed %s\n' "$id"
  unset DOCKER_CONTEXT
  export DOCKER_HOST="unix://$private/absent-docker.sock"
  kill -TERM "$$"
  exit 1
fi
python3 "$engine_root/envelope-controller.py" remove "$state_dir"
