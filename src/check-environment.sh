#!/usr/bin/env bash
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../implementation" && pwd)
source "$root/versions.env"
mode=${1:-}
[[ $# -le 1 && ( -z "$mode" || "$mode" == --tools-only || "$mode" == --delivery ||
                 "$mode" == --product-tools || "$mode" == --product ) ]] || {
  echo 'Usage: bash src/check-environment.sh [--tools-only|--delivery|--product-tools|--product]' >&2; exit 2;
}
fail() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
# Compare only successful probes. A command substitution passed straight to a
# function can hide a nonzero exit even under errexit and pipefail.
check() {
  local name=$1 expected=$2 actual
  shift 2
  actual=$("$@") || fail "$name: probe failed. Check the installed tools and permissions."
  case "$name" in
    kind|Buildx) actual=$(awk '{print $2}' <<<"$actual") ;;
    Docker-CLI|dockerd) actual=$(awk '{sub(/,$/, "", $3); print $3}' <<<"$actual") ;;
    kubectl) actual=$(jq -er .clientVersion.gitVersion <<<"$actual") ;;
  esac
  if [[ "$name" == Buildx && "$mode" == --product* && "$actual" != "$expected" ]]; then
    fail "Buildx: expected $expected, found $actual. Install the pinned system-wide Docker CLI plugin."
  fi
  [[ "$actual" == "$expected" ]] || fail "$name: expected $expected, found $actual. Rebuild the environment."
}
os=$(uname -s) || fail 'Cannot identify the operating system.'
arch=$(uname -m) || fail 'Cannot identify the architecture.'
[[ "$os/$arch" == Linux/x86_64 ]] || fail 'This environment requires Linux AMD64.'
tools=(node npm docker dockerd kind kubectl git curl jq make openssl sha256sum tar python3 trivy conftest cosign helm)
lock_args=(--delivery)
missing_hint='rebuild the devcontainer.'
case "$mode" in
  --product|--product-tools)
    # Never resolve npm project configuration in the caller's working directory.
    cd /
    # Delivery starts with a private Docker configuration. On Linux /proc/self
    # has neither config.json nor cli-plugins and needs no temporary writes.
    export DOCKER_CONFIG=/proc/self
    tools+=(free nproc df)
    export npm_config_update_notifier=false npm_config_logs_max=0 npm_config_offline=true
    missing_hint='install the product prerequisites and check PATH.' ;;
  --delivery) ;;
  *) tools+=(kyverno act); lock_args=() ;;
esac
for tool in "${tools[@]}"; do
  command -v "$tool" >/dev/null || fail "Missing $tool; $missing_hint"
done
if [[ $mode == --product* ]]; then
  # The shared profiles use Path.is_relative_to and descriptor-relative
  # rmtree (Java cleanup, Python 3.11). Probe capabilities without deleting.
  python_hint='Install Python 3.11+ with pathlib and safe shutil.rmtree(dir_fd=...) support.'
  runtime=$(python3 -B -I -S -c 'import inspect, pathlib, shutil, sys
if (sys.version_info < (3, 11) or not pathlib.Path("service/src").is_relative_to("service")
        or "dir_fd" not in inspect.signature(shutil.rmtree).parameters
        or not shutil.rmtree.avoids_symlink_attacks):
    sys.exit(1)
print("Python " + sys.version.split()[0])') || fail "$python_hint"
  [[ $runtime == "Python "* ]] || fail "$python_hint"
  printf '%s. Capacity commands present. Capacity NOT_CHECKED.\n' "$runtime"
fi
check Node "v$NODE_VERSION" node --version
check npm "$NPM_VERSION" npm --version
check kind "v$KIND_VERSION" kind version
check kubectl "v$KUBERNETES_VERSION" kubectl version --client=true --output=json
check Docker-CLI "$DOCKER_VERSION" docker --version
check dockerd "$DOCKER_VERSION" dockerd --version
check Buildx "v$BUILDX_VERSION" docker buildx version
python3 -B -I -S "$root/../src/check-tool-versions.py" "${lock_args[@]}"
printf 'Tools: Node %s, npm %s, Docker %s, Buildx %s, kind %s, kubectl %s\n' \
  "$NODE_VERSION" "$NPM_VERSION" "$DOCKER_VERSION" "$BUILDX_VERSION" "$KIND_VERSION" "$KUBERNETES_VERSION"
git --version
curl --version | head -n 1
jq --version
case "$mode" in
  --tools-only)
    echo 'PASS tools. Run make smoke-env to check the engine and cluster.'
    exit 0 ;;
  --product-tools)
    echo 'PASS product tools. Docker daemon NOT_CHECKED. Run preflight without --tools-only after starting Docker.'
    exit 0 ;;
esac
if ! docker info >/dev/null 2>&1; then
  if [[ "$mode" == --product ]]; then
    fail 'The Docker engine is not responding. Start the local daemon and check socket access.'
  fi
  fail 'The Docker engine is not responding. Reopen the devcontainer or check its internal Docker service.'
fi
check Docker-server "$DOCKER_VERSION" docker version --format '{{.Server.Version}}'
check Docker-platform linux/x86_64 docker info --format '{{.OSType}}/{{.Architecture}}'
if [[ "$mode" == --product ]]; then
  echo "PASS product tools and Docker server $DOCKER_VERSION on linux/x86_64. Capacity, build, admission and delivery NOT_CHECKED."
else
  echo 'PASS diagnostics. Run make smoke-env to build and test in Kubernetes.'
fi
