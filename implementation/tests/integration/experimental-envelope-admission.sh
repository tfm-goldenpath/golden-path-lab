#!/usr/bin/env bash
# One experimental admission run; the caller schedules profiles sequentially.
set -Eeuo pipefail
umask 077
probe_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
if [[ $# == 2 && $1 == --profile ]]; then
  exec python3 "$probe_dir/experimental-envelope-profile.py" "$2"
fi
# This internal invocation is the direct child of the M1 supervisor.
[[ $# == 3 && $1 == --delivery-child && ${GP_RUN_SUPERVISOR_PID:-} == "$PPID" &&
   ${GP_RUN_MODE:-} == development && ${GP_RUN_RECOVERY:-} == 0 ]] || {
  echo 'Usage: experimental-envelope-admission.sh --profile fixed|node|java|pair|f13' >&2
  exit 2
}
probe_profile=$2
probe_workspace=$3
[[ $probe_workspace == /tmp/gp-envelope-profile.* && $probe_workspace == "$(realpath -e -- "$probe_workspace")" &&
   $(dirname -- "$probe_workspace") == /tmp && $(stat -c '%u:%a' -- "$probe_workspace") == "$UID:700" ]] || exit 2
printf '%s\n' "$(basename -- "$GP_RUN_ROOT")" > "$probe_workspace/run-id"
case "$probe_profile" in
  fixed) consumer_args=() ;;
  node|java|pair|f13) consumer_args=(--consumer "$probe_workspace/consumer") ;;
  *) exit 2 ;;
esac
# Consume the established producer observer without reading or retaining its artifacts.
gp_observe() {
  printf 'Producer checkpoint %s %s\n' "$1" "$2"
}
source "$probe_dir/../../../src/run-delivery.sh"
args=(local --admission-backend experimental-envelope --evidence-mode development "${consumer_args[@]}")
if [[ "$probe_profile" == f13 ]]; then
  delivery_run_through_evidence "${args[@]}"
  touch -- "$probe_workspace/matrix-started"
  source "$probe_dir/experimental-envelope-f13.sh"
  experimental_f13_run
  exit 0
fi
delivery_run_through_authorization "${args[@]}"
if [[ "$probe_profile" == pair ]]; then
  delivery_prepare_replacement "$probe_workspace/replacement"
  delivery_run_workload replacement
  touch -- "$probe_workspace/matrix-started"
  jq -cen --slurpfile catalog "$state_dir/envelope-catalog.json" --slurpfile published "$state_dir/envelope-publication.json" '
    $catalog[0].images as $images |
    select([$images[].image] == [$published[0].image, $published[0].replacement.image]) |
    select(all($images[]; (.evidence | length) == 4)) |
    {schema:"experimental-envelope-pair/v1",initial:($images[0].image|split("@")[1]),replacement:($images[1].image|split("@")[1])}'
  python3 "$probe_dir/experimental-envelope-matrix.py" initial --profile node
  workload_http tfm-golden
  source "$probe_dir/../scenarios/l01.sh"
  # I2 can exit from inside a probe. Keep M1 retirement in the parent even then.
  verify_replacement() (
    local port_pid=''
    trap 'code=$?; trap - EXIT; if [[ -n "$port_pid" ]]; then kill "$port_pid" 2>/dev/null || true; wait "$port_pid" 2>/dev/null || true; fi; exit "$code"' EXIT
    local state_dir="$state_dir/replacement" consumer_root="$probe_workspace/replacement"
    local service_root="$consumer_root/service" image_repo digest image repository commit
    load_delivery_context
    delivery_source_recheck
    scenario_l01_apply_and_probe
    python3 "$probe_dir/experimental-envelope-matrix.py" replacement --profile node
    workload_http tfm-golden
    cmp "$GP_RUN_STATE/consumer-response.json" "$state_dir/consumer-response.json"
    jq -cn '{schema:"experimental-envelope-admission-case/v1",case:"l01-http-both",observed:"ACCEPT",
             control:"consumer-commit-and-response",matched:true}'
  )
  verify_replacement
  exit 0
fi
delivery_run_workload
touch -- "$probe_workspace/matrix-started"
python3 "$probe_dir/experimental-envelope-matrix.py" observe --profile "$probe_profile"
