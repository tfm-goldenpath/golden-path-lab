ARG JAVA_BUILDER_IMAGE=maven:3.10.0-eclipse-temurin-25-noble@sha256:b726d3a43d3de48046821dfbfdf55babb0a01474d1059ec6ce8ad4aebb07927f
ARG JAVA_RUNTIME_IMAGE=eclipse-temurin:25.0.5_8-jre-noble@sha256:41a70a160a5a157126929c1901e8dcf17ea4fd88eca1e7b9abf3cb1bb04df6c2
FROM ${JAVA_BUILDER_IMAGE} AS build
ENV MAVEN_OPTS="-Xmx256m -XX:ActiveProcessorCount=2"
WORKDIR /build
COPY pom.xml ./
COPY src/ ./src/
RUN mvn -B -ntp --strict-checksums -Dmaven.repo.local=/build/repository verify \
    && find repository -type f \( -name '*.jar' -o -name '*.pom' \) -print0 | sort -z | xargs -0 sha256sum > build-artifacts.sha256
FROM ${JAVA_RUNTIME_IMAGE}
# Only the dated Ubuntu snapshot authenticates the package index. The official
# pool supplies the two .deb payloads identified by that signed index.
RUN <<'UBUNTU_SNAPSHOT'
set -eu
export LC_ALL=C DEBIAN_FRONTEND=noninteractive
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
chmod 0755 "$work"
mkdir "$work/empty-sources"
snapshot=20261109T000000Z
version=2.8.4ubuntu0.1
printf '%s\ttype:index\n%s\ttype:deb\n' \
    "https://snapshot.ubuntu.com/ubuntu/$snapshot/" 'https://archive.ubuntu.com/ubuntu/' > "$work/mirrors"
printf 'deb [arch=amd64 target=Packages signed-by=/usr/share/keyrings/ubuntu-archive-keyring.gpg] mirror+file:%s noble-security main\n' \
    "$work/mirrors" > "$work/snapshot.list"
snapshot_apt() {
    timeout -k 5s 60s apt-get -o Acquire::Retries=0 -o Acquire::https::Timeout=15 \
        -o Acquire::Languages=none -o Dir::Etc::sourcelist="$work/snapshot.list" \
        -o Dir::Etc::sourceparts="$work/empty-sources" -o Dir::State::lists="$attempt_dir/lists" \
        -o Dir::Cache::archives="$attempt_dir/archives" "$@"
}
# Retain a bounded diagnosis from this command using only fixed tokens.
# An unsigned-repository summary after an HTTP outage is not a signature result.
stage() {
    phase=$1; shift
    if "$@" > "$work/apt.log" 2>&1; then return 0; else status=$?; fi
    cause=$(awk '
        { line=tolower($0) }
        line ~ /no_pubkey|badsig|expkeysig|revkeysig|gpg error|invalid signature|signatures (were invalid|couldn.t be verified|could not be verified)|clearsigned file/ { signature=1 }
        line ~ /hash sum mismatch|unexpected size|hashes of expected file|: failed$/ { hash=1 }
        line ~ /certificate|tls handshake/ { tls=1 }
        line ~ /not signed|does not have a release file|unauthenticated/ { repository=1 }
        line ~ /unable to locate package|no installation candidate|version .* was not found/ { version=1 }
        line ~ /unmet dependencies|held broken packages/ { depends=1 }
        line ~ /method driver .* could not be found|cannot execute|command not found/ { method=1 }
        line ~ /connection (timed out|reset)|temporary failure resolving/ { transport=1 }
        { if (match(line,/[[:space:]](408|429|500|502|503|504)[[:space:]]/)) http=substr(line,RSTART+1,3)
          if (match(line,/[[:space:]](401|403|404|410)[[:space:]]/)) http_hard=substr(line,RSTART+1,3) }
        END {
            if (signature) print "signature"; else if (hash) print "checksum"; else if (tls) print "tls"
            else if (http_hard) print "http-" http_hard; else if (version) print "version-unavailable"
            else if (depends) print "dependency"; else if (method) print "missing-method"
            else if (http) print "http-" http; else if (transport) print "transport"
            else if (repository) print "repository-metadata"; else print "unattributed"
        }' "$work/apt.log")
    case "$cause:$status:$phase" in
      unattributed:124:*) cause=timeout ;;
      unattributed:127:*) cause=missing-tool ;;
      unattributed:66:verify-payload) cause=missing-deb ;;
      unattributed:65:installed-version) cause=wrong-installed-version ;;
    esac
    echo "Java APT diagnostic phase=$phase exit=$status cause=$cause attempt=$attempt/2" >&2
    return "$status"
}
for tool in apt-get timeout dpkg-query sha256sum awk; do
    command -v "$tool" >/dev/null || {
        echo "Java APT diagnostic phase=preflight exit=127 cause=missing-tool tool=$tool" >&2
        exit 127
    }
done
for attempt in 1 2; do
    # The unpatched APT must not resume partial content from an earlier attempt.
    attempt_dir="$work/attempt-$attempt"
    mkdir -p "$attempt_dir/lists/partial" "$attempt_dir/archives/partial"
    echo "Java APT snapshot $snapshot noble-security/main amd64 acquisition $attempt/2"
    if stage index snapshot_apt --error-on=any update && stage packages snapshot_apt -y --no-install-recommends \
            --download-only --reinstall --only-upgrade install "apt=$version" "libapt-pkg6.0t64=$version"; then
        break
    else
        status=$?
    fi
    [ "$attempt" -lt 2 ] || exit "$status"
    case "$cause" in
        http-408|http-429|http-500|http-502|http-503|http-504|timeout|transport) ;;
        *) exit "$status" ;;
    esac
done
verify_payloads() {
    for pkg in apt libapt-pkg6.0t64; do [ -f "${pkg}_${version}_amd64.deb" ] || return 66; done
    printf '%s  %s\n' \
        ad2ea7f107f250ba88b0bfdba31812a341e3247589647aa2b03b9dc4e8abf8ed "apt_${version}_amd64.deb" \
        a50f3e68a793f90b05f44a4b5f2f59f3ec7687e39b5d8bbd1da44c84671fa3d6 "libapt-pkg6.0t64_${version}_amd64.deb" | sha256sum --check
}
installed_versions() {
    for pkg in apt libapt-pkg6.0t64; do
        [ "$(dpkg-query -W -f='${Status} ${Version}' "$pkg")" = "install ok installed $version" ] || return 65
    done
}
cd "$attempt_dir/archives"
stage verify-payload verify_payloads
stage install snapshot_apt -y --no-download --only-upgrade --no-install-recommends install "apt=$version" "libapt-pkg6.0t64=$version"
stage installed-version installed_versions
UBUNTU_SNAPSHOT
ARG BUILD_COMMIT=unknown
LABEL org.opencontainers.image.title="independent-java" \
      org.opencontainers.image.description="Bounded independent Java HTTP consumer" \
      org.opencontainers.image.revision="${BUILD_COMMIT}"
ENV BUILD_COMMIT=${BUILD_COMMIT}
WORKDIR /app
COPY --from=build --chown=10001:10001 /build/target/independent-java.jar ./application.jar
# Build/test artifact inventory only; these dependencies are absent from runtime.
COPY --from=build --chown=10001:10001 /build/build-artifacts.sha256 ./build-artifacts.sha256
USER 10001:10001
EXPOSE 3000
ENTRYPOINT ["java", "-Xms16m", "-Xmx64m", "-Xss256k", "-XX:MaxMetaspaceSize=48m", "-XX:ReservedCodeCacheSize=24m", "-XX:+UseSerialGC", "-XX:ActiveProcessorCount=2", "-XX:-UsePerfData", "-jar", "/app/application.jar"]
