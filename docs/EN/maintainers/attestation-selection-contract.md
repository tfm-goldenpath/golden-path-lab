# ADR: select an explicit delivery authorization

**Product criteria approved on [29 December 2026](cloud-execution-plan.md#owner-decisions).** Under R=B and D4=A, wait for maintained official admission that can enforce exact selection. Implementation and CEL adoption remain blocked. The vote grants no deployment rights or acceptance of any implementation.

**D1a=A.** For each image digest, independently select the SHA-256 of the original authenticated statement bytes for sign/v1, CycloneDX SBOM, SLSA provenance and verification results. Bind each to its original signed representation, signature, bundle and approved context. Neither reserialized JSON nor an envelope digest can replace that identity. Registry order, recency and an unrelated PASS cannot override the selected verdict. Reject a selected FAIL, proven absence or mismatch. Unavailable inputs or conflicting trusted bindings block verification as errors. Changing the selection requires new authorization.

Original ADR · **30 October 2026** ·
`design/attestation-selection-contract`. [Spanish explanation](../../ES/maintainers/attestation-selection-contract.md).

Follow-up **1 November 2026**: the [official-engine feasibility spike](admission-selection-feasibility.md)
closes Kyverno 1.19.2 and policy-controller 0.15.1 as **NO_GO for this four-hash
contract**. The latter's envelope-digest alternative was executed with real local
signatures and fails statement-identity equivalence. That study included no new
admission or hosted execution. Approval and implementation were pending then.
The dated observations below retain their original provenance.

<a id="redeployment"></a>
<a id="m27--proposed-redeployment-semantics"></a>
## M2.7 · Context-bound redeployment

**D1b=B.** Reuse requires an explicitly reusable, current, unrevoked grant. Independently recheck the exact proofs and full context on each request. Deny revoked grants and block if status is unknown. A compromised actor could still trigger repeated restarts or consume resources within scope. Limit privileges and replicas, audit every attempt and require a new grant on any context change. Single installation remains deferred.

All three models require the immutable digest, four authenticated originals, current policy, allowed caller and destination and a safe template. See [GP01–35](../../../implementation/docs/EN/delivery-contracts.md#product-baseline). Retain direct verification and separate the producer, verifier and deployer. No evaluated combination has established all guarantees on supported admission.

| Model | Reuse and audit | Trust and revocation | Operation, availability and recovery |
| --- | --- | --- | --- |
| artifact-based | Reuse digest proofs with independent checks per request. Weak record of the exact authorized context. | Check current keys and origin. An overbroad artifact permission can span eligible contexts. | Low cost. Simple GitOps and little team configuration. Restore registry, keys and policy. |
| context-bound | Protect the scope below and record each delivery and attempt separately. | Administrator fixes scope and verifier requires current status. Renew after changes. Protect revisions and control cache freshness. | Medium cost. GitOps can reconcile approved state. Teams declare targets. Restore trusted context and reconcile UIDs before writes. |
| single-installation | Every installation needs a unique decision and durable consumption history. Distinguish retries from persistence. | Separate issuance, revocation and coordination. Protect keys and fence previously admitted writes. | High cost. Complicates GitOps retries. Block without coordination. Restore consistent history. [M2.6](#delivery-authorization-v1) remains NO_GO for the reviewed paths. |

### Which identity changes?

| Protected record | Meaning |
| --- | --- |
| `authorizationId` | Identifies the grant. Bind consumer and source repository/commit, trusted engine and configuration, image repository and digest, four selected authenticated statement identities, environment, cluster, namespace and workload identities, service account, actor or controller, policy and trust revisions, permitted operations, explicit reuse permission, validity and revocation. |
| `deliveryId` | Identifies one explicit deployment or redeployment under a grant. A technical retry preserves the delivery and intent. |
| `attemptId` | Identifies one execution. Allocate a fresh value on every attempt, including retries. |

Only a trusted authority may grant reuse across deliveries. Resolve the protected record independently and compare the entire scope with the live request and intended workload. Matching caller-supplied IDs confer no rights. Changes to scope or recreation require a fresh protected decision. Renew affected signed proofs when their bindings change, even for the same digest. The historical [single-installation study](#delivery-authorization-v1) retains its original NO_GO.

For example, after a timeout reconcile delivery D7 under grant A1 before retrying as attempt T2. A deliberate redeployment D8 can use A1 with REVERIFY only if A1 explicitly covers reuse. A configuration change D9 and a rollback D10 each require REAUTHORIZE under current policy. If A1 was revoked after D7 succeeded, deny further use of A1.

### Decisions by operation

`bin/deliver local` prepares a fresh delivery. The table preserves the M2.7 model and coverage at the time of the exercise, including partial checks on other paths. Its `PROPOSED` label for case 21 still describes the modeled control. The vote approved the age limits without demonstrating enforcement. API means API server and coordinator, K8s means controllers and admission, Policy means policy administrator, Verifier means independent verifier, Trust means trust administrator and Security means security operations.

Without trustworthy inputs, OPERATIONAL_ERROR blocks the write. A confirmed violation requires DENY. OWNER_DECISION_REQUIRED blocks where a rule is missing. REAUTHORIZE includes REVERIFY and a fresh context decision. REVERIFY requires fresh checks of the exact proofs, policy, trust, scan freshness and effective rights. ALLOW only after every applicable check passes. NOT_APPLICABLE means the restart triggers no new admission. A timeout never proves denial.

The 28 cases include three additional subcases (8a, 18a and 24a). A confirmed revocation or violation takes precedence over renewal. Recheck the intended context at every REVERIFY.

| # | Case | Authority | Proposal | Status | Condition and current limit |
| --- | --- | --- | --- | --- | --- |
| 1 | Timeout retry | API | REVERIFY | PARTIAL | Read live state and match intent before retry. No resume command |
| 2 | Lost API response | API | REVERIFY | PARTIAL | Compare intent, template, UID, generation and digest. Observe a match without reapplying. No durable intent record |
| 3 | Deployment reconciliation | K8s | ALLOW | PARTIAL | Require unchanged approved revision and controller. Ordinary reconciliation exists without a revision ledger |
| 4 | New ReplicaSet and Pods | K8s | ALLOW | PARTIAL | Authenticate controller and live owner chain, check final Pod. E observes ancestry separately |
| 5 | Container restart | K8s | NOT_APPLICABLE | IMPLEMENTED | Same Pod and pinned image, no new API admission on process restart |
| 6 | Failed Pod replacement | K8s | ALLOW | PARTIAL | Require current parent and authorized template. Pod admission exists, no protected lineage decision |
| 7 | Horizontal scaling | K8s | REAUTHORIZE | PARTIAL | Require approved actor and bounds. No scale grant to deployer, ordinary Deployment updates can change replicas |
| 8 | Same digest and context, reusable grant | API | REVERIFY | NOT_IMPLEMENTED | New deliveryId, same valid authorizationId. No redeploy command or rollout proof from a no-op |
| 8a | No reusable grant | Policy | REAUTHORIZE | NOT_IMPLEMENTED | New deliveryId needs a new grant even for the same digest |
| 9 | Changed configuration or consumer source | Policy | REAUTHORIZE | PARTIAL | Bind new commit and template. Consumer hash checked only in fresh delivery |
| 10 | New namespace | Policy | REAUTHORIZE | PARTIAL | Require protected destination and live UID. Current rules scope by name |
| 11 | New cluster | Policy | REAUTHORIZE | NOT_IMPLEMENTED | Verify distinct provisioned identity and trust. Local kind is disposable |
| 12 | New service account | Policy | REAUTHORIZE | PARTIAL | Recheck UID and effective privileges. Token mount restrictions alone cannot bind identity |
| 13 | New image repository | Policy | REAUTHORIZE | PARTIAL | Require approved repository and its evidence. Existing repository rule rejects out-of-scope images |
| 14 | New digest | Verifier | REAUTHORIZE | PARTIAL | Require own scan and four proofs. Fresh builds do this. Live replacement tested separately in L01 |
| 15 | Recreate Deployment by name | API | REAUTHORIZE | NOT_IMPLEMENTED | Treat as new incarnation even when bytes match. No prior UID authorization |
| 16 | Recreate namespace | Policy | REAUTHORIZE | NOT_IMPLEMENTED | New UID invalidates old context. No continuous namespace identity check |
| 17 | Rollback | Policy | REAUTHORIZE | NOT_IMPLEMENTED | Apply current rules to prior digest, source, configuration and trust. No rollback command |
| 18 | Revoked signing key | Trust | DENY | PARTIAL | Reject affected proofs, obtain trustworthy replacements. Lab checks pinned keys, no live revocation feed |
| 18a | Revoked authorization | Trust | DENY | NOT_IMPLEMENTED | Prior success grants no exception |
| 19 | Changed security policy | Policy | REAUTHORIZE | PARTIAL | Re-evaluate against new revision. Current gate enforces its own policy version only |
| 20 | New CRITICAL finding | Security | REVERIFY | NOT_IMPLEMENTED | Rescan before reuse. Confirmed finding blocks under current rule. No monitor for running Pods |
| 21 | Stale Trivy database or analysis | Security | REVERIFY | PROPOSED | Refresh and rescan before proceeding. New selection requires REAUTHORIZE |
| 22 | Missing or corrupt evidence | Verifier | DENY | PARTIAL | Prove absence with a complete inventory or verify mismatch. Fresh delivery checks exist |
| 23 | Registry outage | Verifier | OPERATIONAL_ERROR | PARTIAL | No absence inference. Retry after authenticated retrieval recovers. E exercises outage |
| 24 | Stale authorization cache | Trust | REVERIFY | PARTIAL | Bypass stale entries, require live inputs. Legacy image verification cache disabled |
| 24a | Unknown authorization state | Trust | OPERATIONAL_ERROR | NOT_IMPLEMENTED | Block until current scope and revocation status are known |
| 25 | Admission verifier unavailable | K8s | OPERATIONAL_ERROR | PARTIAL | Stop writes until ready. Fail-closed webhook, no availability guarantee |
| 26 | Changed actor or rights | API | REAUTHORIZE | PARTIAL | Check effective RBAC on every operation. DENY lost rights. No rights epoch binding |
| 27 | Mutating webhook changes template | Policy | DENY | PARTIAL | Deny unapproved changes after defaulting. Current rules check fields, not complete intent |
| 28 | Additional init or sidecar image | Verifier | DENY | PARTIAL | Reject until explicitly bound with its own proofs and runtime review. Current checks lack full template equality |

<a id="redeployment-view"></a>
### Can we redeploy this image?

Use the pinned Node from the repository root. No install or cluster is needed.

```bash
node implementation/tests/integration/redeployment-view.mjs
```

Open the printed loopback address in a browser on the same machine. Select
**EN** and choose an operation by ID, name, family or current outcome.
**Compare** offers guided pairs and a second case of your choice. Read the
next step first, then check who should act and whether another grant is needed.
Expand the decision for blockers or GP28 for the original reference's scan.
Changing the repository still requires separate verification of the new
reference, even with the same digest.

Try these comparisons from the menu or append the fragment to the printed URL.
Reload and Back preserve the cases and language.

- `#case=8&compare=8a&lang=en` · Only the reusable grant allows rechecking
  for a new delivery. The single-delivery grant requires a replacement.
- `#case=20&compare=21&lang=en` · A confirmed critical finding blocks the next
  write. A stale database calls for a refresh and rescan. Neither action stops
  a running container.

The 31 cases are synthetic and separate from the 20 Fxx/Lxx scenarios.
Even `ALLOW` grants no permission. D2b approves both 24 h limits. The 12 h
example is illustrative. The viewer reads no live reports, performs zero
admissions and keeps its snapshot in memory. Stop it with **Ctrl+C**. After
restarting, reuse the fragment with the newly printed address.

<a id="redeployment-exercise"></a>
### Before repeating a delivery · offline GP26, GP27 and GP33

Run this fixed synthetic exercise from the repository root with the pinned Node.
It needs no registry, credentials, cluster or output files.

```bash
node implementation/tests/integration/redeployment-decisions.mjs
```

**Read the last JSON line first.** Expect `"modeled":31`, `"admissions":0`
and `"write":false`. Exit 0 means the 28 operations and subcases 8a, 18a and
24a matched the [model expectations](../../../implementation/tests/unit/support/redeployment-matrix.mjs).
Exit 1 signals an exercise failure. Neither outcome grants permission.

* **Operations** reads live state after D7/T1 times out. If the exact previous
  state still holds, reverify before considering T2 on D7. If D7 already
  matches, observe without writing again. Reconcile an unexpected UID,
  generation, digest or template first. Restarting a process in the same Pod
  never creates an admission request (`NOT_APPLICABLE`). For a revoked key or
  confirmed severe finding, `STOP` applies only to a future write. The risk
  stays visible and the exercise cannot prevent a process restart.
* **Security (D1)** checks the authorized context for the four selected originals.
  D8 needs explicit reuse under A1 and fresh checks. An unspecified rule
  stops for owner review. D9 changes configuration and D10 rolls back.
  Both require a new grant. A verified rejection or revocation stops reuse,
  even during an unrelated outage. An incomplete lookup cannot prove absence.
* **Product (D2)** checks both age limits and early triggers. In [GP28](#gp28),
  an advisory calls for a rescan. A confirmed HIGH or CRITICAL stops the
  operation. A new clean analysis cannot clear a prior incident or grant
  authority. Check the original SBOM and the DB actually used.
* **Platform and security (D4)** must verify current identity, effective rights,
  revocation, availability and cache rules. Bypass stale entries. Investigate
  unavailable trust or verification before considering a write.

For the same DB, publication ≤ start ≤ finish. At one verification instant
the DB is therefore at least as old as the analysis. With both approved limits
inclusive at 86,400 seconds, the scan cannot expire first. Here the DB first
expires on January 2 at 08:00:01Z and the scan at 09:00:01Z. Equal timestamps
tie. A shorter **illustrative** 12-hour scan window expires first on January 1
at 21:00:01Z. Requiring a newer DB leaves the original age unchanged.

The [evaluator](../../../implementation/tests/unit/support/redeployment.mjs)
separates the proposal, current decision, blockers, next action and need
for renewed authority. Even `ALLOW` is a synthetic comparison. The model
assumes independent facts, opaque statement and bundle identities and a
bounded history in memory. It establishes neither Kubernetes equivalence nor
durable single-use enforcement (GP34). The current command still prepares a
fresh delivery. Exact admission selection and the M2.6 limits remain open.

### Later vulnerabilities

For reuse require the build decision, SBOM and DB revision under approved custody. Repeat delivery if verifiable originals are unavailable. Development stays ephemeral. Before reuse, compare both scan age and DB age with approved limits. On input changes, new advisories or stale data, rescan the exact digest against a current DB and verify the SBOM association. Obtain fresh authenticated results if the decision or its basis changes. Never overwrite prior observations or automatically substitute the latest PASS.

For live workloads, [Trivy Operator](https://github.com/aquasecurity/trivy-operator) could provide continuous detection with in-cluster privileges, reports and resource costs. Scheduled external rescans reduce in-cluster privileges but need a reliable inventory of deployed digests. Check support and report exposure before choosing. Both are post-RC1 and NOT_EXECUTED here. Operations would triage impact, notify and prepare a fixed image. The trust owner would decide revocation and containment. No automatic workload deletion. HIGH and CRITICAL still block reuse. No exceptions are granted. Availability targets and operating responsibilities remain open.

<a id="gp28"></a>
#### GP28 offline exercise · a new finding on yesterday's image

**Synthetic research for GP28 and the freshness part of GP26.** From the
repository root, with the pinned Node, validation packages and Conftest
already available, run

```bash
node implementation/tests/integration/deployed-image-reassessment.mjs
```

The exercise checks CycloneDX 1.7 against the official schema, applies the
existing runtime digest check to a simulated ready Pod and runs Conftest
0.71.1 on generated Trivy 0.76.1 JSON via stdin. The image, prior grant,
inventory, clock, DB and scans are synthetic. Everything stays in memory.
Exit zero means the expected response was observed. The final JSON line
has no authority to deploy, revoke or remove anything.

| Synthetic UTC timeline | What changed | Response |
| --- | --- | --- |
| Jan 1, 2026 · 09:00 | Scan completed with the 08:00 DB. Prior decision at 09:05. | `NO_BLOCKER_OBSERVED` within this coverage |
| Jan 2 · 06:55 | Applicable advisory, then a 07:00 DB. Both original ages still within bounds. | `REFRESH_AND_RESCAN` |
| Jan 2 · 07:02 | Same manifest and SBOM. New DB reveals `SYNTHETIC-001` on `demo@1.0.0`, HIGH with no fix listed. | `TRIAGE` and `HOLD_RISK` |

**When does the old scan stop serving?** At trusted verification time, compare each
age independently with the [D2b limit](cloud-execution-plan.md#owner-decisions).
Exactly 86,400 seconds is within scope. The first stale instants here are
08:00:01Z for the original DB and 09:00:01Z for the scan on Jan 2.
Use primary DB v2 upstream `UpdatedAt` and digest-specific scan completion.
Cache, download, report publication and grant times reset neither clock. The Java identification
DB is separate and excluded. Only whole-second `YYYY-MM-DDTHH:mm:ssZ` is
supported. Unknown, invalid, future or out-of-order times block use. Changes to
security inputs, policy or DB require current assessment even earlier.
For an applicable advisory this exercise requires a later DB and scan start.

| Observation, in priority order | Operations | Before a new delivery |
| --- | --- | --- |
| Confirmed HIGH or CRITICAL, even without a fix | Review exposure with the owner and prepare a corrected image | Hold reuse, scan the new digest and obtain a fresh authenticated decision |
| Missing, failed, unexecuted or inconsistent analysis | Investigate availability, association and coverage. Keep the failed attempt. | Hold, recover trusted inputs and retry separately |
| Stale analysis or changed inputs | Refresh the DB and rescan the exact running digest against its original SBOM | Require renewed authority for a changed decision or basis |
| Fresh, no blocker observed | Review remaining uncertainty, including UNKNOWN | Reverify all four proofs, scope, trust and explicit reuse rights under D1 |

Only the same Alpine and Node targets are comparable. The comparison key
includes class, type, target, vulnerability, package and
installed version. Identical rows count once. Conflicts invalidate the attempt.
UNKNOWN transitions are reclassifications. A downgrade or missing row cannot
resolve an incident. First observed does not date publication. A broken receipt
marks `DISCONTINUOUS`. Later independently matched severe findings still reach
triage. Comparisons across the gap are suppressed and a later clean result
cannot clear the hold. A sealed scanner error and an unexecuted attempt
carry no policy result. Neither contributes an observation of zero findings.

The [test evaluator](../../../implementation/tests/unit/support/reassessment.mjs)
checks a single Linux AMD64 Node/Alpine manifest, its config digest and exact
runtime reference. Indexes are excluded. The synthetic anchor fixes subject,
context, coverage and ordered receipt hashes independently of the reports.
An authorized verifier would need authenticated originals, clocks, input
revisions, workload inventory and image mappings. Live advisory sources,
ownership, cadence, costs, containment, approval and retirement procedures
remain open. Production monitoring stays POST_RC1. Never delete Pods automatically.

<a id="delivery-authorization-v1"></a>
## M2.6 proposal · delivery-authorization/v1 · 16 December 2026

**Historical single-installation design.** [Gate A](immutable-envelope-authorization.md#m26) found no qualifying deployment path. The proposal explored delegating verification of the originals. A compromised issuer could authorize a false result even with perfect signature verification in Kubernetes. The [later vote](cloud-execution-plan.md#owner-decisions) defers single installation and retains direct verification of the selected objects at admission.

```mermaid
flowchart LR
    C[Source and engine commits] --> P[Evidence producer]
    P -->|Four originals per image| V[Independent verifier]
    V -->|Authenticated decision| I[Delivery issuer]
    I -->|Signed grant| S[Protected delivery state]
    R[Revocation authority] --> S
    D[Deployer] -->|Deployment request| A[Admission verifier]
    S -->|Current grant and epoch| A
    T[Policy administrator] -->|Trust and rules| A
    A -->|Allow| W[Runtime policy]
    W -->|Allow| K[API storage]
    K -->|Observed UID and revision| S
    K -->|Controller requests for ReplicaSets and Pods| A
```

Arrows express required checks and observations. Admission and runtime checks must both pass regardless of webhook order. The return from storage requires trusted reconciliation. No such service is installed.

### Minimum authority and compromise boundary

| Principal | Smallest required access | If compromised |
| --- | --- | --- |
| Producer | Build and publish its own image and four scoped proofs. No grant key. | Can lie about inputs. Require protected build identity, source and independent checks. |
| Pre-authorization verifier | Read selected registry bytes, source, pinned policy and trust. Authenticate its decision to issuer only. | Can misreport verification. Bind its identity, inputs and policy and permit independent recheck. |
| Issuer | Read verified decision and approved intent, sign only this grant, propose one reservation. No workload writes or trust administration. | Can mint false decisions. Suspend key and affected grants, reassess running instances and require fresh verification. |
| Deployer | Submit the named Deployment in one namespace, observe status. Admission constrains CREATE by name. No impersonation, deletes, direct children, token minting, scale or policy writes. | Can retry or withhold the approved action. Cannot select another grant. |
| Admission verifier | Authenticate requests, read pinned trust, current state and exact live parents. No grant key, arbitrary Secret reads or workload writes. | Could bypass authorization. Isolate administration, audit decisions and retain independent runtime enforcement. |
| Policy administrator | Manage narrowly scoped bindings, approved issuers, target identity, runtime and trust revisions under reviewed changes. | Can redefine the boundary. Separate from issuance and deployment and audit changes independently. |
| Revocation authority | Advance deny epochs for grants, keys or targets. Cannot issue, roll back or erase state. | Can stop delivery or withhold revocation. Require independent monitoring and emergency freeze. |
| Lifecycle reconciler (missing) | Serialize reservations and closure, observe durable writes and verified controller lineage. No signing or trust changes. | Can reopen consumed grants. Protect monotonic state and require independent recovery checks. |

The [current lab role](../../../src/lib/local-environment.sh) includes Pod writes. The harness uses kind administration to impersonate that service account. These proposed restrictions need effective cross-namespace, subresource, impersonation, secret and policy access tests. A role manifest alone cannot establish them.

### Required authenticated information

Use a maintained verifier for a standard signed representation such as [JWS](https://www.rfc-editor.org/rfc/rfc7515) carrying [JWT](https://www.rfc-editor.org/rfc/rfc7519) claims with [separate validation rules](https://www.rfc-editor.org/rfc/rfc8725). This is a semantic profile, without a selected wire implementation. Authenticate the protected header and original payload before using claims. Reject duplicate keys, missing or ambiguous values, unsupported versions, algorithms or critical extensions, unsigned data and externally supplied trust URLs. Require an asymmetric signature, protected `typ`, `kid` and `alg`, and one permitted algorithm per pinned issuer key. Admission holds only the public verification key. Never derive authority from the request.

| Authenticated group | Determined by | Mandatory comparison |
| --- | --- | --- |
| Grant | Issuer and policy administrator | Require `delivery-authorization/v1`, distinct token type, unique delivery ID (`jti`), issuer, one audience for this admission domain, key ID, authorized deployer identity, policy ID, revision and trust epoch. Match the single current reservation and authenticated caller. Identify this issuance by SHA-256 of exact signed grant bytes. |
| Interval | Issuer within administrator limits | Integer UTC seconds, `iat ≤ nbf < exp`. Enforce a configured maximum lifetime and `nbf ≤ now < exp` at each initial decision. Block uncertain clocks, unknown limits or intervals overlapping a boundary within clock uncertainty. |
| Image and source | Approved intent plus verifier | Exact registry, repository and immutable OCI digest for each image. Require Linux AMD64. For an index, authenticate the descriptor link before admission. Require unambiguous resolution to the verified platform manifest. Block unless the exact scanned and authenticated image can be enforced. Recheck the effective digest after rollout. Match source repository, authorized ref and full commit, consumer/profile, engine repository and commit, committed configuration hash, verifier and build identities to trusted preparation. Require the complete consumer binding where applicable, including `producer`, `engineSnapshot`, `consumerSnapshot` and `configurationSha256`. |
| Destination | Administrator and approved intent | Match the locally pinned cluster identity, namespace name and live UID, API group/version/kind, workload name, service account name and UID, operation, authorized template and controller policy. CREATE requires the reserved absent slot. UPDATE also binds the prior workload UID, generation, template and exact resourceVersion. |
| Decision | Verifier, signed over by issuer | Require the selected four associations below, authenticated decision identity, trust profile, `golden-path-v1`, exact policy revision, PASS result and each required PASS. Bind every association to this source, image and delivery. |

Trusted preparation under administrator policy fixes intent and four exact selections independently of the submitter. Pin a distinct cluster identity at provisioning and replace it on recreation. Include the complete approved typed projection in the grant. The issuer reserves a unique ID for evaluation and checks the verifier's authenticated decision over that ID, intent, selections and policy revision before signing. Never reuse an earlier decision. The admission verifier obtains the reservation by trusted target and operation, verifies the grant and compares the decision references, source, policy and target against protected state and the actual final request. A label, annotation or bearer-selected permit cannot set any expected value.

For each digest require all four [contract predicates](../../../src/contracts.mjs) independently. Verify image signature `https://sigstore.dev/cosign/sign/v1`, CycloneDX `https://cyclonedx.org/bom`, SLSA `https://slsa.dev/provenance/v1` and `https://tfm-goldenpath.dev/attestations/verification-results/v1`. Validate authenticated subjects, trust, schemas and content under the [current contracts](../../../implementation/docs/EN/delivery-contracts.md). Require `unitTests`, `manifestPolicy`, `workflowPolicy`, `vulnerabilityPolicy`, `signature`, `sbom` and `provenance`. Optional Node/Java quality remains outside signed results. Local keys prove nothing about hosted certificate and transparency checks.

Record per predicate the signer and trust profile, subject, evidence locator and OCI descriptor digest, bundle digest, SHA-256 of the original decoded signed statement bytes and identity of the complete DSSE envelope in its declared representation. Preserve exact source bytes or immutable byte references during verification. [E](immutable-envelope-authorization.md#local-envelope) specifically hashes a separately published classic envelope blob. Require exact payload, type and signature association if E is used. Never reconstruct any original by serializing parsed JSON. Neither descriptor nor grant hash replaces a statement hash. Changed representation, signature or selection needs fresh approval under this proposal. Reordering and identical duplicates are inert. Selected FAIL plus unselected PASS, or SBOM without image signature, must block issuance.

### Persistence, retries and revocation

Require a single authoritative, durable history per cluster, namespace incarnation and workload slot, with atomic conditional transitions and monotonic fencing epochs. Maintain a name-level guard across UID changes. Admission reads never consume a permission. These are **requirements without a demonstrated implementation**.

| Event | Required outcome |
| --- | --- |
| Reserve and attempt | Reserve one signed grant and exact intent before submission. A dry run only evaluates. Concurrent identical requests can validate against the same reservation, but at most one initial transition may persist. Reject another intent. A request UID correlates diagnostics only. |
| Failure or lost response | Reconcile against a consistent read and trusted write history. Retry the same live reservation only with no earlier commit and either an absent CREATE target or the intact UPDATE predecessor. If the matching commit exists, return observed success to the coordinator without reapplying. AlreadyExists alone is insufficient. Block ambiguous state. |
| Commit and maintenance | Record observed UID, generation, approved template, controller identities and allowed active revisions. A separate protected maintenance decision for that incarnation permits controller repair after initial grant expiry. No fresh top-level write follows from it. Without that decision, block replacements and report availability loss. |
| Update and rollback | Require a fresh grant even for the same digest, redeployment or rollback. [Deployment permits unconditional updates](https://github.com/kubernetes/kubernetes/blob/v1.37.4/pkg/registry/apps/deployment/strategy.go#L148-L150). Compare the signed predecessor with oldObject on every evaluation and require a conditional write. A rollout needs an approved template change such as a bound revision marker. [An unchanged template can reuse a ReplicaSet](https://github.com/kubernetes/kubernetes/blob/v1.37.4/pkg/controller/deployment/util/deployment_util.go#L611-L638). A marker alone conveys no authority. A changed resourceVersion, including status churn, requires re-preparation. Allow old and new descendants only for the explicit overlap, then retire the old revision. |
| Revoke, expire or delete | End initial eligibility at expiry. Revocation also stops maintenance for the affected scope. Fence writers, drain or invalidate prior admissions through persistence, reconcile any late commit and retain a tombstone before freeing the name. Forbid bypass through namespace deletion or garbage collection. Recreation requires a new epoch and grant. Quarantine late commits after expiry or revocation without automatic maintenance. Running Pods need separate containment. |
| Outage or restoration | No new grants during issuer outage. Existing maintenance requires independently current state. Stop protected writes on lost quorum, stale data, uncertain time or unavailable verifier. Restore against an independently trusted high-water mark, reconcile live UIDs and deny unknown histories. Without a safe baseline, freeze and reauthorize under a new epoch. |

Cache only immutable verification work keyed by exact grant, key, policy, trust epoch and target. Recheck live eligibility, revocation, time, caller, parent and request every time. Limit cache lifetime to the earliest applicable deadline. For planned rotation distribute new trust first, bound overlap, issue with the new key and retire the old key after fencing. Compromise overrides overlap immediately. Never restore an older allow from cache or backup.

### Comparing the final workload

Use the same pinned Kubernetes schema and conversion/defaulting rules in trusted preparation and final validation. Compare a typed projection of the complete desired Deployment spec and Pod template plus all user-controlled metadata. Preserve list order and presence where significant. Ignore map ordering, normalize typed quantities exactly and equate omitted fields only to documented defaults. Reject duplicate and unknown fields in preparation and require [strict decoding](https://github.com/kubernetes/kubernetes/blob/v1.37.4/staging/src/k8s.io/apiserver/pkg/endpoints/handlers/create.go#L119-L137) on the protected submission path. Admission sees the decoded object and cannot detect discarded fields. Reject unmodeled mutations. An authorized server dry run helps predict defaults and approved injection, but the real post-mutation object must match again. Revalidate every update and deny uncovered write paths.

- Include selectors, replicas, rollout strategy, labels and annotations, service account and token mounting, pull secrets, all regular and init containers including sidecars, images by digest, commands, arguments, probes, lifecycle, resources, ports, network, scheduling, Pod and container security contexts, volumes, mounts and environment. Bind external ConfigMaps and Secrets to protected immutable versions and prevent replacement for the lifetime of the workload. Otherwise forbid those references. Do not copy secret values into grants.
- Exclude status, managedFields, server times and generated UID, generation and resourceVersion from desired equality. Check identity and concurrency separately. Restrict status to authenticated status writers and reject metadata changes except modeled deltas such as the [controller revision](https://github.com/kubernetes/kubernetes/blob/v1.37.4/pkg/controller/deployment/sync.go#L289-L297).
- Allow only the approved scheduler to bind each eligible Pod to a verified Linux AMD64 node. Check both bindings and pods/binding paths including [metadata merged onto the Pod](https://github.com/kubernetes/kubernetes/blob/v1.37.4/pkg/registry/core/pod/storage/storage.go#L258-L274). Reject unapproved finalizers, owner changes, injected images, direct Pods, debug and ephemeral container updates, scale and other subresource bypasses. Keep [tfm-runtime](../../../implementation/policies/kyverno/render.py) independent. A valid grant cannot excuse F11. Under D1, delegating tfm-signature, tfm-sbom, tfm-provenance and tfm-results would require prior verification and independent grant enforcement at admission.
- Require the authenticated Deployment controller for ReplicaSets and ReplicaSet controller for Pods. Verify a live unbroken owner UID chain, namespace, active revision and exact derived template. Validate generated names, revision labels, template hash, selectors and controller defaults against pinned derivation rules. An ownerReference alone is insufficient. Limit controller writes to authorized reconciliation and replica bounds. Refuse orphan adoption and unknown transformations. Observe Ready Pods, effective digest and HTTP separately.

### Reopening the gates

**Gate A — Official capability assessment** requires a supported path that demonstrates the missing write barrier or an equally strong alternative. **Gate B — Cryptographic counterexample** needs real signed fixtures and the official verifier for the table above, wrong issuer/key/audience, time and rotation edges, modified or ambiguous fields, swapped originals, stale state and recovery. **Gate C — Real admission validation** needs an isolated patched cluster, real RBAC, L01, F11, denial integrity, restart, deadlines, cold and warm cache, concurrency, protected reversal and verified cleanup. Gates B and C were NOT_EXECUTED for independent delivery authorization.

For F13 distinguish complete inventory and missing results in CI, refusal to issue, Kubernetes denial for a missing grant, and direct denial for a missing original. The last requires a direct checker. [Historical F13](immutable-envelope-authorization.md#local-envelope) made no pre-issuance admission request. Preserve NOT_EXECUTED. Count a negative only with the expected input, reached control, precise reason and intact positive counterpart. Network, permissions, dependencies, transport, verifier or storage errors block progress as operational failures. A nonzero exit proves no rejection by itself.

<a id="decision-and-scope"></a>
## Historical decision and scope

The following ADR and validation notes retain their dated scope. Pending approvals, proposed next steps and implementation gates below describe the original study. See the [product decisions](cloud-execution-plan.md#owner-decisions) for current criteria.

### Separate experimental proposal — 1 November 2026

The owner authorized investigation of **immutable signed-envelope artifacts** on
`spike/inmutable-envelope-authorization`; this is not adoption approval or a
replacement of the statement-byte contract below. For the classic path, select
the SHA-256 of the complete DSSE envelope OCI blob and require its digest to be
associated with the same authenticated, content-checked object. Repacking or
re-signing may require new trusted preparation. Bundles remain canonical; an
additional admission representation needs explicit payload/signature association
and unchanged image, authority and delivery-context checks. Four independent
requirements and delivery-specific scope A remain mandatory.

The [new feasibility report](immutable-envelope-authorization.md) records
**INCONCLUSIVE**: minimal CLI selection and the real sign/v1 producer work, but
official support for a currently maintained Kubernetes/controller combination
was not established. Full local contracts, admission and hosted validation are
NOT_EXECUTED. PR #67 merged as `7ba200f`; its earlier NO_GO and pending human
review remain historical facts, not migration approval. The original proposal
and observations below are preserved.

### Original statement-byte proposal — 30 October 2026

Recommend **authorizing one concrete delivery against explicitly selected,
authenticated evidence**, using the existing trusted run configuration, CI
verification, renderer and coordinator. Identify each selected statement by the
SHA-256 of its exact signed statement bytes. Do not select by registry order,
arbitrary historical PASS, an opaque ID alone, or greatest timestamp.

The product needs delivery authorization now (A). Continuous reassessment,
automatic supersession and revocation (B) are deferred. A new scan or FAIL in a
registry is not automatically a command to revoke a previously configured
delivery. Changing that decision requires a new trusted preparation. This narrower
claim avoids building an authorization service or promising freshness that the
registry cannot establish. It also deliberately narrows the more ambitious
current-authorization recommendation in PR #65.

**Feasibility outcome:** no inspected official Kyverno release implements the
complete proposed selection contract. The unpublished #18049 selector is not
sufficient either. A signed-subject annotation filter is available and was tested,
but does not resolve conflicting contents with the same identifier. Keep the
active ClusterPolicy path and `golden-path-v1` unchanged. Design approval does not
authorize migration or establish compatibility. The next implementation branch is
`feat/delivery-authorization-selection`, gated by the capabilities and tests below.

This ADR is a product decision proposal, not a security standard requiring all
historical statements to conform. Its model tables are intended oracles for future
implementation; they are not observations of Kyverno.

## Base, references and evidence boundaries

Fetched `origin` and started from main
`e0fbe6490794b0da679777d465117a43bdb482ad`. PR
[#65](https://github.com/tfm-goldenpath/golden-path-lab/pull/65) was still OPEN,
ready for review, at `f553b9eacad6ee6a4eb1ebcc0d8608315dd1793b` on this consultation.
At that initial preparation, no merge or cherry-pick was performed. Its
[canonical investigation](https://github.com/tfm-goldenpath/golden-path-lab/blob/f553b9eacad6ee6a4eb1ebcc0d8608315dd1793b/docs/EN/maintainers/kyverno-cel-migration.md)
and [reproducer](https://github.com/tfm-goldenpath/golden-path-lab/blob/f553b9eacad6ee6a4eb1ebcc0d8608315dd1793b/implementacion/tests/integration/kyverno-cel-capabilities.py)
remain commit-pinned references to the original research. PR #65 subsequently
merged into main as `2b654f94e9c1bbb42ee3a6e75e788bc167407787` at
**2026-10-30T20:19:06Z**. PR #66 now incorporates that main revision to resolve
the TODO overlap, retaining both the completed research record and this proposed
design. The [research document](kyverno-cel-migration.md) and reproducer are now
present in this branch; the original execution provenance is unchanged. After synchronization, the combined
inventory covers **519 tracked paths**; its 10 tests, 174 relative documentation
links, Bash syntax and diff checks pass. Runtime, tests and pins match current main.

PR #65 observed order-dependent **selection of authenticated content** in
1.19.2: same reference and signed bytes, reversed referrers, reject/accept/reject.
That is not signature forgery, acceptance with no conforming results, or a general
vulnerability claim for every Kyverno configuration. The old engine was
characterized with CLI; the candidate CEL engine also received real admission
requests. Those synthetic predicates are not the complete Golden Path contract.
Its executed probe hash was
`226a2ba5f9fbeb301638068af6e67602443f675961cb9c373c144f467d76e9ae`, executed from
`19c1094` plus recorded changes before the later documentation commit. Neither
that execution nor passing CI is attributed to this design branch. Original
results, failed attempts and NOT_EXECUTED cases remain unchanged.

## Product context and authority

The existing [delivery contracts](../../../implementacion/docs/EN/delivery-contracts.md)
and [modular architecture](../../../implementacion/docs/EN/architecture.md) remain
active. The following is the proposed future context, frozen for one preparation:

| Expected value | Trusted source and permitted writer | Admission obligation |
| --- | --- | --- |
| Exact image repository and `sha256` digest | Coordinator resolves the built/published object; authorized operator selects source/configuration | Reject tags, a different repository or subject; no automatic tag mutation |
| Four statement types | Reviewed contract/renderer code | Independent `https://sigstore.dev/cosign/sign/v1`, CycloneDX, SLSA provenance and verification-results; no substitution |
| Local authority | Explicit development public key from the owned run | Same key; local timestamp/log exceptions stay local |
| Hosted authority | Reviewed workflow configuration: exact identity/ref, GitHub issuer and roots | Signature, digest, certificate and transparency verification; anchor/escape any identity regex; never widen to arbitrary branches |
| Source repository/revision | Trusted source selection and captured immutable commit | Exact authenticated source; the received statement cannot choose the expectation |
| Contract and policy version | Reviewed producer/validator/renderer configuration | Exact expected version, never “any known version” chosen by the workload |
| Build type/builder | Existing lane-specific contract | Local build type/builder or exact hosted workflow builder, wherever currently required |
| Selected statement hashes | Existing CI authenticates the exact retained statements; coordinator binds their hashes into the reviewed preparation | Retrieve and authenticate those contents independently at admission, then evaluate all fields on each same statement |
| Namespace/resource/operation | Existing platform configuration | Preserve protected Pod/Deployment CREATE/UPDATE and existing subresource/runtime boundaries |

No new environment/channel dimension is needed: A/B already changes authority and
build contracts. Add one later only if it changes a real authorization decision.
Do not let a workload label choose a more permissive lane, source, policy or hash.

The administrator/authorized coordinator can write policy specifications, trust
and preparations. The deployer can request workloads only. The future binding
must be embedded in generated policy constants, persisted with the run receipt,
and checked against actual API/kind/name/UID/spec/generation where exposed. It is
not a ConfigMap selected by a Pod annotation. No new mutable authority store,
database, ledger, webhook or custom cryptographic verifier is proposed.

An administrator capable of replacing admission policies remains trusted; this
design does not defend against that administrator or a fully compromised authorized
producer. Receipt hashes are custody/binding evidence, not a new signature chain.
The existing official verifiers still establish cryptographic authenticity.

```mermaid
flowchart LR
    subgraph CI[Trusted build and delivery administration]
        P[Existing producer and authorized signer]
        V[Existing official CI verifiers]
        C[Coordinator: frozen context and four statement hashes]
        R[Renderer: protected policy constants]
    end
    E[Registry and retained signed bundles]
    W[Restricted workload requester]
    A[Official admission verifier and content evaluation]
    D[Accept / reject / integration error]
    P --> E
    E --> V
    V --> C
    C --> R
    R --> A
    E --> A
    W -->|Pod or Deployment; no authority to select policy| A
    A --> D
```

The registry is an untrusted transport and can withhold objects. Authentication is
required on both crossings into trusted evaluation. The requester cannot write
the CI/coordinator/policy boundary. Local administration controls both signer and
cluster; it is a laboratory trust model, not hosted OIDC isolation.

## Options compared

“Applicable” first means authenticated by the required authority, bound to the
image digest and correct statement type. For the proposed selection it additionally
means the exact content designated by trusted configuration; its source/version/
builder must still be evaluated and pass. A recognized other context cannot
supply evidence for this one. PASS is always an outcome to evaluate **after**
selection, never a filter that removes FAIL candidates.

| Strategy | Admission and recovery | Old/contradictory evidence | Cost and official capability |
| --- | --- | --- | --- |
| All authenticated applicable statements conform | Accept a nonempty set only if each complete statement passes; old FAIL can block same-context recovery until the scope or delivered artifact legitimately changes | Reject visible contradictions; cannot discover a hidden FAIL | Small policy, but applicability/history management is difficult. Active legacy CLI characterization checks every matching statement. IVP 1.19.2 and #18049 do not expose all candidates for this contract |
| At least one complete applicable statement conforms | Accept a complete PASS, including recovery after FAIL; reject partial/complementary statements | Old PASS can survive a newer FAIL. Valid only for an explicitly monotonic permission product, not implicit revocation | Simple existential rule if an authenticated collection exists; `verifyAttestationSignatures` count counts successful attestors, not complete statements. No such collection is exposed by inspected IVP |
| **Exact content selected by trusted preparation** | Require the four designated statements, authenticate each and evaluate the whole contract. Recovery uses a newly prepared binding, never a registry-only override | Registry cannot substitute another authentic PASS for an expected different content hash. New unselected results do not revoke a frozen delivery | Four hashes in existing configuration/receipts; no clock or service. Requires official preselection of authenticated exact contents or an authenticated collection. Inspected Kyverno lacks it; filtering an opaque ID is insufficient |
| Current authorization by time and supersession | New authorized FAIL may revoke and new authorized PASS may recover, if trusted rules establish currentness | Visible maximum time is insufficient; equal-time contradiction must be resolved by authority, not bytes | Requires authoritative head/minimum sequence or other trusted state, time-source rules, expiration/skew and concurrency handling. #18049's newest selector supplies only part of this and no rollback protection. Defer B |

## Proposed contract: immutable preparation, exact contents

1. The existing producer creates modern bundles. Existing CI verifies each exact
   bundle, digest, authority and full applicable content contract. For hosted native
   provenance, preserve the exact authenticated statement corresponding to the
   GitHub verifier output. Fail if that association cannot be established.
2. Compute `sha256` over the decoded DSSE **statement bytes**, without JSON
   reserialization, and bind one hash per type and image to trusted preparation.
   This is a content identifier, not a signed assertion that an arbitrary
   `authorizationId` equals a hash. Admission must hash the very bytes it
   authenticated and compare them with the trusted expected value. A hash in an
   OCI annotation or an unvalidated signed field is insufficient.
3. After authentication, select exact expected content, independent of retrieval
   order. Re-signing identical bytes need not create a new authorization; different
   serialized bytes need a new explicit binding even if their JSON is equivalent.
   Other contents are not fallback authorizations. Selection must not discard
   FAIL because of its outcome. Duplicate exact content has one meaning.
4. Evaluate the selected complete statement. Results require exact source and
   policy version, `result=PASS`, and all seven existing PASS checks: `unitTests`,
   `manifestPolicy`, `workflowPolicy`, `vulnerabilityPolicy`, `signature`, `sbom`,
   `provenance`. Neither fields nor checks may be assembled across statements.
   Keep the independent sign/v1 requirement, CycloneDX conditions/full-schema CI
   boundary and existing provenance source/build requirements.
5. All four independently required statements must succeed. Choosing specific
   SBOM/provenance contents does not give them results-style temporal supersession.
   Inventory completeness remains a CI/laboratory property; admission is not proof
   that every object in the registry was retrieved or that an SBOM is exhaustive.
6. No binding yet, missing selected content, failed cryptography, registry/auth/
   network errors or invalid policy stop protected delivery. Report the actual
   cause; failure to retrieve is not proof of absence. Existing F07/F08/F13
   attribution must eventually cover every admitted representation and retain
   original diagnostics. A generic Kyverno failure does not identify the object
   it authenticated.
7. Bindings are immutable for a prepared laboratory. Serialize configuration and
   delivery using the existing coordinator ownership model. Reject resume after
   an unexpected source, trust, policy or binding change. Initial and replacement
   images each need their own complete binding. Do not install a partially prepared
   allow path while results have not yet been issued.

No new `authorizationId`, sequence, issuance or expiry field is required for A.
This avoids pretending that an editable annotation is authority or that a signed
sequence alone prevents rollback. The annotation experiment below evaluates an
alternative, **not** the proposed exact-content guarantee. Conflicts in opaque IDs
are not resolved by assigning lexicographic precedence. If a future implementation
uses IDs instead of content hashes, it needs separate authenticated uniqueness and
conflict enforcement; that is outside this recommendation.

Modern bundles remain the canonical generation, CI verification and custody
format. An official admission representation may be used only after demonstrating
all four guarantees, same authenticated-content association and the full decision
matrix. A conventional classic image signature is not an in-toto sign/v1 DSSE
statement. Classic storage of DSSE is another case. Neither lookup nor a local
timestamp-free failure establishes hosted/classic support. Preserve the format
decision in PR #65 and require new tests before admitting another representation.

This is a **semantic contract change**, even if existing statement fields can be
reused: old unrelated matching statements would no longer veto a specifically
selected authorization. Reserve a reviewed successor policy version (proposed
`golden-path-v2`) and a versioned preparation/binding receipt for implementation.
Do not reinterpret `golden-path-v1` or change its bytes, producer, schema, policy
version or historical evidence in this branch. A new predicate URI is needed only
if the reviewed statement schema changes; changing the policy version is not an
automatic reason to replace the current results predicate URI.

## Decision table for future implementation

`ACCEPT` assumes safe runtime input and all unrelated controls pass. `REJECT`
means a demonstrated mandatory-content violation. `ERROR` blocks delivery but
does not count as scenario detection. `LIMIT` is a guarantee outside A, not a test
pass. All rows are **proposed expectations**, except executions explicitly reported
later. E is the trusted expected content binding, not a value supplied by the Pod.

| Context and input | Expected decision | Reason / required test |
| --- | --- | --- |
| Complete conforming selected statements for all four types | ACCEPT | Authenticate, exact byte hashes, full same-statement fields |
| Selected sign/v1 absent, other three present | REJECT if absence established; otherwise ERROR | SBOM/results signatures cannot replace independent image signature |
| Selected SBOM absent | REJECT/ERROR as above | No provenance/results substitution |
| Selected provenance absent | REJECT/ERROR as above | No source assertions from another type |
| Selected results absent | REJECT/ERROR as above | No deployment before complete authorization |
| Wrong digest, signer, identity, repository, revision, builder or policy | REJECT when isolated and established; verification ambiguity is ERROR | Valid cryptography alone cannot authorize a different context |
| Identical authenticated duplicates of E | ACCEPT | Same statement bytes; no new decision or renewed lifetime |
| Distinct conforming statements, one equals E | ACCEPT in both orders | Only designated complete content authorizes; absence of E blocks even if another PASS exists |
| Contradictory statements in both orders; E designates FAIL | REJECT both | Outcome evaluated after selection; old PASS cannot substitute |
| Contradictory statements; E designates PASS | ACCEPT both under A; LIMIT for automatic revocation | Selected permission remains until trusted preparation changes; explicitly not current-by-registry semantics |
| Old PASS then later FAIL, no trusted configuration change | Same decision under A; LIMIT | Neither visibility nor timestamp grants authority to change the binding |
| Old FAIL then operator-approved recovery with new E/PASS and complete independent evidence | ACCEPT only in fresh prepared environment | Same-digest recovery needs new binding; preserve failed preparation. Unapproved registry PASS cannot recover |
| Dates absent, future or equal in results | Do not select by them | A has no lifetime claim. Existing certificate/transparency validity still enforced; future invalid crypto evidence blocks |
| Same opaque ID/sequence, contradictory contents | Content hashes distinguish them; select only E, never the ID/sequence | If trusted configuration assigns two hashes to one required slot, ERROR. If an ID-based alternative cannot reject ambiguous duplicates, it is not an implementation of this proposal |
| Another source or policy version beside E | Cannot substitute; ACCEPT only if E itself satisfies configured context | Unknown versions in selected content reject; changing context requires trusted preparation |
| Complementary statements, neither complete | REJECT | Never combine seven checks or source/build fields across statements |
| Registry hides newer FAIL, returns selected old PASS | ACCEPT under unchanged E; LIMIT for automatic freshness/revocation | If administrator changed E to newer content, hidden E blocks; registry cannot roll E back |
| Partial publication of four selected contents | REJECT only for established absence, otherwise ERROR | No temporary exception while publication completes; retry after fresh complete verification |
| Concurrent change of expected authorization/policy | ERROR at coordinator boundary; retire affected preparation | No cross-policy atomic transaction claimed; use isolated fresh environment, serialize authorized changes and confirm actual specs/probes before deployment |
| Cached success after trust/context/policy change | Must not authorize changed preparation | Keep verification cache disabled initially; demonstrate fresh retrieval and unchanged specs, plus manipulated workload annotation negatives |
| Malformed/invalid required bundle or unavailable registry credentials/network | ERROR, or isolated verified cryptographic rejection | No alternate representation may omit a required check; do not report a missing-evidence detection from a transport/certificate error |

## Security limits and state

The only additional trusted state for A is the frozen binding in existing run
configuration and generated policy specs. The authorized coordinator maintains it;
the workload actor has no write privilege. If binding validation/readiness is
unavailable, stop delivery. Policy absence or webhook bypass remains a platform
failure requiring existing availability/RBAC protections; a saved receipt cannot
enforce admission by itself.

The registry can withhold a later authentic decision. The newest visible date and
Rekor inclusion cannot prove that no later authorization or revocation exists.
A signed sequence needs an independently known minimum to prevent rollback.
Expiration only bounds replay and does not provide immediate revocation. A
byte-based tie-break is deterministic but does not decide whose authorization
prevails. These are reasons to defer B rather than invent clocks or a ledger.

Changing policies denies subsequent admissions; it does not evict running Pods.
Kubernetes/controller propagation and in-flight requests are not a linearizable
revocation protocol. A frozen preparation may continue authorizing its original
contents until the trusted operator retires it; the product must not call this
continuous security reassessment. An administrator intentionally restoring an old
binding can authorize old contents. There is no autonomous anti-rollback state.

Future B would need approved authoritative head/supersession state, atomic update
semantics, expiry/skew/time-source rules, cache invalidation and an explicit policy
for existing workloads. None is created by this ADR. A runtime-only migration to
ValidatingPolicy could be a separately justified increment, but retaining legacy
image verification still depends on ClusterPolicy and does not solve its removal.

## Official support and implementation inspected

Direct GitHub release/PR consultation began **2026-10-30T19:27:59Z**; pinned
source retrieval completed **2026-10-30T19:28:59Z**. Artifact checks followed on
the same UTC date; support/migration/schedule pages were also captured directly at
**19:45:43–19:45:44Z**. Commands, raw responses and hashes are retained in the small
design evidence package, without credentials:

```bash
gh api repos/kyverno/kyverno/releases/latest
gh api 'repos/kyverno/kyverno/releases?per_page=20'
gh api repos/kyverno/kyverno/pulls/18049
```

| Official source | Checked result and practical consequence |
| --- | --- |
| [Latest release API](https://api.github.com/repos/kyverno/kyverno/releases/latest), [20-release inventory](https://api.github.com/repos/kyverno/kyverno/releases?per_page=20), [v1.19.2](https://github.com/kyverno/kyverno/releases/tag/v1.19.2) | Latest stable remains **1.19.2**, published 20 October. No newer release/RC with the selector was identified; publication after a merge does not imply inclusion |
| [Community patch support](https://kyverno.io/docs/installation/releases/#community-patch-support) | Supported branch **1.19**, critical bugs and high/critical CVEs; Kubernetes **1.33–1.35**. Support ends at 1.20 release, estimated November, not a confirmed calendar day. 1.19 is not declared unsupported on 30 October |
| [Migration guide](https://kyverno.io/docs/guides/migration-to-cel/) and [API schedule](https://kyverno.io/docs/policy-types/overview/#deprecation-schedule-for-legacy-types) | ClusterPolicy deprecated in 1.19, removal announced for 1.20; stable CEL `policies.kyverno.io/v1`. General feature-parity documentation is not evidence of our selection contract |
| [Official chart index](https://kyverno.github.io/kyverno/index.yaml) | Chart **3.9.2**, appVersion **v1.19.2**, archive SHA-256 `f6fe7184544d5e2ee33a77808c09e67aa603ce6560cc197038fde31d727c861e`; retained archive matches index/lock. Chart's permissive Kubernetes minimum is not the tested support matrix |
| Existing platform/pins | Controller and CLI **1.19.2**, chart **3.9.2**, Kubernetes **1.35.8**, Helm **4.3.1**, Cosign CLI **3.1.4**. Kubernetes is inside the documented range. Prior integrations are linked through #65/main maintenance records; no new full platform integration here |

Reviewed final [#18049](https://github.com/kyverno/kyverno/pull/18049), merged as
`edd8b239e393a611137a5d466d12cdc416331224` on 17 October, and re-fetched the
[release verifier](https://github.com/kyverno/kyverno/blob/v1.19.2/pkg/image/verifiers/ivpol/cosign/verifier.go),
[merge verifier](https://github.com/kyverno/kyverno/blob/edd8b239e393a611137a5d466d12cdc416331224/pkg/image/verifiers/ivpol/cosign/verifier.go)
and [timestamp implementation](https://github.com/kyverno/kyverno/blob/edd8b239e393a611137a5d466d12cdc416331224/pkg/image/verifiers/ivpol/cosign/timestamp.go).
New main `a6ff05d62e1f23833afacbe94256fb02c0f989f7` still has identical
verifier/timestamp bytes to that merge. Release branch
`302ab28f3877e04cfa2b8de5995ea98f3cfda357` still has the 1.19.2 overwrite loop
and no timestamp file; path history shows no equivalent backport. Merge versus
v1.19.2 is diverged (98 ahead / 279 behind). Reuse #65's older-tag inspection for
1.19.0/1.19.1/1.19.2-rc.5; it is not newly executed here.

The 1.19.2 verifier file SHA-256 is
`808531702f1cdf4fdcb5f28c4612a8e900b5debfdb7cdb9e773c1e88933cdafa`;
merge/main timestamp file is
`c6028aa964059aa9cdc312ff5a78501238493218d4c3752729a2097f8df5700d`.
The fix is in development source, **not an identified published release**. Its
future inclusion would still require contract validation, not automatic adoption.

Artifact checks go beyond tag dates:

- Rechecked official CLI archive against freshly retrieved published checksums:
  `357eaf1df8bc24ddd5a73979fadeaae6a032e8710f11af264229756e4956bf4a`.
  Its member matches installed binary
  `dd492a230e3f7c68235efbf925932cdb34cefbabbd4436d932c3287d9450eea8`.
- Read the pinned official controller OCI index
  `sha256:c8c4dd09e720d2cd7fd24ca73ac28e46651001372f988e0cba3f2f612f04b955`,
  amd64 manifest
  `sha256:6f0c520054d863a4a3df53ac7bb67d571d20421b77b99809013a62ec5f1d5947`
  and content-addressed binary layer. `go version -m` on the extracted controller
  (without executing it) reports Cosign **3.1.2**, sigstore **1.10.9**,
  sigstore-go **1.3.0**, Rekor **1.5.3**, rekor-tiles/v2 **2.3.0**, matching the
  CLI build and release dependencies. Controller binary SHA-256:
  `7913082b95920ca27f3490a80c5fe63fc5b0b894d2aab5791e16b2a1f044f7b3`.
- Both official binaries report revision
  `e63308f1e16c05cd009ac4864be6ec25c66b49be` and `vcs.modified=true` in their
  publisher build metadata. This is not a local build/fork. Temporary controller
  layer/binary files were removed; their hashes/build metadata remain.
- #18049 merge dependencies instead use Cosign **3.1.3**, sigstore **1.11.0**,
  sigstore-go **1.3.0**. Updating our Cosign CLI to 3.1.4 did not update the
  controller's verifier. Pins remain untouched in this branch.

### What the official functions do, and what is missing

`VerifyAttestationSignature` authenticates candidates and image subject before
calling `AttestationToPayloadJSON`. In 1.19.2,
`AddVerifiedIntotoPayloads` overwrites the payload for a predicate type.
`verifyAttestationSignatures(image, attestation, attestors)` returns an attestor
success count; `extractPayload(image, attestation)` returns one selected payload.
Neither is an API for all authenticated statements or an exact statement-hash
selector. See the pinned
[CEL function declarations](https://github.com/kyverno/kyverno/blob/v1.19.2/pkg/cel/libs/imageverify/lib.go),
[implementation/cache](https://github.com/kyverno/kyverno/blob/v1.19.2/pkg/cel/libs/imageverify/impl.go)
and [API types](https://github.com/kyverno/api/blob/fb2785727f98/api/policies.kyverno.io/v1alpha1/imagevalidating_policy.go).
`source.repository` changes retrieval location, not authenticated selection by
content hash. `attestations.intoto.type` chooses a predicate, not an authorization.
Comparing fields *after* overwrite can fail closed on a wrong selected statement,
but does not provide order-independent acceptance of the designated valid one.

`cosign.annotations` becomes the expected map passed to
[`IntotoSubjectClaimVerifier`](https://github.com/sigstore/cosign/blob/v3.1.2/pkg/cosign/verifiers.go).
It compares annotations **inside the signed matching subject**, after bundle
authentication, before adding candidates. This is a useful official context
filter, not a mutable Pod annotation. However, two different statements can carry
the same authenticated annotation. It neither computes a content hash nor proves
unique ID assignment. A signed `contentHash` field is also only an assertion until
the verifier compares it with the same authenticated bytes. Do not use it as a
substitute for that missing comparison/selection capability.

The final #18049 implementation changes selection, not the exposed interface:

- Associates each successful signature with its same verified bundle/result;
  deduplicates identical extracted payload bytes and retains available/later times
  for identical payloads. Selection groups by image/predicate, not our full
  authority/source/policy context. Request-scoped candidate storage also merges
  across attestors/evaluations; it is not per-authority isolation.
- A singleton needs no time. Multiple distinct candidates use bundle times if
  **all** have them, otherwise statement times if **all** have them, else fail for
  lack of a common source category. Latest wins; equal times choose the
  lexicographically greatest payload bytes, including contradictory decisions.
  It does not expose every statement or reject every semantic conflict.
- Bundle times first come from the corresponding verification result's earliest
  nonzero `VerifiedTimestamps`. The helper does not inspect the timestamp type;
  some sigstore-go configurations can report verifier `CurrentTime`. Association
  fallback compares envelope/payload with the same bundle, tries verified log or
  RFC3161 timestamps, and includes a raw integrated-time fallback relying on prior
  authentication. Classic DSSE uses verified-signature-associated Rekor or TSA
  material. Bundle time is not necessarily the producer's decision time, nor a
  common trusted clock across every candidate.
- Statement time is an authenticated author assertion: first parseable recognized
  string in predicate metadata, run metadata, creationInfo, predicate/top-level
  date fields, including build/scan start/finish. It accepts RFC3339 and some
  zone-less layouts, not numeric epochs; it does not choose the maximum of all
  fields. No future-date bound, TTL, minimum sequence or revocation state is added.
- Timestamp-free local keys use Cosign's no-observer profile; distinct results
  without usable times would fail even if both conform. Hosted trusted log/TSA
  proofs can enable newest selection. Identical duplicates can be a singleton in
  either lane. These patched-engine conclusions are **source analysis**, not CLI,
  admission or hosted execution. Detailed time-source references remain in #65.

The cache in released IVP includes attestor material/policy-derived keys and can
restore authenticated payloads. It is a different path from legacy caching.
Do not infer invalidation of every trust/context change from key design. The first
implementation must disable it explicitly and prove fresh behavior; re-enabling
requires its own context/rotation/staleness tests. Workload annotations cannot
replace verification even when they resemble an engine receipt.

## Bounded new feasibility experiment

One uncertainty could change the decision: whether the official signed-subject
annotation filter could supply exact authorization selection. Reused PR #65's
hash-pinned `Probe` in an **ignored evidence adapter**, without copying its commits
into this branch or adding another production/test entry point. It used the
existing registry, signing, order proxy, evaluation-count checks and cleanup;
no Kubernetes cluster was created. CLI 1.19.2, Cosign 3.1.4, timestamp-free local
key, new image/bundles, disabled CLI verification cache. The four synthetic
predicate checks remain independent. Only results uses a second attestor with:

```json
{"name":"selected","cosign":{"annotations":{"golden-path.dev/authorization-id":"expected"}}}
```

This fragment omits the required key/trust configuration; it is an explanation,
not an installable policy. Raw statements were signed with official
`cosign attest-blob --statement`, not a custom cryptographic implementation.
The statement's matching subject contains that annotation; `authorized` is in
the signed predicate. These are synthetic fields, not golden-path-v1 results.

| Inputs / intended ID-filter oracle | Official CLI observation |
| --- | --- |
| Expected-ID PASS; other three required types valid | ACCEPT, one evaluation |
| Wrong-ID PASS only, or no ID | REJECT in each case; filter-specific fixture evidence, no F07/F13 attribution claimed |
| Expected-ID PASS plus other-ID FAIL, both orders on the same reference | ACCEPT / ACCEPT |
| Expected-ID FAIL plus other-ID PASS, both orders | REJECT / REJECT |
| Expected-ID PASS and FAIL sharing the ID, both orders; intended conflict rejection | REJECT / **ACCEPT**: opaque-ID alternative fails |

Run `annotations-02`: nine evaluated observations, no skipped resources or engine
errors. Test execution **COMPLETED**, filter capability observed, conflict-contract
evaluation **FAIL**, migration adoption **BLOCKED** (exit 2). This is not a new
execution of the proposed hash-selection contract and not real admission.
Referrer order alone changed within each paired case; request and immutable
manifest/blob hashes were checked. Image digest:
`sha256:704717fe31296e1e64a8ce6fe21161b00c9350bf0673f7d49e2e08da776ef331`.
The executed adapter SHA-256 is
`79b264454129a8541e55b773e1e10a4476d175851aaa4943626484949edd3d9f`;
it imported the reference probe hash recorded above. Execution preceded the design
commit, from base `e0fbe64` with an ignored adapter and uncommitted documentation.
The actual code/lock identities are retained in `source.json`; no execution of a
later commit or an implemented hash selector is inferred.

Preserve `annotations-01` as a test-adapter **ERROR** before engine evaluation:
`cosign attest` did not consume a raw statement, and an overly case-sensitive
cleanup assertion obscured that error. The container was removed and absence
logged. The corrected adapter uses `attest-blob` and checks the owner label and
case-normalized absence diagnostic. These failures are not control detections.

The retained adapter accepts `--reference-probe` and `--output`, asserts the exact
reference probe hash above and refuses an existing output directory. Reproduction
uses that file at its normal path in a checkout of the referenced commit, pinned
tools on PATH, and the adapter from the retained package. It creates only an owned
temporary local registry and removes it. Normal delivery/demo commands neither
reference nor install any of these research fixtures. Do not rerun the full #65
matrix merely to confirm this already isolated limitation.

| Evidence level | This branch's claim |
| --- | --- |
| Official source/history/artifact inspection | Completed, exact references above |
| Proposed model/decision table | Design reasoning only; no test that merely repeats the prose |
| Official CLI | Nine new synthetic signed-ID-filter observations; full hash-selection contract NOT_EXECUTED |
| Actual admission | NOT_EXECUTED here; #65 observations retain their original boundary |
| Hosted exact identity/certificate/transparency | NOT_EXECUTED for this contract; existing legacy runs do not validate it |
| Full delivery/demo/vulnerability suite and campaign | NOT_EXECUTED here; no new runtime implementation to validate |

## Implementation gate, fallback and reversal

**Current exit: the proposed contract is not implementable with the inspected
maintained Kyverno APIs.** This is bounded to the inspected releases and main,
not a claim about all future versions. #18049 is unpublished and insufficient;
waiting only for its release is not an implementation plan. Approve A's scope
and oracle independently, then require an official capability to select the exact
authenticated statement (or expose a collection plus same-byte hash binding)
before starting runtime implementation. Never construct a fork, custom crypto,
verification webhook, ledger or another authorization service to fill the gap.

The 2 November 2026 review is **upcoming**, not overdue on this consultation date.
Recheck sooner if 1.20 is released. The already existing reminder for
30 November 2026 at 09:00 Europe/Madrid is unchanged; it is neither the confirmed
retirement date nor permission for automatic upgrades. No automatic policy removal
or update is configured.

One bounded maintained alternative is worth evaluating if an official Kyverno
route is unavailable before support ends: **Sigstore policy-controller for image
evidence, with Kyverno ValidatingPolicy for runtime controls**. Its
[official overview/API guidance](https://docs.sigstore.dev/policy-controller/overview/)
documents key/keyless authorities and attestation policy evaluation. That is an
evaluation candidate, not demonstrated support for our exact selection contract.
It adds a second maintained admission component and policy language/inventory,
so prefer Kyverno if it gains the needed official capability. Before selecting
this alternative, pin a supported release and test same-byte selection, sign/v1
independence, modern bundles, GitHub trust, errors and both orders; review tag
resolution defaults against our tag rejection requirement. Stop the replacement
if any mandatory property cannot be implemented. No engine substitution is made
here. No second alternative or platform expansion is needed for this decision.

The next PR, `feat/delivery-authorization-selection`, must be bounded as follows:

1. **Entry gate:** human approval of the new semantic version/scope and a small
   official-version proof of exact-content selection, including contradictory
   contents and independent authorities, with the expected binding from trusted
   configuration. Release notes or #18049's closure alone cannot satisfy it.
2. Reuse `context.sh` for frozen bindings; `attestations.sh`,
   `verified-bundle-statement.mjs`/`github-attestation.mjs` for association of exact
   already-authenticated bytes; `lab-contracts.mjs` for versioned content checks;
   the renderer for literal expectations. Hashing/selection is not a new verifier.
   Keep workflow YAML as orchestration and avoid adding producer timestamps or
   authorization-service infrastructure.
3. Adapt readiness stages (`initial`, `update`, `prepared`, `authorized`), explicit
   resource inventories, RBAC, snapshots, diagnostics and historical readers.
   Protect preparation/binding/policy writes from the deployer. Preserve original
   diagnostics and errors distinct from attributable rejection. Review F07/F08/F13
   inventories across every enabled representation before changing their readers.
4. Verify the complete decision table with official CLI and real admission, then
   Pod/Deployment CREATE/UPDATE, oldObject, init/ephemeral containers, namespace
   boundaries, tag rejection, legitimate L06, annotation bypass and cache cases.
   Full independent contract/cryptography tests must precede fresh sequential
   delivery/demo/vulnerability integrations and independently verified L01.
5. Require a newly authorized hosted run on the exact candidate SHA, both native
   provenances, four evidence types, exact branch identity/certificates/transparency,
   implemented negative cases and recovery. Unsupported hosted negatives remain
   NOT_EXECUTED. No hosted run is dispatched merely for this design.

Cost: four small hashes per image and versioned receipt/configuration plumbing
reuse existing modules. Most work is official-engine capability validation,
availability/diagnostics and regression of the four independent controls; it is
not a one-line API rename. Exact-byte binding makes reserialization/re-signing
behavior explicit and requires deliberate fresh preparation for changed contents.
No time service or perpetual authorization database is needed for A.

Reversal in this branch is documentation-only. For a future implementation,
retire its owned laboratory using the existing validated-ownership cleanup,
preserve the package, and prepare a **separate fresh environment** at the previous
revision/pins/contract. Do not edit a sealed preparation, reinterpret v2 as v1,
mix ClusterPolicy and CEL as a success proof, or downgrade a live production
cluster. Restoring an earlier revision after community support ends is a recovery
experiment, not a supported long-term operating recommendation.

## Validation and custody for this design branch

Initial design validation: documentation relative links (170 checked), Bash block syntax and explanatory JSON
parse checks pass; the ownership inventory covers **515 tracked paths** and its
**10 existing tests pass**. `git diff --check` passes. The six tracked changes are
this EN/ES ADR, both navigation indexes, TODO and inventory. Production policies,
producers, workflows, tests, pins and historical records are byte-identical to the
base. No new executable is installed from the normal delivery/demo entry points.
Shared CI runs on the final PR SHA; its actual status belongs in the PR checks,
not in an inferred claim of contract feasibility. No redundant full local suite
or hosted workflow was dispatched for documentation-only tracked changes.

The sequential CLI experiment and subsequent read-only artifact inspection stayed
within **4 cores / 16 GB RAM / 32 GB disk**, with 9.1 GiB initially and 9.0 GiB
finally available on the workspace/Docker filesystem, over 1.69 million free
inodes and the 3 GiB reserve preserved. No Kubernetes was created. Both owned
registry containers were removed with absence confirmed; temporary keys and the
controller layer/binary were removed. Three pre-existing images and three inactive
volumes remain unchanged. No vulnerability DB, historical image or archive was
copied/pruned. Foreign root npm files and the #65 worktree remain untouched.

Compact retained package (ignored, outside Git):
`implementacion/evidence/packages/attestation-selection-design-e0fbe64-20261030.tar.gz`,
**849,839 bytes / 180 entries**, SHA-256
`42caf36666c2fea6d0bd60c9c9b1361e893dec3534b2a73bf7b6141148e2b47d`.
Every archive entry and its SHA256SUMS was compared with original retained bytes.
It contains sources/release/artifact receipts, the reusable reference probe and
small adapter, public synthetic bundles, both attempts, original diagnostics,
order/byte checks and cleanup receipts. It excludes credentials, private keys,
controller binaries/layers, vulnerability DBs and previous archives. The local
package is custody evidence, not a remotely published release asset.

AI assistance: OpenAI Codex performed source inspection, the bounded experiment
and documentation. Human review/design approval remain **pending**. No merge,
release, upstream issue/comment, scheduler change or policy migration was performed.
