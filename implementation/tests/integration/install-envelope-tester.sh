#!/usr/bin/env bash
# Install the official Linux AMD64 tester in a new private directory.
set -euo pipefail
umask 077
[[ $# == 1 && $1 == /* && $(uname -sm) == 'Linux x86_64' ]] || {
  echo 'Usage on Linux AMD64: bash install-envelope-tester.sh NEW_ABSOLUTE_DIRECTORY' >&2
  exit 2
}
dest=$1
mkdir -m 700 -- "$dest"
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P)
source "$root/scripts/install-security-tools.sh"
install_download_deadline=$((SECONDS+300))
version=0.15.1
release="https://github.com/sigstore/policy-controller/releases/download/v$version"
download tester "$version" "$release/tester-linux-amd64" bf9cd8d21dd17c2c1e890ee540ae19d36021d8d805db9c7754b391c405a41437 "$dest/tester.pending"
download tester-signature "$version" "$release/tester-linux-amd64-keyless.sig" 3f70ee44330190566a4b469b596689b680b46d20be1b1deecbca35e84c75c4ea "$dest/tester.sig"
download tester-certificate "$version" "$release/tester-linux-amd64-keyless.pem" eeecaef59bbbdbcb8c408a92a0770511db93e49ce8c6d0196949c0af281a5b57 "$dest/tester.cert.b64"
base64 -d "$dest/tester.cert.b64" > "$dest/tester.cert.pem"
export TUF_ROOT="$dest/tuf" XDG_CACHE_HOME="$dest/cache" XDG_DATA_HOME="$dest/data"
cosign verify-blob --certificate "$dest/tester.cert.pem" --signature "$dest/tester.sig" \
  --certificate-identity "https://github.com/sigstore/policy-controller/.github/workflows/release.yaml@refs/tags/v$version" \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com "$dest/tester.pending"
chmod 0700 "$dest/tester.pending"
mv -- "$dest/tester.pending" "$dest/tester"
