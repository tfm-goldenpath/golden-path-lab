# One legitimate quotes-node delivery

[Guide](README.md) · [Español](../ES/legitimate-delivery.md) ·
[Stages and controls](how-it-works.md) · [Implementation](../../implementation/docs/EN/architecture.md#implemented-modules-and-dependencies)

`bash bin/deliver local` builds one quotes-node image, checks and signs its
evidence, authorizes deployment to ephemeral local kind, observes the workload,
then retires its owned resources and temporary results.

<a id="prerequisites-and-invocation"></a>

## Prerequisites and capacity

Use Linux AMD64, the pinned Codespaces/devcontainer environment, Docker and
network access. From the repository root, add existing checkout-local tools to
PATH if needed, install locked schema dependencies only if missing, then check
the environment:

```bash
export PATH="$PWD/implementation/.tools/bin:$PATH"
make -C implementation setup-validation  # Only if locked validation dependencies are missing.
make -C implementation doctor
```

Commit the source first. The command rejects tracked edits and untracked files
in selected inputs. Every delivery gets a fresh identity; resume and `GP_STATE_DIR`
selection are unsupported. Each retry has a new identity.

Inspect actual capacity before running; use the Docker root reported below:

```bash
nproc
free -h
docker info --format '{{.DockerRootDir}}'
df -h /workspaces /tmp /var/lib/docker
df -i /workspaces /tmp /var/lib/docker
docker system df
```

Keep **3 GiB reserve plus operation-specific growth**: initially 5 GiB for cold
Docker growth (about **8 GiB free total**), 512 MiB for evidence on its filesystem,
and a 2-GiB DB working allowance before analysis. These checks can stop a run;
nominal 32-GB disk size is not free capacity. Separate `/tmp` capacity does not
increase `/workspaces`. Run one local cluster/integration at a time. Never lower
the checks or prune unrelated resources to force execution.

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

Cleanup checks run identity and rejects active, foreign or replaced resources. Diagnostics can contain private material. Candidate mode retains its originals for explicit verification. Pre-M1 receipts keep their original cleanup protocol.

## Finalize an identified local candidate

Candidate mode retains originals; it does not create an archive. For a fresh final
validation, record the reviewed source and engine commits first, then run one scoped
local delivery:

```bash
# In the reviewed engine checkout; for fixed quotes-node both identities are this SHA.
ENGINE_SHA=$(git rev-parse --verify 'HEAD^{commit}')
SOURCE_SHA="$ENGINE_SHA"
bash bin/deliver local --evidence-mode candidate
# Independent Node/Java: record SOURCE_SHA from the committed consumer checkout,
# confirm its golden-path.json engine pin equals ENGINE_SHA, and instead run:
# bash bin/deliver local --consumer /absolute/consumer --evidence-mode candidate
```

Use the absolute `recoveryDirectory` printed by that completed invocation as
`RUN_DIRECTORY`. Review its `delivery-config.json` against the approved profile,
source/engine identities and actual run paths, then record its SHA-256 outside the
run in the concise candidate review record. This runtime-specific configuration hash
cannot be chosen before the run allocates its paths. Do not copy identity values
from an untrusted archive and call them independent expectations.

```bash
CONFIG_SHA256=$(sha256sum "$RUN_DIRECTORY/delivery-config.json" | cut -d ' ' -f 1)
# OUTPUT_DIRECTORY must be a new absolute directory outside the entire owned run tree.
python3 src/finalize-candidate.py create --run "$RUN_DIRECTORY" \
  --output "$OUTPUT_DIRECTORY" --source-sha "$SOURCE_SHA" \
  --engine-sha "$ENGINE_SHA" --configuration-sha256 "$CONFIG_SHA256"
```

The finalizer accepts one completed fixed or independent Node/Java local delivery.
It requires the original candidate-mode lifecycle receipt, unchanged owned root,
retired original/adopted producers, finalization result, immutable original
`lifecycle-summary.json` and bound source/configuration/stage originals.
It acquires the lifecycle lock, so concurrent recovery is refused. The current
`linux-subreaper/v1` producer receipt and confirmed inactivity are required. Development,
legacy/missing receipts, stale candidates older than seven days, incomplete stages,
mixed identities and missing originals are ineligible. A failure before source
capture can remain diagnostic material, but cannot be repaired by inventing the
missing candidate bindings or reconstructing reports from a summary.

`create` securely stages explicit public filenames and bounded runtime patterns, reuses the package writer
and verifier, restores into a fresh bounded directory and rechecks original identity
and hashes. It emits a `.tar.gz`, its `.sha256` sidecar and `verification.json` only
for this explicit candidate operation. A zero exit means custody checks completed,
**not that the delivery passed**: inspect `candidateOutcome`, `lifecycleOutcome` and
the archived functional/cleanup/retention statuses. The original supervisor summary
and every separate `lifecycle-recovery-<uuid>.json` remain unchanged; a successful
recovery never erases an earlier error. A missing original supervisor summary
cannot be reconstructed from recovery. On error the command exits nonzero; partial output has no successful
verification receipt, originals remain intact, and no publication occurs.

By default, `authenticity.status` is `NOT_EXECUTED`. This is not a keyless-verification
mode. To reauthenticate the saved local bundles, append
`--public-key /absolute/independently-approved-public-key.pem` to **create**. The key
must be outside the entire owned run tree (including private/data directories),
match its retained public key, and have a fingerprint
independently approved during validation. Merely copying the run's public key
elsewhere does not establish trust. If no such anchor was established for the
run-generated local key, keep the explicit `NOT_EXECUTED` result.

With that anchor, Cosign verifies each available saved image/SBOM/provenance/results
bundle against the exact image digest and predicate type; the authenticated object
must equal the recorded statement. `VERIFIED_LOCAL_BUNDLES` covers those objects
under the existing local-key trust model. It does not establish GitHub OIDC,
transparency, current registry state, policy correctness, admission replay or release
acceptance. `releaseReadiness` remains `NOT_EVALUATED` and `publication` remains
`NOT_EXECUTED` in every mode.

Record the resulting archive SHA-256 from the successful local verification in the
candidate review record. Later verification/restoration requires that independently
retained hash and the same reviewed identities, not merely the archive's adjacent
checksum file:

```bash
python3 src/finalize-candidate.py verify --archive "$ARCHIVE" \
  --archive-sha256 "$ARCHIVE_SHA256" --source-sha "$SOURCE_SHA" \
  --engine-sha "$ENGINE_SHA" --configuration-sha256 "$CONFIG_SHA256"
python3 src/finalize-candidate.py restore --archive "$ARCHIVE" \
  --archive-sha256 "$ARCHIVE_SHA256" --output "$FRESH_RESTORE_DIRECTORY" \
  --source-sha "$SOURCE_SHA" --engine-sha "$ENGINE_SHA" \
  --configuration-sha256 "$CONFIG_SHA256"
```

All paths must be absolute and canonical. `verify` performs and removes a temporary
restore; a successful `restore` leaves a fresh caller-owned directory. If validation
fails, its new owned partial output is removed; the archive and originals remain.
Both check integrity and
candidate identity and report prior cryptographic results as `recordedAuthenticity`;
**neither repeats cryptographic authentication**, and their current `authenticity`
is `NOT_EXECUTED`. The archive is an audit package, not a replay environment:
source bytes/toolchains, images and scanner DBs are not included. Unknown files are
excluded even when their suffix is `.json`, `.txt` or `.log`; new public producer
outputs require an explicit allowlist change and tests. Private keys, credential/token
files, kubeconfigs, private run state, caches and the workspace are excluded. This
selection does not sanitize arbitrary secrets accidentally written into recognized
public reports: review those originals before custody. A package hash cannot prove
who executed an unsigned local report.

Limits are 256 MiB of public/expanded material, 2,000 files, bounded tree depth and
three GiB plus planned output growth and 10,000 inodes reserved. An over-limit run
fails rather than omitting required originals. These finite limits apply to candidate
create/verify/restore; the existing generic historical verifier keeps its uncapped
size/member defaults. The finalizer never publishes or
deletes candidate originals. After separately authorized remote custody, verify the
remote bytes and applicable trust/recovery checks before retiring working copies.
Close processes and remove only the owned restore/output/run directories whose
identity and inactivity have been established; candidate `cleanup` retires runtime
resources but retains originals. If publication fails, preserve the single necessary
recovery copy with owner/size/expiry and report incomplete custody. Do not prune
unrelated resources or treat this local receipt as publication.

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
the publisher DB is downloaded. New scanner working data belongs to the run. User-supplied external inputs remain under caller control.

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
