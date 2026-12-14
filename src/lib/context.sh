#!/usr/bin/env bash
# Delivery state and source identity. Function definitions only.

fail() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

need() { command -v "$1" >/dev/null || fail "Missing $1; rebuild the devcontainer or install the tools."; }

get() { jq -er --arg key "$1" '.[$key]' "$state_dir/state.json"; }

put() { jq --arg key "$1" --arg value "$2" '.[$key]=$value' "$state_dir/state.json" > "$state_dir/state.next"; mv "$state_dir/state.next" "$state_dir/state.json"; }

record() { printf '\n== %s ==\n' "$1"; }

context_init() {
  [[ -n "${root:-}" && ( "${mode:-}" == local || "${mode:-}" == github ) ]] || fail 'Initialize root and mode before context_init.'
  delivery_roots
  cd -- "$root"
  lock="$tooling_root/tools.lock.json"
  contract="$engine_root/contracts.mjs"
  results_type=https://tfm-goldenpath.dev/attestations/verification-results/v1
  state_dir=''; private=''; cluster=''; registry=''; builder=''; port_pid=''
  preserve=0; consumer_profile=''
}

load_delivery_context() {
  image_repo=$(get imageRepository); digest=$(get digest); image="$image_repo@$digest"
  repository=$(get sourceRepository); commit=$(get sourceCommit)
}

# Separate fresh-only P03 context. No laboratory/measurement state is accepted.

create_delivery_state() {
  repository_root=$(git -C "$root" rev-parse --show-toplevel)
  [[ "$root" == "$repository_root/implementation" ]] || fail 'Unexpected implementation root.'
  [[ "${GP_RUN_SUPERVISOR_PID:-}" == "$PPID" && -n "${GP_RUN_STATE:-}" ]] || fail 'New deliveries require the evidence lifecycle supervisor.'
  local receipt
  receipt=$(python3 "$engine_root/evidence-lifecycle.py" inspect "$GP_RUN_STATE")
  state_dir=$(jq -er .stateDirectory <<< "$receipt"); private=$(jq -er .privateDirectory <<< "$receipt")
  evidence_mode=$(jq -er .mode <<< "$receipt"); run_root=$(jq -er .rootDirectory <<< "$receipt")
  [[ "$run_root" == "$root/.tmp/runs/$(basename "$run_root")" && "$evidence_mode" == "$GP_RUN_MODE" ]] || fail 'Unexpected supervised delivery roots.'
  evidence_root="$run_root/evidence"; private_root="$run_root/private"
  export TRIVY_CACHE_DIR="$run_root/data/cache" GP_VULNERABILITY_SNAPSHOT_ROOT="$run_root/data"
  id=$(basename "$state_dir" | tr '[:upper:]' '[:lower:]')
  cluster="tfm-$id"; registry="tfm-zot-$id"; builder="tfm-build-$id"
  jq -n --arg profile "$execution_profile" --arg mode "$mode" --arg private "$private" --arg cluster "$cluster" --arg registry "$registry" --arg builder "$builder" \
    '{profile:$profile,mode:$mode,private:$private,cluster:$cluster,registry:$registry,builder:$builder,ownedContainers:{}}' > "$state_dir/state.json"
  export DOCKER_CONFIG="$private/docker"; mkdir -p "$DOCKER_CONFIG"
  node "$contract" delivery-init "$state_dir"
}

load_delivery_state() {
  [[ "$1" == /* ]] || fail 'Cleanup requires an absolute delivery directory.'
  state_dir=$(realpath -e -- "$1")
  evidence_mode=legacy
  if [[ -e "$state_dir/evidence-lifecycle.json" || -L "$state_dir/evidence-lifecycle.json" ]]; then
    [[ "${GP_RUN_SUPERVISOR_PID:-}" == "$PPID" && "${GP_RUN_RECOVERY:-}" == 1 ]] || fail 'Lifecycle cleanup requires the recovery lock.'
    local receipt
    receipt=$(python3 "$engine_root/evidence-lifecycle.py" inspect "$state_dir")
    evidence_mode=$(jq -er .mode <<< "$receipt"); run_root=$(jq -er .rootDirectory <<< "$receipt")
    [[ "$run_root" == "$root/.tmp/runs/$(basename "$run_root")" ]] || fail 'Unexpected delivery recovery root.'
    evidence_root="$run_root/evidence"; private_root="$run_root/private"
  else
    recovery_roots "$state_dir"
  fi
  [[ "$(dirname "$state_dir")" == "$evidence_root/raw" && "$(basename "$state_dir")" =~ ^delivery-[A-Za-z0-9]+$ && -f "$state_dir/state.json" && ! -L "$state_dir/state.json" ]] || fail 'Not an owned delivery directory.'
  [[ ( "$(get profile)" == delivery-v1 || "$(get profile)" == consumer-v1 ) && "$(get mode)" == local ]] || fail 'Not a local legitimate delivery.'
  id=$(basename "$state_dir" | tr '[:upper:]' '[:lower:]')
  private=$(get private); cluster=$(get cluster); registry=$(get registry); builder=$(get builder)
  [[ "$cluster" == "tfm-$id" && "$registry" == "tfm-zot-$id" && "$builder" == "tfm-build-$id" ]] || fail 'Delivery resource identity mismatch.'
  [[ "$(realpath -m "$private")" == "$private" && "$(dirname "$private")" == "$private_root" && "$(basename "$private")" =~ ^private-[A-Za-z0-9]+$ ]] || fail 'Invalid private recovery directory.'
  jq -e --arg node "$cluster-control-plane" --arg registry "$registry" --arg builder "buildx_buildkit_${builder}0" \
    '.ownedContainers | type=="object" and all(to_entries[]; (.key==$node or .key==$registry or .key==$builder) and (.value|test("^[a-f0-9]{64}$")))' "$state_dir/state.json" >/dev/null
  jq -e --arg builder "buildx_buildkit_${builder}0_state" '.ownedVolumes // {} | type=="object" and all(to_entries[]; (.key==$builder or (.key|test("^[a-f0-9]{64}$"))) and .value.Name==.key)' "$state_dir/state.json" >/dev/null
  consumer_profile=$(jq -r '.consumerBinding.profile // ""' "$state_dir/state.json")
  export DOCKER_CONFIG="$private/docker"
}

# Recovery alone can select the retained pre-rename evidence/private roots.
# Never redirect new execution or accept arbitrary roots/symlink aliases.
recovery_roots() {
  local legacy="$repository_root/implementacion"
  if [[ "$(dirname -- "$1")" == "$legacy/evidence/raw" ]]; then
    [[ "$(realpath -e -- "$legacy/evidence/raw")" == "$legacy/evidence/raw" && "$(realpath -e -- "$legacy/.tmp")" == "$legacy/.tmp" ]] || fail 'Ambiguous historical recovery roots.'
    evidence_root="$legacy/evidence"; private_root="$legacy/.tmp"
  fi
}

capture_delivery_source() {
  if [[ "${execution_profile:-}" == consumer-v1 ]]; then
    capture_consumer_source
    return
  fi
  repository_root=$(git -C "$root" rev-parse --show-toplevel)
  git -C "$repository_root" diff --quiet HEAD -- . || fail 'Commit tracked changes before a legitimate delivery.'
  commit=$(git -C "$root" rev-parse HEAD)
  repository=${GP_SOURCE_REPOSITORY:-https://github.com/tfm-goldenpath/golden-path-lab}
  [[ "$repository" =~ ^https://[A-Za-z0-9.-]+/[A-Za-z0-9_./-]+$ && "$commit" =~ ^[a-f0-9]{40}$ ]] || fail 'Invalid source identity.'
  node "$engine_root/delivery-source.mjs" "$root" > "$state_dir/source-inputs.json"
  put sourceRepository "$repository"; put sourceCommit "$commit"
  put sourceSnapshot "$(jq -er .sha256 "$state_dir/source-inputs.json")"
  put identity local-development-key
  delivery_producer=implementacion/scripts/deliver.sh
  put producer "$delivery_producer"
  jq -n --arg repositoryRoot "$repository_root" --arg implementationRoot "$root" --arg stateDirectory "$state_dir" \
    --arg repository "$repository" --arg commit "$commit" --arg snapshot "$(get sourceSnapshot)" \
    --arg engineRoot "$engine_root" --arg serviceRoot "$service_root" --arg policiesRoot "$policies_root" --arg schemasRoot "$schemas_root" --arg toolingRoot "$tooling_root" --arg evidenceRoot "$evidence_root" --arg privateRoot "$private_root" \
    --arg sourceLayout "$(if [[ $(git -C "$root" config --bool core.sparseCheckout || true) == true ]]; then echo sparse-checkout; else echo full-checkout; fi)" \
    --arg base "$SERVICE_NODE_IMAGE" --arg database "${GP_VULNERABILITY_DB:-publisher-download}" \
    '{schema:"legitimate-delivery/v1",profile:"delivery-v1",mode:"local",repositoryRoot:$repositoryRoot,implementationRoot:$implementationRoot,
      roots:{engine:$engineRoot,service:$serviceRoot,policies:$policiesRoot,schemas:$schemasRoot,tooling:$toolingRoot,evidence:$evidenceRoot,private:$privateRoot},sourceLayout:$sourceLayout,
      service:"quotes-node",buildContext:"services/quotes-node",stateDirectory:$stateDirectory,
      namespace:"tfm-golden",actor:"system:serviceaccount:tfm-golden:deployer",producer:"implementacion/scripts/deliver.sh",
      source:{repository:$repository,commit:$commit,snapshot:$snapshot},nodeImage:$base,
      trust:{identity:"local-development-key",publicKey:"development-public-key.pem"},databaseInput:$database,
      cleanupOwner:"deliver.sh",resume:false}' > "$state_dir/delivery-config.json"
  put configurationSha256 "$(sha256sum "$state_dir/delivery-config.json" | cut -d ' ' -f 1)"
}

delivery_source_recheck() {
  if [[ "${execution_profile:-}" == consumer-v1 ]]; then
    node "$engine_root/consumer.mjs" capture "$repository_root" "$consumer_root" > "$private/source-recheck.json"
    cmp "$state_dir/consumer-inputs.json" "$private/source-recheck.json"
    local hash
    hash=$(sha256sum "$state_dir/delivery-config.json" | cut -d ' ' -f 1)
    jq -e --slurpfile expected "$private/source-recheck.json" --arg hash "$hash" \
      '.consumerBinding==$expected[0].binding and .configurationSha256==$hash' "${1:-$state_dir/state.json}" >/dev/null
    jq -e --slurpfile expected "$private/source-recheck.json" '.==$expected[0].binding' "$state_dir/consumer-binding.json" >/dev/null
    return
  fi
  [[ "$(git -C "$root" rev-parse HEAD)" == "$(get sourceCommit)" ]] || fail 'Source revision changed.'
  node "$engine_root/delivery-source.mjs" "$root" "$(get sourceSnapshot)" > /dev/null
  [[ "$(sha256sum "$state_dir/delivery-config.json" | cut -d ' ' -f 1)" == "$(get configurationSha256)" ]] || fail 'Delivery configuration changed.'
}

delivery_step() {
  local step=$1; shift
  node "$contract" delivery-step "$state_dir" "$step" RUNNING
  "$@"
  node "$contract" delivery-step "$state_dir" "$step" PASS
}

delivery_result() { node "$contract" delivery-result "$state_dir" "$1" "$2" "${admission_backend:-kyverno}"; }

delivery_package() {
  [[ "${evidence_mode:-legacy}" == legacy ]] || { echo 'Explicit candidate finalization is required; development never packages.' >&2; return 2; }
  local marker="$state_dir/.evidence-packaged" status
  [[ ! -L "$marker" ]] || return 1
  if [[ -f "$marker" ]]; then return 0; fi
  [[ ! -e "$marker" ]] || return 1
  if [[ "${consumer_profile:-}" == java-http-consumer/v1 ]]; then environment_capacity before-package || return; fi
  status=$(jq -er .status "$state_dir/result.json") || return
  python3 "$engine_root/package_evidence.py" "$state_dir" "$evidence_root/packages" "$status" delivery-v1 || return
  touch "$marker"
}

delivery_finalize() {
  local functional=$1 cleanup=$2 retention=$3 code=$1
  local finished
  finished=$(python3 -c 'import datetime;print(datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00","Z"))') || return
  [[ "$code" != 0 || "$cleanup" == 0 ]] || code=$cleanup
  [[ "$code" != 0 || "$retention" == 0 ]] || code=$retention
  jq -n --arg mode "$evidence_mode" --argjson exitStatus "$code" --argjson functionalExitStatus "$functional" \
    --argjson cleanupStatus "$cleanup" --argjson retentionStatus "$retention" --arg finishedAt "$finished" \
    '{schema:"legitimate-delivery-finalization/v1",mode:$mode,status:(if $exitStatus==0 then "PASS" else "ERROR" end),exitStatus:$exitStatus,functionalExitStatus:$functionalExitStatus,cleanupStatus:$cleanupStatus,retentionStatus:$retentionStatus,finishedAt:$finishedAt}' > "$state_dir/finalization.json"
}

# Explicit internal roots for the fixed local profile; no environment API yet.
delivery_roots() {
  repository_root=$(cd -- "$root/.." && pwd -P)
  [[ "$root" == "$repository_root/implementation" && ! -L "$root" ]] || fail 'Unexpected implementation root.'
  engine_root="$repository_root/src"
  service_root="$root/services/quotes-node"
  policies_root="$root/policies"; schemas_root="$root/schemas"
  tooling_root="$root"; evidence_root="$root/evidence"; private_root="$root/.tmp"
  local path
  for path in "$engine_root" "$service_root" "$policies_root" "$schemas_root" "$tooling_root" "$evidence_root" "$private_root"; do
    [[ "$(realpath -m -- "$path")" == "$path" ]] || fail 'Ambiguous or symlinked delivery root.'
  done
}

# Separate identities; the engine owns tools/policies, the consumer owns all app inputs.
capture_consumer_source() {
  node "$engine_root/consumer.mjs" capture "$repository_root" "$consumer_root" > "$state_dir/consumer-inputs.json"
  repository=$(jq -er .repository "$state_dir/consumer-inputs.json")
  commit=$(jq -er .commit "$state_dir/consumer-inputs.json")
  consumer_profile=$(jq -er .binding.profile "$state_dir/consumer-inputs.json")
  delivery_producer=$(jq -er .binding.producer "$state_dir/consumer-inputs.json")
  put sourceRepository "$repository"; put sourceCommit "$commit"
  put sourceSnapshot "$(jq -er .source.sha256 "$state_dir/consumer-inputs.json")"
  put identity local-development-key; put producer "$delivery_producer"
  jq '.source' "$state_dir/consumer-inputs.json" > "$state_dir/source-inputs.json"
  jq '.engine' "$state_dir/consumer-inputs.json" > "$state_dir/engine-inputs.json"
  jq '.binding' "$state_dir/consumer-inputs.json" > "$state_dir/consumer-binding.json"
  cp "$consumer_root/golden-path.json" "$state_dir/consumer-config.json"
  jq -n --slurpfile binding "$state_dir/consumer-binding.json" --arg consumerRoot "$consumer_root" --arg engineRoot "$repository_root" \
    '{schema:"legitimate-consumer-delivery/v1",profile:"consumer-v1",consumerRoot:$consumerRoot,engineRoot:$engineRoot,binding:$binding[0]}' > "$state_dir/delivery-config.json"
  jq --slurpfile binding "$state_dir/consumer-binding.json" '.consumerBinding=$binding[0]' "$state_dir/state.json" > "$state_dir/state.next"
  mv "$state_dir/state.next" "$state_dir/state.json"
  put configurationSha256 "$(sha256sum "$state_dir/delivery-config.json" | cut -d ' ' -f 1)"
}
