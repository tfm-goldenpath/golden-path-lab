#!/usr/bin/env bash
set -euo pipefail
entry_file=$(realpath -e -- "${BASH_SOURCE[0]}")
root=$(cd -- "$(dirname -- "$entry_file")/.." && pwd -P)
source "$root/versions.env"
dev=0
if [[ $# == 0 && ${LAB_RETENTION:-development} != campaign ]]; then set -- --evidence-mode development; fi
case "${1:-}" in
  --evidence-mode)
    [[ $# == 2 && $2 == development ]] || exit 2
    parent="$root/.tmp/runs"
    [[ $(realpath -ms -- "$parent") == "$(realpath -m -- "$parent")" ]] || exit 2
    mkdir -p -- "$parent"
    exec python3 "$root/../src/evidence-lifecycle.py" supervise --parent "$parent" --kind smoke --mode development -- bash "$entry_file" --supervised ;;
  --recover)
    [[ $# == 2 && $2 == "$root"/.tmp/runs/smoke-*/evidence/raw/smoke-* ]] || exit 2
    exec python3 "$root/../src/evidence-lifecycle.py" recover "$2" -- bash "$entry_file" --supervised ;;
  --supervised)
    dev=1; run=${GP_RUN_STATE:?}; id=${run##*/}
    [[ $PPID == "${GP_RUN_SUPERVISOR_PID:?}" && $id =~ ^smoke-[a-f0-9]{32}$ && $run == "$root/.tmp/runs/$id/evidence/raw/$id" ]] || exit 2
    python3 "$root/../src/evidence-lifecycle.py" inspect "$run" >/dev/null
    ;;
  '') mkdir -p "$root/evidence/environment"; run=$(mktemp -d "$root/evidence/environment/run-XXXXXXXX");;
  *) echo 'Unknown smoke mode' >&2; exit 2;;
esac
exec 3>&1 4>&2
exec > >(tee -a "$run/run.log") 2>&1
log_pid=$!
cluster="tfm-env-$(basename "$run" | tr '[:upper:]' '[:lower:]')"
image="tfm-env-probe:${cluster}"
kubeconfig="$run/kubeconfig"
created=0
image_built=0
cleanup() {
  functional=$?; result=$functional; cleanup_result=0; log_result=0
  trap - EXIT
  set +e
  if [[ $dev == 1 && ${GP_RUN_RECOVERY:-0} == 1 ]]; then
    functional=$(jq -er '.functionalExitStatus | select(type=="number")' "$run/finalization.json" 2>/dev/null) || functional=1
    result=$functional
  fi
  if [[ $dev == 1 ]]; then
    # Crash recovery must confirm identity even if interrupted before recording
    # the ID. An ambiguous resource stays available for inspection.
    probe_ids=$(docker ps -aq --no-trunc --filter "name=^/${cluster}-probe$") || cleanup_result=1
    if [[ -n "$probe_ids" ]]; then
      if [[ -f "$run/probe.id" && ! -L "$run/probe.id" && "$(< "$run/probe.id")" == "$probe_ids" ]]; then
        docker rm -f "$probe_ids" || cleanup_result=1
      else echo "Unconfirmed probe identity: $cluster"; cleanup_result=1; fi
    fi
    node_ids=$(docker ps -aq --no-trunc --filter "name=^/${cluster}-control-plane$") || cleanup_result=1
    image_ids=$(docker image ls -q --no-trunc "$image") || cleanup_result=1
    if [[ -n "$node_ids" ]]; then
      if [[ -f "$run/node.id" && ! -L "$run/node.id" && "$(< "$run/node.id")" == "$node_ids" ]]; then
        docker rm -fv "$node_ids" || cleanup_result=1
      else echo "Unconfirmed node identity: $cluster"; cleanup_result=1; fi
    fi
    if [[ -n "$image_ids" ]]; then
      if [[ -f "$run/image.id" && ! -L "$run/image.id" && "$(< "$run/image.id")" == "$image_ids" ]]; then
        docker image rm "$image" || cleanup_result=1
      else echo "Unconfirmed image identity: $image"; cleanup_result=1; fi
    fi
    if (( cleanup_result == 0 )); then touch "$run/.resources-retired" || cleanup_result=1; fi
    if (( result == 0 )); then result=$cleanup_result; fi
  elif [[ $created == 1 ]]; then
    if [[ $result != 0 ]]; then
      kind export logs "$run/cluster-logs" --name "$cluster"
    fi
    kind delete cluster --name "$cluster"
    cleanup_result=$?
    if [[ $cleanup_result != 0 ]]; then
      echo "Could not delete temporary cluster $cluster; its kubeconfig remains at $kubeconfig."
      result=1
    else
      rm -f -- "$kubeconfig"
    fi
  else
    rm -f -- "$kubeconfig"
  fi
  if [[ $dev == 0 && $image_built == 1 ]]; then
    docker image rm "$image" || { echo "Could not delete temporary image tag $image."; result=1; }
  fi
  if [[ $result == 0 ]]; then status=PASS; else status=FAIL; fi
  printf '{"check":"environment-smoke","status":"%s","exitCode":%s,"cluster":"%s"}\n' \
    "$status" "$result" "$cluster" > "$run/result.json" || log_result=1
  echo "$status: evidence at $run"
  exec 1>&3 2>&4
  wait "$log_pid" || log_result=1
  if [[ $dev == 1 ]]; then
    jq -n --argjson f "$functional" --argjson c "$cleanup_result" --argjson r "$log_result" \
      '{functionalExitStatus:$f,cleanupStatus:$c,retentionStatus:$r}' > "$run/finalization.json" || log_result=1
  fi
  (( result != 0 )) || result=$log_result
  exit "$result"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
if [[ $dev == 1 && ${GP_RUN_RECOVERY:-0} == 1 ]]; then exit 0; fi
cp "$root/versions.env" "$run/versions.env"
bash "$root/scripts/check-environment.sh"
docker version --format '{{json .}}' > "$run/docker-version.json"
dpkg-query -W > "$run/os-packages.txt"
docker buildx build --load --platform linux/amd64 --provenance=false \
  --build-arg "NODE_IMAGE=$NODE_IMAGE" --tag "$image" "$root/tests/environment"
image_built=1
if [[ $dev == 1 ]]; then docker image inspect --format '{{.Id}}' "$image" > "$run/image.id"; fi
docker image inspect "$image" > "$run/image.json"
probe_args=()
if [[ $dev == 1 ]]; then probe_args+=(--name "${cluster}-probe" --cidfile "$run/probe.id"); fi
docker run --rm "${probe_args[@]}" --network none "$image" > "$run/container.json"
jq -e --arg node "v$NODE_VERSION" \
  '.check == "environment-smoke" and .ok == true and .platform == "linux" and .arch == "x64" and .node == $node' \
  "$run/container.json"

kind get clusters > "$run/existing-clusters.txt"
if grep -Fxq "$cluster" "$run/existing-clusters.txt"; then
  echo 'The temporary name already exists; it will not be modified.' >&2; exit 1
fi
created=1
kind create cluster --name "$cluster" --image "$KIND_NODE_IMAGE" --kubeconfig "$kubeconfig" --wait 180s
if [[ $dev == 1 ]]; then docker inspect --format '{{.Id}}' "$cluster-control-plane" > "$run/node.id"; fi
k() { kubectl --kubeconfig "$kubeconfig" --context "kind-$cluster" --request-timeout=30s "$@"; }
k wait --for=condition=Ready nodes --all --timeout=120s
k get nodes -o json > "$run/nodes.json"
jq -e --arg version "v$KUBERNETES_VERSION" \
  '(.items | length) > 0 and all(.items[]; .status.nodeInfo.kubeletVersion == $version and .status.nodeInfo.architecture == "amd64")' \
  "$run/nodes.json"
kind load docker-image "$image" --name "$cluster"
k create namespace tfm-environment
for revision in initial updated; do
  k -n tfm-environment create configmap environment-probe --from-literal="revision=$revision" --dry-run=client -o yaml | k apply -f -
done
[[ "$(k -n tfm-environment get configmap environment-probe -o jsonpath='{.data.revision}')" == updated ]]
cat <<EOF | k apply -f -
apiVersion: batch/v1
kind: Job
metadata:
  name: environment-probe
  namespace: tfm-environment
spec:
  backoffLimit: 0
  activeDeadlineSeconds: 120
  template:
    spec:
      restartPolicy: Never
      securityContext:
        runAsNonRoot: true
        runAsUser: 1000
        seccompProfile:
          type: RuntimeDefault
      containers:
        - name: probe
          image: ${image}
          imagePullPolicy: Never
          securityContext:
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
            capabilities:
              drop: [ALL]
          resources:
            requests: {cpu: 50m, memory: 32Mi}
            limits: {cpu: 250m, memory: 128Mi}
EOF
k -n tfm-environment wait --for=condition=complete job/environment-probe --timeout=150s
k -n tfm-environment logs job/environment-probe > "$run/kubernetes.json"
jq -e --arg node "v$NODE_VERSION" \
  '.check == "environment-smoke" and .ok == true and .node == $node and .platform == "linux" and .arch == "x64"' \
  "$run/kubernetes.json"
k -n tfm-environment get pods -o json > "$run/pods.json"
echo 'Verified image build, Docker execution, Ready node, ConfigMap creation/update and completed Job.'
