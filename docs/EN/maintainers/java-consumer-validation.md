# Bounded Java consumer trial — acceptance record

## Surefire compatibility

The reviewed POM uses [Surefire 3.7.0](https://github.com/apache/maven-surefire/releases/tag/surefire-3.7.0) with Maven 3.10.0, JDK 25.0.5+8, release 25 and Jupiter 6.1.3. The built-in JUnit Platform provider needs no custom provider API. Keep the two JVM options as separate arguments. The fork uses ProcessBuilder directly, so avoid shell expansion. Require the full suite and keep `forkCount=1` and `reuseForks=true` in the reviewed POM. Keep last-failure selection and reruns disabled. Both report readers reject flaky and rerun markers even with zero failures in suite totals.

Only quality derives a POM after exact input validation, adding JaCoCo 0.8.16 and allowing the evaluator to classify JUnit assertions from XML. A failed Maven process remains an error. Verify the [seven cases](consumer-quality-validation.md#java-fixture-verification) before accepting changes to the fork or agent.

With full Git history, run `node implementation/tests/integration/java-migration.mjs` to compare the current checkout with `7516ad359732`. The historical and updated consumers must preserve custom sources and resources with quality disabled. Each mixed POM or Dockerfile must fail in both directions before tool execution. Inventory against the target engine must flag exactly the stale files, including after test-only rollback restores the original tree. This offline test installs no old packages. For a real delivery, also require `consumerCheck=PASS` and the checked consumer commit in the Java observations.

<a id="container-diagnostics"></a>
## Container diagnostics and recovery

Use the [Java failure table](../java-consumer-quickstart.md#reading-a-java-test-failure)
for the first failed step. Keep its revision, run, attempt and original outcome.
A later collection or retirement error can require recovery even after exit zero.
An operational error in Java quality stays `ERROR/2`. Inspect `rejectedAt` and
the optional `container` fields separately from assertion or threshold results.

The metadata client drains both pipes under a 60 s deadline. It rejects stdout
above 1 MiB and examines at most the last 16 KiB of stderr for complete creation
errors. The builder may be fetched implicitly by `create`. No preliminary pull
or automatic job retry occurs. A number, response body or login hint alone
cannot establish an HTTP status. After a verified nonzero process exit and
safe collection, Maven diagnosis uses at most the final 4 KiB and 40 lines of
the owned log. Fresh Surefire XML takes precedence for attributable assertions.

A client disconnect can precede daemon completion. Without a verified ID, even
an empty listing leaves recovery pending. A private marker preserves a conflict
across the CI wrapper's second cleanup. Only the exact receipt, container ID,
owner and pinned image permit removal of a live container. Confirm absence
before collection. Keep uncertain work private and resolve it with the runner
owner before retrying or rolling back.

Run the offline regression from the engine root with
`python3 -B -I -S implementation/tests/unit/test_java_consumer.py DockerPreparation RunnerDiagnostics`.
For a confirmed external incident, observe `Retry-After`, check recovery once
with a bounded read, confirm an empty queue and retry only failed jobs once
on the same candidate. Never retry an assertion or integrity error for a pass.
To roll back diagnostic presentation, revert the producer and its projections
together, keep the identity and retirement checks, and repeat the regressions.
Keep image pins, strict checksums and quality thresholds intact.

## Maven resolution

The test and quality adapters share `MAVEN_ARGS` in `src/java-tests.py`. Each run starts with an empty private repository. Quality phases share it within that run, including cached lookup failures. The separate image build keeps the fixed consumer Dockerfile and its transport defaults. JaCoCo uses pinned tools outside Maven plugin resolution.

[Maven 3.10.0](https://github.com/apache/maven/blob/maven-3.10.0/pom.xml) uses Resolver 2.0.24. The pinned builder selects [ApacheTransporter](https://github.com/apache/maven-resolver/blob/maven-resolver-2.0.24/maven-resolver-transport-apache/src/main/java/org/eclipse/aether/transport/apache/ApacheTransporter.java). Its [native settings](https://github.com/apache/maven-resolver/blob/maven-resolver-2.0.24/maven-resolver-api/src/main/java/org/eclipse/aether/ConfigurationProperties.java) limit a GET to two retries on 429, 502, 503 or 504. Waits are 2 s then 4 s unless Retry-After specifies a delay. A delay over 10 s stops the request. Connect and read inactivity limits are 15 s and 60 s. Eligible I/O retries are separate. The engine never restarts Maven. Keep the 900 s test deadline and 1–300 s per quality phase. Retry-After accepts seconds or an HTTP date. The unparseable text `invalid` used the native backoff in the probe. Negative numeric values were not tested. These limits apply per eligible transfer. They do not bound total requests.

Cap both `aether.connector.basic.downstreamThreads` and `aether.dependencyCollector.bf.threads` at two. The first limits batch downloads per connector, the second limits breadth-first descriptor collection. With eight version ranges on one repository the pair reduces simultaneous JAR, POM and metadata requests and can slow cold resolution. Total requests were unchanged. Changing `aether.metadataResolver.threads` alone showed no benefit here. This is no global rate limit or guarantee against 429.

Run `python3 -B -I -S implementation/tests/integration/maven-resolution.py` with Maven 3.10.0 and OpenSSL on PATH. Set `JAVA_HOME` to Temurin 25.0.5+8 before running. Check `mvn -v` and `"$JAVA_HOME/bin/java" -version` to confirm the same runtime and build. Maven prefers `JAVA_HOME` over PATH. CI uses `--from-builder` after the service test to copy both tools from its local image by digest. The fixture mirrors every repository to loopback, uses fresh models, checks native waits, rejects TLS and checksum faults and compares two cold graphs. Only the timeout case shortens read inactivity to 300 ms.

Compile and test in one quality run reuse the private repository. A cached miss can suppress a new GET and lose the original HTTP status. Keep separate repositories across fixture revisions, CI jobs, independent consumers, experimental deliveries and the image build. Keep the starter workflow's choice between ordinary tests and quality. Avoid adding a preliminary download pass or reusing writable consumer output.

The fixture checks the positive delays programmed by HttpClient against elapsed time between GETs. A zero delay indistinguishable from backoff or a first batch that cannot synchronize within two seconds is inconclusive. The comparison measures peak concurrency under controlled overlap.

CI copies the tools from a stopped container with no host mount. It verifies removal before starting the probes and reports success only after deleting the temporary tools. If retirement fails, keep the separate `maven-owner-*` directory for recovery. Use `python3 -B src/java-tests.py cleanup "$OWNER"` with the exact receipt directory. Never remove by label alone.

Treat `resolutionScope`, `component`, `failureKind` and optional `httpStatus` as reported symptoms. Only explicit transfer statuses qualify. For 429, gateway errors or timeouts, apply the [recovery rules](#container-diagnostics). Investigate access, missing artifacts, TLS, metadata and checksum errors directly. Keep strict checksums to reject missing or inconsistent content even after the connector's built-in reread. Never infer a cause from `unknown` or retry on log text alone.

<a id="maven-efficiency"></a>
## Maven demand and reuse decision

**Keep the current transport and private repositories.** Two of nine original
pushes stopped on a visible 429. We lack the volume and time data needed to
justify a proxy.

### What stopped on main

For each push to `main` in `.github/workflows/ci.yml` from #135 through #163,
match the job and its annotations by run, attempt and revision. Read all attempts
and count the bounded Java service step once per original run. Seven passed,
two stopped during download. None were skipped, cancelled or unobservable.
A dash means there was no second attempt. Each retry kept the same SHA.

| Run | SHA | Attempt 1 | Attempt 2 |
| --- | --- | --- | --- |
| [51356351099](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/51356351099) | `b31c152dfe29` | PASS | — |
| [51447162297](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/51447162297) | `79df2b271685` | PASS | — |
| [51686248259](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/51686248259) | `1aa2294d8433` | PASS | — |
| [51745971122](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/51745971122) | `bca2c99462b6` | [HTTP 429](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/51745971122/job/159967598176) | [PASS](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/51745971122/job/159972620942) |
| [51840671194](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/51840671194) | `3d079cc48ace` | PASS | — |
| [51856918680](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/51856918680) | `e3d496f9bcf2` | PASS | — |
| [51948314024](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/51948314024) | `cde1d51ec0fc` | PASS | — |
| [51963071693](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/51963071693) | `f92991ca066a` | PASS | — |
| [52012427518](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/52012427518) | `e1b8733428db` | [HTTP 429](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/52012427518/job/160817693382) | [PASS](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/52012427518/job/160820732092) |

Both failures reported `dependency-resolution`, `maven-resources-plugin` and
`http-rate-limit` before Surefire. The first #163 job had already passed the
shared checks including synthetic custody. Collection and retirement completed.
Exclude PRs, experiments, Docker failures, JUnit text and synthetic 429s.
**2/9 counts visible terminal failures.** A passing job can hide native retries.
The exact failed URL, quota source and HTTP error rate remain unknown. On recurrence,
preserve the first attempt and follow the [recovery limit](#container-diagnostics)
on the same SHA. Stop if recovery is uncertain or the one retry fails.

### Observed local transfers

In [PR #164, attempt 1](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/52014265551/job/160823561368)
on `0bee2a66f7fd`, both cold graphs returned 52 matching HTTP 200 bodies.
Each wrote 4,312 B (9 POMs 1,962 B, 8 metadata files 1,112 B, 9 JARs 198 B,
26 checksums 1,040 B). Neither graph repeated a GET.

| Loopback graph | Peak handlers | First GET to last write (ms) | Maven process (ms) |
| --- | ---: | ---: | ---: |
| Original | 5 | 1,037 | 1,768 |
| Two thread limits | 2 | 1,775 | 2,519 |

One controlled pair includes artificial delays. The local window includes
intervening waits and excludes startup. It is unavailable without GETs or
with incomplete responses. Process time covers the entire invocation.
Neither duration measures production resolution.

Across this job's 18 probes and two graphs, `loopbackTotals` counts 142 GETs,
11 repeats of a path within a case (9 status retries plus 2 checksum-related
rereads), 8 synthetic 429s and one unanswered GET. Refused connections and
TLS failures precede HTTP. Body writes totalled 10,696 B. Of these, 10,616 B
matched individual fixture bodies. The two wrong checksums account for 80 B.
A matching POM alone cannot satisfy strict verification.

Count bytes accepted by the server socket, including any error bodies and
known partial prefixes. Exclude headers and transport overhead. Client receipt
remains unknown. Missing observations invalidate a sample. An interrupted write
can provide a lower bound only. Never infer delivery from `Content-Length`.
Keep these mixed case totals separate from any savings estimate.

### Offline upper bound

From the repository root with Python 3.11 or later, run
`python3 -B -I -S implementation/tests/integration/maven-reuse.py`.
This optional model uses the same fixed graph in memory, without starting
Maven, writing files or contacting a server. Run its regressions with
`python3 -B -I -S implementation/tests/unit/test_java_consumer.py MavenReuse`.

| Two modeled reads | Origin GETs | Origin body bytes | Logical fill bytes | Verified pairs |
| --- | ---: | ---: | ---: | ---: |
| Cold control | 104 | 8,624 | 0 | 52 |
| Same scope, 3,072 B limit | 68 | 5,744 | 2,880 | 52 |
| Same scope, 1,536 B limit | 76 | 7,138 | 1,486 | 52 |
| Expired, withdrawn or different origin or trust | 104 | 8,624 | 2,880 | 52 |

Every miss costs one GET per attempted body and sidecar, counting all bytes
returned. The trusted origin fills the read-only view during the first 52 GETs.
Each logical entry costs payload plus 40 B for its checksum, in fixture order,
leaving 192 B at full fill. The view expires at 60 simulated seconds or on
withdrawal and disappears with the process. Fill excludes indexes, memory
overhead and physical storage costs.

Recheck the SHA-256 reference and the strict SHA-1 sidecar on each use.
Only exact release POM and JAR identities, versions, digests, origin and trust
can hit. Job output never populates the view. Always request mutable metadata
and its checksums (16 GETs, 1,432 B per read). At best, 18 hits save 36 GETs
and 2,880 B over two reads. With zero capacity both reads are cold.
A terminal 429 at the second read's first metadata lookup leaves 27 verified
pairs in each arm. The model adds no retries. A 429, partial body or missing
or wrong checksum preserves incurred costs and yields `saved=null`.
Changed coverage or failed verification also rules out a gain.

### Decision from the initial study

Stack [#167](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/167)
kept private resolution and proposed measuring ordinary jobs.
The [Resolver notice](#maven-telemetry) now covers logical transfers.
Only compare equivalent complete samples. Keep failures separate. Before
reporting a percentile, specify population, sample size and method.

Consider an isolated pilot only with separate authorization if measured costs
or repeated incidents justify operation, storage and transfer charges.
Require approved origins, an isolated trusted writer, read-only consumers,
strict integrity, quotas, expiry and withdrawal. On integrity, isolation or cost
regression, withdraw access and return to cold private resolution. This study
changes no product settings. To withdraw it, revert its test and documentation
changes together and rerun the original transport suite.

<a id="maven-telemetry"></a>
## Reading the ordinary Java Resolver notice

**Scope.** In this repository's `ci.yml`, inspect the `tests` job and the
**Run bounded Java service tests** step. The positive starter runs one
`mvn verify` with an empty private repository. Only that step enables
`GP_RESOLVER_TELEMETRY=1`. Quality, negative tests, migration, loopback,
image builds, experimental admission, deliveries and other consumers are
outside this sample. Their requests do not enter these counters.

### How to check one attempt

Open its job link and look for **Maven Resolver telemetry** in the check
annotations. No artifact is needed. Match exactly one
`maven-resolution-telemetry/v1` notice by `ciRunId`, `ciRunAttempt`,
`event`, `job=tests`, `profile=java-service-cold`, `head` and `revision`.
The host supplies these fields. A push checks out the head. A PR checks out
the integration commit and records the proposed head separately. For example,
the #169 PR below has `head` starting with `ba58f7e51adc` and `revision` with
`46b5a36149de`. Check the full SHAs and attempt against GitHub.

Use the step outcome to distinguish skipped or cancelled work, including
cancellation before publication. Exclude missing, duplicated or mismatched
notices. `UNAVAILABLE` indicates no usable frame, for example before Maven
or after compiler fallback. `ERROR` indicates an invalid frame or unconfirmed
execution. `CANCELLED` reports an observed interruption. `PARTIAL` keeps
observations from a failed invocation separate.
Preserve the [first failure](#container-diagnostics) and each retry's identity.

**Positive sample rule.** Require `COMPLETE`, a successful Java service step
and confirmed retirement of the Make process group and outer report directory
in that same job and attempt. The notice precedes these final checks. Verify
the checked-out [wrapper](../../../implementation/tests/unit/test_java_consumer.py)
and its exit status. `run_real_command` tracks the group, and `real_service`
returns success only after retirement and directory cleanup. The step prints
`Java service test reports retired after producer cleanup.` on that path.
Exclude the sample if either check fails or cannot be verified, even if the
notice says `COMPLETE`. Record the missing check or failure separately.

### What the counters mean

The [Maven CLI](https://github.com/apache/maven/blob/maven-3.10.0/maven-embedder/src/main/java/org/apache/maven/cli/MavenCli.java#L1015)
sends an execution request to a core extension. It chains the original transfer
listener. The nested `transfers` object uses `maven-resolver-transfers/v1`.

| Signal | Fields and limits |
| --- | --- |
| Resolver GET callbacks | `initiated` counts logical transfers. `failed` counts failed terminals. `peak` counts overlapping live transfers. `starts` counts body starts and `restarts` additional starts of the same transfer. `corruptions` counts corruption events. |
| Progress buffer lengths | `progressBytes` sums byte deltas, including repeated writes and delivered prefixes. `failedBytes` is the subset of `progressBytes` from ultimately failed transfers. Never add it again. `byKind` uses typed POM, JAR, metadata or other objects. |
| Monotonic clock | `windowNs` spans the first initiation through the last terminal callback. Overlap counts once. This end-to-end window includes idle gaps, waits and any intervening plugins or tests. Startup, work outside the window and total Maven time are separate. With no GET the window is null. An observed zero is valid. |
| Typed HTTP exception on failure | `terminalHttp` counts only 429, 5xx or other explicit 4xx in a direct `HttpTransporterException` cause. A 404 can lose its status in translation. Recovered 429s and 5xx can be invisible. A zero here cannot rule out HTTP errors. |
| Outside the listener | `http.reason=resolver-events-only`. Physical requests, retries, responses, failures without response and body bytes remain null. The [connector](https://github.com/apache/maven-resolver/blob/maven-resolver-2.0.24/maven-resolver-connector-basic/src/main/java/org/eclipse/aether/connector/basic/BasicRepositoryConnector.java#L536) fetches sidecars separately, so `byKind.checksum` is null. |

The pinned [connector](https://github.com/apache/maven-resolver/blob/maven-resolver-2.0.24/maven-resolver-connector-basic/src/main/java/org/eclipse/aether/connector/basic/BasicRepositoryConnector.java#L551-L569)
allows at most one reread on a retryable checksum mismatch. The
[strict policy](https://github.com/apache/maven-resolver/blob/maven-resolver-2.0.24/maven-resolver-impl/src/main/java/org/eclipse/aether/internal/impl/FailChecksumPolicy.java#L33-L36)
rejects a final mismatch before a second corruption event. In each kind,
`restarts` cannot exceed `starts - restarts`. Total corruptions cannot exceed
the number of first reads. These bounds say nothing about HTTP retries.

### First observations

Cold service runs on tree `46fa3fe45e23`. Windows rounded to the nearest millisecond.

| Event · attempt · job | Checkout | Notice | Logical GETs | Failed | Progress B | Peak | Window ms |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| [push · 1 · 161048757591](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/52084509743/job/161048757591) | `ba58f7e51adc` | PARTIAL | 1 | 1 | 0 | 1 | 6049 |
| [PR · 1 · 161048770370](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/52084513630/job/161048770370) | `46b5a36149de` | COMPLETE | 190 | 0 | 22572364 | 2 | 5781 |
| [push · 2 · 161067284820](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/52084509743/job/161067284820) | `ba58f7e51adc` | COMPLETE | 190 | 0 | 22572364 | 2 | 6019 |

The first push stopped on a POM with `terminalHttp.429=1`, `starts=0`,
`progressBytes=0` and `http.bodyBytes=null`. The zero records observed
progress only. Exclude this partial attempt. The PR and the single push retry each passed
the Java step including the [outer retirement checks](https://github.com/tfm-goldenpath/golden-path-lab/blob/ba58f7e51adc01b8f8e81896576f982007bf057e/implementation/tests/unit/test_java_consumer.py#L2188-L2246)
and final job cleanup. Retirement follows from the wrapper exit contract and
the step results. In each, 131 POM transfers (1,863,788 B) and 59 JAR transfers
(20,708,576 B) account for all progress. No metadata, other GETs, restarts or
terminal HTTP statuses were observed in either. Keep the retry separate from
the original attempts. It followed the successful PR on the same tree after
the queue drained.

This small sample on one tree cannot establish a p95, financial return,
quota source or HTTP failure rate. The [earlier study](#maven-efficiency)
covers a different population. To close the HTTP gap would require an approved
transport observer counting each exchange, including retries, sidecars and
actual reads inside TLS, without exposing identifiers or remote text.

### Reproduce and withdraw

From the engine root run
`python3 -B -I -S implementation/tests/unit/test_java_consumer.py ResolverTelemetry ResolverCI RealServiceLifecycleTests`.
With the pinned tools already installed as above, run
`python3 -B -I -S implementation/tests/integration/maven-resolution.py --meter`
on loopback. CI uses its existing builder copy. Both graphs compare 26 logical
GETs and 3,272 B with 52 server GETs and 4,312 B including 1,040 B of checksums.
In the mismatch case, one logical GET started twice, with 304 B of failed
progress. A recovered 429 was invisible at the listener. Three persistent
429 responses produced one terminal 429.

Each measured invocation adds one local compilation of the observer
with Maven's own libraries in the existing tmpfs
under a 25 s compiler timeout, inside the original 900 s limit. It retains
at most 128 active transfers and accepts at most one million GET callbacks.
The host caps initiations and starts at 65,536 each and progress at 16 GiB.
It checks a single 276-byte frame on the original inode after container
retirement. A fresh per-invocation binding detects mixed frames. The notice
is capped at 3,072 ASCII characters. No separate cost timing was collected.
No log or consumer text feeds the counters. Code sharing the JVM or UID
remains inside the trust boundary. Treat the result as an unauthenticated diagnostic.
The private workspace follows normal retirement and recovery. Remove the
step's two environment entries to disable the adapter. To withdraw the study,
revert the three layers together and rerun the previous transport suite.

**Recommendation.** Keep cold private resolution. Subject to owner approval,
review comparable observations from future ordinary jobs before deciding
whether deeper measurement is justified. No extra runs or pilot are authorized.

## Renewed delivery and durable custody — 10 November 2026

Both fresh deliveries PASS on actual engine
**`e083164f749babc070378be052b90577fc4a7d71`**, with clean origin
`https://github.com/tfm-goldenpath/golden-path-lab`. Human review remains pending.
This section updates the custody state and adds new executions; it does not
relabel the 9 November receipts below. Final documentation head and final-head
push/PR CI artifact identities are recorded in PR #78.

At resume, `/tmp/pr78-20261109-fresh-temp/` was absent and `/tmp` reported a
different backing device. The owner reports no Codespace restart; the cause is
unknown. The previous successful consumer repositories and DB source/snapshot
bytes there are unavailable. All three 9 November packages remain intact and
were reverified against their unchanged outer and 67/179/166 internal hashes.
Their observations remain historical, with this custody gap explicitly retained.
No missing original was reconstructed. The owner authorized new attempts.

New consumers were initialized through `bin/deliver`, committed independently in
`/workspaces/pr78-20261110-consumers/{java,node}`, and checked outside the engine.
Configured repository identities below are synthetic, not remote ownership claims.
Verified Git bundles are retained under ignored
`implementation/evidence/raw/pr78-20261110-custody/` alongside commands, exit
statuses, tool/resource receipts, directed requests/responses and hash manifests.

| Consumer / repository | Consumer commit | Run / result |
| --- | --- | --- |
| `https://example.invalid/pr78-20261110-java` | `383da64f1b4a15ed668fd677303a633765b450c9` | `delivery-GKchqp9L` / PASS |
| `https://example.invalid/pr78-20261110-node` | `27768fc2fc2f2a6e4f4fa32dbf429840843f06e3` | `delivery-wZNLxGVu` / PASS |

| Delivered image | SHA-256 digest |
| --- | --- |
| Java | `b4629e3c76e970cccc9fa85854d26ea2b3f41d9bfe0bdfbeaa503c5a221e03b8` |
| Node | `eb6e61ec927f2c55930d27ac4e6293a6516a1f74db4118d504edd783a6cb1a24` |

Both executions passed immutable capture, real service tests, pinned builds,
real CycloneDX/schema and vulnerability checks, independent image/SBOM/provenance/
results cryptographic verification, exact bindings, restricted admission and
rollout. `/healthz`, `/version` and root responses passed; version reports the
respective consumer commit and ready Pods match the image digest. Java still has
**192Mi**. Its 110-component SBOM identifies Ubuntu, 108 Debian packages (including
fixed APT 2.8.4ubuntu0.1) and the application; no separate Temurin JRE component.
Maven/JUnit test dependencies and build-artifact hashes are not runtime-library
inventory. No general Java/framework or complete-SBOM claim follows.

The Java directed test repeated the supported isolated-policy procedure below:
restricted actor acceptance, only copied results `engineCommit` changed to forty
zeros, authenticated `CONSUMER_BINDING_engineCommit` rejection attributed solely
to `pr78-tfm-results / autogen-require-results`, then restoration and acceptance.
Original policies retained UIDs/generations/specs. The observer retained cleanup
ownership and resume watchdog; isolated resources were retired using UID checks.
All 141 directed evidence files have a retained hash inventory.

Trivy 0.76.1 explicitly acquired main DB
`c5c0b8f89197cd5e1f2d4588d708bde91ea4aa930e80cca058ee13da377828f0`
(updated 2026-11-10T06:59:14.229854289Z) and Java DB
`467018f9087ddde4e7df26653fbc1f93a77daae3047fe73e7f601fa6b53da6f4`
(updated 2026-11-10T00:57:42.100478509Z). Java source/snapshot identities matched
before/after use. Node independently acquired the main DB, with its own download
metadata and snapshot checks; its retained source was also checked after delivery.
Node did not reuse Java configuration or evidence.

| Evidence package under `implementation/evidence/packages/` | SHA-256 | Internal hashes |
| --- | --- | ---: |
| `delivery-GKchqp9L.tar.gz` | `156b55ad875a499fa369f4e829cc2f383dee4ca0c4477e2f24b0f99a877f1167` | 179 |
| `delivery-wZNLxGVu.tar.gz` | `a1aa403efb50f4321cef7a60fe9874025d4bf06acac7692ce693aeed667266eb` | 166 |

Both passed `python3 src/verify_package.py`, including safe original reports and
diagnostics. DB bytes are now also retained in the workspace evidence directory's
`database-material/`, with sidecars and source/snapshot identity records:

| Compressed DB material | SHA-256 |
| --- | --- |
| `delivery-GKchqp9L-database.tar.gz` | `f1e282d344ddf2e98fd7afe877f079404a6e58394453489c90f8bc11c59aef37` |
| `delivery-wZNLxGVu-database.tar.gz` | `cd77edd28d464510ee319b2de493a0e35660d970ad525f8254e58cc887b4d86c` |

Every compressed member was read back and hashed against the run identity; each
copied archive's SHA-256 was checked again in durable storage. Sizes are
1,200,301,121 and 174,320,305 bytes. The first Node preservation helper invocation
expected the Java-only source receipt and stopped before writing an archive;
its original error remains. A separate post-delivery Node source identity enabled
the successful copy. No delivery report was modified. New temporary DB sources
and snapshots also remain under `/tmp/pr78-20261110-work/`, but custody no longer
relies solely on that mount. These ignored files are not stored in Git.

The existing verified devcontainer image was started without rebuilding the
active Codespace. Its post-create hook, non-root unauthenticated tooling smoke,
`doctor` and 10 environment checks passed: Node 24.22.1, npm 12.2.2, Codex 0.167.0.
The full shared suite below already passed at `1517eae`; only documentation changed
to `e083164`. Both new consumers' 69 engine inputs retain identical bytes and
executable modes through this documentation update. Final-head CI repeats the
shared suite and real Java normal/generated-link checks; its downloaded artifact
digests and internal hashes are verified in the PR handoff. The earlier `e083164`
push/PR runs 42659620418/42659635742 and their Java artifacts were also verified.
No additional fixed-profile integration is warranted: no shared runtime changed
since the successful Java/Node runs and shared checks. Hosted execution, catalogue,
production and general Java support remain outside this trial.

Heavy operations ran sequentially on the owner-authorized 2-CPU/8-GB host; profile
requirements remain 4 CPU/16 GB/32 GB. Initial Docker/workspace free capacity was
11,586,064,384 bytes; separate `/tmp` had 41,877,151,744. After Java, only identified
images owned by the new inner daemon were retired to satisfy Node's 8-GiB gate.
Both deliveries passed supported ownership-checked cleanup. At 07:59:40 UTC the
separate validation container and its two recorded volumes were retired; no
containers or volumes remain. Docker/workspace has **10,190,204,928 bytes** and
1,717,688 inodes free; `/tmp` has **30,327,496,704 bytes** and 2,948,457 inodes free.
Net retained consumption is 1,395,859,456 workspace bytes and 11,549,655,040 temporary
bytes. Pre-existing outer images/build caches and historical packages are intact;
no broad prune or remote deletion occurred. Technical acceptance is complete;
human acceptance, editor installation/sign-in and broader scope are not inferred.

## Fresh Codespace acceptance — 9 November 2026

This section supersedes the earlier capacity-blocked acceptance status; historical
observations below remain attributed to their original revisions. Starting clean
head/origin: `4eaa2d2b111f43b0034641926976d92c913ce939`,
`https://github.com/tfm-goldenpath/golden-path-lab`. Tooling commit
`18b9893f596f2cf1275b98550f911b4007179dec` preceded consumer initialization.
Successful integrated engine: **`1517eae9b8bca75ca8c5cf8c58acae42738eda0d`**.
Final documentation head and push/PR CI identities are recorded in PR #78.
Human acceptance remains **pending**.

The fresh host actually reported 2 CPUs and 8,327,041,024 bytes RAM, not the
requested 4/16 GB; the owner authorized continuing without an interrupting resize.
All three profiles still declare 4 CPUs, 16 GB RAM and 32 GB storage. Heavy work
ran sequentially. Initial Docker/workspace free space was 19,130,949,632 bytes on
`/dev/loop4`; `/tmp` was separate `/dev/sdc1` with 40,174,309,376 bytes free.
Initial Docker inventory was empty. No old Codespace, evidence or resources were
touched. Historical packages were **not transferred or independently reverified**
here; ignored evidence is not contained in Git branches/tags.

### Persistent tooling

Official `npm view ...@latest version engines dist.integrity --json
--registry=https://registry.npmjs.org` queries on 2026-11-09 selected npm
**11.19.1 → 12.2.2**, engines `^22.22.2 || ^24.15.0 || >=26.0.0`, and Codex
**0.164.0 → 0.167.0**, engines `>=16`. Both support pinned Node 24.22.1.
[npm metadata](https://registry.npmjs.org/npm/12.2.2) integrity:
`sha512-KglgbZyacf7jH+FHuNRqVuCzQi8VhI2a7J87Ix43FsPTuZoGWmIXXGdZtBUOA79vwL+IJREqURVzupA7PsQTcA==`.
[Codex metadata](https://registry.npmjs.org/@openai%2Fcodex/0.167.0) integrity:
`sha512-1FSQgbTIKAdTub5Ln6z36NT4eXDmBRkinfigzycbgn9yLZdJ3UdkQZqr0N7jnl8/D1xxT/Pz3Fl2l7S2dmRaFA==`.
The existing installer verifies the npm archive before installing globally and
asserting its version. Codex retains `/opt/codex`, exact isolated platform locks
and `/usr/local/bin/codex`; no service dependency or control uses Codex.

The Dockerfile build and locked CLI 0.89.0 full devcontainer build/start passed,
including the actual post-create hook. A separate owned container was used; the
active Codespace was not rebuilt. Non-root, unauthenticated smoke checks reported
Node 24.22.1, npm 12.2.2 and Codex 0.167.0; npm/Codex resolved under `/usr/local/bin`,
and `codex --help` passed. All profiles retain `openai.chatgpt`; actual remote
editor installation/sign-in was not observed. Use interactive `codex login` (or
supported device auth) privately; no credentials, login or model calls were used.
The original host doctor failure (`kind` missing) is retained; doctor subsequently
passed in the configured devcontainer, with Docker 29.9.2 and Buildx 0.38.1.

### Attempts and the bounded runtime repair

Initial Java `delivery-2S0pATl4`, engine `18b9893`, consumer
`435a7797fb9c9fd8871d86c33718428c4f6c6480`, failed the real vulnerability policy:
`apt` and `libapt-pkg6.0t64` 2.8.3 were HIGH for
[CVE-2026-109518](https://ubuntu.com/security/CVE-2026-109518). Finalization was
ERROR, with attributable POLICY_REJECTED stage; signing/admission/rollout were
NOT_REACHED. Its original reports and 67-file verified archive remain preserved.
The current Temurin AMD64 tag still resolved to the pinned vulnerable digest.
Commit `1517eae` therefore upgrades only those two packages to 2.8.4ubuntu0.1
from signed Ubuntu snapshot `20261109T000000Z`, disabling APT retries during
bootstrap. No image pin, trust rule, vulnerability threshold or memory limit was
relaxed. Nine focused Java tests passed before new committed consumer bindings.
The first initializer invocation used unsupported argument order and rejected;
its log is retained separately from the successful documented-order invocation.

Both fresh consumers below use explicitly synthetic `https://example.invalid/`
identities, not remotely verified ownership. Each has a separate Git history.

| Consumer / configured repository suffix | Consumer commit | Run / result |
| --- | --- | --- |
| `pr78-1517-java` | `aa86dff2b24f49bcfa3cadd380313ffe39394b51` | `delivery-YoZBjqac` / PASS |
| `pr78-1517-node` | `fc23ffd8527a480ffff60fcea16d240774cb2ece` | `delivery-vJaLLQ4B` / PASS |

Both deliveries ran on engine `1517eae`, with npm 12.2.2 and Codex 0.167.0 available.
`check` ran from `/tmp`, outside the engine. Immutable capture, real tests,
pinned captured-input image build, full CycloneDX schema validation, independent
image/SBOM/provenance/results authentication, exact subject/profile/producer/
consumer/engine/configuration binding, restricted admission, ready-Pod digest and
HTTP checks all passed. `/healthz`, `/version` and `/` matched their respective
consumer contracts; deployed Java retains **192Mi**. Node used separate database
source/snapshot storage and evidence. It did not reuse Java predicates.

| Image | SHA-256 digest |
| --- | --- |
| Java | `9fba538910f4cdb4ea34a7cb0973b4f87c33e65c6385034557cee39b5b756c29` |
| Node | `050281d077443b6e195c10a8e4e2c5696983cd71e1af4d51d5601f6e1474b19f` |

Java main DB SHA-256:
`df53926a9cc6a579932e4163f52e8a9441d09b0e7d7aab06e09c7dc7a0c72723`,
updated 2026-11-09T13:58:27Z; Java identification DB:
`b91d168ad0b06a4bd0fa1ff11907679bcdfe43fb9d12e55e6f61b40aae6297bb`,
updated 2026-11-09T00:59:24Z. Trivy 0.76.1 acquired both explicitly; source/snapshot
identities were checked before and after use. Exact metadata hashes, timestamps
and Node's independently acquired main DB identity are in each package's
`database-identity.json`, `database-source-identity.json` and `analysis.json`.
The Java SBOM has 110 components: Ubuntu, 108 Debian packages, and the application
Maven component; both APT versions are fixed. It does **not** identify a separate
Temurin JRE component. Maven/JUnit are build/test dependencies, absent from the
runtime dependency inventory; `build-artifacts.sha256` is a separate hash inventory.
This dependency-free starter does not establish complete inventory or general
Java/framework support.

### Directed admission and evidence custody

The retained observer followed the earlier independent-consumer procedure: pause
only the identified coordinator after authorized admission, retaining its cleanup
trap, with a 600-second resume watchdog. Isolated copies of all five policies and
namespace `pr78-java-binding` accepted the authentic image as the restricted actor.
Changing only the copied results expectation `engineCommit` to forty zeros yielded
sole policy/rule `pr78-tfm-results / autogen-require-results` and
`CONSUMER_BINDING_engineCommit`. Restoring it accepted the same signed image.
Controller restarts used the existing endpoint-convergence checker. Original
policy UIDs/generations/specs were unchanged; isolated resources were deleted with
UID preconditions and the coordinator resumed to finish normally. This is one
binding trial, not all-binding live coverage. No request was retried as detection.
Original requests/responses, policy copies, ownership and restoration are under
`implementation/evidence/raw/pr78-20261109-fresh/attempt-02/directed/`.

Archives under `implementation/evidence/packages/` were verified with
`python3 src/verify_package.py`; safe original reports and diagnostics are retained:

| Archive | SHA-256 | Internal hashes |
| --- | --- | ---: |
| `delivery-2S0pATl4.tar.gz` | `d27f62be73e84d8e2a11f512d826931872df58b582e5adb68e9efadc4616ffc1` | 67 |
| `delivery-YoZBjqac.tar.gz` | `f6e7e1934274d32c70ab1a0624a9aaa0e5ce18f321c6570b3ba339f1be2448b0` | 179 |
| `delivery-vJaLLQ4B.tar.gz` | `98227515afdfaa0dc9578e72372294de8ad8b026f2da00f57014f7b0c2f50d14` | 166 |

Raw commands/logs, exit receipts, metadata, runner/hash checks and sanitized
`delivery-summary.json` are under `implementation/evidence/raw/pr78-20261109-fresh/`.
Normal local Java tests executed two tests; the separate real-link negative
completed Maven with exit 0, rejected collection, retired its producer and retained
no sentinel bytes or successful receipt. The 22 focused Python tests passed.
Runtime push CI 42656527245 and PR CI 42656538626 passed; downloaded Java ZIPs matched
GitHub digests and all normal report/log/inventory and ten negative-receipt hashes.
Final-head CI/ZIP identities are retained in the same directory and PR description.

Successful consumer repositories and required DB material remain on the separate
host mount `/tmp/pr78-20261109-fresh-temp/`: `pr78-consumers-1517/`,
`pr78-db/cache/`, both Java snapshots in `pr78-db/snapshots/`, and the independent
`pr78-node-db/`. Inside the validation container these are `/tmp/...`. Preserve
these actual directories before restarting/replacing the Codespace; do not infer
Git custody. Private recovery remains under `implementation/.tmp/` and is excluded
from packages. All three deliveries passed ownership-checked cleanup; no historical
package was replaced. Final resource/capacity receipts are retained with the logs.

No additional fixed-profile/laboratory integration is required: the only runtime
repair is in the Java starter Dockerfile; real Node delivery covers the shared
engine and updated npm, while shared regressions cover legacy/fixed boundaries.
The full catalogue, campaigns, hosted OIDC, public publication and production were
not run. Final shared/inventory/documentation checks and source-byte/executable-mode
continuity are recorded in the handoff. AI assistance: OpenAI Codex implemented
bounded fixes, tests, validation and records; human review/merge decision pending.

Final local checks PASS: doctor, 10 environment tests, 1,096 service/unit tests,
132 Python policy tests, Conftest/Kyverno, offline Node/Java cryptography, workflows,
153 defense and 22 release tests. Inventory covers 854 tracked paths with 11 tests;
192 relative documentation links/anchors and `git diff --check` pass. Both consumers'
69 selected engine inputs retain integrated bytes and executable modes after the
documentation edits; no receipt is attributed to a newer runtime.

At 16:55:05 UTC, all delivery and directed resources plus the separately owned
validation container and its two captured Docker volumes were retired. No
containers or volumes remain. Docker/workspace free: **12,376,997,888 bytes**,
1,719,022 free inodes; separate `/tmp`: **23,369,474,048 bytes**, 2,947,674 free
inodes. Reproducible image/build caches remain; no broad prune was used. DB snapshots
and consumer sources on the separate mount remain intact. Historical resources
were never present in this environment and were not deleted remotely.

## PR #78 review follow-up — 9 November 2026

Reviewed and starting head: `25ba72af5393ed37b5441bdbd00698f733a8e8c4`, matching
fetched branch. Unrelated root `package.json`/`package-lock.json` are preserved.
The sections below are historical observations; this follow-up supersedes their
claim that only documentation followed `017f20a`. No old integration receipt is
attributed to the repaired runner. [Resumen en español](../../ES/maintainers/java-consumer-validation.md).

Two mocked regressions were run **before** changing the runner:
`vulnerable-regressions.log` records acceptance of a harmless external report link
and ENOSPC replacing a timeout before retirement. The fixes stop and confirm the
exact owned container's removal before collection; traverse generated reports and
JAR/POM files with no-follow descriptor opens/fstat; reject nonregular entries and
bound count/bytes. Retirement is independent of evidence writes. The original
execution exception is retained alongside collection/cleanup errors; unresolved
errors cannot produce PASS. Failed retirement preserves recovery work/receipts.

Focused checks cover external links, report roots/intermediate directories,
artifact links, FIFO/socket, link swaps, limits, stale/fresh bytes and hashes,
process/OOM/interruption failure, ENOSPC/read/hash/manifest failures, exact ownership
and incomplete retirement. These are deterministic test doubles, not Docker or
admission observations. The added stale-report regression exposed a buffered-write
mtime mistake during development; flushing before restoring mtime corrected it.
Both failures and the passing rerun are retained separately.

CI additionally runs normal real Java tests followed by a real-container harmless
link fixture through the ordinary runner/gates. It requires successful Maven
execution, an attributable collection rejection, confirmed producer absence and
no external sentinel contents in uploadable files. CI container tests do not prove
local delivery, cryptographic admission, database scans or runtime memory limits.

Local checks: `python3 implementation/tests/unit/test_java_consumer.py` passed
22 focused tests; `make -C implementation doctor` and `make -C implementation test`
passed (9 environment, 1,096 service/unit, 132 Python policy, Conftest/Kyverno,
real offline Cosign Node/Java negatives, workflows, 153 defense and 22 release).
A second full shared run validates the final runtime bytes; its original log is
`shared-final.log`. Inventory covers 854 tracked paths with 11 inventory regressions.
A one-off relative-link/anchor review checked 395 references in the changed guides;
EN/ES Java shell blocks match. No generic tracked link-check Make target exists.
`git diff --check` passed. Logs distinguish deterministic fixtures from real offline
cryptography. The latter does not establish live registry or admission behavior.

The supported `make -C implementation test-java JAVA_TEST_OUTPUT=...` was attempted
with the fresh output `implementation/evidence/raw/java-runner-review-20261109/local-java-test-capacity-stop`.
It rejected at the unchanged 10 GiB Docker guard before pull/create/Maven; its log
is `local-java-test-capacity-stop.log`. No tests executed in that local attempt.
The local generated-link container negative and both full deliveries were therefore
not started. No new local database dates, hashes, images or consumer bindings exist.
This fix changes only Java test lifecycle/collection; no extra fixed/lab integration
is justified by those paths alone. The earlier shared profile changes still need
the requested Java/Node live coverage before assessing broader acceptance.

### Committed fix and CI artifact verification

Runtime fix commit: **`7a0127a5d435f2f34fec652c151d1a839bb0a012`**. Subsequent
handoff edits are documentation only; all 70 canonical engine-input files retain
identical bytes and executable modes (`runtime-files.json`). No real consumer
integration is attributed to this commit. The final PR head and its separate push/
PR checks are recorded in the PR description and retained `final-head-ci.json`;
this source record identifies the immutable runtime tested below.

Both [push CI 42631337823](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/42631337823)
and [PR CI 42631348008](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/42631348008)
passed on attempt 1 at that exact runtime commit. Each executed two ordinary
Java service tests in the pinned 2 CPU/1 GiB Maven container, followed by the real
harmless generated-link fixture. Maven exited 0 in the fixture; collection then
rejected the unsafe entry, without PASS, after verified producer retirement.
This is an actual bind-mount/collection negative, **not** an admission negative.

Downloaded artifacts retained under `implementation/evidence/raw/java-runner-review-20261109/`:

| CI artifact / local ZIP | Verified GitHub SHA-256 | Original ServerTest XML SHA-256 |
| --- | --- | --- |
| `13681770966` / `java-13681770966.zip` (push) | `312319d82dbce5b6126c39c0155ef85538e266befd35c9a67709d4f039c8fbab` | `37b79fb4ff5923c65b5c1027ad7cf09699cc8cbfcad0e12abdb884c6a209ce8a` |
| `13682320409` / `java-13682320409.zip` (PR) | `01ce632b73707b69853ded36dd770fdd1914958e3aa042e7d80138756aa0c766` | `afd134b68502436411516318b5ba632dc6a517896a8e048b81fa09df9376e59e` |

`verify-ci-artifact.py` checked GitHub ZIP digests, normal report/log/artifact-manifest
hashes and pinned toolchain, plus all ten internal hashes in each negative receipt.
Each ZIP contains 20 files and **no symlinks or external sentinel contents**, including
the failed run's uploaded evidence. ZIP timestamps do not preserve nanosecond
freshness; that property was enforced at execution, while archive checks compare
original bytes/hashes. `java-<artifact>-verification.json` retains these observations.
Original Maven/runner logs and report bytes remain inside the ZIPs; no extra large
archive was created. Both receipts observed builder image ID
`sha256:c7a5284d62811ecb0d3f8154ad1ed5303d5f8f327492a9947d48960bfe96d462`
for the pinned builder manifest above, and application JAR SHA-256
`d73a0e2d5bac3fde87fbe32a6ba0c2f8499e75e719d1541f4df8beb98f2cf41a`.
These are test-build artifacts, not a delivered runtime image or SBOM. Shared-final log SHA-256 is
`b0b83cc1bd4556d2a8247a8500fbb63c1e383270e1df73df06afd0a367e0e06b`.

### Capacity and preserved evidence

Read-only inventory: 4 CPUs, approximately 15 GiB RAM/13 GiB available, no swap.
Workspace and Docker share device 1796 (`/dev/loop4`); `/tmp` is separate device
2049. At 13:58:13 UTC Docker/workspace had **8,364,621,824 bytes free**, 1,681,528
free inodes. Java's unchanged 10 GiB gate needs **2,372,796,416 additional bytes**
(2.210 GiB); this is only the gate deficit, not a complete allowance for cumulative
image/build/DB/snapshot/evidence growth. Node's 8 GiB gate also fails.
Separate `/tmp` had 114,619,088,896 free bytes; it cannot enlarge Docker storage.

No containers or active named builder exist. APT has no downloaded `.deb` files.
Three original infrastructure images (~1.973 GB) and three inactive BuildKit volumes
(~471 MB) remain. Historical coordinator receipts identify removed containers but
not immutable container-to-volume mounts; labels are absent. A name match alone
cannot justify deletion. No pre-existing resource was deleted: **0 bytes reclaimed**. Unique
historical evidence, private recovery and DB snapshots remain untouched.

Evidence for this follow-up is retained under
`implementation/evidence/raw/java-runner-review-20261109/` (ignored by Git):
`capacity.json`, original failing regression logs, `focused-final-02.log`,
`doctor.log`, shared/inventory/link check logs and final CI verification receipts.
No new large archive is created. Previous packages and sidecars remain at
`implementation/evidence/packages/`; their historical identities are listed below.
**`/tmp/java-consumer-trial` is absent in this Codespace session**. Its older paths
below describe the original run, not currently recoverable files; repository copies
under `implementation/evidence/raw/java-consumer-trial/` remain. Missing originals
must not be reconstructed or silently treated as retained custody.

### Fresh-Codespace handoff and remaining acceptance

1. Preserve the current checkout, unrelated files, `implementation/evidence/`,
   physical historical `implementacion/evidence/`, and private recovery/DB snapshots
   under `implementacion/.tmp/`. Transfer existing packages with their sidecars;
   copy missing raw/private material directly to verified destination storage.
   Do not build a second large archive here. Verify transfer hashes at destination
   before any deletion; custody of missing old `/tmp` originals remains unresolved.
2. Provision Docker storage with at least 10 GiB **free**, plus space for cumulative
   growth on shared mounts. Retain the separate 3.5 GiB evidence, 5 GiB test-temp and
   7 GiB per DB source/snapshot guards. Reinspect mounts/bytes/inodes before each
   download, build, database copy, cluster and package stage. Do not lower gates.
3. Fetch the final PR head; use its exact reviewed runtime commit as `ENGINE_SHA`.
   Follow the [Java quickstart](../java-consumer-quickstart.md) with fresh, independent
   committed consumers and unique evidence directories. Run normal container tests
   then the harmless real negative:
   `python3 implementation/tests/unit/test_java_consumer.py --real-link-negative "$FRESH_NEGATIVE_OUTPUT"`.
   This requires an absolute, nonexistent output path and ordinary Docker capacity.
4. Complete Java delivery, current main/Java DB capture and delivered-image SBOM
   inspection, four authenticated evidence types, 192 MiB restricted rollout and
   [directed wrong-binding admission/restoration](independent-consumer-validation.md).
   Verify the archive, retire only its owned resources, remeasure, then complete
   Node delivery on that same engine commit. Do not reuse historical consumer pins.
5. Reassess whether fixed/lab runtime coverage still needs a bounded extra run.
   Shared fixed/lab regressions pass only at their tested boundary; no full catalogue
   or campaign is required. Keep hosted delivery/OIDC, publication and production
   **NOT_EXECUTED**, and human review pending.

No fresh integrated consumer commits, delivered image digests, databases or delivery
packages exist for this fix yet. Full Java/Node delivery and the directed admission
negative remain merge blockers, independently of CI. Final commit/check details are
recorded below and in the same draft PR; no merge/release is authorized.

## Implementation plan and acceptance

Baseline: fetched `origin/main` at `39f93a449623920368fcad8e19da7714f8752280`,
including merged PR #77. Branch `feat/java-consumer-trial` starts there. Unrelated
root npm files and all pre-existing evidence, images and volumes are preserved.

1. Replace only the explicit Node assumptions in consumer initialization, fixed
   template validation, test execution/report parsing, build arguments, HTTP
   assertions and authenticated profile/producer expectations. Default Node,
   fixed delivery and laboratory interfaces retain their current behavior.
2. Add `java-http-consumer/v1`: Temurin 25, Maven, JDK HttpServer, no production
   libraries, fixed POM/plugins/test dependencies and fixed Docker context. Keep
   namespace, workload identity, port and restricted runtime contract unchanged.
3. Capture Java main/test/resources and build configuration against immutable Git
   trees. Exclude only root `service/target/`, also excluded from Docker. Capture
   binary resources without interpreting them as UTF-8. Recheck before protected
   stages. Run tests in a fresh copy with bounded CPU/memory, no credentials or
   Docker socket, and ownership-checked cleanup. Validate real Surefire reports
   and process success, retaining logs, resolved artifact hashes and reports.
4. Bind both authenticated contracts and admission to the exact configured Java
   profile/producer and existing consumer/engine/configuration snapshots. Preserve
   all seven checks, four independent evidence types and vulnerability thresholds.
5. Preserve the Java identification database alongside the main Trivy database,
   with explicit acquisition, metadata, hashes and immutable per-attempt copies.
6. Test configuration/source/report/trust/cleanup negatives and existing adapters;
   run doctor/shared checks and CI. On a committed candidate, run independent Java
   delivery plus one attributable admission negative/restored acceptance, retire
   it, then independent Node. Verify both archives. Further fixed/lab integration
   depends on uncovered shared behavior; no full catalogue or hosted dispatch.

Acceptance requires those real deliveries; unit fixtures and implementation alone
cannot establish it. Human review remains pending.

## Resource boundary

Initial host: 4 cores, 15 GiB RAM (13 GiB available), no swap. Workspace and Docker
share a 32 GiB filesystem with approximately 7.9 GiB free and 1,681,914 free
inodes. `/tmp` is a separate 118 GiB filesystem with 109 GiB free. No containers
are active. Three pre-existing BuildKit volumes and three images are preserved.
The existing 3 GiB reserve + 5 GiB cold-growth gate already fails. Java requires
additional builder/runtime, Maven and Java DB allowances. `/tmp` placement does
not increase Docker capacity. No image pull or cluster creation is authorized by
a failed capacity check. Lightweight implementation/checks continue; runtime
acceptance stays pending until safe capacity is available.

## Selected versions and official verification

Verified **2026-11-09**. [Apache's download page](https://maven.apache.org/download.cgi)
identifies Maven **3.10.0** as the current stable release. [Adoptium's API](https://api.adoptium.net/v3/assets/latest/25/hotspot?architecture=x64&image_type=jdk&os=linux)
returned Temurin **25.0.5+8 LTS**. The [official Maven image definition](https://github.com/carlossg/docker-maven/blob/4bcc1dea6507fba8ec40c602bf1bfdb963e21288/eclipse-temurin-25-noble/Dockerfile)
and [Docker Official Images catalogue](https://github.com/docker-library/official-images/blob/master/library/eclipse-temurin)
were inspected. Registry manifests/configuration were retrieved without pulling
layers; both selected Linux AMD64 configs report `JAVA_VERSION=jdk-25.0.5+8`.
Tags alone are not treated as immutable.

Exact selections are in [`src/java-toolchain.json`](../../../src/java-toolchain.json):

| Input | Exact verification |
| --- | --- |
| Maven builder, Linux AMD64 | `maven:3.10.0-eclipse-temurin-25-noble@sha256:b726d3a43d3de48046821dfbfdf55babb0a01474d1059ec6ce8ad4aebb07927f` |
| JRE, Linux AMD64 | `eclipse-temurin:25.0.5_8-jre-noble@sha256:41a70a160a5a157126929c1901e8dcf17ea4fd88eca1e7b9abf3cb1bb04df6c2` |
| Temurin distribution SHA-256 | `68982529869257d0ee6b824ec5aa270ff8b118bb438670da0b97ebdab178d7fb`; downloaded official release bytes matched the Adoptium checksum |
| Maven distribution SHA-512 | `908b1501bfb420bf7c8affb855534a9c407fd6099367bfb9f2f2dcb8e9799102bffb84518cde74c679bd76870247c6528683abdd620581bffa90f95d92d175aa`; downloaded official bytes matched the publisher checksum |
| Fixed Maven plugins | clean 3.5.0, resources 3.5.0, compiler 3.16.0, surefire 3.6.1, jar 3.5.1; stable releases checked in official Maven Central metadata |
| Test dependency | JUnit Jupiter 6.1.3, test scope only; resolved hashes retained separately from runtime inventory |

Trivy remains **0.76.1**, without changing existing tool locks/downloader. Its
[pinned JAR analyzer](https://github.com/aquasecurity/trivy/blob/v0.76.1/pkg/fanal/analyzer/language/java/jar/jar.go)
opens a Java DB client; its [pinned client](https://github.com/aquasecurity/trivy/blob/v0.76.1/pkg/javadb/client.go)
rejects skipping updates when metadata is absent. Java therefore requires
`ghcr.io/aquasecurity/trivy-java-db:1` acquisition before protected analysis, in
addition to the existing main DB. No actual new database download/scan is claimed
while Docker delivery is blocked. Database dates/hashes from PR #77 remain
historical and are not reused as a current Java vulnerability assessment.

## Observations and failed checks

Development logs and downloaded verification receipts are retained locally under
`/tmp/java-consumer-trial/`; selected handoff logs will also be retained under
`implementation/evidence/raw/java-consumer-trial/`. Raw evidence and distributions
are not committed. These are local observations, not independent custody.

- `focused-01.log`: 94 focused checks PASS (Node, Java, fixed delivery and legacy
  boundaries); deterministic fixtures do not prove live admission.
- `host-tests-01.log`: real Java source compiled and two JUnit tests passed using
  the checksum-verified Temurin distribution and pre-existing Maven 3.10.0. This
  preliminary check is not a container or delivery result.
- `java-regressions-02.log`: one added synthetic lifecycle check FAILED because
  wall-clock nanoseconds preceded filesystem timestamp visibility. The runner
  now uses a fresh marker on the same filesystem. `java-regressions-03.log` PASS
  preserves stale-report rejection, process failure and interruption cleanup.
- `render-02.log`: 17 renderer tests PASS, including exact Java profile/producer
  equality and Node-producer rejection. No cryptographic/live admission claim.

The initial implementation was followed by focused regressions; no earlier TDD
history is asserted. Runtime acceptance, integrated consumer revisions, archives,
Java SBOM contents, actual memory under 192 MiB and directed live admission are
**NOT_EXECUTED** until a safe-capacity delivery is observed. No runtime PASS is
inferred from compilation, schema fixtures or a green shared suite.

`doctor-01.log` PASS. `shared-01.log` PASS: 9 environment, 1,093 service/unit,
132 Python policy, Conftest/Kyverno, offline Cosign (Node and Java), static workflow,
153 defense and 22 release checks. This shared suite starts no Kubernetes delivery.
The real offline tests use labelled synthetic predicates and real keys/signatures;
they reject cross-profile authorization and signature-type substitution after
cryptographic verification. They do not establish registry/admission integration.
PR #77 push [42472801921](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/42472801921)
was independently confirmed `success`, attempt 2, head `225f9843f8029470ad669d122eca17bdf596765e`.

The preliminary JAR inspection retained `Main-Class: trial.Server`, implementation
version 1.0.0, Java 25 metadata and Maven `pom.properties` for
`dev.goldenpath.trial:independent-java:1.0.0`. Its only class is `trial/Server.class`;
no test/dependency JAR is embedded. This proves the inspected application archive's
contents, not deployed-image SBOM identification. The latter is still unexecuted.

## Committed-candidate attempts and exact limits

Candidate **`300fc5958da4bf31c14b23add317a451879d7fc6`** was committed before the
separate repositories were initialized through `bin/deliver init --profile ...`.
Both have explicit local `https://example.invalid/java-trial-{java,node}` identities,
no remote origin and distinct Git histories. Exact commands/CWD/status/timings are
in `/tmp/java-consumer-trial/candidate-300fc59/receipt.json`, SHA-256
`0854d7226effdf4fcd20aa43fa174e333d04eb3b3a068b42a1387d0a9782cd96`.

| Consumer | Committed source | Actual observations |
| --- | --- | --- |
| Java | `e2dd53b04a3ccf32b3efc70a9194493e89979dc5` | `check --consumer` PASS from `/tmp`; two real tests PASS in 4.703 s using both checksum-verified distributions, from consumer `service/`; delivery stopped at capacity before unitTests/build/infrastructure. |
| Node | `bef217923fe8734b88d09833ca2771b024635204` | `check --consumer` PASS from `/tmp`; actual Node tests PASS in 0.363 s; delivery stopped at capacity before infrastructure. |
| Intentional Java test failure | `791602e4c01c4e9fd17cdfef8e91184833247631` | Separate initialized/committed fixture with wrong greeting; real Maven exited 1 in 4.650 s. Original failed Surefire report retained; not a delivery/admission negative. |

The successful Java Surefire report SHA-256 is
`2ece29f053ee21fd9f165d9df5de2861aae11a47d74b45246fcb320df8499c4a`;
Maven output `61bbdf6c392bbe0890db004ec4927e47674c8554bbd0db1f3bc568f70c3a3f92`.
The failed report is `dfc8621afe139c00a04e56af51fb3467924a12c65466fac1dacf83efd1c7b32b`.
Node test output is `8bee38fbaaae6d3f7f07df2398bc6b02b76d7d7f832a2ffdb97baa931f564191`.

The exact candidate JAR also ran in a host JVM with the documented heap/native
budgets. All three routes returned the expected values, including actual consumer
commit `e2dd53b…` at `/version`. After 100 sequential requests, `/proc` reported
59,428 KiB RSS/high-water and 15 threads. The owned process was terminated. This
is **not** a 192 MiB cgroup, read-only-container, image scan or Kubernetes proof.
It cannot satisfy the requested runtime acceptance.

Both capacity-stop attempts preserve an ERROR result, unreached protected stages,
first archive and private recovery. `verify_package.py` passed outer/internal
hashes, and repeated `cleanup` exited 0 without replacing those archives:

| Attempt | Archive in `implementation/evidence/packages/` | SHA-256 | Internal hashes |
| --- | --- | --- | ---: |
| Java capacity stop | `delivery-dXxezlcI.tar.gz` | `619e3b9790dd572c870f7f3679ed190e4fb0e5c7ed999d9ff1d655b581d8c061` | 14 |
| Node capacity stop | `delivery-H6fG6uwG.tar.gz` | `a3178e7a62332b53f6f0312950bcf9a49eb8cf884e579c870e3371fca4533434` | 13 |

At the measured checkpoint Docker/workspace free bytes were **8,364,756,992**
(7.790 GiB), below Node's 8 GiB gate by **225,177,600 bytes** and Java's 10 GiB
gate by **2,372,661,248 bytes** (2.210 GiB). Separate `/tmp` had
114,515,107,840 free bytes. No image layers were pulled, DBs downloaded, cluster
created, or existing image/volume deleted. Three pre-existing volumes and three
images remain. Safe Docker capacity remains the blocking requirement; do not
lower the gate or treat `/tmp` free space as Docker capacity.

Required remaining acceptance: full independent Java delivery and authenticated
four-type evidence; current main/Java DB bytes and delivered-image SBOM analysis;
192 MiB restricted-container rollout; attributable live admission negative and
restored acceptance; then full Node compatibility delivery. Fixed/laboratory
checks passed in the shared suite, but because neither consumer reached shared
runtime stages, the decision to omit additional fixed/lab integration cannot yet
be justified by live coverage. Reassess after the two required deliveries; no
catalogue/demo/campaign rerun is claimed. Hosted OIDC/signing, public publication,
production and full catalogue remain **NOT_EXECUTED**.

| Activity | Assistant contribution | Human review | Decision |
| --- | --- | --- | --- |
| Implementation, tests, EN/ES documentation and bounded local checks | OpenAI Codex / GPT-6 | Pending | Draft implementation; real delivery acceptance blocked by capacity |

Repository licensing, private reporting and historical custody decisions remain
unchanged. Existing third-party notices are retained. No remote consumer
repository, hosted dispatch, settings change, merge or release was performed.

`shared-02.log` also passed (1,095 service/unit checks plus the same remaining
shared suites), adding Java source mode/symlink and XML package coverage. Final
source review corrected Java build state to record `javaBuilderImage` and
`javaRuntimeImage`, avoiding an irrelevant legacy `nodeImage` field. The affected
build-adapter regression in `java-final-01.log` passed all nine Java checks and
verifies both immutable arguments and the captured build context. This is a
synthetic Docker boundary, not an image-build result. Eleven inventory regressions
passed; 853 tracked paths have exact coverage. EN/ES Java command blocks match,
499 relative links/anchors in 16 affected guides passed, and whitespace checks
passed. The final push/PR CI status is recorded in the draft PR against its exact
head; no earlier CI is relabelled.

### Final runtime candidate

After the build-state correction, both consumers were initialized and tested again
on **`017f20ac6979c5ab70b8447876e299bab35ecaa2`**. Both checks and host service tests passed; both
deliveries again stopped at the unchanged environment capacity gate before tests,
build, scan, signing or infrastructure. Repeated cleanup passed and all archive
hashes verified. These are capacity-stop observations, not full deliveries.

| Consumer | Commit | ERROR run | Archive SHA-256 |
| --- | --- | --- | --- |
| java | `bf2c6a80472ddf1053cdbe6fba0580578ca1c331` | `delivery-Q20qd13r` | `d5b7858b48db8bcd073eb2821c4b0f1ac0f91b9ecb961573ddfc9db90c8ca8fc` |
| node | `1ae942efddedf1cabb2a64de38429ff73ff2aab7` | `delivery-ILYFGGt3` | `ceedf3e5e3db8c7a7bfd5fe1c1c478aa1d5352fd227d1ac21dabf166871d587f` |

Final candidate receipt: `/tmp/java-consumer-trial/candidate-017f20a/receipt.json`,
SHA-256 `52838c6a1806e6cd722b6826e9268251cee64a29e9b3473845508fb9a292c9af`.
Only documentation changes follow this runtime candidate; source/mode continuity
is checked against the final PR head. Its two capacity-stop archives contain
14 (Java) and 13 (Node) verified internal hashes. All local containers are absent;
the original three images and three volumes remain unchanged. Full acceptance
stays blocked by the capacity requirement above.
