#!/usr/bin/env bash
# One legitimate quotes-node delivery; no scenario dispatch or measurements.

# A trusted integration driver may source these two stages to inspect live,
# authorized outputs before M1 retires them. Sourcing alone performs no work.
delivery_initialize() {
  set -Eeuo pipefail
  root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../implementation" && pwd -P)
  engine_root="$root/../src"
  if [[ "${1:-}" == preflight || "${1:-}" == setup ]]; then
    local operation=$1
    shift
    if [[ $operation == setup && $# != 0 ]]; then echo "Usage: bash bin/deliver setup" >&2; exit 2; fi
    local tools_only=0 consumer='' lexical physical
    while (( $# )); do
      case "$1" in
        --tools-only) [[ $tools_only == 0 ]] || { echo 'Duplicate --tools-only' >&2; exit 2; }
          tools_only=1; shift ;;
        --consumer)
          [[ $# -ge 2 && -z "$consumer" && -n "$2" && "$2" != -* ]] || { echo 'Expected one consumer path' >&2; exit 2; }
          consumer=$(realpath -e -- "$2") || exit 2
          [[ "$(realpath -ms -- "$2")" == "$consumer" ]] || { echo 'Symlinked consumer root' >&2; exit 2; }
          shift 2 ;;
        *) echo 'Usage: bash bin/deliver preflight [--tools-only] [--consumer PATH]' >&2; exit 2 ;;
      esac
    done
    lexical=$(realpath -ms -- "${BASH_SOURCE[0]}")
    physical=$(realpath -e -- "${BASH_SOURCE[0]}")
    [[ "$lexical" == "$physical" && "$physical" == "$(dirname -- "$root")/src/run-delivery.sh" ]] ||
      { echo 'Expected canonical product paths' >&2; exit 2; }
    [[ -f "$engine_root/preflight.mjs" && ! -L "$engine_root/preflight.mjs" ]] || { echo "Missing or linked preflight entry" >&2; exit 1; }
    unset NODE_OPTIONS NODE_PATH NODE_COMPILE_CACHE
    if [[ $operation == setup ]]; then
      [[ -f "$engine_root/setup.mjs" && ! -L "$engine_root/setup.mjs" ]] || { echo "Missing or linked setup entry" >&2; exit 1; }
      exec node "$engine_root/preflight.mjs" setup
    fi
    exec node "$engine_root/preflight.mjs" "$tools_only" "$consumer"
  fi
  if [[ "${1:-}" == init ]]; then
    shift
    exec node "$engine_root/consumer.mjs" init "$root/.." "$@"
  fi
  if [[ "${1:-}" == quality ]]; then
    shift
    exec node "$engine_root/quality-gate.mjs" "$root/.." "$@"
  fi
  consumer_root=''; evidence_mode=development; admission_backend=kyverno
  local admission_seen=0 evidence_mode_seen=''
  original_args=("$@")
  if [[ "${1:-}" == local || "${1:-}" == check ]]; then
    requested_phase=$1; shift
    while (( $# )); do
      case "$1" in
        --consumer)
          [[ $# -ge 2 && -z "$consumer_root" ]] || { echo 'Expected one consumer path' >&2; exit 2; }
          consumer_root=$(realpath -e -- "$2")
          [[ "$(realpath -m -s -- "$2")" == "$consumer_root" ]] || { echo 'Symlinked consumer root' >&2; exit 2; }
          shift 2 ;;
        --admission-backend)
          [[ $# -ge 2 && "$admission_seen" == 0 && "$requested_phase" == local ]] || { echo 'Invalid admission backend option' >&2; exit 2; }
          admission_backend=$2; admission_seen=1; shift 2 ;;
        --evidence-mode)
          [[ $# -ge 2 && -z "${evidence_mode_seen:-}" && "$requested_phase" == local ]] || { echo 'Invalid evidence mode option' >&2; exit 2; }
          evidence_mode=$2; evidence_mode_seen=1; shift 2 ;;
        *) echo 'Use --help for supported invocation.' >&2; exit 2 ;;
      esac
    done
    [[ "$evidence_mode" == development || "$evidence_mode" == candidate ]] || { echo 'Evidence mode must be development or candidate' >&2; exit 2; }
    case "$admission_backend" in
      kyverno) ;;
      experimental-envelope)
        [[ "$evidence_mode" == development ]] || { echo 'Experimental admission requires a local development delivery.' >&2; exit 2; } ;;
      *) echo 'Unknown admission backend.' >&2; exit 2 ;;
    esac
    if [[ "$requested_phase" == check ]]; then
      [[ -n "$consumer_root" ]] || { echo 'check requires --consumer PATH' >&2; exit 2; }
      node "$engine_root/consumer.mjs" capture "$root/.." "$consumer_root"
      exec bash "$engine_root/check-environment.sh" --delivery
    fi
    set -- local
  fi
  cd "$root"
  if [[ "${1:-}" == --help ]]; then
    printf 'Usage: bash bin/deliver local [--consumer PATH] [--evidence-mode development|candidate] [--admission-backend kyverno|experimental-envelope]\ncleanup ABSOLUTE_DELIVERY_DIRECTORY\ninit DEST [--profile PROFILE] --repository HTTPS_URL --engine-commit FULL_SHA\ncheck --consumer PATH\nsetup (install locked local schema dependencies into a fresh engine)\npreflight [--tools-only] [--consumer PATH] (read-only prerequisites, --tools-only skips daemon and local validators)\nquality --consumer PATH [--output FRESH_DIRECTORY] | quality --verify DIRECTORY\nLocal delivery only. Development is the default: no archive, owned outputs retire after checks. Candidate retains originals for explicit finalization. Fresh state required; resume is unsupported.\n'
    exit 0
  fi
  [[ $# == 1 && "$1" == local || $# == 2 && "$1" == cleanup ]] || { echo 'Use --help for supported invocation.' >&2; exit 2; }
  mode=local; phase=$1; execution_profile=delivery-v1
  [[ -z "$consumer_root" ]] || execution_profile=consumer-v1
  source "$root/versions.env"
  for module in context admission local-environment delivery attestations workload local-delivery; do
    source "$engine_root/lib/$module.sh"
  done
  context_init
  if [[ "$phase" == local ]]; then
    [[ -z "${GP_STATE_DIR:-}" ]] || { echo 'Delivery resume is unsupported; GP_STATE_DIR cannot select prior state.' >&2; exit 1; }
    [[ -z "${DELIVERY_CACHE_FROM:-}" && -z "${GP_REUSE_VULNERABILITY_DB:-}" ]] || fail 'Measurement/manual cache controls are not delivery configuration.'
    [[ "${GP_NODE_IMAGE:-$SERVICE_NODE_IMAGE}" == "$SERVICE_NODE_IMAGE" ]] || fail 'This profile uses the pinned quotes-node base.'
    if [[ "${GP_RUN_SUPERVISOR_PID:-}" != "$PPID" ]]; then
      [[ -z "${GP_VULNERABILITY_SNAPSHOT_ROOT:-}" ]] || { echo 'Lifecycle runs own their snapshot storage; GP_VULNERABILITY_SNAPSHOT_ROOT is incompatible. An immutable GP_VULNERABILITY_DB input remains supported.' >&2; exit 2; }
      [[ "$(realpath -m -- "$root/.tmp/runs")" == "$root/.tmp/runs" ]] || { echo 'Symlinked lifecycle parent' >&2; exit 1; }
      mkdir -p -- "$root/.tmp/runs"
      exec python3 "$engine_root/evidence-lifecycle.py" supervise --parent "$root/.tmp/runs" --kind delivery --mode "$evidence_mode" -- bash "$engine_root/run-delivery.sh" "${original_args[@]}"
    fi
  elif [[ -f "$2/evidence-lifecycle.json" || -L "$2/evidence-lifecycle.json" ]]; then
    if [[ "${GP_RUN_SUPERVISOR_PID:-}" != "$PPID" || "${GP_RUN_RECOVERY:-}" != 1 ]]; then
      exec python3 "$engine_root/evidence-lifecycle.py" recover "$2" -- bash "$engine_root/run-delivery.sh" cleanup "$2"
    fi
  fi
  build_context=services/quotes-node
  if [[ -n "$consumer_root" ]]; then service_root="$consumer_root/service"; build_context="$service_root"; fi
  if [[ "$phase" == cleanup ]]; then
    load_delivery_state "$2"
    cleanup_code=0
    environment_cleanup || cleanup_code=$?
    environment_capacity after-cleanup || { [[ "$cleanup_code" != 0 ]] || cleanup_code=1; }
    # An abrupt interruption may precede the EXIT report. Retain it as failure,
    # never resume the unfinished stages or replace an existing result/package.
    if [[ ! -f "$state_dir/result.json" ]]; then delivery_result 1 "$cleanup_code"; fi
    if [[ "${evidence_mode:-legacy}" == legacy ]]; then
      delivery_package || { [[ "$cleanup_code" != 0 ]] || cleanup_code=1; }
    else
      original_functional=$(jq -er .exitStatus "$state_dir/result.json")
      if [[ -f "$state_dir/finalization.json" && ! -L "$state_dir/finalization.json" ]]; then
        original_functional=$(jq -er '.functionalExitStatus // .exitStatus' "$state_dir/finalization.json")
      fi
      delivery_finalize "$original_functional" "$cleanup_code" 0
      [[ "$original_functional" == 0 ]] || exit "$original_functional"
    fi
    exit "$cleanup_code"
  fi
  [[ -z "${GP_STATE_DIR:-}" ]] || fail 'Delivery resume is unsupported; GP_STATE_DIR cannot select prior state.'
  [[ -z "${DELIVERY_CACHE_FROM:-}" && -z "${GP_REUSE_VULNERABILITY_DB:-}" ]] || fail 'Measurement/manual cache controls are not delivery configuration.'
  [[ "${GP_NODE_IMAGE:-$SERVICE_NODE_IMAGE}" == "$SERVICE_NODE_IMAGE" ]] || fail 'This profile uses the pinned quotes-node base.'
  state_dir="$GP_RUN_STATE"; private="$GP_RUN_PRIVATE"; delivery_initialized=0
  exec 3>&1 4>&2
  log_pid=
  on_exit() {
    local functional_code=$? code cleanup_code=0 retention_code=0
    code=$functional_code
    trap - EXIT
    trap '' INT TERM
    if [[ "$delivery_initialized" == 0 ]]; then
      # No protected operation can run before state initialization returns.
      # A failed local write does not create Docker or external resources.
      [[ "$code" != 0 ]] || code=1
      touch "$state_dir/.resources-retired" || cleanup_code=1
      delivery_finalize "$code" "$cleanup_code" 0 || true
      printf 'Delivery initialization failed (exit %s); no infrastructure was attempted.\n' "$code" >&2
      exit "$code"
    fi
    # These routines explicitly propagate every failure; protected stages above
    # are never called from a conditional that suppresses Bash errexit.
    environment_cleanup || cleanup_code=$?
    environment_capacity after-cleanup || { [[ "$cleanup_code" != 0 ]] || cleanup_code=1; }
    [[ "$code" != 0 || "$cleanup_code" == 0 ]] || code=$cleanup_code
    delivery_result "$code" "$cleanup_code" || { retention_code=1; [[ "$code" != 0 ]] || code=1; }
    # Close and reap tee before hashing run.log; packaging cannot mutate its input.
    exec 1>&3 2>&4
    [[ -z "$log_pid" ]] || wait "$log_pid" || { retention_code=1; [[ "$code" != 0 ]] || code=1; }
    delivery_finalize "$functional_code" "$cleanup_code" "$retention_code" || { [[ "$code" != 0 ]] || code=1; }
    printf 'Delivery exit %s. Functional exit %s; cleanup %s. Mode: %s.\n' "$code" "$functional_code" "$cleanup_code" "$evidence_mode"
    [[ "$evidence_mode" != candidate && "$cleanup_code" == 0 ]] || printf 'Retained originals/recovery: %s\n' "$state_dir"
    exit "$code"
  }
  trap on_exit EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM
  create_delivery_state
  delivery_initialized=1
  exec > >(tee "$state_dir/run.log") 2>&1
  log_pid=$!
}

delivery_run_through_evidence() {
  delivery_initialize "$@"
  # Direct stage calls preserve fail-stop behavior within all shared operations.
  delivery_step source capture_delivery_source
  delivery_step environment environment_check
  delivery_step unitTests delivery_service_tests
  delivery_step workflowPolicy delivery_workflow_policy
  delivery_step versions delivery_versions
  delivery_step environmentCreate environment_create
  delivery_build_through_evidence initial
}

delivery_run_through_authorization() {
  delivery_run_through_evidence "$@"
  delivery_step authorization attestations_authorize_results
}

delivery_build_through_evidence() {
  delivery_step buildSource delivery_source_recheck
  delivery_step build delivery_build "$build_context" '' '' '' "$execution_profile"
  load_delivery_context
  delivery_step storageAfterBuild environment_capacity after-build
  if [[ "$1" == initial ]]; then delivery_step namespaces environment_namespaces; fi
  delivery_step manifest delivery_render_manifests tfm-golden
  delivery_step manifestPolicy delivery_check_manifest
  delivery_step vulnerabilityPolicy delivery_analyze
  delivery_step sourceRecheck delivery_source_recheck
  delivery_step evidence attestations_verify_delivery
}

# Only the trusted development driver can request a second captured source.
# One supervisor owns the cluster, key, private DB and both independent receipts.
delivery_prepare_replacement() (
  trap - EXIT
  local parent="$state_dir" original_digest="$digest"
  [[ "$admission_backend" == experimental-envelope && "$evidence_mode" == development &&
     "$consumer_profile" == node-http-consumer/v1 && "$parent" == "$GP_RUN_STATE" ]] ||
    fail 'A live experimental Node delivery is required.'
  local initial_state
  initial_state=$(node "$engine_root/envelope-publication.mjs" --replacement-input "$parent")
  delivery_source_recheck - <<< "$initial_state"
  environment_capacity before-replacement
  consumer_root=$(realpath -e -- "$1")
  [[ "$consumer_root" == "$1" ]] || fail 'Ambiguous replacement source.'
  service_root="$consumer_root/service"
  build_context="$service_root"
  state_dir="$parent/replacement"
  mkdir -m 700 -- "$state_dir"
  jq '{profile,mode,private,cluster,registry,builder,ownedContainers,imageRepository,registryNetwork,vulnerabilityDatabase}' \
    <<< "$initial_state" > "$state_dir/state.json"
  cp "$parent/database-identity.json" "$state_dir/database-identity.json"
  node "$contract" delivery-init "$state_dir"
  id="$id-replacement"
  delivery_step source capture_delivery_source
  delivery_step unitTests delivery_service_tests
  delivery_step workflowPolicy delivery_workflow_policy
  delivery_step versions delivery_versions
  delivery_build_through_evidence replacement
  [[ "$digest" != "$original_digest" ]] || fail 'Replacement digest must differ.'
  python3 "$engine_root/vulnerability-database.py" check "$(get vulnerabilityDatabase)" "$parent/database-identity.json"
  delivery_step authorization attestations_authorize_results
)

delivery_run_workload() {
  delivery_step admission environment_admission "$@"
  delivery_step deploy workload_deploy "$state_dir/admission.log"
  delivery_step rollout workload_rollout tfm-golden
  delivery_step deployedDigest workload_image tfm-golden
  delivery_step http workload_http tfm-golden
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  delivery_run_through_authorization "$@"
  delivery_run_workload
fi
