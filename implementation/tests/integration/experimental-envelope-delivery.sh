#!/usr/bin/env bash
# Run the official tester against the outputs of an ordinary real local delivery.
# The shared preparation and workload stages own all checks and retirement.
set -Eeuo pipefail
umask 077
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
repo=$(cd -- "$here/../../.." && pwd -P)
original=("$@")
[[ $# == 2 || $# == 4 ]] && [[ $1 == --tester && $2 == /* ]] || {
  echo 'Usage: experimental-envelope-delivery.sh --tester ABSOLUTE_TESTER [--consumer ABSOLUTE_CONSUMER]' >&2
  exit 2
}
tester=$(realpath -e -- "$2")
[[ "$tester" == "$2" && -f "$tester" && -x "$tester" ]] || { echo 'A canonical executable tester is required.' >&2; exit 2; }
# The acquisition helper authenticates the official publisher. Recheck the
# known executable digest before provisioning a registry or cluster.
printf '%s  %s\n' bf9cd8d21dd17c2c1e890ee540ae19d36021d8d805db9c7754b391c405a41437 "$tester" | sha256sum --check --status
shift 2
if (( $# )); then
  [[ $1 == --consumer && $2 == /* ]] || { echo 'Expected --consumer ABSOLUTE_CONSUMER.' >&2; exit 2; }
fi
if [[ "${GP_RUN_SUPERVISOR_PID:-}" != "$PPID" ]]; then
  parent="$repo/implementation/.tmp/runs"
  [[ "$(realpath -m -- "$parent")" == "$parent" ]] || { echo 'Symlinked lifecycle parent.' >&2; exit 1; }
  mkdir -p -- "$parent"
  exec python3 "$repo/src/evidence-lifecycle.py" supervise --parent "$parent" --kind delivery --mode development \
    -- bash "$here/experimental-envelope-delivery.sh" "${original[@]}"
fi
[[ "$GP_RUN_MODE" == development ]] || exit 2
source "$repo/src/run-delivery.sh"
delivery_run_through_authorization local --evidence-mode development "$@"
# Only successful, freshly issued product results can reach this point.
publication=$(node "$repo/src/envelope-publication.mjs" "$GP_RUN_STATE" tfm-golden "$cluster")
catalog=$(jq -er .catalog <<< "$publication")
catalog_sha256=$(jq -er .catalogSha256 <<< "$publication")
image_ref=$(jq -er .image <<< "$publication")
mkdir -m 700 "$private/prepared-selection"
python3 "$here/experimental-envelope-crypto.py" --fixture prepared --tester "$tester" \
  --scratch-parent "$private/prepared-selection" --catalog "$catalog" --catalog-sha256 "$catalog_sha256" --image "$image_ref"
# The official tester is a CLI result. Finish the normal delivery under its
# existing controller so only native admission is attributed to that backend.
delivery_run_workload
