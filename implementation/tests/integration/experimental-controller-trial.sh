#!/usr/bin/env bash
# Installation/retirement compatibility drill before any image authorization.
set -Eeuo pipefail
umask 077
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
repo=$(cd -- "$here/../../.." && pwd -P)
[[ $# == 0 ]] || { echo 'Usage: experimental-controller-trial.sh' >&2; exit 2; }
if [[ "${GP_RUN_SUPERVISOR_PID:-}" != "$PPID" ]]; then
  parent="$repo/implementation/.tmp/runs"
  [[ "$(realpath -m "$parent")" == "$parent" ]]
  mkdir -p "$parent"
  exec python3 "$repo/src/evidence-lifecycle.py" supervise --kind delivery --mode development --parent "$parent" -- bash "$here/experimental-controller-trial.sh"
fi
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
python3 "$engine_root/envelope-controller.py" remove "$state_dir"
