# Experimental immutable-envelope authorization — 1 November 2026

<a id="platform-review"></a>
### M2.7 · Platform review · 17 December 2026

**[D4=A approved on 29 December 2026](cloud-execution-plan.md#owner-decisions). Adoption remains blocked.** Wait for a maintained official verifier that enforces [D1](attestation-selection-contract.md) on a supported Kubernetes combination. The 17 December review found none. The experimental envelope digest E cannot replace the original authenticated statement identities. Keep the experiment and the legacy path isolated. No controller or version was adopted.

| Published component | Maintenance, compatibility and decision |
| --- | --- |
| [Kubernetes 1.38.0](https://github.com/kubernetes/kubernetes/releases/tag/v1.38.0) · 16 December | [Release branches](https://kubernetes.io/releases/) now list 1.36–1.38. The [1.35 schedule](https://github.com/kubernetes/website/blob/02afdd646ba6ed0ea74fcc304c434bd74be10f78/data/releases/schedule.yaml#L69-L80) starts maintenance mode on 28 December 2026 and ends support on 28 February 2027. [1.35.12](https://github.com/kubernetes/kubernetes/releases/tag/v1.35.12) is published. Review the lab pin 1.35.8 separately for patches and compatible kind images. |
| [Kyverno 1.20.0](https://github.com/kyverno/kyverno/releases/tag/v1.20.0) · latest stable | [Community support](https://kyverno.io/docs/installation/releases/) covers Kubernetes 1.34–1.37 with limited patches for critical bugs and high/critical vulnerabilities until 1.21 (estimated February 2027). [#18049](https://github.com/kyverno/kyverno/pull/18049) still [selects the newest](https://github.com/kyverno/kyverno/blob/v1.20.0/pkg/image/verifiers/ivpol/cosign/verifier.go#L483), leaving original statement selection unresolved. Keep 1.19.2 outside community patch support in isolated historical labs only. |
| [Sigstore Policy Controller 0.15.1](https://github.com/sigstore/policy-controller/releases/tag/v0.15.1) · latest stable | [Release policy](https://github.com/sigstore/policy-controller/blob/v0.15.1/README.md#support-policy) lists 1.27–1.29 with a testing caveat. [Tagged CI](https://github.com/sigstore/policy-controller/blob/v0.15.1/.github/workflows/kind-e2e-cosigned.yaml) covers 1.31–1.34. [Development CI on 1.35–1.37](https://github.com/sigstore/policy-controller/actions/runs/49347584184) and local E on 1.35.8 extend neither release support nor product compatibility. E selects envelope bytes. |

Neither verifier establishes support for 1.38. Reopen [M2.8](cloud-execution-plan.md#m27) only when a maintained release and a patched compatible pair can plausibly enforce exact authenticated statement selection. Test that counterexample first.

<a id="local-envelope"></a>
## Local experimental envelope authorization — December 2026

The owner authorized an opt-in implementation and a compatibility trial on maintained Kubernetes. The [Kyverno 1.20 statement-byte NO_GO](kyverno-cel-migration.md#m2-1) still applies to that original contract. Here trusted preparation selects the complete classic OCI DSSE blob. Repacking or re-signing can require a new preparation. Every replacement image needs four independent associations. A later unselected statement does not revoke the prepared delivery.

Stack #91 integrated the experiment at `46a4527`. Java [attempt 1](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/48607043021/job/149373323886) stopped on APT 502 then timeout. [Attempt 2](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/48607043021/job/150004629163) reached HTTP on `5ad3937`. These results belong to that historical tree.

Run `bash implementation/tests/integration/experimental-envelope-admission.sh --profile pair` in the locked development container. Fixed quotes-node ties service and engine to one HEAD, so the pair uses two consecutive independent Node consumer commits. The second adds a response header. The engine, configuration, local authority and checked Trivy DB stay fixed. Each digest earns its own seven checks and four signed originals. The supervisor owns both states until retirement. The installer reads both immutable publications back, installs the two exact policies and waits for readiness before enabling workloads. A partial failure stops installation and never replaces an existing tag.

Preparation and publication share a bounded reader for both states. It checks M1 ownership, rejects links and non-regular files, and checks file identity before and after each read. A changed state, incomplete second image or failed second policy stops the run before namespace opt-in. M1 retires both revisions together. If cleanup fails, use `bash bin/deliver cleanup ABSOLUTE_RECOVERY_DIRECTORY` with the reported path. A successful recovery preserves the original functional failure.

The L01 pair profile checks HTTP and the exact runtime digest for independently authorized I1 and I2. Replacing I1 with I2 must advance generation on the same Deployment and yield a new owning ReplicaSet and new Ready Pods. Inactive historical ReplicaSets may remain. I1 stays authorized. A different platform manifest needs a verified index link.

For each revision, reject the unprepared I3 UPDATE through `gp-envelope-deployments` and immediately compare the workload to its original baseline. Stop on any change. Repeat the comparison after `gp-envelope-pods` denies the I3 Pod server dry run. Check Deployment UID, generation and spec including the template, active ReplicaSet and Pod identities and owners, replicas, readiness, effective identity and digest. Each intact result in the nine cases now requires both checkpoints (`live-revision-after-update-and-pod`). Earlier results checked only after the pair.

Run the same supervisor with `--profile f13` for a fresh Node consumer and an empty owned registry. After CI-delivery (VERIFIED, exit 0), the authorized gate must return MISSING_RESULTS (42) with a complete inventory and only the authenticated image signature, SBOM and provenance. The trial compares referrer descriptors and discovery mode and requires MANIFEST_UNKNOWN at the classic tag on both sides. A transport or verification error fails the trial. Trusted preparation stops before any restricted CREATE. The request is NOT_EXECUTED. The positive counterpart issues real results on the same digest, requires all four verifications, admission, rollout, runtime digest and HTTP, then checks the four-E boundary by removing only the results association in memory. An invalid catalog establishes NO_GO for preissuance admission with this contract. The separate post-selection omit-results check and default Kyverno regression do not establish this denial.

Run these commands from the repository root on Linux AMD64 with the locked Cosign, Node, schema dependencies and Docker. Use a fresh private working directory. The trusted configuration names the local public key, trusted root, source, image, admission context and namespace. Associations name one canonical bundle and one classic envelope per requirement. Preparation verifies their signatures, subject, contents and correspondence and returns the SHA-256 needed by the renderer. The administrator retains that value in the trusted run context.

```bash
catalog_sha256=$(node src/envelope-authorization.mjs prepare "$config" "$associations" "$work/catalog.json" | jq -er .catalogSha256)
node src/envelope-authorization.mjs validate "$work/catalog.json" "$catalog_sha256"
node src/envelope-policy.mjs "$work/catalog.json" "$catalog_sha256" "$image"
bash implementation/tests/integration/install-envelope-tester.sh "$work/tools"
mkdir -m 700 "$work/runs"
python3 implementation/tests/integration/experimental-envelope-crypto.py \
  --tester "$work/tools/tester" --scratch-parent "$work/runs" --fixture synthetic
```

The last command exercises an isolated registry, the official tester, real local signatures and labelled synthetic predicates. Its development lifecycle retires owned resources after checking the result. If retirement fails, use the state path printed by the supervisor with `experimental-envelope-crypto.py --recover ABS_STATE`. The output catalog and downloaded tools from the explicit commands belong to the caller. No development dossier is produced. The PR links outcomes for each exact revision. Workload enforcement, hosted identity and adoption require separate decisions and tests.

The producer trial runs the same tester against the outputs of a real development delivery. It requires the complete pinned development environment. The seven mandatory checks must pass before any signed result can authorize admission.

```bash
bash implementation/tests/integration/experimental-envelope-delivery.sh --tester "$work/tools/tester"
```

### Opt-in local admission

From the repository root in the pinned Linux AMD64 development environment, run:

```bash
bash implementation/tests/integration/experimental-controller-trial.sh
bash bin/deliver local --admission-backend experimental-envelope
bash bin/deliver local --consumer "$consumer" --admission-backend experimental-envelope
```

The first command provisions and retires an owned kind cluster to test installation independently of application checks. Delivery binds the current workload namespace, source and digest to its trusted catalog. The Sigstore validating webhook authenticates the four selected envelopes. Kubernetes ValidatingAdmissionPolicy enforces the exact image reference and restricted Pod and Deployment settings. The mutating webhook excludes the protected namespace so a supplied tag stays visible. The coordinator waits for readiness, checks policy typing and submits restricted-actor dry runs before deployment. An installation or verification error stops the delivery.

Before creating the selected ClusterImagePolicy, the installer submits the same manifest as a server dry run. It records each attempt and retries only a refused TCP connection from the API server to the verified policy webhook Service. The actual policy is created once.

**D4 · NO_GO for adoption, checked 13 December 2026.** [Controller v0.15.1](https://github.com/sigstore/policy-controller/blob/v0.15.1/README.md#support-policy) lists Kubernetes 1.27–1.29 with limited testing. Its [kind tests](https://github.com/sigstore/policy-controller/blob/v0.15.1/.github/workflows/kind-e2e-cosigned.yaml) exercise 1.31–1.34. Neither list overlaps the [maintained branches](https://kubernetes.io/releases/) 1.35–1.37. The [release schedule](https://github.com/kubernetes/website/blob/main/data/releases/schedule.yaml) puts 1.35 end of life on 28 February 2027. [Chart 0.10.8](https://github.com/sigstore/helm-charts/blob/ac3cd6b417947f4c7f85d67b81ee47937ac3ca0f/charts/policy-controller/Chart.yaml) defaults to v0.13.1. The installer pins chart bytes, CRDs, image index, AMD64 image and controller v0.15.1 separately. A trial on 1.35.8 establishes compatibility only for the observed cases. [Kyverno 1.20](https://github.com/kyverno/website/blob/main/src/content/docs/docs/installation/releases.md) covers 1.34–1.37, but [#18049](https://github.com/kyverno/kyverno/pull/18049) orders verified statements by time. It cannot select the original statement bytes required by #87.

The ordinary development lifecycle retires the whole owned cluster, registry and private materials. After an interrupted delivery, use `bash bin/deliver cleanup "$absolute_state"` with the printed recovery receipt. Subsequent ordinary deliveries select Kyverno by omitting the backend option. The experiment adds one controller replica, CRDs, webhooks, native policies, one private classic manifest plus four envelope blobs per image, and one additional verification pass over the four local canonical bundles. Hosted identity, project release and cutover remain pending.

The experimental workflow checks the tested merge's ordered parents and combines its immediate diff with changes since the unique common ancestor with `origin/main`. For a native stack it follows up to eight merges (including the tested one), checking each lower tip, tree and ancestry back to that ancestor. It includes intermediate diffs even after reverts. The event SHAs and local Git objects suffice. Stack membership alone cannot prove which tree ran. Only explicitly listed experimental helpers get a narrower selection. An unknown input or uncertain comparison selects all four jobs. Only intentional omissions can bypass a dependency. A failed prerequisite blocks later trials.

Read the scope summary for the comparison, revisions and selected jobs. The shared CI profile is independent. For example, the maintainer decision in [#109](https://github.com/tfm-goldenpath/golden-path-lab/pull/109) still requires full shared CI, but a proven documentation-only stack needs just scope in this workflow. Changing the selector itself requires selection, producer, controller and admission.

<a id="admission-observations"></a>
### Read one completed admission job

**[O4=A](cloud-execution-plan.md#owner-decisions) · Diagnostics only.** The fixed matrix remains `PARTIAL`. F13 pre-issuance admission remains `NOT_EXECUTED` because no request was sent. Neither the later recovery nor the L01 denials establish that missing denial.

From the repository root on Linux, use Bash, the pinned Node and an existing
`gh` session. Start with **check annotations** for this [#182 admission job](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/52260393588/job/161630290728)
from `experimental-envelope.yml` if you have Checks read access.

```bash
set -o pipefail
gh api 'repos/tfm-goldenpath/golden-path-lab/check-runs/161630290728/annotations?per_page=100' \
  --paginate --jq '.[] | [.annotation_level,.message]' |
  node implementation/tests/integration/admission-observations.mjs --annotations \
    --run 52260393588 --job 161630290728 --attempt 1 \
    --expect-sha 14ca5e2f66573c0850a92b6177c16621e0232527 --view
```

Expect **PARTIAL (2)** even with three F13 and nine L01 observations.
`ANNOTATIONS_ONLY` and `NO_JOB_END` mean the source cannot prove completion,
exhaustiveness or authenticity. Keep the original order of all pages. The
reader accepts the entire sequence forward or reversed, up to 128 pairs.
Failure annotations add a gap. Free text never supplies decisions.

If your existing access permits reading the **job log**, use this alternative.
A 403 on logs can coexist with readable annotations. No permission change is needed.

```bash
set -o pipefail
gh api repos/tfm-goldenpath/golden-path-lab/actions/jobs/161630290728/logs |
  node implementation/tests/integration/admission-observations.mjs \
    --run 52260393588 --job 161630290728 --attempt 1 \
    --expect-sha 14ca5e2f66573c0850a92b6177c16621e0232527 --view
```

Open the printed loopback address on the same machine and select **EN**. Stop
with **Ctrl+C**. Omit `--view` for terminal output only. No log or artifact is
saved. If access fails, check Actions read permission and log expiry. An expired
log cannot be reconstructed from retired development evidence.

- **F13** separates missing results in CI, the unsent admission request
  (`NOT_EXECUTED`) and later recovery with four statements on the same digest.
- **L01** separates the I1 to I2 replacement from I3 UPDATE and Pod dry-run
  denials. The pair block supplies the two digests. Case rows only carry the
  decision and control. No I3 digest or independent per-row identity is available.

In Bash, inspect `echo "${PIPESTATUS[@]}"` immediately after the pipeline.
Expect `0 2` for annotations. Discard the reading if `gh` failed, even if a
partial page reached Node. The reader cannot see the upstream exit code.

For another job, check the job name, run and attempt with
`gh api repos/tfm-goldenpath/golden-path-lab/actions/jobs/JOB_ID --jq '[.name,.run_id,.run_attempt,.check_run_url]'`.
Take the check ID from `check_run_url` and update all references together. Use the
`checkout` SHA in the scope notice for `--expect-sha`. PR head and current main
can differ. Run, job and attempt are operator labels. The reader cannot
authenticate stdin, bind labels to it, verify signatures or grant permission.

For logs, use the full timestamped job stream with runner start, job name, native
`##[notice]` lines and end marker. Untimestamped continuations are inert.
Limits are 8 MiB, 50,000 lines, 64 KiB per line and 128 JSON notices of up to
4 KiB each. With a successful pipe, reader exits are **0 READ** for a complete
reading, **2 PARTIAL** for gaps or failures, **1 ERROR** for invalid input or
options. An expected denial can match. Neither READ nor a profile PASS settles
the job verdict. Check retirement separately. The fixed matrix stays PARTIAL.

### Reproduce the compatibility matrix

Run one profile at a time in the pinned checkout. Wait for successful cleanup and retirement before continuing. Each independent consumer pins the engine commit. The fixed profile runs the detailed admission matrix.

```bash
bash implementation/tests/integration/experimental-envelope-admission.sh --profile f13
bash implementation/tests/integration/experimental-envelope-admission.sh --profile pair
bash implementation/tests/integration/experimental-envelope-admission.sh --profile fixed
bash implementation/tests/integration/experimental-envelope-admission.sh --profile node
bash implementation/tests/integration/experimental-envelope-admission.sh --profile java
bash implementation/tests/integration/experimental-controller-trial.sh --retirement-drill
bash bin/deliver local --evidence-mode development
```

The supervisor and CI check the original observations against the run ID, checked-out engine commit, consumer, backend and image digests. For pull requests, compare the head with the synthetic merge SHA and tree in the scope check. A start marker never establishes completion. Missing, duplicate or contradictory observations after a successful producer cause an integrity error. A failed producer keeps its first error and a partial diagnostic. The fixed profile remains `PARTIAL` for its six explicit limits. Development success requires complete cleanup and `retained=false`. The originals cannot be recovered after retirement.

The independent retirement drill interrupts an installed controller trial before workload authorization, disconnects only that child from Docker during cleanup, and runs the normal M1 recovery command. It checks the original signal result, both cleanup outcomes, the disappearance of every receipted container and volume, and retirement of the private directory.

The fixed profile separates registry unavailability from a webhook timeout. It temporarily binds the owned Zot service to loopback, checks that its container ID and network address remain the same and restores its original configuration. The webhook must report a failed connection to that exact registry. Pausing Zot tests the webhook deadline separately. A generic timeout cannot satisfy the first case.

The original independent Node template was rejected by the vulnerability policy. A fixture-only Dockerfile edit was also rejected by source capture, which requires the consumer to match its pinned engine template. The candidate Node template applies the same five Alpine package pins already reviewed for the identical quotes-node base. Freshly initialized Node consumers receive those fixes. When pinning an existing consumer to this candidate, update its service Dockerfile from the candidate template and commit both changes before delivery. The profile continues to require exact source capture, all seven checks and real image-specific signatures.

| Scope | Oracle |
| --- | --- |
| Canonical local bundles and classic OCI layers | The official tester must accept the four original selections and reject a different selected E on the same candidate set. |
| Fixed quotes-node | Restricted actor, Pod and Deployment requests, generated Pods, rejected updates, evidence and runtime controls, rollout, deployed digest and HTTP. |
| Independent Node and Java | Separate consumer configuration and source revision; same engine commit; real mandatory checks, authorization and workload observations per profile. |
| F13 and L01 | Run the isolated f13 and pair profiles above. The fixed profile alone cannot close either case. |
| Hosted product identity | New issuance and admission NOT_EXECUTED. A local key on Actions still exercises local trust. |

An `ACCEPT` or `POLICY_REJECTED` observation must identify the request and its enforcing component. Registry or webhook failures and ambiguous denials are `INTEGRATION_ERROR`. Missing prerequisites leave dependent cases `NOT_EXECUTED`. The current PR lists the combination and exact tested SHA, including adverse observations. Development receipts can be retired after cleanup. GitHub's native logs provide a bounded summary; they cannot restore deleted originals.

Before each profile, add simultaneous growth on each physical filesystem once. The planning estimates are 5 GiB for scan and workspace, 1 GiB for temporary files and 8 GiB for Docker including the controller and layers (10 GiB for the pair). Preserve the 3 GiB reserve and 50,000 free inodes per device alongside M1 phase, time and quota checks. Before/after free space is a boundary observation, not peak usage.

The official signed index is labeled v0.15.1. The Linux AMD64 binary in that image records module version `v0.15.1+dirty` and commit `cc75baab1d34d3bae47bde7bd934bf79e5ca3afc`. The installer compares the startup log and runtime image ID with this artifact identity. Source reproducibility requires separate evidence.

The pinned controller installation and explicit removal completed on Kubernetes 1.35.8 with zero remaining controller resources. On the fixed product, candidate `89998ccd` matched 50 of 51 admission expectations. A legitimate dry run succeeded after the ready endpoint count reached zero. The current matrix records that draining interval independently and verifies disappearance of all serving Pods and endpoints before testing total controller loss. The Java image build received HTTP 503 from its signed Ubuntu snapshot before reaching admission. [Installation and removal](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/48510242126) · [Compatibility observations](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/48512026769) · [Current candidate and outcomes](https://github.com/tfm-goldenpath/golden-path-lab/pull/90).

The admission profile runs F13, L01, fixed, Node and Java sequentially, plus the retirement drill and default Kyverno regression. Select it with `-f profile=admission` on manual dispatch. The recovery probe records the first authorized dry run, exit code, elapsed time and a bounded public cause before M1 retires the originals. It checks the policy configuration and submits a directed runtime denial. On `417072ff`, total controller loss blocked admission. The first legitimate request after restoration succeeded in 144 ms with the same preparation, and the native control rejected the prohibited request. Registry and deadline recovery succeeded on their first attempts. The cause of the earlier failure at `c0568623` remains unknown. Each Java acquisition failure reports its phase, exit code and bounded cause before retirement. [Observed run](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/48573070635) · [Previous candidate and consumer results](https://github.com/tfm-goldenpath/golden-path-lab/pull/90).

On `b035f448`, the first legitimate request after the Deployment and endpoints became ready returned a TCP connection refusal to the owned webhook Service after 77 ms. The functional recovery probe allows up to four identical requests within 12 seconds, with delays of 1, 2 and 4 seconds only after that exact refusal. It records every attempt and the total duration before checking the directed denial. Policy, certificate, timeout and unknown errors stop immediately. Before interrupting the registry, server dry runs of the policy schema confirm that the API server can reach the same TLS service without admitting the workload or populating its verification cache. [Observed refusal](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/48580968201/job/149282699352).

The Java starter keeps the signed Ubuntu noble-security/main AMD64 index of 9 November 2026 for APT and libapt `2.8.4ubuntu0.1`. On `2773049c`, Trivy reported Ubuntu HIGH `CVE-2026-136270` for `libc-bin`, `libc6` and `locales` at `2.39-0ubuntu8.9`. The template pins these three packages to Ubuntu’s fixed version `2.39-0ubuntu8.13` using a second dated index, `20261210T150000Z`. Each transaction verifies the Ubuntu signature, package versions and SHA-256 values before offline installation. Transport failures allow at most two acquisitions per index. An unexpected package, bad signature or digest stops the build. On `c0546c75`, attempt 1 stopped before Surefire during Maven resolution. The second attempt on the same tree verified both Ubuntu materials, passed Java tests and completed the directed runtime recovery with the restricted actor. Its native recovery receipt recorded 248 ms. The workflow now gives each consumer its own reporting step to preserve the full case and cleanup notices. Consumers adopting this engine must commit the candidate template Dockerfile together with the new engine pin. [Trivy findings and original delivery](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/48586844270/job/149304212996) · [Current candidate](https://github.com/tfm-goldenpath/golden-path-lab/pull/90).

### Privilege and interruption checks

Before scaling the isolated controller, verify the pinned Role and ClusterRole, both bindings, the deployment writer and inherited grants across namespaces. Ask Kubernetes for effective access with 50 access reviews. These checks read authorization decisions without fetching secrets. The installer and trusted preparer share kind administrator credentials. They exercise different operations but have no separation of duties.

The controller can read individual secrets across namespaces, manage secrets in its namespace and patch ClusterImagePolicies and TrustRoots. These permissions exceed this local experiment’s needs. The deployment actor can write Pods and Deployments in the workload namespace. Check every active Pod in fixed, Node, Java and both L01 revisions, including after each rejected I3. Require the default account and a literal false for automatic API token mounting. Neither account should have direct secret access or administrative grants. Pod creation can still expose credentials through mounts or other accounts. Keep the namespace dedicated and free of unrelated secrets. Require narrower upstream grants and workload identity constraints before adoption.

In the fixed profile, after the separate server deadline, keep the owned registry paused and interrupt one restricted Pod CREATE server dry run after four seconds. Require the exact validating webhook's CREATE duration and count to confirm one interrupted call before its deadline, no additional acceptance, no persisted Pod and unchanged Deployment UID, generation and spec. A client timeout alone proves nothing. Restore the registry and check the first authorized request. This is an integration error under test. Interrupting the whole delivery during admission and live backend rollback remain untested. The separate retirement drill exercises M1 recovery. Starting a new Kyverno delivery checks the default path only.

Both monotonic times start immediately before CREATE. `clientElapsedMs` ends at client return or timeout, before reading metrics. `observationElapsedMs` ends at the first matching metrics change. The histogram delta `webhookMs` can exceed the client time if cancellation arrives later. Neither duration may exceed the observation time. Historical `elapsedMs` includes metrics collection.

On [Kubernetes 1.35.8](https://github.com/kubernetes/kubernetes/blob/v1.35.8/staging/src/k8s.io/apiserver/pkg/admission/plugin/webhook/validating/dispatcher.go#L172-L193), a cancelled context records a failed webhook duration but skips the [rejection counter](https://github.com/kubernetes/kubernetes/blob/v1.35.8/staging/src/k8s.io/apiserver/pkg/admission/metrics/metrics.go#L191-L203). First require established policy and transport series and one new calling error at the server deadline. Then require one slow failed call with no change in any rejection cause or code across two scrapes. Reject restarts, missing observations and inconsistent totals. Revalidate this alpha counter with every server change.

<a id="admission-readiness"></a>
<a id="admission-decision-for-owner-review--14-december-2026"></a>
### Historical admission review · 14 December 2026

The dated recommendations below predate the [product vote](cloud-execution-plan.md#owner-decisions). D2a limits GP-RC1 to local Linux AMD64 for fixed quotes-node, independent Node and bounded Java. Each profile still needs validation with supported admission.

**D1.** Keep four independent selections per image, one for each of signature, SBOM, provenance and results. The image digest identifies the subject. The OCI descriptor identifies the bundle. SHA-256 of the decoded, signed payload identifies the statement. **E** hashes the complete classic DSSE layer including its final newline. Re-serializing JSON proves neither original byte sequence.

| Choice | Consequence for one delivery | Recommendation |
| --- | --- | --- |
| Original signed statement | Stable across signatures over identical bytes. Requires an authenticated exact selector before field evaluation. | Preserve the [original requirement](attestation-selection-contract.md). NO_GO on the inspected releases. |
| Prepared E | The trusted administrator fixes source, image, trust, policy and scope before deployment. A changed envelope after signing or repacking requires fresh preparation. | Local opt-in only. Extra publication, lookup and policy per image. Owner must accept this identity change. |
| Newest or any favorable statement | A newer statement can displace an authorized older one. An unrelated PASS can hide a selected FAIL under existential matching. | Reject both. Neither binds the delivery choice. |

For E, identical duplicates and ordering cannot change the decision. A different authenticated object cannot replace, rescue or revoke the selected one. Require a fresh trusted decision on scope or policy change. Check warm and cold cache, missing selection and restoration under that decision. Registry failures are integration errors. Continuous revocation and freshness checks are outside the contract. Native hosted verification still lacks a binding to original E and certificate together. See [the observed boundaries](#m2-review).

**D2.** Keep the [local GP-RC1 scope](cloud-execution-plan.md) with seven mandatory checks, four authenticated requirements and supported admission. Exclude general Java support, untested platforms, production clusters, hosted trust, signed quality results and continuous runtime vulnerability detection.

**D4.** [Kubernetes maintenance](https://github.com/kubernetes/website/blob/f8458564efbde1604328cd5aedae469cd133138a/data/releases/schedule.yaml) covers 1.35, 1.36 and 1.37 until 28 February, 28 June and 28 October 2027 respectively. The lab pins 1.35.8. The 1.35 branch enters maintenance mode on 28 December 2026. A supported minor still needs patch review.

| Option | Support and observation | Operations, risk and exit | Decision |
| --- | --- | --- | --- |
| [Kyverno 1.19.2](https://github.com/kyverno/kyverno/releases/tag/v1.19.2) ClusterPolicy | Historical lab passes on 1.35.8. Already outside the [community patch schedule](https://github.com/kyverno/website/blob/1507de9f1cb8600adb5e41730000b2f7dbd6b0e2/src/content/docs/docs/installation/releases.md). | Existing cluster admission privileges and lowest change cost. Freeze to disposable labs now. Isolate or retire before further exposure. | NO_GO for supported delivery. |
| [Kyverno 1.20.0 CEL](kyverno-cel-migration.md#m2-1) | Supported on 1.34–1.37 until 1.21, estimated February 2027. #18049 selects newest. #18164 and #18228 confirm legacy enforcement ends. | Requires rewriting policies and validating new permissions on a separate cluster. [Development code](https://github.com/kyverno/kyverno/blob/b88eb2242c51e92b01fdb3fdb8e4cee2c3f21fe5/pkg/image/verifiers/ivpol/cosign/verifier.go) still selects newest. | NO_GO for exact selection. Do not upgrade in place. |
| [Policy controller 0.15.1](https://github.com/sigstore/policy-controller/releases/tag/v0.15.1) plus native workload policy | Release matrix and chart details above. [Upstream main](https://github.com/sigstore/policy-controller/blob/36603894f3b34cb6efe7d481a16931e4d346f745/README.md#support-policy) documents CI through 1.34 for 0.15.x. [#2040](https://github.com/sigstore/policy-controller/pull/2040) moved only some tests forward. [Three development jobs](https://github.com/sigstore/policy-controller/actions/runs/49347584184) passed on 1.35–1.37. | Extra controller, CRDs, secret access and webhook lifecycle. Chart 0.10.8 defaults to 0.13.1. The [installer](../../../src/envelope-controller.py) overrides the image by digest. Retire the isolated cluster. | NO_GO for adoption. Neither those jobs nor our 1.35.8 experiment extend release support. |
| Native workload rules alone | Can restrict image and runtime settings. No registry-backed authentication of the four selected objects. | Small operational footprint. Removing the verifier loses a required check. | NO_GO as a substitute. |
| Defer migration | No qualifying released selector or supported E combination identified. | Keep development isolated. Evaluate replacements alongside the last protected environment. Switch only after negative, cache, privilege and rollback tests. | Recommended. Block GP-RC1 and keep the default unchanged. |

**Security review before reuse.** [Kyverno 1.19.2](https://github.com/kyverno/kyverno/blob/v1.19.2/go.mod), [1.20.0](https://github.com/kyverno/kyverno/blob/v1.20.0/go.mod) and [policy-controller](https://github.com/sigstore/policy-controller/blob/v0.15.1/go.mod) embed Cosign 3.1.2, 3.1.3 and 3.0.5 respectively. Updating the standalone CLI cannot patch those libraries. [Cosign advisories](https://github.com/sigstore/cosign/security/advisories) cover CLI 3.1.4 through 3.1.5, fixed in 3.1.6. Retain the independent [signature predicate check](https://github.com/sigstore/cosign/security/advisories/GHSA-8984-84r5-8mvx) and review classic format, timestamp and local registry exposure. [Helm advisories](https://github.com/helm/helm/security/advisories) cover 4.3.1, fixed in 4.3.3. Pinned chart bytes limit input exposure. Review archive handling, credentials and cache separately. A version match prompts reachability checks. It does not demonstrate an affected execution. Require a dedicated security refresh before any candidate.

<a id="supported-strategy"></a>
### M2.5 · Supported admission strategy · 15 December 2026

**Recommendation at the time.** Defer adoption. Use the [version and support table](#admission-readiness) above with the [updated security assessment](security-toolchain-refresh-validation.md#m25). The common test for all options is one owner-approved selection per delivery, four independent authenticated requirements per digest, and equivalent protections on CREATE and UPDATE. Keep hosted identity separate. Evidence of deploying a workload establishes only that particular case.

| Route | Selection, contradictions and cache | Operation, maintenance and residual risk | Decision |
| --- | --- | --- | --- |
| Legacy Kyverno ClusterPolicy | Separate predicates on the same digest. Per-policy matching lacks exact selection. Even with verification caching disabled, competing valid statements and repacking remain unresolved. | Existing installation and cluster-wide admission privileges. Least immediate change, highest exposure to unpatched code. Preserve a working protected lab while testing replacements separately. | **GO** for restricted regression only. **NO_GO** for GP-RC1. |
| Kyverno CEL / ImageValidatingPolicy | Newest wins regardless of the prepared object. Re-signing or conflicting statements can change the winner. Cache expiry cannot fix that ordering. | Maintained minor, familiar operations and Kyverno dependencies. Rewrite five policies, audit permissions and establish cold and warm behavior on a fresh cluster. Legacy objects cease enforcement on upgrade. | **NO_GO** until an exact selector passes the same tests. |
| Sigstore Policy Controller + native policies | Local E binds all four. Reversed order and duplicates preserve selection. Repacking requires new preparation. Warm and restarted controllers reject the wrong E. No continuous revocation or native hosted binding. | Extra replica, CRDs, webhook, policy and four published blobs per image. Chart and image updates are separate. Excess secret access and lack of released support persist despite successful local recovery. | **NO_GO** for adoption. Keep the explicit experiment isolated. |
| Independent delivery authorization (historical option D) | Verify originals before issuance. Kubernetes must independently authenticate the decision and compare the actual request. Exact selection, replay protection, rotation and hosted binding need proof. | Potentially less controller-specific policy code. Adds a trusted issuer, key custody, an independent verifier, availability and revocation state. No supported end-to-end implementation identified or measured. | **EVIDENCE_REQUIRED** for a bounded feasibility check. No implementation authorized. |

#### What D would need to prove

1. An independent verifier checks the image signature, SBOM, provenance and results against one digest and the seven required controls. Evaluate the selected bytes under the approved policy before issuance. An unrelated PASS cannot override failure. Identical duplicates and reordering must be harmless. Retain the selected identities so a verifier can audit all four. Under E a changed envelope requires new preparation.
2. A separate authority with protected, rotatable keys signs a short-lived grant. Bind issuer, audience, destination cluster and namespace, workload identity and template, allowed operation, image digest, consumer, source, engine, configuration, policy revision, four selections, unique delivery ID and validity interval. Only an independently authorized identity can revoke it. Explicitly decide whether trusting the issuer for upstream facts satisfies D1. Compromise could authorize an otherwise invalid delivery.
3. At admission, independently verify signer, signature, audience, time, revocation and every relevant request field. Deny missing or stale authority, substituted targets and replay. Permit only approved controller-created descendants and idempotent retries within that rollout. Scope cache keys to the grant, policy and target and expire on rotation, revocation or deadline. Fail closed if status cannot be established. Keep runtime constraints independent.
4. [Native policies](https://kubernetes.io/docs/reference/access-authn-authz/validating-admission-policy/) can evaluate the request and parameters. The [documented CEL libraries](https://kubernetes.io/docs/reference/using-api/cel/) do not establish external signature verification. An editable annotation or a PASS statement is insufficient. Require a supported verifier and test key loss, issuer outage, forged parameters, replay, stale cache, rollback and issuer/certificate binding before considering hosted trust.

#### Temporary isolation and protected transition

**Implemented** · Use the owned kind cluster, dedicated namespace, local ephemeral credentials and private lab registry. Verify actual Pod accounts and disabled token mounts. Retire only owned state through M1 and check recovery separately. **Observed** · Access reviews expose shared kind administration and broad controller privileges. Successful first requests after restoration and a fresh Kyverno run cover only recovery and a new delivery. **Required before wider use** · Exclude untrusted operators, workloads, production access, third-party secrets and external registry writers. Enforce operator/preparer separation, minimal grants, mount restrictions and patched infrastructure. These restrictions are not all enforced automatically.

Map [the five active policies](../../../implementation/policies/kyverno/render.py) before changing any cluster. Preserve `tfm-runtime` including ephemeral containers, then map `tfm-signature`, `tfm-sbom`, `tfm-provenance` and `tfm-results` individually. On a separate supported stack, compare real allows and directed denials for Pods, generated Pods and Deployment changes. Include wrong identity, digest, one missing proof at a time, conflicting objects, order, cache, deadlines, loss of a verifier and recovery. Require attributable results with identical controls and an approved transition rehearsal. A policy object's presence cannot demonstrate enforcement.

Keep the old protected target intact until the new target enforces every gate. Freeze changes during cutover. On failure stop new writes, route back only to a still-protected approved target, and recheck negative and positive probes. If neither target qualifies, keep writes blocked. Remove the old controller and credentials only after verifying the new path and rehearsing reversal. Never switch automatically. Hot rollback and full delivery interruption remain untested.

<a id="m26"></a>
### M2.6 · Can admission enforce one delivery? · 16 December 2026

**Gate A did not pass.** NO_GO for the configurations below. A stronger deletion protocol remains INCONCLUSIVE. None earned GO_FOR_BOUNDED_EXPERIMENT. Kyverno CEL and Sigstore Policy Controller had no newer stable release on the review date. Prefer a supported direct selector if one ships. Independent delivery authorization would add key custody and durable lifecycle state even if the cluster could check a signed grant today. [Proposed contract and conditions to reopen](attestation-selection-contract.md#delivery-authorization-v1).

#### A counterexample at the storage boundary

Consider a legitimate signed CREATE for one exact Deployment. Give the verifier perfect signature, issuer, target, template and time checks. These are reasoning cases against published interfaces, without trial traffic.

1. Admission allows A. A later check or a storage failure prevents persistence. Consuming the grant on admission breaks a valid retry. A dry run must have no delivery effects. See [Kubernetes side effects](https://kubernetes.io/docs/reference/access-authn-authz/extensible-admission-controllers/#side-effects) and [final validation and idempotence](https://kubernetes.io/docs/concepts/cluster-administration/admission-webhooks-good-practices/).
2. Keep the grant usable. A persists, the object is deleted, then the same grant and bytes arrive before expiry. Both CREATEs lack an old object. An unused-looking token, image, admission request ID or cached allow cannot prove this is a retry. The new UID represents a second installation. An eventually consistent replica may also miss a completed revocation.
3. Close before delete and require a live read. Two requests can pass before closure. One persists. After deletion the delayed second write can find the name free again. [Validation precedes storage][d-store]. [CREATE checks absence][d-etcd] of the target key, without comparing a separate permission record. A [timeout][d-timeout] does not prove all work drained. UPDATE with a required previous UID and revision can use optimistic concurrency on the same object. It cannot guard that CREATE.

Denying deletes to the deployer helps. A permanent ban, pre-creating all targets for UPDATE only, or assuming a trusted deployer changes the requirement. To reopen A, show a supported barrier across writers, deletion, namespace turnover, garbage collection and recovery, including a delayed write after revocation. A protected state machine with reconciliation might supply it. Operating that service would require a separate mandate, durable storage, fencing, backups, on-call support and an independent security review.

#### Capability matrix

Checked on the date above against release metadata, tagged source, schemas and upstream tests. Recheck `GET /repos/{owner}/{repo}/releases/latest` and compare the linked paths at any successor tag. Use the named Kubewarden policy release and the pinned Google API revision. Maintenance is distinct from compatibility. [Supported Kubernetes branches][d-support] are 1.35–1.37. The [lab exposure](security-toolchain-refresh-validation.md#m25) remains on kind 0.33.0 / 1.35.8. No binaries installed or privileges exercised for D.

S = SUPPORTED primitive, P = PARTIAL, U = UNSUPPORTED in this composition, ? = UNKNOWN. Issuer and image refer to the object actually verified. Signature means a delivery grant. Cluster needs a trusted target identity, NS means namespace, workload includes configuration, C/U means CREATE versus UPDATE. Retry includes a lost response. Cache means safety under stale data. Separate means independent of the deployer. Pods includes proving ancestry. A field comparison alone earns no replay credit. For the image-only rows, U under Signature means they verify the image but have no separate grant input. Rotation ratings cover key replacement and its propagation.

| Route | Signature | Issuer | Audience | Cluster | NS | Workload | Image | C/U |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| VAP | U | U | U | P | S | S | S | S |
| JWT + VAP | S | S | S | P | S | S | S | S |
| Kyverno IVP | P | S | P | P | S | S | S | S |
| Policy Controller + VAP | P | S | P | P | S | S | S | S |
| Gatekeeper + JWT | S | S | S | P | S | S | S | S |
| OPA + live GET | S | S | S | P | S | S | S | S |
| Ratify + Gatekeeper image template | U | S | U | U | U | U | S | P |
| Kubewarden image policy | U | S | U | U | U | U | S | P |
| Connaisseur | U | S | U | U | U | U | S | P |
| kubectl sigstore | P | S | U | U | P | P | P | U |
| Binary Authorization v1 | U | S | U | P | P | U | S | U |

| Route | Time | Replay | Retry | Revoke | Rotate | Cache | Separate | Pods |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| VAP | U | U | P | P | U | P | P | P |
| JWT + VAP | P | U | P | P | P | P | P | P |
| Kyverno IVP | S | U | P | P | P | P | P | P |
| Policy Controller + VAP | P | U | P | U | P | P | P | P |
| Gatekeeper + JWT | S | U | P | P | P | P | P | P |
| OPA + live GET | S | U | P | P | P | P | P | P |
| Ratify + Gatekeeper image template | U | U | U | U | P | P | P | P |
| Kubewarden image policy | U | U | U | U | P | P | P | P |
| Connaisseur | U | U | U | U | P | P | P | P |
| kubectl sigstore | U | U | U | U | P | ? | U | U |
| Binary Authorization v1 | U | U | U | P | P | ? | P | P |

#### Release evidence and operating cost

Each row is **NO_GO** for the described path, including a live GET without a write barrier. Support outside the cited combinations is UNKNOWN. Access describes source or chart grants, subject to effective RBAC verification. Costs are relative estimates. For every path keep the protected target intact, freeze writes and follow the [transition checks](#supported-strategy) before withdrawing any experimental binding, webhook, credentials or external dependency.

| Released option and maintenance | Verification and scope | Dependencies, privilege, cache and residual risk |
| --- | --- | --- |
| [Kubernetes 1.37.4][d-k] · maintained | [VAP](https://kubernetes.io/docs/reference/access-authn-authz/validating-admission-policy/) compares request, old object and parameters. [CEL](https://kubernetes.io/docs/reference/using-api/cel/) has no grant signature verifier. [JWT authentication][d-auth] adds issuer, signature, audience and claim mapping. | Low incremental VAP cost, higher with API server trust changes and issuer/JWKS. ID tokens are bearer credentials without individual revocation. [Parameter lookup][d-param] can reuse a positive informer entry even with a fallback on miss. Protect mappings, parameters, bindings and impersonation. |
| [Kyverno 1.20.0][d-ky] · 1.34–1.37 | [ImageValidatingPolicy](https://kyverno.io/docs/policy-types/image-validating-policy/) offers [request, time and HTTP][d-ivp]. A signed predicate could carry fields. The [selector][d-new] and [order test][d-newtest] still choose newest in Kyverno CEL. | Medium. Registry, [webhook administration][d-kyr] and policy rewrite. [Cache key][d-kycache] uses image, attestors and attestation definition. Neither this nor a separate GET records a committed delivery. |
| [Sigstore 0.15.1][d-pc] + VAP · release table through 1.29 with caveat | [Policy Controller](https://docs.sigstore.dev/policy-controller/overview/) verifies E locally. [Policy output][d-pco] exposes digest and optional metadata, omits payload bytes from outer JSON. VAP cannot authenticate a link to a separate webhook decision. | High. CRDs, trust roots, registry, [secret reads and policy writes][d-pcr]. Optional [image and policy cache][d-pcc] lacks a delivery epoch. Newer CI coverage does not extend Policy Controller support. |
| [Gatekeeper 3.24.0][d-gk] · current and previous minor, assumes supported Kubernetes | Embedded OPA 1.23.0. [JWT verification][d-jwt] can check issuer, audience and dates. Require the claims, algorithm and trusted key explicitly. [Synced inventory][d-sync] is eventual. | Medium. [Broad reads and VAP writes][d-gkr]. [Chart defaults][d-gkc] include Ignore, external data cache 3 min and disabled http.send. Fail closed and disable stale responses. Neither resolves the persistence race. |
| [Plain OPA 1.23.2][d-opa] · maintained alternative, exact cluster matrix unknown | [JWS checks][d-jws] plus Rego request comparisons and [HTTP][d-http] can read protected state with TLS and inter-query caching off. OPA excludes using http.send for side effects. | High. Operate webhook TLS, policy distribution, narrow state reads and network access. No atomic link between GET and commit. A separate lifecycle authority remains unproven. |
| [Ratify 1.4.9][d-r] + Gatekeeper · [requires Kubernetes ≥1.30 and Gatekeeper ≥3.18][d-rqs], [AKS CI][d-rci] includes 1.35.5 with 3.22.2 | [Notation issuer template][d-rt] sends Pod image keys, including init and ephemeral. The separate [Cosign verifier][d-rc] checks subject. Same image under another rollout yields the same lookup. | High. OCI, provider, [secret reads and Provider writes][d-rr]. [Two 10 s caches][d-rv] plus Gatekeeper. Certificate revocation cannot retire one delivery. |
| [Kubewarden 1.39.0][d-kw] + [verify-image-signatures 1.0.15][d-kwp] · [chart][d-kwchart] accepts ≥1.19 | [Policy][d-kwread] checks configured image matches and signers. No match passes. Signed image annotations stay the same on recreation. | High. Wasm policy distribution, OCI, [webhook writes][d-kwr] and [60 s verification cache][d-kwc]. Chart constraint alone gives no tested support range. |
| [Connaisseur 3.14.1][d-con] · active, exact matrix unknown | Image trust pinning. [Child approval][d-child] can skip re-verification. It lacks delivery identity. | Medium. Registry, [secret and workload reads][d-conrole], [Redis default 30 s][d-redis]. Disabling child approval leaves Pod-only verification, so a Deployment can pass while its Pods fail. |
| [k8s-manifest-sigstore 0.5.4][d-man] · February 2024, current support unknown | [Resource verification][d-manv] compares signed content with configurable exclusions. A client can skip the CLI. | Low client cost. Independent enforcement would need another verifier. No supported server lifecycle established. |
| [Google Binary Authorization v1][d-ba] · managed schema, no local kind enforcement shown | Attestor keys and image occurrences. Cluster, namespace or service account rule selection does not bind a unique installation. | High platform change. Requires cloud IAM, attestors and occurrence reads. No local rollback equivalent. Only the API contract was reviewed. |

**Dependency screen.** [Kubernetes][d-kmod] declares go-oidc 2.5.0, go-jose v2.6.3 and cel-go 0.29.2. Kyverno and Policy Controller embed Cosign 3.1.3/3.0.5 respectively, covered by the [M2.5 advisory review](security-toolchain-refresh-validation.md#m25). [Gatekeeper][d-gmod] and [plain OPA][d-omod] reference jwx 3.4.0. [Ratify][d-rmod] uses OPA 1.18.2, Notation-Go 1.3.2 and Cosign 2.6.4. [OPA set evaluation][d-ogh] affects both embedded OPA ranges through 1.23.1. Assess actual Rego usage. Updating a CLI leaves those copies unchanged.

[Kubewarden][d-kwmod] uses Rust sigstore 0.15.0. Release 1.39.0 fixes [TLS rotation][d-kwgh]. [Connaisseur][d-cmod] uses Cosign 2.6.5 and Notation-Go 1.3.2. The release addresses [updates during deletion][d-cgh]. The [manifest plugin][d-mmod] pins Cosign 2.2.1 and Kubernetes API 0.28.3. Ratify, Policy Controller and the plugin fall within the [legacy Cosign advisory][d-cosgh] ranges. Distinguish legacy JSON from unaffected protobuf verification. Managed internals, binary reachability and residual CVEs are UNKNOWN. Check the exact deployed images before any trial.

A [SLSA v1.2 verification summary](https://slsa.dev/spec/v1.2/verification_summary) reports a verifier's policy decision for artifacts. It grants no exclusive right to install one revision. We claim no VSA conformance. The [specification source][d-vsa] and the references below are review inputs. No cryptographic or admission result for D follows from them.

[d-k]: https://github.com/kubernetes/kubernetes/releases/tag/v1.37.4
[d-kmod]: https://github.com/kubernetes/kubernetes/blob/v1.37.4/go.mod
[d-store]: https://github.com/kubernetes/kubernetes/blob/v1.37.4/staging/src/k8s.io/apiserver/pkg/registry/generic/registry/store.go#L569-L594
[d-etcd]: https://github.com/kubernetes/kubernetes/blob/v1.37.4/staging/src/k8s.io/apiserver/pkg/storage/etcd3/store.go#L297-L336
[d-timeout]: https://github.com/kubernetes/kubernetes/blob/v1.37.4/staging/src/k8s.io/apiserver/pkg/server/filters/timeout.go#L117-L147
[d-param]: https://github.com/kubernetes/kubernetes/blob/v1.37.4/staging/src/k8s.io/apiserver/pkg/admission/plugin/policy/generic/policy_dispatcher.go#L344-L367
[d-support]: https://github.com/kubernetes/website/blob/fb6f79ec4d7a599f0f6aee7c707ec3c0f48aa986/data/releases/schedule.yaml
[d-auth]: https://github.com/kubernetes/website/blob/fb6f79ec4d7a599f0f6aee7c707ec3c0f48aa986/content/en/docs/reference/access-authn-authz/authentication.md#L407-L653
[d-ky]: https://github.com/kyverno/kyverno/releases/tag/v1.20.0
[d-ivp]: https://github.com/kyverno/kyverno/blob/v1.20.0/pkg/image/verification/evaluator/compiler.go#L227-L310
[d-new]: https://github.com/kyverno/kyverno/blob/v1.20.0/pkg/image/verifiers/ivpol/cosign/verifier.go#L421-L509
[d-newtest]: https://github.com/kyverno/kyverno/blob/v1.20.0/pkg/image/verifiers/ivpol/cosign/timestamp_test.go#L174-L197
[d-kycache]: https://github.com/kyverno/kyverno/blob/v1.20.0/pkg/image/verification/cache/client.go#L96-L129
[d-kyr]: https://github.com/kyverno/kyverno/blob/v1.20.0/charts/kyverno/templates/admission-controller/clusterrole.yaml#L32-L51
[d-pc]: https://github.com/sigstore/policy-controller/blob/v0.15.1/README.md#L133-L150
[d-pco]: https://github.com/sigstore/policy-controller/blob/v0.15.1/pkg/webhook/validator_result.go#L36-L125
[d-pcr]: https://github.com/sigstore/policy-controller/blob/v0.15.1/config/200-clusterrole.yaml#L54-L77
[d-pcc]: https://github.com/sigstore/policy-controller/blob/v0.15.1/pkg/webhook/cache.go#L33-L56
[d-gk]: https://github.com/open-policy-agent/gatekeeper/blob/v3.24.0/docs/Release_Management.md#L49-L63
[d-gkr]: https://github.com/open-policy-agent/gatekeeper/blob/v3.24.0/charts/gatekeeper/templates/gatekeeper-manager-role-clusterrole.yaml#L21-L56
[d-gkc]: https://github.com/open-policy-agent/gatekeeper/blob/v3.24.0/charts/gatekeeper/values.yaml
[d-gmod]: https://github.com/open-policy-agent/gatekeeper/blob/v3.24.0/go.mod
[d-sync]: https://github.com/open-policy-agent/gatekeeper/blob/v3.24.0/website/docs/sync.md#L31-L78
[d-jwt]: https://github.com/open-policy-agent/opa/blob/v1.23.0/v1/topdown/tokens.go#L1085-L1178
[d-jws]: https://github.com/open-policy-agent/opa/blob/v1.23.2/v1/topdown/tokens.go#L1085-L1178
[d-opa]: https://github.com/open-policy-agent/opa/blob/v1.23.2/docs/docs/kubernetes/index.md#L54-L64
[d-omod]: https://github.com/open-policy-agent/opa/blob/v1.23.2/go.mod
[d-ogh]: https://github.com/open-policy-agent/opa/security/advisories/GHSA-3286-9922-cjp3
[d-http]: https://github.com/open-policy-agent/opa/blob/v1.23.2/docs/docs/policy-reference/builtins/http.mdx#L9-L92
[d-r]: https://github.com/notaryproject/ratify/releases/tag/v1.4.9
[d-rqs]: https://github.com/notaryproject/ratify-web/blob/85b750a4f6958b03fb771f62b6b04777e13e12bf/versioned_docs/version-1.4/quick-start.mdx#L11-L12
[d-rci]: https://github.com/notaryproject/ratify/blob/v1.4.9/.github/workflows/run-full-validation.yml#L28-L49
[d-rt]: https://github.com/notaryproject/ratify/blob/v1.4.9/library/notation-issuer-validation/template.yaml#L23-L73
[d-rc]: https://github.com/notaryproject/ratify/blob/v1.4.9/pkg/verifier/cosign/cosign.go#L235-L280
[d-rr]: https://github.com/notaryproject/ratify/blob/v1.4.9/charts/ratify/templates/ratify-manager-role-clusterrole.yaml#L242-L258
[d-rv]: https://github.com/notaryproject/ratify/blob/v1.4.9/charts/ratify/values.yaml#L112-L143
[d-rmod]: https://github.com/notaryproject/ratify/blob/v1.4.9/go.mod
[d-kw]: https://github.com/kubewarden/adm-controller/releases/tag/v1.39.0
[d-kwchart]: https://github.com/kubewarden/adm-controller/blob/v1.39.0/charts/admission-controller/Chart.yaml#L6
[d-kwp]: https://github.com/kubewarden/policies/releases/tag/verify-image-signatures/v1.0.15
[d-kwread]: https://github.com/kubewarden/policies/blob/747d55bdad42a04594fac809bbb2a7e3a7816b8d/policies/verify-image-signatures/README.md#L14-L21
[d-kwr]: https://github.com/kubewarden/adm-controller/blob/v1.39.0/charts/admission-controller/templates/controller/controller-rbac-roles.yaml#L14-L23
[d-kwc]: https://github.com/kubewarden/adm-controller/blob/v1.39.0/crates/policy-evaluator/src/callback_handler/sigstore_verification.rs#L29-L50
[d-kwmod]: https://github.com/kubewarden/adm-controller/blob/v1.39.0/Cargo.lock#L6865-L6869
[d-kwgh]: https://github.com/kubewarden/adm-controller/security/advisories/GHSA-g62h-p6qf-949g
[d-con]: https://github.com/sse-secure-systems/connaisseur/releases/tag/v3.14.1
[d-child]: https://github.com/sse-secure-systems/connaisseur/blob/v3.14.1/docs/features/automatic_child_approval.md
[d-conrole]: https://github.com/sse-secure-systems/connaisseur/blob/v3.14.1/charts/connaisseur/templates/role.yaml
[d-redis]: https://github.com/sse-secure-systems/connaisseur/blob/v3.14.1/docs/features/caching.md
[d-cmod]: https://github.com/sse-secure-systems/connaisseur/blob/v3.14.1/go.mod
[d-cgh]: https://github.com/sse-secure-systems/connaisseur/security/advisories/GHSA-5vh9-3jwq-3qq4
[d-man]: https://github.com/sigstore/k8s-manifest-sigstore/releases/tag/v0.5.4
[d-manv]: https://github.com/sigstore/k8s-manifest-sigstore/blob/v0.5.4/pkg/k8smanifest/verify_resource.go#L54-L151
[d-mmod]: https://github.com/sigstore/k8s-manifest-sigstore/blob/v0.5.4/go.mod
[d-cosgh]: https://github.com/sigstore/cosign/security/advisories/GHSA-fx35-mq7g-6g98
[d-ba]: https://github.com/googleapis/googleapis/blob/63e76e8295ec988c97281b6b3c2fc18de298176a/google/cloud/binaryauthorization/v1/resources.proto#L73-L254
[d-vsa]: https://github.com/slsa-framework/slsa/blob/v1.2/docs/spec/v1.2/verification_summary.md

<a id="m2-review"></a>
### M2 observations · merged stack #96

| Case and authority | Observation at the named review layer |
| --- | --- |
| [Two independent preparations](https://github.com/tfm-goldenpath/golden-path-lab/pull/92) · local key | Two Node revisions, eight original associations and both policies ready. I1 reached HTTP. |
| [L01 replacement](https://github.com/tfm-goldenpath/golden-path-lab/pull/93) · local key | Same Deployment, real I1 → I2, new ReplicaSet and Ready Pods, imageID and HTTP verified. I3 hit the native Deployment control and Pod dry run before and after the update. |
| [F13 before issuance](https://github.com/tfm-goldenpath/golden-path-lab/pull/94) · CI | Node passed before-results (0), then returned MISSING_RESULTS (42). Three authenticated types, stable referrers API and MANIFEST_UNKNOWN at the classic tag. |
| F13 · admission | CREATE NOT_EXECUTED. Preparation stopped at DELIVERY_STAGE_NOT_ESTABLISHED. The in-memory three-E control returned INVALID_CATALOG_IMAGE, confirming NO_GO for this capability. |
| F13 · positive counterpart | The same digest passed authorized (0) with four authentic types, restricted CREATE, rollout, runtime digest and HTTP. |
| Hosted selection · #95 | Synthetic mapping tests passed. Historical signature checks are separate. New issuance and admission NOT_EXECUTED. |
| Regression · L01 PR | Fixed profile covered 56 cases, including conflicting unselected results, duplicates, cache and fault recovery. Independent Node covered 13 and Java 15. Default Kyverno reached HTTP. The retirement drill recovered after signal 143 and deliberate cleanup failure. |

Each row belongs to its own profile and revision. See the PR summaries for exact SHAs, run links, first failures and the cumulative replay. The real producer stops before signing failed checks, so selected FAIL with an unselected PASS remains synthetic. An interruption during installation cannot establish interruption during workload admission. Incomplete cleanup requires its own injected failure and a verified recovery receipt. Human acceptance, controller adoption and publication remain pending.

### Hosted identity and limits

The GitHub workflow keeps its ordinary gate. GitHub CLI verifies native provenance. Cosign verifies signature, SBOM and results separately. The local path uses the development key. No failure changes the chosen authority.

Only the code entry point `verifyExperimentalHostedDelivery` enables dual verification. Neither the workflow nor a consumer can select it. This adapter joins each retrieved bundle to its OCI manifest by digest. It requires Cosign 3.1.6 with the public Sigstore root and `gh attestation verify` on the same saved bytes. These tools verify the artifact, Fulcio certificate, SCT, time and Rekor inclusion. The gate requires one matching verified row, the exact GitHub issuer, workflow path/ref and signer SHA, source URI/ref/SHA and GitHub-hosted runner. An independently valid row cannot repair the selected one. Native GitHub provenance is one of four requirements per image. Signature, CycloneDX and results require separate verification. Cosign sign/v1 can omit the subject name, so the trusted GHCR path and OCI subject binding still apply. Synthetic tests exercise the mapping, arguments, content and error paths only.

**D2 · NO_GO for native hosted admission under E.** The image digest names the image. The OCI descriptor names the exact bundle bytes. The statement digest identifies the decoded payload. E includes the complete classic DSSE layer, including its final newline. The [pinned controller](https://github.com/sigstore/policy-controller/blob/v0.15.1/pkg/webhook/validator.go#L1374) requires keyless authority for native bundles. Its [Cosign 3.0.5 verifier](https://github.com/sigstore/cosign/blob/v3.0.5/pkg/cosign/verify.go#L1884-L1903) calls `json.Marshal(dsse.DsseEnvelope)` after verification and returns a static attestation. That serialization omits the original trailing newline. Its hash cannot prove E. Keep the local-key renderer restricted to classic blobs. Hosted admission needs a supported way to bind the verified native object and certificate to the original selected bytes.

**Read-only historical check.** For [d39086c](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/36741081776), Cosign verified two public native provenances (image SHA-256 prefixes `371a278ea23e` and `566e5d40e76b`). Each rejected the other digest, a wrong SAN, issuer, source commit and ref. The certificate extensions matched the source, signer and hosted runner. Anonymous GHCR manifest access returned 401, preventing the gh OCI check. This replay covers neither the new candidate nor all four requirements or admission.

**Separate owner decision.** Defer until exact-object support exists. Then approve one protected SHA and ref, one sequential isolated runner for up to 60 Linux minutes and a named registry custodian. Limit the reviewed workflow to `contents: read`, `packages: write`, `attestations: write` and `id-token: write`. Never grant PR code those credentials. Publish two images under `ghcr.io/tfm-goldenpath/golden-path-lab-quotes-node`, each with four objects including native provenance from the pinned attest action. Verify both correct and swapped selections with the actual workflow identity, then exercise restricted admission and a directed negative only if the byte binding is demonstrable. Retire the owned runner resources immediately. Agree on a storage/egress cap and expiry before publication, inventory new digests and remove only owned registry objects under separate deletion authority. GitHub attestations, Fulcio/CT and Rekor records can outlive that deletion. The cost ceiling is a proposal. Bytes and charges are unmeasured. The current golden-path workflow also retains a package for 14 days and is outside development validation.

## Historical investigation — November 2026

**INCONCLUSIVE overall; minimal selection works, GO_LOCAL is not established.**
No currently maintained Kubernetes combination could be established from the
inspected official support/install/test sources. This is a support-evidence gap,
not an observed incompatibility or a statement that installation is impossible.
The bounded investigation closes here; do not start product implementation or
another documentation-only chain. Branch name:
`spike/inmutable-envelope-authorization` (intentional spelling). Base:
`7ba200fd1119082b93d49dd80bee960e4709244b`, the observed merge of PR #67.
[Spanish explanation](../../ES/maintainers/immutable-envelope-authorization.md).
That merge does not establish migration approval or completed human review.
Unrelated root `package.json`/`package-lock.json` were preserved untracked; the
branch starts directly at updated main without resetting the previous checkout.

| Evidence boundary | Result |
| --- | --- |
| Inspection | Official API/format and support sources inspected; maintained admission combination unresolved |
| Unit tests | 14 harness regressions PASS; no engine capability inferred from them |
| Real CLI | Minimal selection confirmed; actual sign/v1 producer confirmed; other three predicates synthetic |
| Full experimental contract / local viability | INCONCLUSIVE; complete contracts and supported admission not established |
| Real admission / rollout / HTTP | NOT_EXECUTED |
| Hosted integration | NOT_EXECUTED |
| Product adoption | Not approved; human review pending |

## Contract fixed before execution

This experiment changes identity explicitly. For policy-controller's classic
DSSE path, E is the SHA-256 digest of the OCI **layer blob containing the DSSE
JSON envelope**, media type `application/vnd.dsse.envelope.v1+json`. It includes
every envelope byte (payload string, payload type, signatures and JSON formatting).
It is not the image digest, containing OCI manifest digest, canonical bundle hash,
decoded statement hash or a publisher annotation. A retained local envelope file
has this hash only when its bytes equal the uploaded blob. Repacking/re-signing
may require a new protected preparation even when signed statement bytes agree.
The earlier four-statement-hash contract and PR #67's NO_GO remain unchanged.

Trusted preparation authenticates each canonical bundle, retains its exact
statement and signatures, and binds the corresponding admission blob's digest,
image repository/digest, authority and delivery context. The experimental policy
must receive the digest from the same verified object whose complete content
passed its internal policy. The outer collection contains only successful internal
policy results, not all authenticated candidates. Selected FAIL may block before
outer evaluation; other authentic FAIL does not revoke a selected PASS. An outer
digest match alone is insufficient without independent image/authority/content checks.
The blob does not include the containing OCI manifest, descriptor annotations,
certificate annotations or transparency material outside the envelope. Those
remain independent authentication obligations; do not substitute a publisher's
declared digest. In the native bundle path, the same field instead describes a
**derived, JSON-marshaled envelope**, not the retained bundle or OCI blob. The
classic binding demonstrated here cannot be assumed to identify that bundle.

The administrator owns the binding and trust policy; the workload actor must be
unable to modify either. No workload label, annotation or registry metadata may
choose an alternative expectation. Keep four independent sign/v1, CycloneDX,
provenance and results requirements. Results must carry the configured source,
golden-path-v1, result=PASS and all seven existing PASS checks on one statement.
Those checks are `unitTests`, `manifestPolicy`, `workflowPolicy`,
`vulnerabilityPolicy`, `signature`, `sbom` and `provenance`. Provenance must retain
the configured repository/revision, local build type
`https://tfm-goldenpath.dev/buildtypes/local/v1` and builder
`https://tfm-goldenpath.dev/builders/local-development`; hosted provenance instead
requires the existing workflow build type and exact configured workflow builder.
CycloneDX remains version 1.7 with the required main component and nonempty
component list; the [current contracts](../../../implementacion/docs/EN/delivery-contracts.md)
remain the authority for complete producer/CI requirements.
SBOM schema validation belongs in CI; selected fields at admission do not prove
schema conformance or real inventory completeness. Bundles remain canonical.

## Gates and predefined acceptance matrix

1. Official source/API, formats, trust, Kubernetes support and cache feasibility.
2. Real official CLI: minimal selection first, then actual local producer formats
   and contract fields. Record inventory/bytes before each request; no harness
   candidate filtering. A failed necessary capability stops dependent phases.
3. Only after gate 2: one supported isolated cluster, restricted actor, Pod CREATE,
   Deployment CREATE/UPDATE and generated Pods, tags, namespaces/webhooks, failure
   closure, cache E1→E2, separate admission/rollout/HTTP observations.

| Case | Required outcome |
| --- | --- |
| Four authentic conforming selected artifacts | ACCEPT |
| Identical duplicates | Same ACCEPT |
| Selected PASS plus authentic FAIL, both orders | ACCEPT both |
| Selected FAIL plus authentic PASS, both orders | REJECT both |
| Selected absent with another PASS | Proven absence rejection; retrieval error is integration error |
| Two complementary partial statements | REJECT; no field splicing |
| Each of four required types absent | Independent REJECT |
| Other attestation substitutes for sign/v1 | REJECT |
| Wrong image digest, signer or delivery context | REJECT with attributable cause |
| Signed bytes altered, signature retained | Cryptographic rejection |
| Repacked envelope under previous binding | REJECT |
| New protected binding selects conforming repacked envelope | ACCEPT |
| Workload changes selection/trust | No authorization gained |
| Incomplete/ambiguous/altered protected configuration | Configuration error, blocked |
| Network/registry/permission/evaluation failure | Integration error, blocked |

Results issuance follows mandatory checks and preissuance absence diagnostics;
an unset fourth hash is configuration failure, not F13. Removing a previously
selected artifact is a different observation. No synthetic check is called F13,
and initial/replacement image digests require independent authorizations.

## Official capability and admission eligibility

Consulted **2026-11-01 UTC**, 19:10–19:19. Only the already identified alternative
was investigated; Kyverno #65–#67 observations retain their original scope.
Latest official [policy-controller release v0.15.1](https://github.com/sigstore/policy-controller/releases/tag/v0.15.1)
still resolves to `cc75baab1d34d3bae47bde7bd934bf79e5ca3afc`; main is
`b6c7d5b010ffb1a7e7a842758f54e45bdfcd1de8`, not another published candidate.
The tester uses embedded Cosign 3.0.5; the local producer/verifier is pinned
Cosign 3.1.4. No global pins changed.

| Boundary | Inspection / consequence |
| --- | --- |
| [Internal and outer policies](https://github.com/sigstore/policy-controller/blob/cc75baab1d34d3bae47bde7bd934bf79e5ca3afc/pkg/webhook/validator.go#L830) | Verified candidates pass through individual Rego policies; successful results retain the digest from that same object. The outer policy requires one selected digest per independent type and the explicit trusted authority. FAIL candidates are absent from this collection. Their existence does not defeat a selected PASS |
| [Native bundles](https://github.com/sigstore/policy-controller/blob/cc75baab1d34d3bae47bde7bd934bf79e5ca3afc/pkg/webhook/validator.go#L1374) | Still restricted to keyless authorities. Local key + native bundle remains unsupported by this API. Additional classic DSSE representation is demonstrated only for local keys, with canonical bundle verification and identical payload/signatures |
| [Bundle digest conversion](https://github.com/sigstore/cosign/blob/v3.0.5/pkg/cosign/verify.go#L1856) | After bundle verification, Cosign marshals the DSSE object and returns a static attestation. Its digest identifies those derived bytes; it is not the original immutable bundle artifact digest. A hosted binding design must account for this explicitly |
| Hosted trust | Exact subject/issuer, Fulcio/SCT/Rekor and trusted-root paths exist. Local keys do not exercise them. Native GitHub provenance, both image digests and any classic representation retaining certificate/transparency controls need a separately authorized hosted trial |
| [Supported versions](https://github.com/sigstore/policy-controller/blob/cc75baab1d34d3bae47bde7bd934bf79e5ca3afc/README.md#support-policy) | Table lists Kubernetes 1.27–1.29 for controller >0.10.x, qualified as not fully tested. This does not document support for the repository's Kubernetes 1.35.8 |
| [Release E2E matrix](https://github.com/sigstore/policy-controller/blob/cc75baab1d34d3bae47bde7bd934bf79e5ca3afc/.github/workflows/kind-e2e-cosigned.yaml#L35) | 1.31–1.34; inspected main tests 1.33–1.34. Workflow declarations alone are not executed compatibility evidence |
| [Kubernetes lifecycle](https://kubernetes.io/releases/patch-releases/) | 1.34 ended support on 2026-10-27; earlier listed minors are also EOL. 1.35 remains maintained. No overlap with the inspected controller support/test declarations was found |
| [Official Helm chart](https://github.com/sigstore/helm-charts/blob/ac3cd6b417947f4c7f85d67b81ee47937ac3ca0f/charts/policy-controller/Chart.yaml) | Chart 0.10.8 identifies app 0.13.1, not the tested 0.15.1. Absence of a kubeVersion restriction is not a positive support declaration. No chart or controller image was installed |
| Scope / namespaces | Webhooks register Pod and Deployment CREATE/UPDATE; namespace opt-in and matching policies matter. Default tag resolution is not tag rejection. [Scale-down detection](https://github.com/sigstore/policy-controller/blob/cc75baab1d34d3bae47bde7bd934bf79e5ca3afc/pkg/apis/duck/v1beta1/podscalable_types.go) compares replica counts; validator skips that update before policy. Generated Pod enforcement and template-changing updates need explicit tests; blanket Deployment UPDATE enforcement is not claimed |
| Cache | Tester receives the official NoCache fallback and is a fresh process each time. Effective controller cache disabling/invalidation is NOT_EXECUTED. The E1/E2 CLI control is not an admission cache test |

Gate 1 established a plausible classic local identity route but **did not close
supported admission eligibility**. The small CLI exploration completed while
support sources were checked; it is not a sequential three-gate success. No
unmaintained Kubernetes was installed, and the existing 1.35.8 pin was not used
as an unsupported compatibility assumption. Full producer-contract and admission
phases are NOT_EXECUTED after this unresolved prerequisite.

## Actual CLI observations and remaining matrix

The [existing reproducer](../../../implementacion/tests/integration/admission-selection-feasibility.py)
adds `--contract immutable-envelope`; its historical default still characterizes
the previous statement contract. It reuses registry, signing and command capture,
adds stage-aware classification, immutable-ID/name/label cleanup and same-input
order checks. No alternate verifier or selection service was added.

Final `attempt-03` ran base `7ba200f` plus uncommitted harness SHA-256
`43950a52f9460e59b6edbfbbb926cc7b0874408f4830656af1a63ac72d4975b8`.
Its source copy/status and all public bundle/envelope bytes are retained. This is
not attributed to a later commit. The reused base probe is unchanged.

| Case | Observed in attempt-03 |
| --- | --- |
| Four selected synthetic artifacts | ACCEPT, one outer evaluation |
| Identical result-envelope duplicate | ACCEPT |
| Selected PASS + authentic FAIL, forward / reverse | ACCEPT / ACCEPT |
| Selected FAIL + authentic PASS, forward / reverse | Outer selection REJECT / REJECT |
| Selected FAIL only | Internal content REJECT; outer policy correctly unreached |
| Original selected descriptor absent from classic discovery, repacked PASS available | Outer selection REJECT; complete classic manifest stable before/after |
| New protected binding selects repacked envelope | ACCEPT |
| Real `cosign sign` producer for sign/v1, other three synthetic | ACCEPT; canonical bundle separately authenticated with official Cosign before exposure |

Ten evaluations, all matching their predefined outcomes. For each order pair,
image, policy bytes and candidate multiset are identical; only descriptor order
changes. The classic inventories and all blobs are retained. The nonselected FAIL
is actually published/authenticated, not filtered by the harness. The absent case
withdraws the selected descriptor from the enabled classic discovery inventory;
it does not prove physical deletion of an unreferenced blob or absence across
other discovery modes. This is **not preissuance F13**.

Attempts 01 (nine observations) and 02 (ten) are retained as successful partial
development runs, including their original INCONCLUSIVE exit/status and earlier
cleanup receipts. Attempt 03 adds explicit ownership verification before deletion
and complete native-producer envelope custody. No unfavorable result was erased.
Exit 1 for COMPLETED/INCONCLUSIVE is not a policy detection or infrastructure failure.

The following predefined cases remain **NOT_EXECUTED** at the engine boundary:
full local SBOM/provenance/results contracts; complementary full-contract partials;
individual requirement absence/substitution; wrong digest/signer/context;
new signed-byte corruption; workload tampering; invalid protected configuration;
registry/permission/network fault injection. Eligibility remains unresolved and
the exploration stops before full contracts. PR #67's signed-byte rejection is
historical evidence, not relabeled as a new execution. Fourteen harness regressions
cover byte association, candidate/order preservation, exact evaluation counts,
internal/outer/technical classification, persisted unfavorable observations,
changing inventories and cleanup ownership/absence. These unit tests do not
establish any of those unexecuted engine or Kubernetes outcomes.

## Preparation, integration and operational cost

The intended owner is the trusted delivery coordinator using administrator-only
policy/binding writes; the workload actor only requests workloads. Actual RBAC,
policy immutability, namespace admission, tags, fail-closed webhooks, generated
Pods, E1→E2 enforcement, rollout and HTTP are all **NOT_EXECUTED**. Configuration
must require four unambiguous artifact bindings; missing/altered configuration is
an error and must never become an absence diagnosis or a workload-selected fallback.

Keep the current production sequence: authenticate signature/SBOM/provenance;
complete required checks and preissuance absence proof; emit/authenticate results;
freeze the complete binding; authorize admission. No full golden-path-v1 PASS
results were fabricated to advance the experiment. Synthetic `authorized:true`
predicates only exercise selection. Their success does not establish the real
seven checks, CycloneDX schema validation, inventory accuracy or producer integration.
For future preissuance F13, valid independent diagnostics, complete stable
inventories across all enabled representations and singleton cause attribution
are still required; an unconfigured expected results digest cannot satisfy it.

This delivery-specific proposal differs from active policies that check all
authenticated applicable contents: an unselected FAIL does not revoke E=PASS.
Recovery means a new protected binding. Re-signing or rewrapping introduces an
availability/operational cost: retained exact artifacts and explicit re-preparation,
including each replacement image. No continuous revocation, timestamp selection,
ledger, compromised-producer defense or inventory-completeness guarantee is added.

A maintainable direction exists **in principle** through the official classic
local verifier and four protected envelope identities. It is not an available
consumer feature or an implementation-ready route. The smallest external
prerequisite is an official maintained Kubernetes/controller combination for a
published artifact (for example explicit support for 1.35+); then complete the
already defined full local contracts and admission matrix. Hosted representation,
exact GitHub identity/certificates/transparency and both native provenances remain
separate mandatory work. No new upstream issue/comment or hosted workflow was sent.

Reversal: stop invoking this opt-in mode, retire only resources identified by its
creation receipts, and retain the verified package. Active policies, producers,
renderer, demos, workflows, pins and golden-path-v1 remain byte-identical to base.
No migration rollback is necessary because none was activated. Human review is pending.

## Reproduction, resources and custody

Use the [previous verified download procedure](admission-selection-feasibility.md#reproduction-and-custody)
with the same official v0.15.1 tester and exact publisher identity. This run freshly
downloaded and verified checksum **and** detached keyless signature before execution.
Tester SHA-256: `bf9cd8d21dd17c2c1e890ee540ae19d36021d8d805db9c7754b391c405a41437`.
Check CPU/RAM, disk/inodes and Docker storage/resources before reproduction; preserve
3 GiB reserve. The inherited CLI guard requires 3.5 GiB; any future admission needs
at least 8 GiB plus a growth budget preserving the reserve and supported versions.

```bash
export PATH="$PWD/implementacion/.tools/bin:$PATH"
make -C implementacion doctor
# experiment_tools is the unique verified-download directory from that procedure.
python3 implementacion/tests/integration/admission-selection-feasibility.py \
  --contract immutable-envelope --tester "$experiment_tools/tester" \
  --output implementacion/evidence/raw/inmutable-envelope-reproduction
# Current partial probe: exit 1, execution COMPLETED, 10 evaluations,
# decision INCONCLUSIVE, fullLocalContract/admission/hosted NOT_EXECUTED.
```

Output directories must be fresh. The package includes the reusable code at its
normal repository paths; no ignored adapter is needed. Private keys are temporary
and excluded. Three owned registry containers were created **sequentially** and
removed with independently checked absence. No cluster, new volume, image build,
scanner/database or controller installation occurred. Existing three Docker images
and three inactive volumes remain. Four cores, about 15 GiB usable RAM, approximately
8.6 GiB free and 1.69 million free inodes on the workspace/Docker filesystem;
Docker root is `/var/lib/docker`. The downloaded tester used separate `/tmp` storage.

Final pinned-PATH `make -C implementacion doctor` and `make -C implementacion test`
passed on the executed harness bytes above. Fourteen focused harness tests and
ten inventory tests pass; inventory covers 525 tracked paths. Relative documentation
links, Bash examples and `git diff --check` pass. Normal CI on the final commit is
linked in the PR; it does not establish admission or hosted compatibility.

Local package: `implementacion/evidence/packages/immutable-envelope-authorization-7ba200f-20261101.tar.gz`,
**268,811 bytes / 339 members**, SHA-256
`d42318299b1d8a5c1e9f1add31f7b2b9b251b328bd996ecce4f4d405f4e3c02a`.
All 338 data-file hashes and every archive member were checked against original
bytes. The adjacent `.receipt.json` also records removal of the hash-checked
downloaded tester **after** archive verification. Final workspace/Docker capacity:
9,251,422,208 free bytes (about 8.6 GiB). No prior evidence was removed.
Raw evidence: `implementacion/evidence/raw/inmutable-envelope-20261101/`.
Package excludes private keys, credentials, downloadable binaries, image layers,
DBs and prior historical evidence. Sources, commands, policies, public fixtures,
original outputs, exact executed source, inventories and cleanup are retained.
Codex performed the investigation and changes; human review/adoption remain pending.

### Review follow-up — 1 November 2026

Both [checksum-status](https://github.com/tfm-goldenpath/golden-path-lab/pull/67#discussion_r4436958214)
and [cleanup-failure](https://github.com/tfm-goldenpath/golden-path-lab/pull/67#discussion_r4436958241)
comments on merged PR #67 remain applicable to the first version of this spike.
The follow-up rejects an unverified tester with exit 1 before creating output or
running an engine. After confirming ownership, registry log collection, removal
and absence inspection proceed independently; every failure is retained in
`cleanup.json` and prevents a successful execution/NO_GO summary. An ownership
failure records diagnostics and prevents deletion. Original execution errors are
retained independently of cleanup failures.

Four new regression tests (18 total, including fault subcases) reproduced the
defects before the fixes. All 18 focused tests, the shared suite, doctor and
inventory checks pass on the follow-up files. Validation is recorded separately under
`implementacion/evidence/raw/inmutable-envelope-review-20261101/` and in PR #68.
This changes harness failure handling after the ten engine observations; those
observations, their executed source SHA and the package above remain unchanged.
No new engine or admission run is attributed to these corrected bytes.
