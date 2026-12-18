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
# Each dated Ubuntu snapshot authenticates its own package index. The official
# pool supplies only the hash-pinned .deb payloads for that transaction.
RUN <<'UBUNTU_SNAPSHOT'
set -eu
export LC_ALL=C DEBIAN_FRONTEND=noninteractive
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
chmod 0755 "$work"
mkdir "$work/empty-sources"
apt_snapshot=20261109T000000Z
glibc_snapshot=20261210T150000Z
shadow_snapshot=20261217T100000Z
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
      unattributed:67:verify-payload) cause=unexpected-deb ;;
      unattributed:65:installed-version) cause=wrong-installed-version ;;
    esac
    echo "Java APT diagnostic phase=$phase exit=$status cause=$cause attempt=$attempt/2 material=$material" >&2
    return "$status"
}
for tool in apt-get timeout dpkg-query sha256sum awk; do
    command -v "$tool" >/dev/null || {
        echo "Java APT diagnostic phase=preflight exit=127 cause=missing-tool tool=$tool" >&2
        exit 127
    }
done
verify_payloads() (
    cd "$attempt_dir/archives" || exit 1
    while read -r hash file; do [ -f "$file" ] || exit 66; done < "$work/$material.sha256"
    # The fresh cache must contain exactly the allowlisted files, including dependencies.
    set -- ./*.deb
    [ "$#" -eq "$package_count" ] || exit 67
    sha256sum --check "$work/$material.sha256"
)
installed_versions() {
    for pin do
        [ "$(dpkg-query -W -f='${Status} ${Version}' "${pin%%=*}")" = "install ok installed ${pin#*=}" ] || return 65
    done
}
update_pinned_packages() {
    material=$1
    snapshot=$2
    shift 2
    package_count=$#
    cat > "$work/$material.sha256"
    printf '%s\ttype:index\n%s\ttype:deb\n' \
        "https://snapshot.ubuntu.com/ubuntu/$snapshot/" 'https://archive.ubuntu.com/ubuntu/' > "$work/mirrors"
    printf 'deb [arch=amd64 target=Packages signed-by=/usr/share/keyrings/ubuntu-archive-keyring.gpg] mirror+file:%s noble-security main\n' \
        "$work/mirrors" > "$work/snapshot.list"
    for attempt in 1 2; do
        # The unpatched APT must not resume partial content from an earlier attempt.
        attempt_dir="$work/$material/attempt-$attempt"
        mkdir -p "$attempt_dir/lists/partial" "$attempt_dir/archives/partial"
        echo "Java APT snapshot $snapshot noble-security/main amd64 acquisition $attempt/2"
        if stage index snapshot_apt --error-on=any update && stage packages snapshot_apt -y --no-install-recommends --no-remove \
                --download-only --reinstall --only-upgrade install "$@"; then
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
    stage verify-payload verify_payloads
    stage install snapshot_apt -y --no-download --no-remove --only-upgrade --no-install-recommends install "$@"
    stage installed-version installed_versions "$@"
    echo "Java APT verified material=$material"
}
update_pinned_packages apt "$apt_snapshot" apt=2.8.4ubuntu0.1 libapt-pkg6.0t64=2.8.4ubuntu0.1 <<'APT_HASHES'
ad2ea7f107f250ba88b0bfdba31812a341e3247589647aa2b03b9dc4e8abf8ed  apt_2.8.4ubuntu0.1_amd64.deb
a50f3e68a793f90b05f44a4b5f2f59f3ec7687e39b5d8bbd1da44c84671fa3d6  libapt-pkg6.0t64_2.8.4ubuntu0.1_amd64.deb
APT_HASHES
update_pinned_packages glibc "$glibc_snapshot" libc-bin=2.39-0ubuntu8.13 libc6=2.39-0ubuntu8.13 locales=2.39-0ubuntu8.13 <<'GLIBC_HASHES'
12b06e00f91375635149b5f6a20da4bb85da6f916a57128dbb429653764fb18b  libc-bin_2.39-0ubuntu8.13_amd64.deb
e6fe66bfd5bbb40043020611458689937464965f928832128bb952deb6c4e37f  libc6_2.39-0ubuntu8.13_amd64.deb
235236bc5c63de7e79a1ae940a808b3e3418ea631fb9ecbe8dab7358965e64aa  locales_2.39-0ubuntu8.13_all.deb
GLIBC_HASHES
# APT percent-encodes the epoch in cache names. Ubuntu pool paths omit it.
update_pinned_packages shadow "$shadow_snapshot" login=1:4.13+dfsg1-4ubuntu3.4 passwd=1:4.13+dfsg1-4ubuntu3.4 <<'SHADOW_HASHES'
6b746d6b5a1181d3b966edcaa7c7fa7cdeda5049153ba6f41cfeedae973616b0  login_1%3a4.13+dfsg1-4ubuntu3.4_amd64.deb
58a25490f051a4e0d40407d908d619c60c0dfecf23fa6bc1fb8af3c93227a892  passwd_1%3a4.13+dfsg1-4ubuntu3.4_amd64.deb
SHADOW_HASHES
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
