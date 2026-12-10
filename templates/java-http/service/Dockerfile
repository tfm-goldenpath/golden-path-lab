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
snapshot=20261109T000000Z
version=2.8.4ubuntu0.1
printf '%s\ttype:index\n%s\ttype:deb\n' \
    "https://snapshot.ubuntu.com/ubuntu/$snapshot/" 'https://archive.ubuntu.com/ubuntu/' > "$work/mirrors"
printf 'deb [arch=amd64 target=Packages signed-by=/usr/share/keyrings/ubuntu-archive-keyring.gpg] mirror+file:%s noble-security main\n' \
    "$work/mirrors" > "$work/snapshot.list"
snapshot_apt() {
    timeout -k 5s 60s apt-get -o Acquire::Retries=0 -o Acquire::https::Timeout=15 \
        -o Acquire::Languages=none -o Dir::Etc::sourcelist="$work/snapshot.list" \
        -o Dir::Etc::sourceparts=- -o Dir::State::lists="$attempt_dir/lists" \
        -o Dir::Cache::archives="$attempt_dir/archives" "$@"
}
for attempt in 1 2; do
    # The unpatched APT must not resume partial content from an earlier attempt.
    attempt_dir="$work/attempt-$attempt"
    mkdir -p "$attempt_dir/lists/partial" "$attempt_dir/archives/partial"
    log="$attempt_dir/acquire.log"
    echo "Java APT snapshot $snapshot noble-security/main amd64 acquisition $attempt/2"
    if (snapshot_apt --error-on=any update && snapshot_apt -y --no-install-recommends \
            --download-only --only-upgrade install "apt=$version" "libapt-pkg6.0t64=$version") > "$log" 2>&1; then
        cat "$log"
        break
    else
        status=$?
    fi
    cat "$log" >&2
    if [ "$attempt" -eq 2 ] || grep -Eiq 'NO_PUBKEY|not signed|invalid signature|signatures could(n.t| not) be verified|hash sum mismatch|certificate|unauthenticated' "$log"; then
        exit "$status"
    fi
    if [ "$status" -ne 124 ] && ! grep -Eiq ' (408|429|500|502|503|504) +|connection (timed out|reset)|temporary failure resolving' "$log"; then
        exit "$status"
    fi
done
cd "$attempt_dir/archives"
printf '%s  %s\n' \
    ad2ea7f107f250ba88b0bfdba31812a341e3247589647aa2b03b9dc4e8abf8ed "apt_${version}_amd64.deb" \
    a50f3e68a793f90b05f44a4b5f2f59f3ec7687e39b5d8bbd1da44c84671fa3d6 "libapt-pkg6.0t64_${version}_amd64.deb" | sha256sum --check
snapshot_apt -y --no-download --only-upgrade --no-install-recommends install "apt=$version" "libapt-pkg6.0t64=$version"
for pkg in apt libapt-pkg6.0t64; do
    [ "$(dpkg-query -W -f='${Status} ${Version}' "$pkg")" = "install ok installed $version" ]
done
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
