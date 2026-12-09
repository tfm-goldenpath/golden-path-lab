#!/usr/bin/env bash
# Coordinate the ephemeral lab; modules define functions without starting work.
set -Eeuo pipefail
entry_file=$(realpath -e -- "${BASH_SOURCE[0]}")
root=$(cd -- "$(dirname -- "$entry_file")/.." && pwd -P)
cd "$root"
mode=${1:-local}; phase=${2:-run}
[[ "$mode" == local || "$mode" == github ]] || { echo 'Mode: local or github' >&2; exit 2; }
case "$phase" in run|prepare|finish|reference|cleanup|vulnerabilities|manual) ;; *) echo 'Invalid phase' >&2; exit 2 ;; esac
# Direct campaign and hosted calls retain their historical multi-phase protocol.
# Make's interactive local run/reference use a fresh supervised development tree.
lab_dev=0
if [[ $mode == local && ( $phase == run || $phase == reference ) && $# -le 2 && ${LAB_RETENTION:-development} != campaign ]]; then
  set -- "$mode" "$phase" --evidence-mode development
fi
case "${3:-}" in
  --evidence-mode)
    [[ $# == 4 && $4 == development && $mode == local && ( $phase == run || $phase == reference ) ]] || { echo 'Development mode requires a local run or reference.' >&2; exit 2; }
    parent="$root/.tmp/runs"
    [[ $(realpath -ms -- "$parent") == "$(realpath -m -- "$parent")" ]] || exit 2
    mkdir -p -- "$parent"
    exec python3 "$root/../src/evidence-lifecycle.py" supervise --parent "$parent" --kind lab --mode development -- bash "$entry_file" "$mode" "$phase" --supervised
    ;;
  --recover)
    [[ $# == 4 && $mode == local && $phase == cleanup ]] || exit 2
    [[ $4 == "$root"/.tmp/runs/run-*/evidence/raw/run-* || $4 == "$root"/.tmp/runs/lab-*/evidence/raw/lab-* ]] || exit 2
    exec python3 "$root/../src/evidence-lifecycle.py" recover "$4" -- bash "$entry_file" local cleanup --supervised
    ;;
  --supervised)
    [[ $mode == local && ( $phase == run || $phase == reference || $phase == cleanup ) ]] || exit 2
    lab_dev=1 ;;
  '') ;;
  *) [[ $phase == manual ]] || { echo 'Invalid lab arguments.' >&2; exit 2; } ;;
esac
source versions.env
for module in context lab delivery attestations workload; do
  source "$root/scripts/lib/$module.sh"
done
for scenario in l01 f13 f07 f08 sbom provenance results l05 runtime f11 vulnerabilities; do
  source "$root/tests/scenarios/$scenario.sh"
done
context_init
[[ "$phase" != vulnerabilities || "$mode" == local ]] || fail 'Vulnerability fixtures are local-only.'

if [[ $lab_dev == 1 ]]; then
  source "$engine_root/lib/local-delivery.sh"
  state_dir=${GP_RUN_STATE:?}; private=${GP_RUN_PRIVATE:?}
  id=$(basename -- "$state_dir")
  [[ $id =~ ^(run|lab)-[0-9a-f]{32}$ && "$GP_RUN_ROOT" == "$root/.tmp/runs/$id" && $state_dir == "$GP_RUN_ROOT/evidence/raw/$id" ]] || exit 2
  [[ $PPID == "${GP_RUN_SUPERVISOR_PID:?}" && $private == "$GP_RUN_ROOT/private/private-${id#*-}" ]] || exit 2
  python3 "$engine_root/evidence-lifecycle.py" inspect "$state_dir" >/dev/null
  cluster="tfm-demo-$id"; registry="tfm-zot-$id"; builder="tfm-build-$id"
  run_root=$GP_RUN_ROOT
  export DOCKER_CONFIG="$private/docker"
  export GP_VULNERABILITY_SNAPSHOT_ROOT="$GP_RUN_ROOT/data"
  export TRIVY_CACHE_DIR="$GP_RUN_ROOT/data/cache"
  lab_create() { environment_capacity before-infrastructure; environment_create; }
fi

on_exit() {
  local code=$?
  trap - EXIT
  if [[ $lab_dev == 1 ]]; then
    local cleanup_code=0 log_code=0
    if [[ $phase == cleanup ]]; then
      code=$(jq -er '.functionalExitStatus | select(type=="number")' "$state_dir/finalization.json" 2>/dev/null) || code=1
    fi
    environment_cleanup || cleanup_code=$?
    if [[ -n ${lab_tee_pid:-} ]]; then
      exec 1>&3 2>&4
      wait "$lab_tee_pid" || log_code=$?
    fi
    jq -n --argjson functional "$code" --argjson cleanup "$cleanup_code" --argjson retention "$log_code" \
      '{functionalExitStatus:$functional,cleanupStatus:$cleanup,retentionStatus:$retention}' > "$state_dir/finalization.json" || log_code=1
    printf 'Lab exit=%s cleanup=%s collection=%s\n' "$code" "$cleanup_code" "$log_code"
    (( code != 0 )) || code=$((cleanup_code || log_code))
    exit "$code"
  fi
  if [[ "$phase" == manual && -n "${manual_owner:-}" ]]; then state_dir=$manual_owner; fi
  if [[ "$preserve" != 1 ]]; then
    if ! cleanup; then [[ "$code" != 0 ]] || code=1; fi
    if [[ "$phase" == manual && -n "${manual_owner:-}" ]]; then
      if ! manual_task_cleanup_check; then [[ "$code" != 0 ]] || code=1; fi
    fi
  elif [[ "$phase" == manual && -n "$port_pid" ]]; then
    kill "$port_pid" 2>/dev/null || true
    wait "$port_pid" 2>/dev/null || true
  fi
  if [[ "$code" != 0 ]]; then printf '\nDelivery stopped. Evidence: %s\n' "$state_dir" >&2; fi
  exit "$code"
}

if [[ "$phase" == manual ]]; then
  [[ "$mode" == local ]] || fail 'Manual tasks require lane A.'
  source "$root/tests/scenarios/manual-tasks.sh"
  trap on_exit EXIT
  manual_task_dispatch "${@:3}"
  exit 0
fi

if [[ $lab_dev == 1 ]]; then
  [[ -f "$state_dir/evidence-lifecycle.json" && -d "$private" ]] || exit 2
  if [[ $phase != cleanup ]]; then
    jq -n --arg mode "$mode" --arg private "$private" --arg cluster "$cluster" --arg registry "$registry" --arg builder "$builder" \
      '{mode:$mode,private:$private,cluster:$cluster,registry:$registry,builder:$builder,ownedContainers:{}}' > "$state_dir/state.json"
    mkdir -p "$DOCKER_CONFIG" "$GP_RUN_ROOT/data"
  fi
  trap on_exit EXIT
  trap 'exit 143' TERM
  trap 'exit 130' INT
fi
if [[ "$phase" == cleanup ]]; then
  [[ $lab_dev == 0 ]] || exit 0
  load_state; cleanup; exit 0
fi
lab_check_environment
trap on_exit EXIT
if [[ "$phase" == finish ]]; then
  load_state
  exec > >(tee -a "$state_dir/run.log") 2>&1
else
  [[ "$phase" != prepare || "$mode" == github ]] || fail 'prepare is reserved for the GitHub workflow.'
  if [[ $lab_dev == 1 ]]; then exec 3>&1 4>&2; else create_state; fi
  exec > >(tee -a "$state_dir/run.log") 2>&1
  lab_tee_pid=$!
  delivery_preflight
  capture_source_context
  if [[ "$phase" != vulnerabilities ]]; then scenario_l05_prepare; fi
  lab_create
  delivery_build
  lab_prepare_namespaces
  delivery_render_manifests
fi
load_delivery_context

if [[ "$phase" == vulnerabilities ]]; then
  scenario_vulnerabilities
  exit 0
fi

if [[ "$phase" != finish ]]; then
  workload_reference
  if [[ "$phase" == reference ]]; then
    jq -n --arg image "$image" '{status:"PASS",scope:"reference-only",image:$image}' > "$state_dir/result.json"
    exit 0
  fi
  delivery_check_manifest
  scenario_f11_early
  scenario_runtime_prepare
  delivery_analyze
  scenario_l01_prepare_update
  if [[ "$phase" == prepare ]]; then
    printf 'image=%s\ndigest=%s\n' "$image_repo" "$digest" >> "$GITHUB_OUTPUT"
    preserve=1
    record 'Image prepared; the workflow will issue native GitHub provenance'
    exit 0
  fi
fi

attestations_verify_delivery
scenario_f13_prepare
lab_install_admission
scenario_f13_admission
record 'Authorize results and check L01 against the same digest'
attestations_authorize_results
if [[ "$mode" == local ]]; then
  scenario_f07_admission
else
  scenario_f07_pending
fi
scenario_runtime_create
scenario_l01_accept
if [[ "$mode" == local ]]; then
  scenario_f07_complete
fi
scenario_l06
scenario_l01_update
scenario_l05
jq -n --arg image "$image" --arg mode "$mode" --arg repo "$repository" --arg commit "$commit" \
  --slurpfile f11 "$state_dir/F11-completed.json" \
  --slurpfile f12 "$state_dir/F12-completed.json" \
  --slurpfile l06 "$state_dir/L06-result.json" \
  --slurpfile f07 "$state_dir/F07-completed.json" \
  --slurpfile f05 "$state_dir/F05-completed.json" \
  --slurpfile f06 "$state_dir/F06-completed.json" \
  --slurpfile f09 "$state_dir/F09-completed.json" \
  --slurpfile f13 "$state_dir/F13-completed.json" \
  --slurpfile f14 "$state_dir/F14-completed.json" \
  --slurpfile f10 "$state_dir/F10-completed.json" \
  --slurpfile l05 "$state_dir/L05-result.json" \
  --slurpfile l03 "$state_dir/L03-result.json" \
  --slurpfile f08 "$state_dir/F08-completed.json" \
  --slurpfile ci "$state_dir/F07-CI-completed.json" \
  --slurpfile l04 "$state_dir/L04-result.json" \
  --slurpfile update "$state_dir/L01-image-update.json" \
  '{status:"PASS",mode:$mode,evidenceFormat:"sigstore-bundle-v0.3",image:$image,source:{repository:$repo,commit:$commit},reference:"healthy",L01:"accepted-and-healthy",F13Preissuance:"denied-by-require-results",F13:$f13[0],F14:$f14[0],F07:$f07[0],F07CI:$ci[0],F08:$f08[0],F05:$f05[0],F06:$f06[0],L03:$l03[0],F09:$f09[0],F10:$f10[0],L05:$l05[0],L04:$l04[0],F11:$f11[0],F12:$f12[0],L06:$l06[0],legitimateUpdate:$update[0],measurement:"functional-integration-only"}' > "$state_dir/result.json"
record "PASS: L01 accepted; F13 and F11 rejected; F07 status recorded for the selected lane. Evidence: $state_dir"
