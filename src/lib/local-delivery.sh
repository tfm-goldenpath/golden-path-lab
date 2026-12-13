#!/usr/bin/env bash
# P03 local environment adapter. Uses the explicit local environment primitives.
# Function definitions only; the coordinator owns the EXIT trap.

environment_check() {
  local active
  local_check_environment
  bash "${engine_root:-$root/../src}/check-environment.sh" --delivery
  environment_capacity before-infrastructure
  active=$(docker ps -q --filter label=io.x-k8s.kind.cluster)
  [[ -z "$active" ]] || fail 'Another kind laboratory is active on this Docker endpoint; preserve it and resolve ownership before starting.'
}

environment_capacity() {
  local checkpoint=$1 docker_root
  [[ ! -f "$state_dir/.evidence-packaged" || "$checkpoint" != after-cleanup ]] || return 0
  if [[ "$checkpoint" == after-cleanup && -f "$state_dir/evidence-lifecycle.json" && ! -L "$state_dir/evidence-lifecycle.json" && ! -e "$state_dir/java-test-container.id" ]] &&
     jq -e '.infrastructureAttempted != "true" and (.ownedContainers|type=="object" and length==0) and ((.ownedVolumes // {})|length==0)' "$state_dir/state.json" >/dev/null; then
    python3 "$engine_root/evidence-lifecycle.py" inspect "$state_dir" >/dev/null || return
    return 0
  fi
  docker_root=$(docker info --format '{{.DockerRootDir}}') || return
  { nproc || return; free -h || return; df -h "$root" /tmp "$docker_root" || return; df -i "$root" /tmp "$docker_root" || return; docker system df || return; } > "$state_dir/storage-$checkpoint.log"
  # Cold-start planning allowance, not a universal guarantee. Evidence needs a
  # separate 512 MiB allowance in addition to the 3 GiB reserve.
  python3 - "$root" "$docker_root" "$checkpoint" "${GP_VULNERABILITY_SNAPSHOT_ROOT:-$root/.tmp}" "${TRIVY_CACHE_DIR:-$root/.tmp}" "${consumer_profile:-}" <<'PY'
import shutil, sys
from pathlib import Path
growth_by_device = {}
for path, growth in ((sys.argv[1], 0.5), (sys.argv[2], (7 if sys.argv[6]=='java-http-consumer/v1' else 5) if sys.argv[3]=='before-infrastructure' else 0),
                     (sys.argv[4], (4 if sys.argv[6]=='java-http-consumer/v1' else 2) if sys.argv[3] in ('before-infrastructure','after-build','before-analysis') else 0),
                     (sys.argv[5], (4 if sys.argv[6]=='java-http-consumer/v1' else 2) if sys.argv[3] in ('before-infrastructure','after-build','before-analysis') else 0)):
    path=Path(path)
    while not path.exists(): path=path.parent
    if sys.argv[3] == 'before-replacement' and str(path) == sys.argv[2]:
        growth += 4  # Additional image layers, registry and controller.
    device = path.stat().st_dev
    growth_by_device[device] = growth = growth_by_device.get(device, 0) + growth
    free=shutil.disk_usage(path).free
    if free < (3+growth)*1024**3:
        raise SystemExit('Insufficient capacity at '+str(path)+': preserve 3 GiB plus planned growth; see storage log')
PY
}

# Called immediately after creation by the existing environment operations.
# Record immutable container IDs; cleanup will not rely on similar names.
environment_record_container() {
  local name=$1 container_id mounts
  [[ "$name" == "$registry" || "$name" == "$cluster-control-plane" || "$name" == "buildx_buildkit_${builder}0" ]] || fail 'Unexpected created resource.'
  container_id=$(docker inspect --format '{{.Id}}' "$name")
  [[ "$container_id" =~ ^[a-f0-9]{64}$ ]] || fail 'Invalid owned container identity.'
  jq --arg name "$name" --arg id "$container_id" '.ownedContainers[$name]=$id' "$state_dir/state.json" > "$state_dir/state.next"
  mv "$state_dir/state.next" "$state_dir/state.json"
  # Retain exact volume metadata while it is attached to its creating container.
  mounts=$(docker inspect --format '{{json .Mounts}}' "$container_id")
  local volume metadata
  while IFS= read -r volume; do
    metadata=$(docker volume inspect "$volume")
    jq --arg name "$volume" --argjson metadata "$metadata" '.ownedVolumes[$name]=$metadata[0]' "$state_dir/state.json" > "$state_dir/state.next"
    mv "$state_dir/state.next" "$state_dir/state.json"
  done < <(jq -r '.[] | select(.Type=="volume") | .Name' <<< "$mounts")
}

environment_create() {
  local name existing status=0
  existing=$(docker volume ls -q --filter "name=^buildx_buildkit_${builder}0_state$")
  [[ -z "$existing" ]] || fail 'Builder state already exists.'
  for name in "$registry" "$cluster-control-plane" "buildx_buildkit_${builder}0"; do
    existing=$(docker ps -aq --filter "name=^/$name$")
    [[ -z "$existing" ]] || fail 'Requested resource already exists.'
  done
  put infrastructureAttempted true
  local_create
  docker buildx inspect "$builder" --bootstrap > "$state_dir/builder-bootstrap.log" 2>&1 || status=$?
  existing=$(docker ps -aq --filter "name=^/buildx_buildkit_${builder}0$")
  if [[ -n "$existing" ]]; then
    environment_record_container "buildx_buildkit_${builder}0"
  fi
  return "$status"
}

environment_namespaces() { local_prepare_namespaces tfm-golden; }
environment_admission() {
  if [[ "${execution_profile:-}" == consumer-v1 ]]; then delivery_source_recheck; fi
  if [[ "${admission_backend:-kyverno}" == experimental-envelope ]]; then
    local_install_envelope_admission "$@"
  else
    local_install_admission authorized
  fi
}

# Wrap individual external commands and the kubectl adapters k/actor only.
# Their stdout remains available to the caller. M1 owns the private stderr file.
envelope_checked_step() {
  local operation=$1 status
  shift
  if "$@" 2>"$envelope_stderr"; then
    if [[ "$operation" == authorized-readiness-positive ]]; then
      python3 "$engine_root/envelope-controller.py" diagnose "$operation" 0 "${name:-}" < /dev/null
    fi
    return 0
  else
    status=$?
  fi
  python3 "$engine_root/envelope-controller.py" diagnose "$operation" "$status" "${name:-}" < "$envelope_stderr" || true
  return "$status"
}

# Preparation, installation and opt-in run inside the same owned development
# cluster. The protected namespace remains empty until both enforcers are live.
local_install_envelope_admission() {
  local namespace=tfm-golden catalog hash selected name= native resource envelope_stderr status
  [[ "$mode" == local && "$evidence_mode" == development && "$cluster" == "tfm-$id" ]] || fail 'Experimental admission requires the owned development cluster.'
  local -a options=()
  if [[ "${1:-}" == replacement ]]; then options=(--replacement); fi
  envelope_stderr=$(mktemp "$private/envelope-install-XXXXXXXX.stderr")
  envelope_checked_step prepare-envelopes node "$engine_root/envelope-publication.mjs" "$state_dir" "$namespace" "$cluster" "${options[@]}" > "$state_dir/envelope-publication.json"
  catalog=$(envelope_checked_step read-catalog-receipt jq -er .catalog "$state_dir/envelope-publication.json")
  hash=$(envelope_checked_step read-catalog-hash jq -er .catalogSha256 "$state_dir/envelope-publication.json")
  selected=$(envelope_checked_step read-image-receipt jq -er .image "$state_dir/envelope-publication.json")
  [[ "$catalog" == "$state_dir/envelope-catalog.json" && "$selected" == "$image" ]] || fail 'Delivery image or catalog changed.'
  envelope_checked_step compare-admission-context jq -e --arg ns "$namespace" --arg context "$cluster" '.admission == {namespace:$ns,context:$context}' "$catalog" >/dev/null
  envelope_checked_step render-selected-policy node "$engine_root/envelope-policy.mjs" "$catalog" "$hash" "$selected" > "$state_dir/envelope-cip.json"
  if (( ${#options[@]} )); then
    local second
    second=$(jq -er .replacement.image "$state_dir/envelope-publication.json")
    [[ "$second" != "$image" && "$second" == "$image_repo@$(jq -er .digest "$state_dir/replacement/state.json")" ]] ||
      fail 'Replacement publication mismatch.'
    envelope_checked_step render-selected-policy node "$engine_root/envelope-policy.mjs" "$catalog" "$hash" "$second" > "$state_dir/replacement/envelope-cip.json"
  fi
  envelope_checked_step render-native-policy node "$engine_root/envelope-runtime.mjs" "$catalog" "$hash" > "$state_dir/envelope-runtime.json"
  name=$(envelope_checked_step read-policy-name jq -er .metadata.name "$state_dir/envelope-cip.json")
  # This command reports sanitized installer-stage failures from its individual tools.
  python3 "$engine_root/envelope-controller.py" install "$state_dir" > "$state_dir/envelope-controller-installed.json"
  envelope_checked_step install-native-policies k create -f "$state_dir/envelope-runtime.json"
  python3 "$engine_root/envelope-controller.py" install-selected-policy "$state_dir"
  envelope_checked_step wait-selected-policy-ready k wait "--for=condition=Ready" --timeout=90s "clusterimagepolicy/$name"
  if (( ${#options[@]} )); then
    python3 "$engine_root/envelope-controller.py" install-selected-policy "$state_dir" --replacement
    name=$(jq -er .metadata.name "$state_dir/replacement/envelope-cip.json")
    envelope_checked_step wait-selected-policy-ready k wait "--for=condition=Ready" --timeout=90s "clusterimagepolicy/$name"
  fi
  for native in gp-envelope-pods gp-envelope-deployments gp-envelope-pods-ephemeralcontainers; do
    resource="validatingadmissionpolicy/$native"
    envelope_checked_step "wait-$native" k wait '--for=jsonpath={.status.observedGeneration}=1' --timeout=60s "$resource"
    envelope_checked_step "inspect-$native" k get "$resource" -o json > "$private/envelope-native.json"
    envelope_checked_step "validate-$native" jq -e '(.status.observedGeneration == .metadata.generation) and ((.status.typeChecking.expressionWarnings // []) | length == 0)' "$private/envelope-native.json" >/dev/null
  done
  envelope_checked_step opt-in-namespace k label namespace "$namespace" policy.sigstore.dev/include=true
  # Prove the native deployment binding is effective for the real actor with a
  # single harmless dry-run mismatch. Keep integration failures distinct.
  envelope_checked_step build-readiness-probe jq 'del(.spec.template.spec.securityContext.seccompProfile)' "$state_dir/tfm-golden.json" > "$private/envelope-readiness.json"
  status=0
  actor "$namespace" create --dry-run=server -f "$private/envelope-readiness.json" > /dev/null 2>"$envelope_stderr" || status=$?
  python3 "$engine_root/envelope-controller.py" diagnose native-readiness-negative "$status" "$name" < "$envelope_stderr" ||
    fail 'Readiness denial could not be attributed to the expected native deployment control.'
  envelope_checked_step authorized-readiness-positive actor "$namespace" create --dry-run=server -f "$state_dir/tfm-golden.json" >/dev/null
  if (( ${#options[@]} )); then
    envelope_checked_step authorized-readiness-positive actor "$namespace" create --dry-run=server -f "$state_dir/replacement/tfm-golden.json" >/dev/null
  fi
}

environment_cleanup() {
  local code=0 name expected actual volume
  if [[ -n "${state_dir:-}" ]] && [[ -e "$state_dir/java-test-container.id" || -L "$state_dir/java-test-container.id" || -e "$state_dir/java-test-work.json" || -L "$state_dir/java-test-work.json" ]]; then
    python3 "${engine_root:-$root/../src}/java-tests.py" cleanup-work "$state_dir" || code=1
  fi
  [[ -z "${port_pid:-}" ]] || { kill "$port_pid" 2>/dev/null || true; wait "$port_pid" 2>/dev/null || true; port_pid=''; }
  [[ -n "${state_dir:-}" && -f "$state_dir/state.json" ]] || return "$code"
  [[ ! -L "$state_dir/.resources-retired" && ! -L "$state_dir/.diagnostics-retained" ]] || return 1
  [[ ! -f "$state_dir/.resources-retired" ]] || return "$code"
  [[ ! -L "$state_dir/state.json" ]] || return 1
  jq -e --arg registry "$registry" --arg node "${cluster:-}-control-plane" --arg builder "buildx_buildkit_${builder:-}0" '
    (.ownedContainers | type=="object" and all(to_entries[];
      (.key==$registry or .key==$node or .key==$builder) and (.value|test("^[a-f0-9]{64}$")))) and
    (.ownedVolumes // {} | type=="object" and all(to_entries[];
      (.key==($builder+"_state") or (.key|test("^[a-f0-9]{64}$"))) and .value.Name==.key))
  ' "$state_dir/state.json" >/dev/null || return 1
  # A tool may create a container/volume and fail before its immutable receipt is
  # written. Do not silently remove recovery files or delete such objects by name.
  if jq -e '.infrastructureAttempted=="true"' "$state_dir/state.json" >/dev/null; then
    for name in "$registry" "${cluster:-}-control-plane" "buildx_buildkit_${builder:-}0"; do
      if ! jq -e --arg name "$name" '.ownedContainers[$name]' "$state_dir/state.json" >/dev/null; then
        actual=$(docker ps -aq --filter "name=^/$name$") || { code=1; continue; }
        if [[ -n "$actual" ]]; then
          printf 'ERROR: unreceipted possible run resource retained: %s\n' "$name" >&2; code=1
        fi
      fi
    done
    volume="buildx_buildkit_${builder:-}0_state"
    if ! jq -e --arg volume "$volume" '.ownedVolumes[$volume]' "$state_dir/state.json" >/dev/null; then
      actual=$(docker volume ls -q --filter "name=^$volume$") || code=1
      if [[ -n "$actual" ]]; then
        printf 'ERROR: unreceipted possible run volume retained: %s\n' "$volume" >&2; code=1
      fi
    fi
  fi
  # Retain private recovery material. Do not delete keys/kubeconfigs on failure.
  if [[ ! -f "$state_dir/.diagnostics-retained" ]]; then
    if [[ -f "$private/kubeconfig" ]]; then
      environment_diagnostic "$state_dir/cluster-pods.txt" k get pods -A -o wide || code=1
      environment_diagnostic "$state_dir/cluster-events.txt" k get events -A --sort-by=.lastTimestamp || code=1
      if [[ ! -f "$state_dir/admission-failure-pods.json" ]]; then local_capture_admission_diagnostics || code=1; fi
    fi
    if jq -e --arg registry "$registry" '.ownedContainers[$registry]' "$state_dir/state.json" >/dev/null; then
      environment_diagnostic "$state_dir/registry.log" docker logs --tail 100 "$registry" || code=1
    fi
    if [[ "$code" == 0 ]]; then touch "$state_dir/.diagnostics-retained" || code=1; fi
  fi
  # No broad kind/buildx deletion: remove only containers with captured IDs.
  while IFS=$'\t' read -r name expected; do
    if ! actual=$(docker inspect --format '{{.Id}}' "$name" 2>/dev/null); then
      # Distinguish confirmed absence from daemon/transport failure.
      local remaining
      remaining=$(docker ps -aq --filter "name=^/$name$") || { code=1; continue; }
      [[ -z "$remaining" ]] || code=1
      continue
    fi
    if [[ "$actual" != "$expected" ]]; then
      printf 'ERROR: resource identity changed: %s\n' "$name" >&2; code=1; continue
    fi
    docker rm -f "$expected" > "$state_dir/cleanup-$name.log" 2>&1 || code=1
  done < <(jq -r '.ownedContainers // {} | to_entries[] | [.key,.value] | @tsv' "$state_dir/state.json")
  while IFS= read -r volume; do
    local metadata users
    if ! metadata=$(docker volume inspect "$volume" 2>/dev/null); then
      local remaining
      remaining=$(docker volume ls -q --filter "name=^$volume$") || { code=1; continue; }
      [[ -z "$remaining" ]] || code=1
      continue
    fi
    if ! jq -e --arg name "$volume" --argjson metadata "$metadata" '.ownedVolumes[$name]==$metadata[0]' "$state_dir/state.json" >/dev/null; then
      printf 'ERROR: volume identity changed: %s\n' "$volume" >&2; code=1; continue
    fi
    users=$(docker ps -aq --filter "volume=$volume") || { code=1; continue; }
    [[ -z "$users" ]] || { printf 'ERROR: volume still has consumers: %s\n' "$volume" >&2; code=1; continue; }
    docker volume rm "$volume" > "$state_dir/cleanup-volume-$volume.log" 2>&1 || code=1
  done < <(jq -r '.ownedVolumes // {} | keys[]' "$state_dir/state.json")
  if [[ "$code" == 0 ]]; then
    touch "$state_dir/.resources-retired" || code=1
  fi
  return "$code"
}

# Preserve each first diagnostic even if another diagnostic failed.
environment_diagnostic() {
  [[ ! -L "$1" ]] || return 1
  if [[ -f "$1" ]]; then return 0; fi
  capture_diagnostic "$@"
}
