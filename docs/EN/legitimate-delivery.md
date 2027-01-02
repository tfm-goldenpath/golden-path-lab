# One legitimate quotes-node delivery

[Guide](README.md) · [Español](../ES/legitimate-delivery.md) ·
[Stages and controls](how-it-works.md) · [Implementation](../../implementation/docs/EN/architecture.md#implemented-modules-and-dependencies)

`bash bin/deliver local` builds one quotes-node image, checks and signs its
evidence, authorizes deployment to ephemeral local kind, observes the workload,
then retires its owned resources and temporary results.

The local development option `--admission-backend experimental-envelope` trials a second controller. See the [commands, evidence identity and support limits](maintainers/immutable-envelope-authorization.md#local-envelope).

<a id="prerequisites-and-invocation"></a>

## Prerequisites and capacity

Start at a trusted, committed engine root on Linux AMD64. Provide Bash, GNU
utilities (including `nproc` and `df`), `free` (procps), Git, Python 3.11+,
make, tar, curl, jq and OpenSSL. Both product modes check the commands and
Python APIs, including safe descriptor-relative cleanup for Java. Capacity
is measured separately. Put Node, npm, Docker
CLI and dockerd, Buildx, kind and kubectl on PATH at the [pinned versions](../../implementation/versions.env).
Use [locked](../../implementation/tools.lock.json) Trivy, Conftest, Cosign and Helm.
The product needs neither an editor nor AI credentials, act or the Kyverno CLI.
Kyverno admission still applies during delivery.
Install Buildx system-wide. Delivery uses a private Docker configuration.
Product probes ignore personal Docker plugins and saved contexts. Use a
local endpoint and verify socket access.

```bash
bash bin/deliver preflight --tools-only
bash bin/deliver setup  # Only when the engine's validation modules are absent.
# Start the local Docker daemon before the full check.
bash bin/deliver preflight
```

`setup` requires registry access and the pinned Node/npm pair. It checks
`implementation/versions.env` and projects only the committed `package.json` and
`package-lock.json` from `implementation/tooling/` into temporary npm input.
`npm ci --ignore-scripts --no-audit --no-fund` prepares Ajv and its dependencies,
excluding the devcontainer CLI. It sends nothing to Docker and refuses to replace
existing modules. Use regular, unlinked inputs (0600, 0640 or 0644). Setup
keeps only `implementation/tooling/node_modules` after success. It removes its
private staging area and cache on ordinary failure or handled interruption.
After a hard kill or damaged installation, use a fresh trusted checkout.

Fixed preflight ignores generated `node_modules`, `.tools` and `__pycache__`
directories in the selected tree. Keep tracked inputs intact. Fixed delivery
also requires `git diff --quiet HEAD -- .` at the repository root, even for
tracked edits outside that selection.

Read-only `preflight` checks committed inputs and tool versions. The full check
also requires the Docker server, local Ajv and locked CycloneDX files, including
LICENSE. Add `--consumer PATH` to either check for a committed [Node](consumer-quickstart.md)
or [Java](java-consumer-quickstart.md) repository. On failure verify the pin, PATH
and socket access. A pass grants no authorization and skips capacity, build and
admission. Delivery still requires network access and its own checks.

**Maintainers** keep the full checkout and devcontainer. Use
`make -C implementation setup-validation` and `make -C implementation doctor`
for repository tooling and environment tests.

Commit the source first. The command rejects tracked edits and untracked files
in selected inputs. Every delivery gets a fresh identity; resume and `GP_STATE_DIR`
selection are unsupported. Each retry has a new identity.

Inspect actual capacity before running; use the Docker root reported below:

```bash
nproc
free -h
docker_root=$(DOCKER_CONFIG=/proc/self docker info --format '{{.DockerRootDir}}')
df -h -- "$PWD/implementation" /tmp "$docker_root"
df -i -- "$PWD/implementation" /tmp "$docker_root"
DOCKER_CONFIG=/proc/self docker system df
```

Before infrastructure, [delivery](../../src/lib/local-delivery.sh) reserves 3 GiB
once per device and adds growth for each path on it. If Docker has a dedicated
device it needs 8 GiB free for fixed/Node or 10 GiB for Java. If all four paths
share a device, use the following minimums in GiB.

| Profile | Reserve + workspace + Docker + DB snapshot + scanner cache | Free |
| --- | --- | ---: |
| Fixed / Node | 3 + 0.5 + 5 + 2 + 2 | **12.5 GiB** |
| Java | 3 + 0.5 + 7 + 4 + 4 | **18.5 GiB** |

Check actual free space and inodes at each stage. Other gates still apply.
Run one integration at a time. Never lower checks or prune unrelated resources.

## Run

From the repository root, after the checks above:

```bash
bash bin/deliver local
```

An absolute entry path works from another working directory. The fixed profile
uses quotes-node, local development-key trust, `tfm-golden` and the restricted
`deployer` actor. See [current scope](#current-scope).

<a id="decisions-and-authorization"></a>
The sequence is committed source → service/workflow checks → build → manifest
policy → original SBOM and vulnerability analysis → authenticated evidence and
results authorization → policy/controller readiness and authorized server dry-run
→ deployment, rollout, effective-image and HTTP observations → cleanup.
The mandatory checks remain `unitTests`, `manifestPolicy`, `workflowPolicy`,
`vulnerabilityPolicy`, `signature`, `sbom`, `provenance`. Any failed or incomplete
mandatory control stops later protected stages. Independent image signature,
SBOM, provenance and results remain separate evidence contracts.

<a id="evidence-and-retirement"></a>

## Inspect results and evidence

| Entry point | Mode | Material available afterwards |
| --- | --- | --- |
| `bash bin/deliver local`, with or without `--consumer PATH` (Node or Java) | Default `development` | Console summary and exit code. Temporary originals retire after resource cleanup is verified. |
| Same delivery with `--evidence-mode candidate` | Explicit candidate | Originals in the printed directory for finalization of that revision. Delivery alone creates no package. |
| `bash bin/deliver quality --consumer PATH` | Development | Runs the configured gate, verifies the reports and retires temporary output. Missing configuration reports `NOT_EXECUTED`. |
| `quality --consumer PATH --output FRESH_DIR` | Explicit functional output | Caller verifies with `quality --verify FRESH_DIR` and retires the reports after use. |
| `python3 src/java-tests.py SERVICE FRESH_DIR` or `make -C implementation test-java JAVA_TEST_OUTPUT=FRESH_DIR` | Explicit functional output | The caller owns the test reports. See [standalone Java recovery](java-consumer-quickstart.md#standalone-test-recovery). |
| `make -C implementation test` or `test-workflows` | Development | Verified workflow reports are retired. With an explicit fresh `WORKFLOW_EVIDENCE` or `--output` the caller owns the reports. |
| `make -C implementation smoke-env`, `demo`, `reference` | Local development | Execution and retirement summary. These targets take `LAB_RETENTION=campaign` for their historical protocol. |
| Campaigns, pairs, manual, defense, vulnerabilities, multi-phase hosted lane | Separate protocols | May retain or publish material. Outside ephemeral development and local delivery finalization. |

A delivery gets an exclusive directory under `implementation/.tmp/runs/` for reports, SBOM, signatures, bundles, sources and configuration, logs, local keys and scanner working data. Results distinguish attributable rejection, operational error and stages never reached. Read the functional status, resource cleanup and retention status separately. After retirement, the summary cannot recover or verify those bytes. If acceptance requires them, rerun the relevant validation in candidate mode on the identified commits.

## Cleanup

On normal exit, the runner closes producers, checks owned resources and retires the development directory. The supervisor monitors a one-hour runtime, 8 GiB of working files, 12 GiB of data and 100,000 entries. If it cannot establish retirement, it reports failure and a recovery directory. Recovery of an oversized run can consume up to 64 MiB more while retiring existing data. The receipt gives a 24-hour diagnostic window. The next invocation of the same kind checks up to 64 entries and retires expired development diagnostics only when ownership, producer shutdown and resource cleanup are proven. It reports blocked cases for explicit recovery. If the host stopped, recover from the original checkout when it returns. Use the absolute path printed by the runner:

```bash
bash bin/deliver cleanup "$RUN_DIRECTORY"
# For a lab or smoke receipt, use the matching coordinator:
bash implementation/scripts/demo.sh local cleanup --recover "$RUN_DIRECTORY"
bash implementation/scripts/smoke-environment.sh --recover "$RUN_DIRECTORY"
```

If a run exceeds the entry limit, use the same recovery command. Recovery inspects up to 101,025 entries and allows up to 1,024 new entries and 64 MiB of growth. When that inspection cannot cover the tree, recovery also monitors free inodes and blocks on its filesystem. Activity by another process can stop recovery. After verified resource retirement, development can remove the owned tree while still reporting an incomplete inventory. A candidate with incomplete collection needs a successful recovery before finalization. The top-level directory is reserved for supervisor metadata. Recovery stops for inspection if it contains more than 128 entries. After SIGKILL or host loss, recover when the original checkout and host are available. Persistent storage failure while removing the final recovery records can require manual inspection.

Cleanup checks run identity and rejects active, foreign or replaced resources. Diagnostics can contain private material. Candidate mode retains its originals for explicit verification. The seven-day eligibility limit for finalization does not remove a candidate. The operator retires its originals explicitly after verification, once the required copy is secure. Pre-M1 receipts keep their original cleanup protocol.

## Finalize an identified local candidate

Finalization checks the live run under its lock, including verified resource retirement, collection and producer shutdown. Offline verification checks the packaged retirement records. A functional failure with completed retirement remains eligible. An unresolved cleanup failure requires recovery first.

Select the reviewed engine commit and a fresh candidate. For independent Node or Java, record the consumer commit as `SOURCE_SHA`, check its full engine pin, and add `--consumer "$CONSUMER"` to the delivery command. For fixed quotes-node both commits identify the engine checkout.

```bash
ENGINE_SHA=$(git rev-parse --verify 'HEAD^{commit}')
SOURCE_SHA="$ENGINE_SHA"
bash bin/deliver local --evidence-mode candidate
```

Set `RUN_DIRECTORY` to the absolute recovery directory printed by the completed run and `OUTPUT_DIRECTORY` to a new absolute directory outside the entire run tree. Compare `delivery-config.json` with the reviewed profile, commits and assigned paths. Record its approved SHA-256 separately. The assigned paths make this hash specific to the run.

```bash
CONFIG_SHA256=$(sha256sum "$RUN_DIRECTORY/delivery-config.json" | cut -d ' ' -f 1)
pins=(--source-sha "$SOURCE_SHA" --engine-sha "$ENGINE_SHA" --configuration-sha256 "$CONFIG_SHA256")
python3 src/finalize-candidate.py create --run "$RUN_DIRECTORY" --output "$OUTPUT_DIRECTORY" "${pins[@]}"
```

To reauthenticate the saved local bundles, append `--public-key /absolute/trusted-key.pem` to `create`. Supply a key from outside the entire run tree whose fingerprint was independently approved during validation. Cosign checks each available bundle against the image digest, predicate type and recorded statement. Without this trust anchor, authenticity is `NOT_EXECUTED`. Local key verification covers neither hosted OIDC nor a live admission decision.

Creation acquires the lifecycle lock, checks producer retirement, packages the original records and performs a bounded restore. It accepts candidate receipts up to seven days old. Missing source bindings, absent originals, mixed identities and incomplete retirement stop finalization. A zero exit confirms local package verification. Read `candidateOutcome` and `lifecycleOutcome` for the functional and supervisory decisions, including earlier failures and recovery attempts. `releaseReadiness` remains `NOT_EVALUATED` and publication `NOT_EXECUTED`.

Set `ARCHIVE` to the resulting tarball. Record the verified archive SHA-256 outside the output directory and use that independent value as `ARCHIVE_SHA256` for subsequent checks. For restoration choose a fresh absolute directory.

```bash
python3 src/finalize-candidate.py verify --archive "$ARCHIVE" --archive-sha256 "$ARCHIVE_SHA256" "${pins[@]}"
python3 src/finalize-candidate.py restore --archive "$ARCHIVE" --archive-sha256 "$ARCHIVE_SHA256" \
  --output "$FRESH_RESTORE_DIRECTORY" "${pins[@]}"
```

Both commands verify the expected identities, outer hash, internal inventory and restored bytes. They report the recorded authenticity result. The package supports audit of one local delivery. Source bytes, image layers, scanner databases, caches, private keys and credentials stay outside it. Exact reexecution requires independently available inputs. The bounds are 256 MiB, 2,000 files, a 3 GiB reserve and 10,000 free inodes plus output growth. Review logs before any separately authorized transfer. Retire only confirmed inactive, owned copies after checking destination bytes and recovery. If publication fails, preserve the only necessary recovery copy with its owner, size and expiry. Remote custody remains pending.

<a id="synthetic-custody"></a>

## Synthetic custody exercise

**[Approved targets](maintainers/cloud-execution-plan.md#owner-decisions).** `D3a=B` selects **level 2**. `D3b=A` targets **12 months** of private, protected, versioned custody with content deduplication for explicitly finalized candidates only. Approval grants no operational permissions and leaves retention unchanged. Never archive or transfer development runs.

M1 verifies and restores local packages. Its seven-day eligibility window applies only to package creation. This exercise uses fictitious bytes in memory. Recovery from real custody remains unproven.

**Level 1** audits integrity and recorded decisions. **Level 2**, the sole target of this simulation, adds restoration and independent verification against expectations kept outside the destination. **Level 3** reproduces the run and may require full sources, image layers, toolchains, dependency inputs and scanner databases. Hashes alone establish neither origin nor future availability.

| Category and minimum retained | What an auditor can check | Role and target term | Exclude and why |
|---|---|---|---|
| Candidate, source and engine revisions, configuration digest, policies and thresholds | Which inputs and rules applied | Custodian, 12 months | Private configuration and secrets expose access |
| Artifact digest and target platform (`linux/amd64`), tool and database identities | Exact subjects and analysis context | Custodian, 12 months | Full build inputs and caches add reproduction cost |
| Four distinct simulated originals per subject where issued — image signature, SBOM, provenance and results — plus public verification material | Role, subject and recorded verification for each object | Custodian, 12 months | Private keys and credentials confer authority |
| Case inputs, original reports, expected and observed decisions, errors, limits and unreached steps | Success, attributable rejection, operational error or `NOT_EXECUTED` | Custodian, 12 months | Raw logs can leak data. Missing records justify no conclusion |
| Inventory, sizes, digests, logical references and recovery instructions | Completeness and restored bytes against an independent expectation | Custodian, 12 months | Duplicate bytes add cost without adding context |
| Separate custody confirmation after destination verification and successful recovery | Who checked which version and when | Custodian, 12 months | A transfer receipt alone cannot establish recovery |

Within one trust scope, recompute SHA-256 over the actual bytes and verify existing content before reuse. Keep every candidate, configuration, case and role association. Repeating an identical finalization changes nothing. Reject changed content under the same ID without overwriting the record.

The [model](../../implementation/tests/release/synthetic_custody.py) counts bytes (B) by role and in total. The baseline is the sum of all referenced bodies plus all association rows (compact ASCII JSON with LF). The destination counts the same rows plus unique bodies and one scope/digest key per unique body. Charge shared bytes to the first referencing role once. Net saving equals baseline minus destination. A transfer counts the keys, bodies and rows actually copied into staging. Rechecking an identical ID copies zero bytes.

The sending peak is the largest simultaneous sum of one source (logical bodies and rows), destination and newly staged bytes. The printed `peak` column breaks down the overall maximum by role, reached during recovery here. Each subject has 18 slots, each bounded to 1,024 B of body and 256 B of row. Reserve 2 KiB per slot including index across two subjects (72 KiB total), and 144 KiB for work. These are model limits. Exclude interpreter allocations, transient encoding buffers, independent expectations and control state. Physical storage, compression, provider replicas, transport framing and fees remain unmeasured.

Keep any indispensable private recovery material separate, access-controlled and temporary with a named owner and expiry. Live authorization and revocation state stays outside the restored material. Restoration never authorizes deployment.

### One-minute check for the proposed custodian

Run this from the repository root with Python 3.11+ and its standard library. The exercise takes no arguments, works offline and prints only counts and status. It never opens a run, creates an archive or calls M1.

```bash
python3 -B -I -S implementation/tests/release/synthetic_custody.py
```

Look for two `SYNTHETIC-only` summaries and a final recovery and retirement message with exit 0. Two fictional candidates each have four cases. The shared pair reuses policy, public verification material, tool identities and test inputs. The distinct pair changes those bytes at equal lengths. Each reference keeps its candidate, trust boundary, case, role, outcome, length and SHA-256. Independent constants in the test pin all ordered rows. The [regressions](../../implementation/tests/release/test_synthetic_custody.py) reject even a matching change to a body and its row.

| Measured bytes for the pair | Shared | Distinct |
|---|---:|---:|
| Logical originals + association rows | 11,520 + 5,108 | 11,520 + 5,108 |
| Baseline without deduplication | 16,628 | 16,628 |
| Unique originals + additional index | 6,656 + 2,210 | 11,520 + 3,060 |
| Destination including rows | 13,974 | 19,688 |
| **Net saving** | **2,654** | **−3,060** |
| First + interrupted + incremental retry + repeat | 8,053 + 100 + 5,921 + 0 | 9,844 + 100 + 9,844 + 0 |
| Transferred to destination, including failures | 14,074 | 19,788 |
| Recovered separately, both / held B only | 13,974 / 8,053 | 19,688 / 9,844 |
| Sending peak (destination + 8,314 B source) | 22,288 | 28,002 |
| Overall peak during recovery / remaining work budget | 27,948 / 119,508 | 39,376 / 108,080 |
| Remaining storage budget | 59,754 | 54,040 |

The interrupted 100 B add traffic only. The retry starts from the last verified version. Recovery holds the destination and an isolated copy at once, so the overall peak is twice the stored bytes. Net storage savings alone cannot guarantee a lower recovery peak. No reuse makes the index a net cost. **Hypothesis only** — 12 × pairs per month × stored B per pair, assuming independent cohorts, no holds or early retirement. Two pairs per month would occupy 335,376 B or 472,512 B before the first expiry. This gives no price or capacity forecast for the repository.

M1 `create` records authenticity for retained bundles checked with a supplied independent local key, or `NOT_EXECUTED` without it. M1 `verify` and `restore` report that record without checking signatures again. This simulation never handles real signatures.

Without the source, the test copies the entire destination to fresh memory, rechecks identities and recovers `PASS`, `POLICY_REJECTED`, `ERROR` and `NOT_EXECUTED` with their original limits. Only successful verification and cleanup permit separate confirmation. A failed transfer leaves the prior version intact. Retry the identical input after diagnosis. Incomplete transfer, damaged inventory or failed recovery blocks retirement.

**Trust assumptions.** The exercise trusts the independent expectations, UTC clock, confirmation time, retention holds and custodian identity. Before real custody, decide who may change these controls, protect them separately against tampering and audit every change.

**Proposed schedule.** In the simulation, the first confirmation starts the clock. Use the same UTC instant 12 calendar months later, clamping the day to month end. 29 February 2024 at 13:30 UTC becomes 28 February 2025 at 13:30 UTC. Expiry alone estimates eligibility. Require an explicit decision for that subject after clearing any hold. Only A's exclusive 5,921 B or 9,844 B qualify while B is held. The exercise restores B again before releasing the hold and simulating its retirement. No real data is removed.

**Before real custody.** The owner must resolve legal and organizational obligations, name a custodian, choose a location, budget for retries, copies and recovery space, and agree on a restore drill. The proposal calls for storage outside the runner, restricted access, audited writes and independent recovery review quarterly and after verifier or storage changes.

Obtain separate authorization to validate and finalize an identified candidate. Verify the destination and authenticate the originals. Transfer requires explicit authorization. On failure report incomplete custody and protect only the necessary temporary copy as described above. To withdraw this test, remove its two Python files, inventory entries and guide references together. M1 remains unchanged.

## Current scope

The command without `--consumer` remains fixed to **local quotes-node**. For a
separate service repository, use the [Node consumer quickstart](consumer-quickstart.md).
General workload configuration and production-cluster adapters remain unsupported. It does not run reference/scenario/measurement or
presentation procedures; those belong to the [laboratory](../../lab/README.md).
Local keys do not establish hosted OIDC/certificate/transparency verification.
No production-readiness, full DORA compliance, SLSA Build L3, complete SBOM
inventory or blanket vulnerability-safety claim follows from a successful run.
Historical executions validate their recorded revisions, not a later checkout.
See [current decisions and next increment](../../implementation/TODO.md#current-decisions-and-actions).

<details>
<summary>Advanced: retained configuration and compatibility</summary>

`GP_SOURCE_REPOSITORY` supplies the expected HTTPS source repository (default:
this repository). `GP_VULNERABILITY_DB` selects an existing real Trivy DB; otherwise
the publisher DB is downloaded. The run sets its own `TRIVY_CACHE_DIR` and rejects an external `GP_VULNERABILITY_SNAPSHOT_ROOT`. User-supplied database inputs remain under caller control.

Engine/service/policy/tooling/evidence/private paths are **derived internal paths**,
recorded in `delivery-config.json`; symlinked roots are rejected. See the
[module contract](../../implementation/docs/EN/architecture.md#module-contract).
Legacy `bash implementation/scripts/deliver.sh local`, its cleanup command and
`make -C implementation deliver` delegate to the same implementation. Provenance
retains the authorized producer `implementacion/scripts/deliver.sh`;
`legitimate-delivery-package/v1` remains compatible.

The [maintainer validation](maintainers/delivery-core-validation.md#p01b-implementation-boundary--4-november-2026)
records sparse-checkout independence, exact execution revisions, hashes and
historical package verification. It does not close custody or human-review gates.

</details>

### English layout and legacy access

New executions use `implementation/`; `bin/` and `src/` retain their entry/engine
roles, and `lab/` retains laboratory guidance. This rename does not finish the
product/laboratory separation. Linux Codespaces checks out tracked compatibility
links for old source paths and a delegating `implementacion/Makefile`; there is
one implementation. `bin/deliver` and both spellings of `scripts/deliver.sh`
support help, local and cleanup. Direct laboratory commands also remain supported:
`bash implementacion/scripts/demo.sh local` and
`GP_STATE_DIR=/absolute/original/run-directory bash implementacion/scripts/demo.sh local cleanup`.
The laboratory coordinator and other retained shell entries resolve the invoked
file before deriving the canonical root. Bounded regressions exercise legacy demo
preflight and saved-state validation from the repository, entry directory and an
unrelated CWD via absolute path; they do not provision or delete real resources.
Directory links are compatibility access, never the selected delivery root.
Platforms that do not preserve Git symlinks must use canonical commands.

Ignored evidence, snapshots and private state are **not moved**. Historical
`implementacion/evidence/` and `implementacion/.tmp/` remain readable in place.
Cleanup accepts an original absolute delivery directory under either exact root,
validates its original resource/private receipts and writes any missing package
to that same evidence root. No resume is added. Historical laboratory cleanup
also recognizes its original evidence/private roots; check out the recorded revision in the original repository location
for historical manual/defense sessions whose session paths are revision-bound.
Never substitute a new path into a signed statement or old source receipt.

Local provenance producer strings `implementacion/scripts/deliver.sh` and
`implementacion/scripts/demo.sh` remain stable compatibility identifiers, supported
by the legacy source entries. New source captures list actual `implementation/`
files; archive format and verification of old packages are unchanged. Workflow
filenames, hosted identities, logical build contexts and dependency pins remain
unchanged. See the [module contract](../../implementation/docs/EN/architecture.md#module-contract).
