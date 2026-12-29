# Contracts for the first integrated delivery

For supervisor ownership, retention modes, outcomes and recovery, see [retention modes and cleanup](../../../docs/EN/legitimate-delivery.md#evidence-and-retirement).

[English documentation](README.md)

[Versión en español](../ES/delivery-contracts.md).

The demonstration initially shares one `linux/amd64` image of `quotes-node`, identified by digest, between reference path R and protected path G. L01 subsequently replaces G's image with a second digest from the same source commit and a distinct build label, with its own analysis and signed evidence. This tests image replacement while preserving application behavior; **it is not a timing-measurement pair**. The [execution guide](cases/L01-F13/runbook.md) provides current commands, and [TODO](../../TODO.md) separates implemented capabilities from observed acceptance.

<a id="product-baseline"></a>
## M2.7 · Proposed product security baseline for GP-RC1

A local delivery must bind reviewed source to one immutable image, verify four proofs and require independent admission, restricted execution and safe retirement. **GP-RC1 remains blocked** on exact selection and supported least-privilege admission. The M2.7 proposal below is preserved as originally classified.

[Executable contract](../../../src/contracts.mjs) · [Coordinator](../../../src/run-delivery.sh) · [Policies](../../policies/) · [Product decisions](../../../docs/EN/maintainers/cloud-execution-plan.md#owner-decisions) · [Modes](../../../docs/EN/legitimate-delivery.md)

Require `golden-path-v1` with PASS for `unitTests`, `manifestPolicy`, `workflowPolicy`, `vulnerabilityPolicy`, `signature`, `sbom` and `provenance`. Authenticate `https://sigstore.dev/cosign/sign/v1`, CycloneDX SBOM, SLSA provenance and `https://tfm-goldenpath.dev/attestations/verification-results/v1` independently for the same digest. The local path uses one key per run for all four types. Check hashes against a trusted reference for integrity. Signatures authenticate signers under configured trust. Content evaluation and permission to deploy require separate decisions.

**How to read the M2.7 snapshot after the 29 December 2026 vote.** The owner approved the direction and criteria. The original D and Open labels below record where a decision or capability was missing at the time. Coverage and test outcomes have not changed.

- **GP21–22, GP26–27 and GP33.** D1a still requires independent selection of each authenticated statement’s original bytes by SHA-256. Under D1b and D4, recheck current trust, revocation and the entire approved context on every request. Only an explicitly reusable grant can cover a new delivery in the same context. Prove these checks on CREATE and UPDATE, including failures and rollback, on a maintained official path. The [redeployment cases](../../../docs/EN/maintainers/attestation-selection-contract.md#redeployment) exercise the rules offline. GP34 single installation is deferred.
- **GP10 and GP15.** O2 keeps optional service quality outside signed results. D2b adds independent 24 h criteria for database and scan age plus early reassessment. GP15 alone cannot establish those checks.
- **GP32 and GP35.** D2a targets only local Linux AMD64 for fixed quotes-node, independent Node and bounded Java. Hosted trust stays separate. Under O4 the [F13/L01 reader](../../../docs/EN/maintainers/immutable-envelope-authorization.md#admission-observations) only diagnoses observations. The fixed matrix remains PARTIAL and F13 pre-issuance admission remains NOT_EXECUTED.

C = CORE_REQUIRED, T = CONDITIONAL when that profile applies, O = OPTIONAL, P = POST_RC1, L = LAB_ONLY, D = OWNER_DECISION_REQUIRED. D1–D5 identify the original decision areas. Local means implemented on the local path, Partial means limited coverage, Open means future requirement and Lab means experimental only. Require every C and applicable T row. A failed requirement blocks delivery. Missing trustworthy inputs or unavailable infrastructure stop progress as operational errors. A configured optional gate retains its own outcome outside signed results. Listed evidence is functional input to verification. Only explicit finalization enables custody.

| ID | Class and decision | Status | Risk | Owner, checkpoint and test | Evidence and limit |
| --- | --- | --- | --- | --- | --- |
| GP01 | C · D1 | Local | Source substitution | Context at start → record declared repository and local Git HEAD | Repository and commit. Local remote URL cannot authenticate ownership |
| GP02 | C · D1 | Local | Workspace drift | Delivery before build and signing → recheck captured inputs | Snapshot hashes. Requires trusted host |
| GP03 | T · D2 | Local | Configuration drift | Consumer check → require committed supported config | Configuration hash. Fixed service uses its own tree |
| GP04 | T · D2 | Local | Wrong consumer | Consumer check → compare repository, profile and producer | Consumer snapshot. Origin may be absent |
| GP05 | C · D1 | Local | Wrong engine | Context → bind exact engine revision, check pin for independent profiles | Commit and source identity. Requires reviewed pin |
| GP06 | C · D2 | Partial | Dependency drift | Bootstrap and build → check locked tools, templates and base digests | Tool versions and locks. No complete transitive guarantee |
| GP07 | C · D2 | Local | Unsafe automation | Conftest before build → require workflow YAML and passing rules | Workflow report. Static scope |
| GP08 | C · D2 | Local | Unsafe specification | Conftest before signing → validate generated manifest | Manifest and report. Later mutations need admission |
| GP09 | C · D2 | Local | Broken service | Service adapter before build → require passing unit suite | Test results. Depends on test coverage |
| GP10 | O · D2 | Local | Test gaps | Separate Node or Java quality command → enforce configured thresholds | Verified report or NOT_EXECUTED if absent. Unsigned |
| GP11 | C · D2 | Local | Wrong build | Buildx → build reviewed context for Linux AMD64 | Build metadata. Builder remains trusted |
| GP12 | C · D1 | Local | Tag drift | Delivery → use repository@sha256 throughout | Image digest. Index and platform manifest require a verified link |
| GP13 | C · D2 | Local | Missing inventory | Trivy after build → inventory that image | CycloneDX and hash. Detection can miss packages |
| GP14 | C · D2 | Local | Malformed SBOM | Schema validator before signing and after authentication → validate original | Schema result. Full validation in CI, limited fields at admission |
| GP15 | C · D2 | Local | Known severe flaws | Trivy and Conftest → scan original SBOM, block HIGH and CRITICAL | Report and DB identity. New findings can appear later |
| GP16 | P · D2 | Open | Inventory omissions | Independent scanner → reconcile image packages before acceptance | Difference report. #81 is separate research |
| GP17 | C · D1 | Local | Unsigned image | Cosign and CI → require distinct sign/v1 for digest | Verified image bundle. Key compromise remains |
| GP18 | C · D1 | Local | Substituted SBOM | CI → verify signer, subject and CycloneDX content | Authenticated SBOM bundle. Depends on GP13–14 |
| GP19 | C · D1 | Local | False lineage | CI → verify SLSA predicate, source and builder | Provenance bundle. Local producer trust |
| GP20 | C · D1 | Local | False success | Results gate → authenticate policy, source, digest and seven PASS values | Results bundle. Issuer can misreport |
| GP21 | C · D1 | Partial | Unauthorized release | Delivery before deploy → verify four originals and approved bindings | Authorization outcome. Exact selection across admission unresolved |
| GP22 | C · D4 | Partial | CI bypass | Cluster admission → require independent enforcement on CREATE and UPDATE | API decision. Legacy Kyverno lacks patch support |
| GP23 | C · D4 | Local | Privileged execution | tfm-runtime at admission → enforce Pod constraints and deny ephemeral debug | Policy decision. No continuous runtime inspection |
| GP24 | C · D4 | Partial | Excess authority | RBAC before writes → restrict actor and protect policy | Effective access reviews required. Lab shares admin and allows Pod writes |
| GP25 | C · D2 | Local | Wrong or unhealthy rollout | Workload checks → require readiness, effective digest and HTTP | Status, imageID and response. Point in time |
| GP26 | D · D1 | Open | Unintended reuse | Before redeploy → decide whether prior evidence still qualifies | Fresh decision needed. No consumer redeploy command |
| GP27 | D · D4 | Open | Revoked trust | Trust owner before new writes → require current key and policy status | Revocation revision required. No live revocation service |
| GP28 | P · D2 | Open | New CVEs in running images | Operations after rollout → reassess deployed digest | Fresh report and disposition. Build verdict ages |
| GP29 | C · D3 | Local | Data leakage | Lifecycle → verify functional outputs, retire development originals | Exit and retention status. Originals become unavailable |
| GP30 | T · D3 | Partial | Audit gaps | Finalizer for approved candidate only → verify package and hashes | Custody receipt required. Destination pending |
| GP31 | C · D3 | Local | Stranded resources | Supervisor on exit → verify ownership, retire or recover | Separate cleanup status. Failed cleanup blocks completion |
| GP32 | T · D1 | Partial | Wrong hosted issuer | Hosted verifier only → require certificate, workflow and transparency bindings | Hosted verification. Local keys prove no hosted claim |
| GP33 | D · D1 | Open | Cross-context replay | Admission → require current actor, target and configuration | Protected comparison required. No delivery grant active |
| GP34 | D · D1 | Open | Second installation | Lifecycle authority → serialize grant and storage transitions | Durable history required. M2.6 gate failed |
| GP35 | L · D4 | Lab | False confidence | Isolated E, Fxx/Lxx and fault injection → compare to fixed oracles | Case observations. No general product authorization |

**Cost of deferral.** GP16 and GP28 leave possible omissions and late findings. Retain schema checks, the initial scan and review before reuse. Security and operations would need maintained scanners, DB updates, finding history and triage. Cost is medium to high with an availability dependency if gating releases. For GP27 and GP33 require current trust and reject unapproved destinations. Live revocation adds reliable distribution and recovery. GP34 needs an explicit single-use business case. Platform teams would have to operate durable coordination and recovery at high cost and block writes on state loss. See [M2.6](../../../docs/EN/maintainers/immutable-envelope-authorization.md#m26).

These are project choices. [SLSA provenance](https://slsa.dev/spec/v1.2/provenance), [OpenSSF checks](https://github.com/ossf/scorecard/blob/main/docs/checks.md), [OWASP SCVS](https://github.com/OWASP/Software-Component-Verification-Standard), [Cosign verification](https://github.com/sigstore/cosign/blob/v3.1.6/doc/cosign_verify.md) and [Kubernetes Pod Security Standards](https://kubernetes.io/docs/concepts/security/pod-security-standards/) inform the design. NIST SSDF and DORA provide secure development and technology risk context. This review establishes neither regulatory applicability nor certification.

## Bundle profile and validation status

The [CEL architecture decision](../../../docs/EN/maintainers/kyverno-cel-migration.md)
revises format exclusivity for the proposed migration: bundles remain canonical
for generation, CI verification and custody; official admission representations
require demonstrated authenticity and authorization. Classic retrieval alone is
no longer a blocker. The active ClusterPolicy route remains unchanged during
capability assessment; old bundle-only inventories do not prove absence for CEL.

The current pins configure Cosign 3.1.6 Sigstore bundles and Kyverno 1.19.2 `SigstoreBundle` consumers. The [security maintenance record](../../../docs/EN/maintainers/security-toolchain-refresh-validation.md) separates new validation from the historical observations below; hosted compatibility is pending until explicitly executed on this candidate. [Local compatibility run `run-De88fpWy`](../../registros/cosign_bundles_validation_EN.md) passed with strict inventory retrieval, and [hosted validation at `82728c5`](../../registros/pr15_review_EN.md) exercised OIDC, SCT and transparency. Local directed F07 subsequently passed in `run-xFGRe6X1`; hosted F07 remains pending. See the [operational record](cases/F07/record.md) for source hashes and acceptance limits. The earlier `run-De88fpWy` used Docker Engine 24.0.5/cgroup v1 with explicit `GP_CGROUP_V1_COMPAT=1`; it is not a campaign measurement. The classic v0.1.0 baseline and its retained executions do not prove the new profile.

The independent image-signature contract requires `https://sigstore.dev/cosign/sign/v1` for the expected digest. A signed SBOM, provenance or results statement cannot stand in for it. The remaining predicates, CycloneDX content, vulnerability threshold and authorization conditions are unchanged.

## Inputs, decisions and evidence

| Contract | Implemented check | Limitation |
|---|---|---|
| Service | Health, version/commit, deterministic synthetic quote and rejection of invalid inputs. | Not an actuarial engine; no personal data. |
| Image | `@sha256` reference, same image for scanning/signing/deployment, AMD64 platform. | Does not evaluate ARM or full multi-platform index semantics. |
| Vulnerabilities | Real Trivy report separate from SBOM; Conftest blocks HIGH/CRITICAL even without a fix. | Depends on identified components and available vulnerability information. |
| SBOM | Original CycloneDX JSON and Cosign attestation; signature, predicate type and matching subject. CI validates the unmodified official draft-07 schema before signing and after authenticating the exact bundle. Main component and nonempty component list remain additional laboratory requirements. | Official CycloneDX 1.7 schema validation in CI; selected-field admission checks do not establish semantic inventory accuracy/completeness. |
| Image signature | Cryptographic validity, the independent `https://sigstore.dev/cosign/sign/v1` predicate and trust configured for the selected lane. | A valid signature does not mean vulnerability-free or malware-free software. |
| Provenance | Expected subject, type and origin, with different build contracts in A and B. | No claim of SLSA Build L3 or isolation from complete builder compromise. |
| Results | Signed custom predicate, `golden-path-v1` policy, source and mandatory checks reporting PASS. | A statement by the authorized process, not VSA conformance or a replacement for direct verification. |
| Admission | Kyverno runtime, signature, SBOM, provenance and results rules in the protected namespace. | Covers laboratory resources/operations, not all cluster security. |

## Local development provenance: lane A

Kyverno image-verification caching is disabled so that **F13 → results issuance → local F07 rejection/restoration → L01 → F11 → image UPDATE** retrieves the relevant evidence. Trivy may reuse downloaded database/cache content, but each digest is analyzed separately and records its scanner version, database metadata and hash. The initial and replacement images have separate run labels and evidence directories under one laboratory builder. Source-level test results may be reused for the unchanged source; image reports and authorizations are not transferred to a different digest. These conditions serve the functional demonstration; campaign cache policy and paired ordering follow the experimental protocol.

The script creates a SLSA v1-shaped provenance statement with custom `buildType` `https://tfm-goldenpath.dev/buildtypes/local/v1`, signed with an ephemeral development key. It retains the declared repository, commit when available, run identifier and selected source-file snapshot. Without a Git repository, forty zeros identify an unavailable commit and `gitCommitAvailable` is false; the snapshot does not turn the sentinel into a real commit.

The local producer uses an explicit signing configuration with no public signing or transparency-log services and a local trust-root file without hosted CA/log material; the configured development public key is the trust anchor. Local Kyverno permits `keys.rekor.ignoreTlog: true` and `keys.ctlog.ignoreSCT: true` for this timestamp-free profile. Those exceptions do not authorize lane B.

This lane checks generation, storage, retrieval, signatures and consumption of the local contract. The same laboratory administration controls the environment and key, so it supplies neither hosted OIDC identity nor an independent guarantee about the statement or SLSA Build L3. See the [SLSA specification](https://slsa.dev/spec/v1.2/).

## Native GitHub provenance: lane B

The manual workflow builds and publishes both image candidates to GHCR. Two SHA-pinned `actions/attest` steps emit native build provenance as a **SigstoreBundle** for their respective digests. GitHub CLI checks each signature, exact workflow identity, OIDC issuer, repository, commit and source reference. The content validator then examines JSON from successful verification; it does not perform cryptography itself. Kyverno retrieves the bundle and enforces provenance conditions directly at admission. References: [GitHub CLI](https://cli.github.com/manual/gh_attestation_verify), [official action](https://github.com/actions/attest), [Kyverno and Sigstore](https://kyverno.io/docs/policy-types/cluster-policy/verify-images/sigstore/).

Image signatures and SBOM/results attestations use Cosign's default bundle representation and hosted signing configuration. All evidence policies use `SigstoreBundle`, while native provenance keeps its separate GitHub CLI verifier and content contract. B retains authenticated Sigstore trust material, exact OIDC identity/issuer, certificate trust, transparency and applicable timestamp/SCT verification. The active path no longer edits classic `.sig`/`.att` chain annotations. Matching formats do not establish matching trust or successful retrieval; these remain real integration checks. Lane A's identities and keys do not authorize B. The workflow is not an isolated reusable builder that automatically establishes SLSA Build L3.

## Custom results summary and acceptance order

Predicate type: `https://tfm-goldenpath.dev/attestations/verification-results/v1`. Its content includes `policyVersion`, `source`, `result`, `checks` and evidence references with SHA-256 hashes. The orchestrator generates it after mandatory prior checks and validators succeed. Generating JSON does not rerun those checks; trust depends on the authorized process that produces and signs it.

The design is **inspired by VSA's purpose** but uses a custom contract. It does not claim conformance to the [Verification Summary Attestation specification](https://slsa.dev/spec/v1.2/verification_summary). Admission is recorded after issuing the summary, avoiding a circular prerequisite. Kyverno retains direct signature, SBOM, provenance and configuration checks alongside the summary's outcome and policy.

F13 prepares all other evidence and omits only that summary. The preparation check records its absence, and the directed admission test must identify `tfm-results`/`require-results` as the rejection cause. After summary issuance, initial L01 must be admitted and respond correctly. F11 checks privileged input both early and through a directed update. Finally, L01's replacement receives its own signed summary and must pass admission, complete rollout on the distinct digest and preserve the quote response. These checks do not close the remaining catalogue or replace campaign measurements.

Local F07 runs after normal results authorization. It authenticates the complete
starting inventory, removes exactly the independent image-signature manifest and
requires a singleton `tfm-signature` rejection with the expected absence diagnostic.
It restores the original artifact before L01. `F07/result.json` is intermediate;
`F07-completed.json` records `DIRECTED_ACCEPTANCE_COMPLETE` only after successful
same-digest L01 admission/HTTP checks and observed Deployment/Pod digest checks.
Later F11 or replacement failures still prevent overall PASS. Hosted F07 is
`NOT_EXECUTED`; GHCR compatibility remains unproven. The [early CI F07/L04 record](cases/L04/record.md) describes the separate pre-results replacement check.

Kyverno 1.19.2's bundle verifier reports `no matching signatures found` both for missing predicates and some trust failures. F13 therefore requires exactly one identified `tfm-results`/`require-results` rejection (including its generated Deployment rule), valid bundle-only inventories captured before and after denial, with the original preflight revalidated before the request, absent results and present image-signature/SBOM/provenance predicates for the same digest. Other admission policies must pass, and L01 must subsequently admit that same digest after results issuance before the overall run can pass. Inventory parsing is structural evidence, not signature authentication. Additional rules, malformed or unavailable inventories and unrelated verification errors fail the test.

The [strict inventory retriever](../../scripts/download-bundle-inventory.mjs) replaces any assumption that successful Cosign download output contains every bundle. It performs read-only OCI referrer retrieval with bounded pagination/fallback, checks manifest/blob digests and sizes, validates all expected bundles and requires a matching second listing. It fails on unreadable, malformed, unsupported or changing inventory instead of interpreting missing output as missing results. Local HTTP is confined to A; GHCR uses a fixed repository pull scope. Retain `registry-inventory-before-results.json`, `registry-inventory-after-denial.json` and `registry-inventory-authorized.json` with their bundle arrays. Retrieval integrity is separate from cryptographic trust; see the [migration rationale](cosign-bundle-migration.md#strict-registry-inventory-retrieval).

The pre/post strict descriptor sets must also match; `F13-inventory-consistency.json` records that comparison. Added, removed or changed descriptors fail, while ordering is irrelevant. This assumes one controlled publisher and a fresh digest with no evidence mutation during the request. It is not an atomic snapshot and cannot exclude transient changes between observations; later same-digest L01 admission remains mandatory.

## Retained representation and evaluation boundary

Each image retains `image.bundle.json`, `sbom.bundle.json` and `results.bundle.json`; A also retains `provenance.bundle.json`. B's native GitHub provenance is retained in the full downloaded inventories. `attestation-inventory-before-results.json` records the F13 preparation state, and `bundle-inventory-authorized.json` records the authorized inventory. These raw files are distinct from the successful `verified-*-bundle.txt` verification reports and `verified-signature.json`, `verified-sbom.json`, `verified-provenance.json` and `verified-results.json` outputs consumed by the content validators. The saved bundles are independently authenticated with `verify-blob-attestation` against their digest and predicate; inventory parsing alone cannot replace that verification. The after-denial snapshot is `attestation-inventory-after-denial.json`; retain `bundle-profile-before-results.json`, `bundle-profile-after-denial.json`, `F13-early.json` and `F13-after-denial.json` with the original admission log. `development-public-key.pem` is retained for reproducible local verification; private keys remain excluded.

For Cosign evidence, `verified-bundle-statement.mjs` extracts content only after the saved bundle passes verification, into those same `verified-*.json` files. The content validator therefore checks the authenticated statement rather than output from a separate registry query. The extractor is not a cryptographic verifier. Native GitHub provenance keeps its successful GitHub CLI output and content checks.

The [dual hosted verifier](../../../docs/EN/maintainers/immutable-envelope-authorization.md#hosted-identity-and-limits) is an explicit code-only experiment. The ordinary workflow retains its existing verifier for each evidence type.

`evidence-profile.json` identifies `sigstore-bundle-v0.3`, digest, phase and predicates. It records configuration and structural observations, not an independent cryptographic verdict. Retain it with the original CycloneDX JSON, trust material and applied policies for the initial image and `L01-update/`. Exclude keys and credentials and verify the package's file hashes.

The twenty-scenario method is unchanged. R and G must use the same frozen source revision; R omits G's experimental signing, attestation and admission controls while keeping ordinary Kubernetes and functional checks. Freeze the adopted profile after pilot validation; do not combine classic development timings and bundle campaign measurements. Bundle adoption does not establish a higher SLSA level or full VSA conformance.

Hosted F07 compatibility is unproven after the [bounded investigation](cases/F07/hosted-compatibility.md). The prepared protocol experiment runs separately after normal hosted delivery and cannot establish admission rejection or restored L01 acceptance. Existing trust, caching, issuance and local F07 behavior are unchanged.

## Fresh CI gate and L04

`attestations_issue_delivery` performs scheduled signing; the read-only CI gate
retrieves a complete current inventory and authenticates each retrieved bundle
before accepting digest, predicate and lane-specific trust. Saved issuance bundles
or earlier positive reports cannot satisfy this gate. Results issuance repeats it
before authorization, then authenticates the resulting authorized inventory.
Native GitHub provenance uses the exact downloaded bundle with the existing
identity, source, certificate and timestamp checks.

After F11, the local replacement sequence is: scheduled signing → pre-results
F07 backup/removal → CI rejection → exact restoration → fresh CI verification →
normal results issuance/verification → L01 replacement admission, rollout and HTTP
checks shared with L04. Results may be absent during the negative attempt; SBOM
and provenance must remain valid. The new digest remains in the same run-owned
repository. Admission-mode F07 still requires all four evidence types.

Only exit 42 plus a complete inventory and authenticated non-target evidence
establishes `MISSING_IMAGE_SIGNATURE`. Trust, registry, transport and malformed
inputs are integration failures; unexpected acceptance is unfavorable. Recovery
retains both errors. `L04-result.json` and `F07-CI-completed.json` are written only
after successful positive control. These are linked records of one execution,
not extra scenarios or campaign measurements. See the [record and commands](cases/L04/record.md).

## Controlled F08 diagnostic

F08 changes one ECDSA signature value on the local replacement, preserving readable
DSSE/base64/DER, payload, verification material and other artifacts. The registry
receives a new bundle blob and manifest with recalculated descriptors; the original
signature referrer is unavailable during the negative check. Exactly one target
signature is required. No delivery control or trust policy is relaxed.

The gate retains `verificationFailure` (predicate, exit status and verifier rejection
versus execution error) without turning a failed verification into authorization.
F08 combines that fresh failure with strict current inventories, original acceptance,
unchanged trust, independent authentication of non-targets and a direct original/
variant cryptographic check. A threshold message alone is insufficient. Exact
restoration and fresh successful verification precede continuation. Directed
admission additionally requires cache disabled, unchanged policy specs, positive
server dry-run, singleton signature-rule rejection and eventual real L04 acceptance.
See the [record](cases/F08/record.md); hosted F08 remains NOT_EXECUTED.

## F05 / F06 / L03

The replacement now adds the pinned L03 fixture component. Full schema validity, laboratory content, authenticity, digest binding and the known component change remain distinct checks. F05 requires complete retrieval and authenticated non-targets; F06 retains exact donor bytes and a structured early subject mismatch, independently authenticating the donor against its original digest. Recovery precedes normal authorization. Directed admission follows results issuance and checks only the applicable SBOM rule. See [commands, evidence and limitations](cases/F05-F06-L03/runbook.md).

## F09 / F10 / L05

CI and admission now require the configured repository, exact revision, lane-specific
build type and builder. Local builder: `https://tfm-goldenpath.dev/builders/local-development`;
hosted builder: the exact configured workflow identity. These expected values come
from trusted run configuration. CI authenticates the exact bundle before fields;
F09 requires complete retrieval and all unrelated contracts valid; F10 requires
only the selected repository authorization property to fail. Other failures remain
integration errors. See the [oracle and procedure](cases/F09-F10-L05/runbook.md).
L05 selects two actual immutable revisions and exports their real source contents;
same-commit L01/L03 image evolution does not establish source-revision evolution.

## Post-issuance F13 / F14 results authorization

The existing preissuance F13/readiness observation is preserved as
`F13Preissuance`. After normal replacement results issuance, isolated local trials
remove only results (F13) or replay authentic successful laboratory P0 bytes with
P1 unavailable (F14). P1 remains `golden-path-v1`; P0 is explicitly
`laboratory-results-p0-fixture`, never a historical production policy.

Fresh authorized CI distinguishes `MISSING_RESULTS` from
`RESULTS_POLICY_VERSION_MISMATCH` only after complete retrieval and validation of
all unrelated evidence. Authentication of the exact raw bundle precedes content
checks. Additional invalid fields, duplicates and retrieval/verification errors
remain integration failures. Kyverno requires the same P1 and emits
`RESULTS_POLICY_VERSION` for its policy condition. A singleton results-rule denial
and complete isolation evidence are mandatory. Exact restoration, fresh CI,
same-digest L01 admission/rollout/HTTP complete each trial. See the
[oracle](cases/F13-F14/record.md) and [commands](cases/F13-F14/runbook.md).
Local live and hosted negative boundaries remain NOT_EXECUTED in this handoff.
The F09/F10/L05 gaps recorded by PR #26 remain open. The versioned laboratory
results predicate is retained; no full VSA conformance is claimed.

Hosted issuance retries only the observed GitHub ambient-OIDC JSON parse failure
before signing starts, up to three attempts with two/four-second delays. Each
attempt is retained as `<bundle>.signing-attempt-N.log`; `<bundle>.signing.json`
records the final command status. Existing/partial bundles, signing/publication
markers and other failures prevent retry. Signing success still requires the
normal cryptographic/content verification and CI gate. See the
[PR #27 failure audit](../../registros/pr27_hosted_oidc_failure_EN.md); the user reports subsequent normal hosted run `36746422169` succeeded at
`d66d223`. Its package was not audited in the F01/F02 increment and hosted
F13/F14 negative trials remain skipped.

## Static workflow acceptance: F01 / F02

The [workflow trials](cases/F01-F02/runbook.md) run the production Conftest policy
on an accepted inert L01 original and isolated F01/F02 variants. They require
exact structured diagnostics, preserve process errors separately and never run
candidate commands. The pinned YAML parser converts unquoted `on` to `true`;
event lookup handles both keys. The conservative pull_request_target prohibition
is not data-flow analysis. Full-SHA rules retain external Action/reusable workflow
scope and the local `./` exception. Ordinary CI still validates actual workflows.
Merge enforcement depends on external repository rulesets and trusted CI, not on
these tests alone. Static acceptance does not establish delivery authorization,
close live-integration gaps or add campaign observations.


## Runtime manifest comparisons

[F11/F12/L06](cases/F11-F12-L06/record.md) keep authorized image evidence constant.
F12 changes only the reference to the persisted original build tag; bounded
read-only resolution must match the backing digest on both sides of each trial.
Digest-scoped signature rules do not authenticate tag-only references. Their
matching scope, repository restriction and `mutateDigest=false` remain unchanged.
The fresh authorized CI gate authenticates the backing digest; L01/L06 provide
its legitimate admission and runtime controls. Rejection requires exact policy
attribution plus NotFound after CREATE or unchanged desired spec/identity after
UPDATE. Shared L01/L06 creation adds no scenario to the catalogue.

## Original SBOM vulnerability analysis

Delivery now generates the original CycloneDX inventory before analysis, then
runs pinned Trivy on that file with one preserved database snapshot. Raw reports
retain `ArtifactType=cyclonedx`. The report's Reference, RepoDigests and ImageID
must agree with the original SBOM and delivered digest; file hashes bind the
analysis receipt to both inputs. HIGH/CRITICAL remain blocking regardless of
correction availability. The receipt and image-specific hashes are rechecked
before successful results issuance, including across hosted prepare/finish. Conftest may report zero successes for multiple denials. Classification requires the expected input, namespace, exit status, complete rule accounting and the exact blocking findings in the original report. Authorization rechecks the clean decision and image association against those bytes.
A snapshot's DB and metadata hashes are checked before/after scans; preserve its
bytes outside Git to reproduce the recorded analysis. This establishes bounded
scanner evidence, not universal vulnerability absence or SBOM completeness.
[F03/F04/L02](cases/F03-F04-L02/record.md) use this shared path; negatives never
receive successful results or enter the protected namespace. Kyverno's evidence
contracts and trust remain unchanged; it does not run a vulnerability scanner.

## Single-delivery measurement boundary

The [paired R/G runner](paired-rg-measurements.md) is a separate coordinator over
shared delivery modules. It measures one independently built legitimate delivery
per arm, with explicit prepare/native-provenance/finish/cleanup phases. It does
not run the demonstration or scenario sequence. Service tests and G workflow
controls are measured; full laboratory regressions, infrastructure, cache
restoration and candidate-independent readiness are separate. Existing demo
preflight and missing-results readiness behavior remain available.

The new main-only `paired-rg.yml` identity is authorized exactly by its own
configuration, with the existing GitHub issuer, native builder and source checks.
R creates no G evidence. Schema `paired-rg-observation/v1` records monotonic/UTC
endpoints and incomplete observations; safe packaging distinguishes individual
measurement arms from scenario completion. Instrumentation is implemented;
development and the four-pair timing pilot are recorded in the
[merged review](paired-rg-pilot-review.md); human acceptance remains pending.

For [campaigns](paired-rg-campaign.md), the separate
`paired-rg-campaign-plan/v1` contract binds final source/configuration, balanced
positions and database/development receipts. `paired-rg-campaign-control/v1`
contains that plan and an explicit human authorization declaration with its own
schema and canonical plan hash. Publication validation is a separate receipt;
neither checksums nor successful delivery infer human authorization. Existing
observation/pair schemas remain v1, with campaign control references added only
for campaign records. Analysis rejects incompatible inputs and preserves originals.

The [manual lane A procedure](manual-task-calibration.md) reuses these same
production controls. Its preparatory oracles, participant actions and timing
records are separate from delivery authorization. F03 completion requires fresh
analysis of the actual corrected image and functional compatibility; F10 selects
an existing authorized artifact and freshly verifies its evidence; F11 retains
the explicit privilege restrictions. No manual event or elapsed-time record can
authorize a protected workload.

## P03 delivery execution profile

The [legitimate local path](../../../docs/EN/legitimate-delivery.md) uses the same
seven `CHECKS`, `golden-path-v1`, predicates and local trust. Successful receipts
bind source/configuration and image evidence; nonempty logs alone cannot authorize.
Provenance generation accepts a validated producer path, defaulting to the historic
`implementacion/scripts/demo.sh`; delivery-v1 declares and verifies
`implementacion/scripts/deliver.sh`. `legitimate-delivery-package/v1` describes
one delivery without scenario summaries. This archive profile is not a new signed
policy/predicate version. Hosted certificate, OIDC, transparency, native provenance
and authorized workflow paths retain their existing obligations.

The M1 candidate manifest (`candidate-evidence/v1`) binds the expected source, engine and delivery configuration to the retained stage records and initial/recovery lifecycle outcomes. Its verified custody report concerns one local package. Authenticity, release readiness and publication have separate fields.

## Independent consumer profile

The separately configured `consumer-v1` execution uses the same delivery modules.
Consumer source, workflow, tests and build inputs come from its own Git repository;
engine, policies, schemas and toolchain inputs remain engine-owned. The exact pin
and both committed snapshots are rechecked before authorization. Both signed
provenance and results carry the exact configured `node-http-consumer/v1` or `java-http-consumer/v1` binding, checked against
trusted execution configuration in CI and admission. Existing laboratory,
`delivery-v1` and hosted producer/authorization semantics remain unchanged.
See the [consumer quickstart](../../../docs/EN/consumer-quickstart.md) and
[exact validation](../../../docs/EN/maintainers/independent-consumer-validation.md).

### Opt-in Node quality boundary

`bin/deliver quality --consumer PATH` is a separate local/CI operation.
`src/quality-gate.mjs` reuses committed consumer/engine capture;
`src/quality-contract.mjs` validates scope, runner events and coverage;
`src/quality-reporter.mjs` serializes native Node events; and
`src/quality-runner.py` bounds execution, reaps owned descendants and inspects
outputs without following links. These modules are included by existing `src/`
source/sparse-export selection and have no import-time execution.
`service/quality-gate.json` already belongs to the selected consumer/build inputs;
no relaxation of `validateConfig` or committed-source checks is needed.

The gate preserves unsigned, run-bound evidence in a fresh directory. Coverage
has no new predicate, signed results check or Kubernetes admission effect. Existing
Node/Java delivery behavior and four independent authenticated evidence types
are unchanged. See [configuration, outcomes and limits](../../../docs/EN/consumer-quickstart.md#optional-test-and-coverage-gate).

### Bounded Java adapter

`src/consumer-profiles.mjs` maps only two fixed profiles. `src/java-toolchain.json`
pins the Java builder/runtime; initialization defaults to Node. Java requires the
fixed POM/Docker inputs, captures `src/main`, `src/test` and resources, excludes only
root `target/` consistently with Docker, and materializes builds from hashed
captured bytes. Binary resources carry explicit base64 encoding in build capture;
legacy UTF-8 captures remain compatible. `src/java-tests.py` owns a bounded test
container and immutable ID receipt; the delivery coordinator's cleanup invokes
its checked cleanup after interruption. No credentials or Docker socket are mounted.

The producer must be retired and absence confirmed before generated outputs are
inspected. Collection uses descriptor-relative `O_NOFOLLOW` opens and validates
opened objects; symlinks, hard links and nonregular entries are rejected, including
report roots/intermediate directories and JAR/POM artifacts. Limits: 10,000 entries,
32 directory levels, 64 MiB per artifact, 512 MiB artifact bytes total, 4 MiB per
report and 16 MiB report bytes total. Retained reports preserve original bytes,
mtime and hashes. These are starter bounds, not configurable Maven policy.

Retirement is attempted independently of execution/receipt/collection errors.
Errors stay nonzero, preserve the primary exception and never issue a successful
`java-tests.json`. `java-test-errors.json` is best effort on a full filesystem;
`java-test-work.json` identifies recovery work outside uploadable evidence. If
retirement cannot be confirmed, no generated output is collected and work/ownership
receipts remain for recovery. Cleanup requires exact ID, owner and pinned image;
a label alone cannot authorize deletion. Repeated cleanup confirms absence.

`src/java-test-reports.py` validates fresh Surefire XML and process success;
`java-tests.json` binds log, reports, resolved artifact hashes and toolchain.
The Java `unitTests` evidence entry hashes this receipt. Authorization revalidates
its retained files; Node retains TAP/log semantics. Maven versions are constrained
by the fixed POM, not claimed as a complete dependency lock. Runtime has no test
libraries. Namespace, port, security controls and 192 MiB limit remain fixed.

Java DB identity adds `schema: 2` and a `java` metadata/hash object; existing main-DB
identities remain schema 1. Required Java DB acquisition uses a fresh cache and
retained source/snapshot hashes. Both databases remain stable with updates disabled
through image inventory and SBOM vulnerability scanning. Large snapshots remain
outside the archive/Git; their identities and commands travel in evidence. Java
XML reports are included with internal package hashes. Profile/producer admission
conditions are exact equalities, never an either-profile authorization. Full local
acceptance and Java inventory coverage must follow the [validation record](../../../docs/EN/maintainers/java-consumer-validation.md);
[operator commands](../../../docs/EN/java-consumer-quickstart.md) do not imply execution.
