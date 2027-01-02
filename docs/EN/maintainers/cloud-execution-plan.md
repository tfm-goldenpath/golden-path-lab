# Cloud execution and bounded release plan

[Español](../../ES/maintainers/cloud-execution-plan.md) · [Current decisions](../../../implementation/TODO.md#current-decisions-and-actions) · [Repository map](repository-map.md) · [Product decisions](#owner-decisions) · [D5 execution](#d5-review) · [Product scope after #211](#product-scope-review)

M1 merged through PRs #84–86 at `1c76f81`. The owner authorized M2 to begin. On 9 December 2026, M2.1 found that Kyverno 1.20.0 cannot select the original signed statement fixed by trusted preparation. Gate A closed this statement-byte route. [M2.1 decision and gate matrix](kyverno-cel-migration.md#m2-1) · [Retention modes and cleanup](../legitimate-delivery.md#evidence-and-retirement). The owner subsequently authorized an isolated [envelope implementation and maintained-Kubernetes trial](immutable-envelope-authorization.md#local-envelope). The default backend and adoption are separately gated.

Stacks [#91](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/91) and [#96](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/96) integrated #87–90 at `46a4527` and #92–95 at `faee3d6`. The latter matches tested tree `44b3672`. [Post-merge CI](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/49381385883) passed the shared suite. The [case table](immutable-envelope-authorization.md#m2-review) records the separate experimental checks. Kyverno stays the default. The ordinary GitHub verifier is unchanged.

The local four-producer trial accepted the selected classic envelopes and rejected a different E. It also completed the legacy rollout, digest observation and HTTP. The separate opt-in backend uses native workload policies and the official Sigstore validating webhook. Its exact-revision installation and admission results are maintained in the review stack. [Real producer run](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/48505205666) · [Backend review](https://github.com/tfm-goldenpath/golden-path-lab/pull/89).

The shared CI job `tests` uses the documentation profile only when an exact diff contains exclusively paths in `EDITORIAL`. Code, configuration, mixed changes and unknown comparisons select the full suite. Ordinary CI verifies functional reports, writes a summary for the evaluated SHA and uploads no artifacts. GitHub retains console logs according to repository settings. To validate a single local development delivery on the pinned Actions devcontainer, use the Lane A workflow with the explicit purpose below. The campaign option retains its historical behavior.

```bash
gh workflow run lane-a-validation.yml --ref "$REVIEWED_BRANCH" -f purpose=development
```

Merged M1 changes in dependency order · [M1.1 #84](https://github.com/tfm-goldenpath/golden-path-lab/pull/84) → [M1.2 #85](https://github.com/tfm-goldenpath/golden-path-lab/pull/85) → [M1.3 #86](https://github.com/tfm-goldenpath/golden-path-lab/pull/86).

<a id="m27"></a>
## M2.7 · Product proposal · 16 December 2026

[Stack #110](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/110) merged #108 and #109 at `9fbeca3`. It matches tree `dc41b72c3a937e11328a1bf4767522c75364986c` of `2494471`. [Post-merge CI](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/49832957659) passed on attempt 1 with zero artifacts. Review the [original security baseline](../../../implementation/docs/EN/delivery-contracts.md#product-baseline). Historical M2.6 findings retain their original scope.

<a id="which-release-path-should-we-fund"></a>
### Release path

**[R=B](#owner-decisions) selects paths 2 + 4.** Design for controlled reuse by context while waiting for maintained official support for exact selection. Keep the seven checks, four proofs, verifiable delivery, runtime restrictions, safe cleanup and explicit evidence finalization. Reuse does not resolve selection. Private evaluation, single installation and a custom controller are outside this path.

The alternatives and estimates below reflect 16 December. The **6–10 PRs** were conditional on suitable support and resources, with no guaranteed date.

| Path | Benefit and cost | Remaining work after M2.7 (planning estimates) |
| --- | --- | --- |
| 1 · Keep current GP-RC1 | Preserve the existing requirements. Release waits on supported exact selection. | If a suitable release appears, 2–4 PRs for M2, 2–3 for M3 and one finalization, **5–8** total. |
| 2 · Revise reuse semantics | Allow legitimate repeat installations after current checks. Retain all core requirements. Explicitly defer single-installation if approved. Residual risk of repeated authorized actions. | **6–10** assuming path 1 plus 1–2 PRs for context, freshness and redeployment tests. Requires owner approval and a maintained verifier. |
| 3 · Private evaluation only | Demonstrate local profiles in disposable isolated environments. Owner must explicitly accept unsupported components, exposure limits, audience, term and teardown. No production or general distribution. | **2–3** for isolation, restricted validation and review assuming existing profiles. Separate authorization for any distribution. GP-RC1 stays blocked. |
| 4 · Wait for upstream | Avoid a custom security service. Delays supported delivery. Maintain isolation and review patches. | **0** implementation PRs while waiting. Reopen with one assessment included in path 1 or 2. |

Estimates exclude waiting and independent maintenance. No reliable schedule before support and resource checks. These are alternatives, not additive commitments. A new coordination service needs a separate estimate and mandate.

### Exit conditions in order

1. The owner accepted M2.7 within its [recorded limits](#m271). The later [product vote](#owner-decisions) leaves the experimental results intact.
2. M2.7.1 and the D5 review have merged. Prepare governance next under a separate assignment. A maintained alternative verifier would require a separate study.
3. **Reopen M2.8** on `spike/supported-admission-revalidation` only with a published, maintained solution, a compatible patched Kubernetes combination and a credible way to enforce the approved selection contract. Reproduce the counterexample on the released API and review embedded libraries and privileges.
4. **Select a candidate** only when the official verifier enforces the approved identity, reuse and scope rules and authenticates the selected bytes under conflicting, missing and reordered inputs. **Start implementation** only with an approved isolated plan, recovery target, budget and acceptance matrix.
5. **Close technical M2** after independent enforcement for all scoped profiles, real CREATE/UPDATE, runtime negatives, authorized reconciliation, fresh and stale inputs, error attribution, effective RBAC, cache, outage recovery, interruption, cleanup and protected reversal. Require supported maintenance and owner review. Keep legacy enforcement until replacement and rollback are proven. Freeze writes if no safe target exists.
6. **Authorize M3** separately after technical M2 closure, one identified candidate, an approved custody and recovery design and separate authority to finalize evidence. **Prepare GP-RC1** only after the full candidate matrix, independent restoration and tamper checks, explicit finalization and review of limitations. **Publish** only after owner acceptance, licensing, private reporting, authorized distribution and verified destination bytes.

<a id="independent-maintenance"></a>
### Independent work while admission is blocked

These branches can proceed independently of M2.8 after assignment. These proposals grant no execution or publication authority. Coordinate overlapping edits and run heavy integrations sequentially.

<a id="m271"></a>
#### M2.7.1 — Automated Dependency Maintenance

[Stack #119](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/119) integrated #116–118 on 21 December 2026 at `995ff0f`, matching the reviewed tree `a70eefc`. [Post-merge CI](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/50751170562) passed. Detection is read-only and proposals remain simulated.

This milestone precedes governance and conditional M2.8 revalidation. A base digest fixes the image contents. Later installs still depend on the package repository. On 17 December 2026 at 16:37 UTC, [the #112 producer](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/50091579865/job/154478641475) stopped before producing a digest. Alpine 3.23 offered [BusyBox r34](https://github.com/alpinelinux/aports/commit/f6af83adcb64af9bf1f0cdb7f6955f17775e38d1) while both Node recipes pinned `busybox`, `busybox-binsh` and `ssl_client` to r33. APK exited 4. Earlier builds of the same recipes had passed.

The [owner accepted M2.7](https://github.com/tfm-goldenpath/golden-path-lab/pull/114#issuecomment-7841850710). Stack #115 merged at `f22a64d`, matching the reviewed #114 tree. [Main CI](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/50305674714) passed. At that point D1–D5 were proposals. The fixed matrix stays PARTIAL and F13 pre-issuance admission stays NOT_EXECUTED.

**Read-only checks from the engine root.** Use Python 3.11+ and set `CONSUMER` to the absolute path of an independent checkout without symlinks for the optional second command.

```bash
tool=implementation/scripts/dependencies/maintenance.py
python3 -B "$tool" inventory
python3 -B "$tool" inventory --consumer "$CONSUMER"
python3 -B "$tool" verify --family apk
python3 -B "$tool" simulate --family shadow
```

Inventory reads declarations as data. It reports the three OCI references, five runtime package families, sources and repeated pins. A stale consumer exits 1. Review the engine pin and changed template files, commit them together and rerun the [Node](../consumer-quickstart.md#update-an-existing-consumer) or [Java](../java-consumer-quickstart.md#java-runtime-updates-and-consumer-migration) checks. A compatible build context alone does not authorize delivery.

Online modes need HTTPS and Docker with a system installation of Buildx. Select `apk`, `deb`, one source family or the default `all`. Anonymous Buildx checks the image configuration for the same digest as the independently hashed manifest. Verification checks the target platform, signed indexes on the pinned bases and the Noble payload hashes. Temporary containers and Docker configuration are retired after the probe. Docker may cache base images.

Simulation checks the dated Noble indexes at scan time (UTC). `checkedSnapshot` records the query cutoff. Only signed package metadata supplies a candidate and its hashes. An unchanged version retains its existing pin. The comparison uses numeric Alpine releases and Debian's `dpkg --compare-versions` for Noble. It collects fixes strictly after the pin through the candidate, including intermediate versions and withdrawn pins. It reports later notices separately under `pendingAdvisories`, even when no new package is available. Exit 0 permits continuing. Exit 1 requires review of pending, unclassified or unattributed fixes or a stale consumer. Invalid inputs and incomplete checks exit 2 without a proposal.

Alpine secdb must include each requested BusyBox or OpenSSL origin once. A verified entry with no matching fix permits a provisional functional classification. Missing coverage stops the scan. For apt, glibc and shadow, require [complete public Noble notice pagination](dependabot-tooling.md#notice-coverage) within the stated limits. Discard the whole scan on inconsistency or exhaustion. Keep coverage metrics out of the proposal fingerprint.

For recurring withdrawals, prefer maintained images containing the fixes where feasible. A signed immutable snapshot would also preserve reproducibility but needs guaranteed retention, expiry review and a process for new fixes. Keep the approved live sources until that trade-off is reviewed.

<a id="proposal-review"></a>
#### Review a package scan

From a trusted checkout, use `inventory` above and run the offline suite with the pinned tools. For an existing run, the last two commands query GitHub read-only. Set `RUN_ID` to the ID under review.

```bash
python3 -B -I -S -m unittest discover -s implementation/tests/unit -p 'test_dependency_*.py'
gh run list --workflow dependency-maintenance.yml --limit 5
gh run view "$RUN_ID" --json event,headSha,status,conclusion,jobs,url
```

Check the exact revision, signed resolution when selected, simulation notices and probe retirement. The [workflow](../../../.github/workflows/dependency-maintenance.yml) is scheduled for 06:17 UTC. An authorized `resolution-failure` scan on main diagnoses a failed install without retrying delivery. For an authorized online diagnosis use `python3 -B implementation/scripts/dependencies/automation.py --family all --diff`. A named family checks its whole ecosystem. Read the JSON and exit status together. The following examples are synthetic.

| Result | Decision |
| --- | --- |
| 0 · `current` or `create` with `repeat=unchanged` | Nothing to update or one simulated patch. No PR was sent. For an authorized manual change, reproduce against current main, check advisories, pins, hashes and the exact edits across both consumers. Require the selected validation below. |
| 1 · `blocked`, `unclassified`, `pending` or outstanding notices | Stop even if a patch exists. Triage notices against signed versions. For conflicts compare all families and competing PRs with their authors. Preserve human edits and ask the owner to choose one proposal. Recompute from the new base after resolution. Never reuse a stale plan or claim a branch by name. |
| 2 · `incomplete` | No usable plan. Identify discovery or proposal failure. Treat inaccessible repositories and incomplete or duplicate PR pages as unknown. A truncated second page can look like `[]`. Discard the whole scan on partial HTTP responses, ambiguous lengths or interrupted transfers. Never infer withdrawal or absence. |
| Missing CI, skipped check or changed base/head | Compare the expected selector, events and actual checkout. Explain intentional skips. Keep required checks pending until the correct revision runs. |

For 403/429 check access, quotas and `Retry-After` or reset time. Stop without escalating access or looping. For inconsistent pagination discard the entire read. For a confirmed transient incident, verify recovery with one bounded read before a single authorized retry on the same candidate. [#138 failed](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/51376628082/attempts/1) despite signed resolution and [recovered](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/51376628082/attempts/2). A signature or hash mismatch requires independent investigation. Keep verification and pins intact.

The simulation retains the original snapshot and number across equivalent Ubuntu scans in the same process. A material change requires a fresh plan. After checking identity and head, it compares the current title and body with the last simulated publication in memory. Missing or edited text blocks reuse (`changed-pr-text`) and invalidates an earlier update (`stale-plan`). Preserve the edit and consult its author. Matching text never proves ownership.

There is no writer or persistent record. A matching live automation PR therefore blocks the CLI. A human must also check for collisions outside `automation/dependencies/`.

APT, glibc and Shadow advance independently. Tests derive the next synthetic UTC snapshot from the latest of the three pins and cover all eight combinations of previous updates. Apply individual and coordinated patches in disposable copies, reread the inventory and rerun the dependency suite there. Unselected families must remain unchanged. Production validation still requires a newer snapshot and version with fresh package hashes.

**Validation on pull requests.** The [experimental workflow](../../../.github/workflows/experimental-envelope.yml) resolves APK before producer-only runs. Admission always checks APK and the three Ubuntu package groups before any build or cluster, including manual admission. The extra migration tests follow the changed recipes. Mixed or unknown changes cover both consumers. Changing either `experimental-envelope-profile.py` or `experimental-envelope-observations.py` selects both producer and admission, including inherited changes.

Check the selected jobs and the tested merge SHA. An unresolved source stops the run before delivery. A successful preflight establishes resolvability only. Check the real producer, deployed package versions, digest-bound CycloneDX and Trivy OS results, policies, rollout, digest and HTTP for the selected profiles. A missing OS result blocks verification. Zero blocking findings cannot establish complete advisory coverage. Inspect cleanup separately from the original failure. Runners retire labeled probes and use the existing development lifecycle without uploading evidence.

| Native GitHub stack | Base | Scope and acceptance criteria |
| --- | --- | --- |
| 1 · `feat/container-dependency-maintenance` | `main` | Derive one local, read-only inventory from the fixed service and independent templates, Dockerfiles, `implementation/versions.env`, `src/java-toolchain.json` and contracts. Group packages by source and runtime. Locate repeated declarations and flag conflicting pins. Verify OCI digests, signed APK/APT indexes, dated Ubuntu snapshots and expected hashes for the target architecture. A dry run must distinguish retired pins, functional updates and official security fixes, identify stale consumers and propose a coordinated migration without edits. |
| 2 · `ci/dependency-update-automation` | PR 1 | Run lightweight read-only detection daily, via `workflow_dispatch` and on demand after a package resolution failure. Simulate one Ready for review PR for all overlapping changes. Retain the existing proposal when only the Ubuntu query time changes. Show the signed version and the first outstanding notice in Actions, with the full list in JSON. Coordinate immutable references, Dockerfiles, tests and contracts. Explain source, old and new versions, risk and official advisories. Require human review. Never auto-merge. |
| 3 · `ci/dependency-security-validation` | PR 2 | Resolve exact pins on the same base and repositories before expensive builds or Kubernetes setup. Select tests by family. Require real builds, installed versions matching each digest-bound SBOM, Trivy and policy checks, consumer migration tests and applicable integration and admission. Attribute failures by stage, distinguish advisory coverage gaps from verified fixes and verify cleanup on every exit. A preflight alone cannot establish compatibility. |

Replay the r33 conflict with fixtures. Distinguish missing pins from inaccessible repositories, invalid signatures or indexes, dependency conflicts, wrong architecture and transient network errors. Unknown sources leave verification incomplete. Evaluate immutable package repositories or maintained bases for recurring losses.

<a id="update-pilot"></a>
<a id="owner-decision-on-a-future-pilot"></a>
#### Hypothetical pilot outside O1

**Stay in simulation.** Only a separate, explicit owner decision covering every item below could authorize a bounded pilot. Merging this [design](dependabot-tooling.md#package-governance) grants no write access.

- [ ] Name the accountable maintainer, independent reviewer and revocation owner. Limit the repository, package families, paths, duration and permitted operations.
- [ ] Approve the App, installation and actor identities, isolated signing, minimum permissions per role, trusted state and race protection.
- [ ] Specify how to observe real push and PR checks on each head, including approval gates, missing checks, alerts and cleanup. Stop the pilot if propagation is unproven.
- [ ] Agree on incident handling and rehearse withdrawal. On expiry, ambiguity, integrity failure or unexpected writes, stop publication, [revoke the token](https://docs.github.com/en/rest/apps/installations#revoke-an-installation-access-token), withdraw installation access and disable further signing. Inspect partial refs and PRs with the owner. Confirm read-only scans and independent checks before resuming. Require fresh approval for any new pilot.

#### Dependabot coverage and coordinated review

[Stack #124](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/124) integrated #121–123 at `8c40068` with reviewed tree `1346468`. [Main CI](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/50799979646) passed. The [ownership matrix and service observations](dependabot-tooling.md) cover npm, Maven and Actions. Keep maintenance governance, wider historical advisory coverage and authorization of a writer separate. D1–D5 and the M2.8 entry conditions stand.

[Stack #131](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/131) integrated the CLI, dependency analysis and CI summary at `7516ad359732`. [Main CI](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/51274083660) passed. #120 is closed.

[Stack #135](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/135) integrated the Surefire 3.7.0 change from #125, the [bounded Maven resolution](java-consumer-validation.md#maven-resolution) and [consumer migration](../java-consumer-quickstart.md) at `b31c152`. The tree matches #134 and [main CI](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/51356351099) passed. [#125](https://github.com/tfm-goldenpath/golden-path-lab/pull/125) closed without merging on 24 December after its only change landed through #135.

[Stack #139](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/139) integrated the [Actions refresh](github-actions-refresh.md) at `79df2b271685` with #138's tree `094a9869cb57`. [Main CI](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/51447162297/job/158979112243) passed. #126 and #127 are closed without merging. Pages checks covered local packaging only. No upload or deployment.

[Stack #143](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/143) integrated package governance (#140–142) at `bca2c99462b6`, tree `cb39413e03a4`. [Main CI](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/51745971122) passed on attempt 2. [Stack #147](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/147) integrated the coordinated Noble glibc update, migration checks and separate SpannerCG assessment (#144–146) at `3d079cc48ace`, tree `c8ca8f9325a9`. [Main CI](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/51840671194) passed. Integration grants no authority to publish updates or adopt a graph service.

[Stack #151](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/151) integrated [Noble history coverage](dependabot-tooling.md#notice-coverage). The reviewed heads of #148, #149 and #150 were `a2aff5b280e8`, `6c38addf005b` and `5158ed152d76`. Their merges were `e8b202d6ee7b`, `57df31e045f3` and `e3d496f9bcf2`. The final tree `2707e38247bd` matches #150. [Main CI](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/51856918680) passed on attempt 1.

The [first scheduled scan after #151](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/51953424707/job/160630196393) passed at `cde1d51ec0fc`. Five families current, no writer, 2,062 notices and 13 matches including 11 beyond the latest 100. Probes retired.

[Stack #167](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/167) integrated the [Maven study](java-consumer-validation.md#maven-efficiency) as `0666b73ff4d0`, `a4f46f8af2e2` and `a60d9a457486`. Tree `8a73f0adeeca` matches #166. [Main CI](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/52082879068/job/161043526118) passed 22 steps on attempt 1. Two of nine original pushes in the earlier window stopped on a visible 429. Keep the synthetic reuse estimate separate from ordinary service observations.

[Stack #171](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/171) integrated #168–170 as `522cff27e19f`, `c3b98ff461ba` and `8ff6324e8ee7dd0fcaa8089c509fc05375a3e2a2`. Tree `7e812ede62fb` matches #170. [Main CI](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/52098752096/job/161094460122) passed all 22 steps on attempt 1 with zero artifacts. [Maven observations](java-consumer-validation.md#maven-telemetry) remain passive.

#### Other independent maintenance

[Stack #155](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/155) integrated the [Java container diagnostics](java-consumer-validation.md#container-diagnostics). The reviewed heads of #152, #153 and #154 were `b2edbbbe110b`, `9b3eeedebc6f`, `f3dddc457536`. Their merges were `d0815cfc7732`, `ba3d584e1fdd`, `cde1d51ec0fc`. Tree `4fbce2261013` matched #154 and passed [main CI](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/51948314024) on attempt 1.

[Stack #159](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/159) integrated the [Trivy CLI 0.76.2 assessment](security-toolchain-refresh-validation.md#trivy-patch) at `f92991ca066a`, tree `24386ccc39d2` matching #158. [Main CI](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/51963071693) passed on attempt 1. Adoption remains INCONCLUSIVE. Keep 0.76.1.

[Stack #163](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/163) merged #160–162 as `55468260e501`, `5c674d6577b1` and `e1b8733428db`. Tree `126c1ac3ed74` matches #162. The [first job](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/52012427518/job/160817693382) passed the shared checks, then stopped at Maven HTTP 429 before Surefire. The [second job](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/52012427518/job/160820732092) passed on the same SHA. [D3](../legitimate-delivery.md#synthetic-custody) exercised level 2 recovery, tampering and expiry on two synthetic pairs in memory. At that time D3 was a proposal. Real custody and finalization require separate approval.

| Branch and deliverable | Inputs and acceptance | Owner decision |
| --- | --- | --- |
| [Stack #175](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/175) · [GP28 exercise](attestation-selection-contract.md#gp28) | Integrated at `29c1391ce9f7` with the #174 tree `0503ea9477bb`. [Main CI](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/52185570644/job/161372931099) passed 22/22 steps on attempt 1 with zero artifacts. | Production monitoring remains POST_RC1. |
| [Stack #179](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/179) · [GP26, GP27 and GP33 exercise](attestation-selection-contract.md#redeployment-exercise) | Integrated at `c0a91ed509b6`, tree `ffec1e33bd1f` matching #178. [Main CI](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/52254992251/job/161594870069) passed 22/22 steps on attempt 1 with zero artifacts. | Use the [local comparison](attestation-selection-contract.md#redeployment-view) of 31 synthetic operations to review scope and conflicts (D1), both ages and advisories (D2), trust and availability (D4). |
| [Stack #183](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/183) · [synthetic explorer](attestation-selection-contract.md#redeployment-view) | Integrated at `8795afc6aee6`, tree `b29e28d617f6` matching #182. [Main CI](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/52272169855/job/161651604891) passed 22/22 steps on attempt 1 with zero artifacts. | Keep simulations separate from recorded observations. |
| [Stack #187](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/187) · [single-job reader](immutable-envelope-authorization.md#admission-observations) | Integrated at `884c2926bc07`, tree `25c44727cef8` matching #186. [Main CI](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/52388290694/job/162046045443) passed 22/22 steps on attempt 1 with zero artifacts. | Keep unsent requests separate from observed denials. |
| [Stack #191](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/191) · [Node](../consumer-quickstart.md#plan-consumer) and [Java](../java-consumer-quickstart.md) upgrade planning | #188–190 integrated at `151b9082a3ae` with the #190 tree `a995194371b3`. [Main CI](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/52501784494/job/162425257877) passed 22/22 steps on attempt 1 with zero artifacts. | Review changes and conflicts manually. No automatic application or reuse grant. |
| [Stack #195](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/195) · [D5 review](#d5-review) | #192–194 integrated at `845f31b4d83b` with the #194 tree `64bd55960a2c`. [Main CI](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/52569206689/job/162656523691) passed 22/22 steps on attempt 1 with zero artifacts. | Rights and support unverified. Private channel test NOT_EXECUTED. |
| [Stack #199](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/199) · [product criteria](#owner-decisions) | #196–198 merged in order at `69720615ed52` with the #198 tree `657e6559e073`. [Main CI](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/52616238315/job/162818892190) passed all 22 shared steps on attempt 1 with zero artifacts. | Shared CI gives no distribution rights or admission approval. |
| [Stack #203](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/203) · [#200](https://github.com/tfm-goldenpath/golden-path-lab/pull/200) → [#201](https://github.com/tfm-goldenpath/golden-path-lab/pull/201) → [#202](https://github.com/tfm-goldenpath/golden-path-lab/pull/202) | Merged in order at `0ec8b4971c23` with the #202 tree `123e48587942`. Main [CI](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/53119187042/job/164490329229) passed 22/22 steps on attempt 1 with zero artifacts. | [Technical scope](#distribution-scope) remains a proposal. No grant. |
| [Stack #207](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/207) | #204 → #205 → #206 merged at `22b671edb2bc` with the #206 tree `3afdeea3b4d0`. Main [CI](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/53204079506/job/164757628015) passed 22/22 steps on attempt 1 with zero artifacts. The scope review grants no rights. |
| [Stack #211](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/211) · [Product scope after #211](#product-scope-review) | #208 → #209 → #210 preserved each tree. [Main CI](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/53278131575/job/164994344144) at `7fe5810c0bcb`, tree `3c0b13ffaf3a`, passed 22/22 shared steps on attempt 1 with zero artifacts. |

The M2.6, M2.5 and earlier recommendations and estimates below are historical. See the [subsequent vote](#owner-decisions) for current criteria.

<a id="m26"></a>
## M2.6 · Independent authorization feasibility · 16 December 2026

[Stack #106](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/106) integrated #103–105 and #107 at `b7d186e`. [Main CI](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/49781785983) passed on attempt 1. Its tree `28d999e1d70799ae5ecc136ca1299d48f943ae02` matches #107 head `b038009` and synthetic merge `e42f96e`. [Both failed #105 attempts](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/49495249256) remain Maven acquisition failures before Surefire with unknown root cause. Separately, #107 passed [push](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/49760861685), [PR](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/49760884116) and [cumulative E integration](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/49760884070), including Java admission, separate timings and both L01 checks per revision.

[M2.6 gate A](immutable-envelope-authorization.md#m26) stops experimentation. NO_GO for the reviewed configurations. INCONCLUSIVE for closure with a provable write barrier. Gates B and C for D cryptography and admission are NOT_EXECUTED. Keep the lab isolated and retain the support requirement. Technical M2 remains open, M3 and GP-RC1 blocked. M2.5 integration leaves human acceptance pending.

Review [delivery-authorization/v1](attestation-selection-contract.md#delivery-authorization-v1) and D1–D5 together. All require owner decisions. After a relevant release, recheck on `spike/supported-admission-revalidation`. Estimate 5–8 PRs after M2.6 only if a maintained path emerges (2–4 to revalidate, implement and prove M2, 2–3 for M3 and one authorized finalization). Without a viable route there is no reliable estimate.

The following M2.5 actions and estimates are historical.

<a id="m25"></a>
## M2.5 review and next decision · 15 December 2026

[Stack #102](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/102) merged #98–101 at `4c19967`, matching the tested tree `2f5fede`. [Main CI](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/49484318014) passed. M2.5 addresses [tool exposure](security-toolchain-refresh-validation.md#m25) and strengthens Pod identity and interruption checks. The [admission strategy](immutable-envelope-authorization.md#supported-strategy) proposes deferral and a protected exit from Kyverno 1.19. Owner acceptance remains open.

Review [stack #106](https://api.github.com/repos/tfm-goldenpath/golden-path-lab/stacks/106) together. Require a fresh cumulative Java admission result, separate client and webhook timings and both L01 integrity checks per revision. The [#105 acquisition failure](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/49495249256) remains unresolved historically. Passing the corrected candidate leaves technical M2 open and M3 blocked.

| Owner choice | Benefit | Cost and limits |
| --- | --- | --- |
| 1 · Keep GP-RC1 requirements (recommended) | Preserve explicit selection and supported enforcement for the fixed, Node and bounded Java profiles. | Wait for a qualifying release or fund a supported alternative. Approve D1 and D4 separately before any change in trust. |
| 2 · Authorize a separate private evaluation | Demonstrate the three local profiles in disposable Linux AMD64 clusters with all seven checks and four proofs. | Accept temporary exposure to unsupported admission and unpatched components under strict isolation. Exclude general distribution, production, hosted trust and claims of supported admission. This does not qualify GP-RC1. |

If approved, start `spike/delivery-authorization-feasibility` with a review of released verifiers for option D. Stop unless one can verify an issuer-bound, target-specific grant and reject replay independently of the deployer. Only then consider a bounded counterexample and implementation. Allow **2–4 PRs** for M2.6 including feasibility, **2–3** for M3 after its gates and **one** authorized finalization. These **5–8** estimates after M2.5 depend on finding a viable supported path.

Review [#81](https://github.com/tfm-goldenpath/golden-path-lab/pull/81) separately after GP-RC1. Its [historical comparison](https://github.com/tfm-goldenpath/golden-path-lab/blob/67a7f2f5f1e416fa540223aff53615afb54e7e67/docs/EN/maintainers/sbom-image-consistency.md) covers dpkg inventories on the Node image and a Temurin base. Port useful comparisons and negative cases to a fresh branch with M1 cleanup, authenticated digest binding and a reviewed Syft pin. Its old CI retention and conflicts make direct integration unsuitable. Schema validity alone cannot establish inventory completeness.

<a id="m2-closure"></a>
## Historical M2 closure proposal · 14 December 2026

The [admission matrix](immutable-envelope-authorization.md#admission-readiness) compares selection, declared support, observed behavior, privileges, maintenance and exit costs. All four decisions await joint owner review.

| Decision | Recommendation | What would change it |
| --- | --- | --- |
| Integrate this stack | Review the checks, launcher and documentation together. Require passing applicable checks on the final candidate. | A regression or unresolved review finding blocks integration. |
| Adopt the controller | **NO_GO**. Keep E local and opt-in. The released controller lacks declared support on maintained Kubernetes and has excessive privileges. | Require supported versions, narrow grants, separate preparation authority and a protected cutover with tested rollback. |
| Close M2 research | Accept explicit deferral. Kyverno CEL selects newest and native hosted verification loses the original envelope bytes. | Reopen on a material change below. Real hosted compatibility remains inconclusive. |
| Complete technical M2 and start M3 | **Blocked**. Preserve GP-RC1 scope and the existing default in disposable labs only. | Require approved D1/D2/D4 and a complete passing matrix on a supported combination before M3. |

With separate approval, a private Linux AMD64 evaluation could demonstrate the three local profiles in disposable clusters after security review. Keep all seven checks and four independent proofs. Exclude release eligibility, supported admission and hosted trust. This option leaves GP-RC1 unchanged.

Recheck when a release supports exact selection, exposes original authenticated bytes, binds the selected object to a hosted certificate or declares compatibility with maintained Kubernetes. An owner-approved contract change or an approaching support deadline also triggers review. Check tagged code, advisories and lifecycle dates first. Run the smallest changed counterexample with two conflicting objects. Only if it passes on supported versions, repeat the affected CREATE/UPDATE, cache, failure, privilege, interruption and rollback tests before considering adoption.

After review, prioritize `chore/verification-security-refresh` independently of M3. Assess Helm, Cosign, embedded libraries, Kubernetes patches and isolation or retirement of Kyverno 1.19 before further exposure. Its community patch window has already closed. Keep protection in place throughout.

## Inspected baseline and reconciliation

Fetched `main` and GitHub's merged-PR list on 7 December: both identify
`03203f4a1b99ed15b7ca1811ee6915e0e3923494` (PR #80). The previously supplied SHA
therefore remains current at inspection, not a permanent base pin. Reconcile again
at each stack. Source inspection and historical reports are not a new integration
validation. No former Codespace or downloaded historical artifact is needed for M0.

| Area | Implemented baseline and limits | Remaining work |
| --- | --- | --- |
| Delivery product | [PR #74](https://github.com/tfm-goldenpath/golden-path-lab/pull/74) extracted `bin/deliver`/`src/`; [#75](https://github.com/tfm-goldenpath/golden-path-lab/pull/75) clarified adapters. Fixed local quotes-node delivery is distinct from the lab. | Current-candidate acceptance, supported admission and new retention behavior. Keep `implementation/` canonical and documented `implementacion/` aliases/wrappers compatible. |
| Independent consumers | [#77](https://github.com/tfm-goldenpath/golden-path-lab/pull/77) Node and [#78](https://github.com/tfm-goldenpath/golden-path-lab/pull/78) bounded Java profiles/templates are merged. [Node](independent-consumer-validation.md) and [Java](java-consumer-validation.md) records describe their own exact revisions. | Broader frameworks/build tools are outside this version; recorded deliveries do not validate a new candidate or establish hosted trust. |
| Quality | [#79](https://github.com/tfm-goldenpath/golden-path-lab/pull/79) Node native lines/functions/branches and [#80](https://github.com/tfm-goldenpath/golden-path-lab/pull/80) Java JaCoCo lines/methods/branches are implemented opt-in local/CI gates. [Commands and scope](../consumer-quickstart.md#optional-test-and-coverage-gate), [Java](../java-consumer-quickstart.md#optional-java-test-and-coverage-gate), [dated validation](consumer-quality-validation.md). Missing configuration means NOT_EXECUTED, not quality acceptance. | Quality is not an authenticated-results requirement or admission gate. `src/contracts.mjs` still requires seven checks: unitTests, manifestPolicy, workflowPolicy, vulnerabilityPolicy, signature, sbom, provenance. Do not schedule basic Java coverage again. |
| Security controls | Conftest checks, original SBOM/schema checks, vulnerability policy, independent image signature/SBOM/provenance/results and Kyverno admission exist. | Schema validity is not independent SBOM↔image completeness; freshness/revocation and exact authorization selection are separate contracts. |
| Admission research | [#65–68](kyverno-cel-migration.md) investigated order dependence, [statement-byte selection](attestation-selection-contract.md), [official feasibility NO_GO](admission-selection-feasibility.md) and [envelope alternative INCONCLUSIVE](immutable-envelope-authorization.md). Active pins remain Kyverno 1.19.2 and ClusterPolicy. | No migration approval follows from a merged investigation. Statement bytes and OCI envelope bytes are different identities. M2 must demonstrate an approved contract on a supported controller. |
| Laboratory | F01–F14/L01–L06, reference/protected lanes, demonstration and historical campaigns remain lab features. [Readiness matrix](../../../implementation/docs/EN/evaluation-readiness.md) and dated acceptance retain their scope. | Do not reopen deferred human-effort measurement, relabel scripted repair as human productivity, or present the defense viewer as a product dashboard. |

GitHub also reports draft [PR #81](https://github.com/tfm-goldenpath/golden-path-lab/pull/81)
open at `67a7f2f5f1e416fa540223aff53615afb54e7e67`: an optional independent SBOM/image
spike with reported bounded dpkg observations, **not merged or adopted**. Its PR
report was read; its experiments/artifacts were not rerun or retrieved. Reuse its
design if separately accepted, rather than duplicate it. See [tooling disposition](dependabot-tooling.md) for #23, #72, #82 and #97.

### Time-sensitive admission finding

On 7 December, the official [latest release endpoint](https://api.github.com/repos/kyverno/kyverno/releases/latest)
reported [v1.20.0](https://github.com/kyverno/kyverno/releases/tag/v1.20.0), published
12 November 2026. Its changelog includes [upstream #18049](https://github.com/kyverno/kyverno/pull/18049):
deterministic newest-verified-attestation selection, timestamp rules and tie/error
handling. This does **not** prove exact selection of the statement authorized by
this project. The release also includes [#18164](https://github.com/kyverno/kyverno/pull/18164)
and [#18228](https://github.com/kyverno/kyverno/pull/18228): legacy policies cease
enforcement; retained objects/reports do not prove protection. These are upstream
source/release observations, not local validation. See the [current support review](immutable-envelope-authorization.md#admission-readiness).

## Proposed version to close: GP-RC1

`GP-RC1` is a planning identifier, not a published tag or a production-support
promise. D2a targets one reusable **Linux AMD64 local-delivery candidate**, covering
the fixed quotes-node path, independent Node and the existing bounded Java profile,
their opt-in quality commands/CI behavior, development retention and explicit
authorization on an officially supported admission path. Existing quality remains
separate from signed results unless the owner explicitly expands this scope.

The candidate is complete only when:

1. M1 demonstrates equivalent applicable controls in development and finalization,
   bounded temporary state and safe cleanup; development produces no historical packages.
2. M2 establishes supported admission and the owner-approved selection semantics;
   CREATE/UPDATE, contradictions, duplicates, cache and integration-error behavior
   have attributable outcomes. An unresolved NO_GO blocks this target. It can close
   the spike, not the migration or GP-RC1; narrowing the target needs owner approval.
3. M3 tests one identified source/engine/configuration candidate across the scoped
   profiles, preserves fresh final favorable and unfavorable observations, and
   verifies the final package and declared recovery level. Different SHAs are not
   silently combined. A changed control invalidates affected acceptance checks.
4. Documentation and compatibility match observed behavior. Unsupported general Java,
   production clusters and untested hosted claims remain explicit exclusions.
5. The owner accepts limitations, licensing/reporting disposition and the candidate;
   remote custody/publication happens only with explicit authorization and verified
   destination bytes. A prepared package or draft release is not published custody.

Local trust does not establish GitHub OIDC. M2's hosted checks are required for any
hosted behavior included in the decision. D2a limits the product claim to local delivery.
Treat hosted laboratory regression as a separate, exact-SHA validation
on an explicitly authorized runner. A missing required hosted check remains a block,
not an implied waiver. No general hosted-consumer support is added by this plan.

## Milestones, dependencies and small stacks

| Milestone / PR branch | Scope | Acceptance and dependency |
| --- | --- | --- |
| **M0** `chore/cloud-execution-plan` | This EN/ES plan, reconciled TODO, navigation and inventory. | Document checks; owner reviews the decisions below. No M1 features in this PR. |
| **M1.1** `feat/development-evidence-mode` | Explicit development/finalization lifecycle using existing coordinators and packagers. Preserve compatibility and all applicable controls. Separate functional temporary outputs from historical archive. | Tests prove both modes apply the same checks, propagate failures and retire only owned resources. Requires accepted M0. No automatic archive in development, including failure/interrupt paths. |
| **M1.2** `ci/lightweight-development-validation` | Proportional validation routing, short retention, no routine intermediate uploads/downloads; integrate owned cleanup and concise status. | Required checks/protections still work, unrelated changes cannot skip necessary checks, cleanup failures remain visible. Depends on M1.1; do not change protections administratively. |
| **M1.3** `feat/release-evidence-finalization` | Fresh bounded candidate validation, existing package/verifier reuse, recovery test and finalization failure handling. | Verifiable final package; clear audit/reexecution scope and bounded recovery after publication failure. No automatic release. Depends on M1.1–2. |
| **M2.1** `spike/kyverno-1-20-selection-revalidation` | Recheck official versions/support and only the cases needed to decide viability of the approved selection contract. Use M1 ephemeral development mode. | GO/NO_GO/INCONCLUSIVE with same-object authentication, independence, contradiction/duplicate/order/cache/CREATE/UPDATE/error cases and local/hosted scope. Depends on M1 and semantic decision; investigate alternatives without adopting them. |
| M2 · `feat/experimental-multi-image-preparation` | Two immutable images | One local key and scanner DB, two captured Node commits, eight authenticated associations before workload opt-in. |
| M2 · `test/experimental-l01-image-replacement` | L01 real UPDATE | Reject I3 without changing I1, verify the same Deployment, new owners, runtime I2 and HTTP. |
| M2 · `test/experimental-f13-before-results` | F13 before issuance | Three authenticated types, stable inventories, exit 42 and recovery. Separate CI detection from admission. |
| M2 · `test/experimental-hosted-trust` | Hosted boundaries | Identify the exact selected object and evaluate GitHub trust. Gate new public issuance separately. |

Keep `chore/product-release-readiness` blocked until the [M3 conditions](#m27) are met. Follow [D3](#owner-decisions) for recovery and the [final candidate procedure](#final-candidate-archive) for transfer checks.

M2 proceeds in gates: inspect official support/source/API first, then the minimal
local cryptographic/selection counterexample, then real admission and hosted cases
when earlier gates permit them. A demonstrated NO_GO stops unnecessary later phases,
which remain NOT_EXECUTED with a reason. The complete approved matrix is required
for migration GO/closure, not for documenting an early feasibility rejection.

For a stack, open the first PR against current main and each later PR against its predecessor. Record
dependency/base/head SHAs and each relevant CI run. Keep each diff independently
reviewable. Review the cumulative diff and exact top-of-stack candidate at closure.
After authorized merges, reconcile bases/CI before closing dependents; do not infer
merge permission. No bypass of CODEOWNERS, branch protection or required per-PR approvals.

## Autonomy, checkpoints and product decisions

Within an accepted stack the agent can implement dependent PRs, run/correct scoped
tests, resolve justified technical comments, update its own branches/docs and remove
owned temporaries. Routine names, paragraph organization and reversible fixes do
not need questions. Maintain one concise PR/stack summary with evaluated SHA,
commands, outcomes, missing checks, limitations and run links while available.
Update this plan/TODO at stack closure when status changes; no per-attempt chronicle.

Stop for human review at **M0 acceptance, each stack closure, changes to authorization
semantics/accepted risk, and final publication**. If an unapproved decision blocks
one path, document alternatives and continue independent scoped work. Agent review
is automated review, never human acceptance. No merges, releases, administrative
changes or unrelated publications without explicit authority. Do not reopen old
human acceptance to claim approval of new changes.

<a id="owner-decisions"></a>
<a id="pending-owner-decisions"></a>
### Product decisions

**APPROVED · 29 December 2026.** The repository owner explicitly approved all 15 choices below in the summary vote, including the direction and product criteria proposed on 17 December. This records the owner's decision independently of #195 and automated review. Implementation, validation and operational permissions remain separate. This record confers no human acceptance of implementation or documentation.

| Vote | Approved criterion and rationale | Remaining limit or action |
| --- | --- | --- |
| `R=B` | Follow [paths 2 + 4](#m27). Context-bound reuse avoids a new coordination service. | Wait for maintained official admission. No deadline or private evaluation. |
| `D1a=A` | Select four independent SHA-256 identities per digest to prevent substitution of authenticated statements. | Security must prove exact original bytes at admission, including conflicts. |
| `D1b=B` | Allow [contextual redeployment](attestation-selection-contract.md#redeployment) only under an explicitly reusable, current, unrevoked grant. | Limit and audit repeats. Prove revalidation on every request. Defer single installation. |
| `D2a=A` | Bound GP-RC1 to local Linux AMD64 for fixed quotes-node, independent Node and bounded Java. | Product must validate all three. Exclude hosted OIDC, production, ARM64 and general Java. |
| `D2b=A` | Cap both database and digest scan age at 24 h each to limit stale decisions. | Prove both clocks and early reassessment. Keep HIGH and CRITICAL blocking. |
| `D3a=B` | Level 2 restores and independently verifies an authorized candidate without promising full reconstruction. | Demonstrate real recovery. Keep development ephemeral with no archival or transfer. |
| `D3b=A` | Target 12 months of private, protected, versioned custody with content deduplication for explicitly finalized candidates only. | Owner must resolve obligations, custodian, location, budget and restore drill. Retention unchanged. |
| `D4=A` | Wait for an official supported solution enforcing D1. Isolate legacy and experimental paths. | Platform and security must prove enforcement and [rollback](immutable-envelope-authorization.md#supported-strategy). No version adopted. |
| `D5a=A` | Choose Apache-2.0 for cleared future product material for its express patent terms. | Verify [rights and notices](#d5-rights) per file. Owner authorization outstanding. No root license granted. |
| `D5b=A` | Choose GitHub Private Vulnerability Reporting and `SECURITY.md` for coordinated disclosure. Target acknowledgement in five business days. | [Intake](#d5-reporting) disabled. Keep details private. No fix deadline, assigned staff, supported versions or SLA. |
| `O1=A` | Limit Linux packages to detection and simulation to keep publication under human control. | No automatic writing pilot. Dependabot is separate. |
| `O2=A` | Keep Node and Java quality optional per service to allow different project scopes. | Teams set exclusions and thresholds. Outside required signed results. |
| `O3=A` | Preserve historical evidence within its verified scope to avoid retrospective acceptance. | P00 custody and detailed review and P01 human acceptance remain open. No general audit. |
| `O4=A` | Use the [F13/L01 reader](immutable-envelope-authorization.md#admission-observations) only for diagnostics. An unsent request proves no denial. | Fixed matrix PARTIAL. F13 pre-issuance admission NOT_EXECUTED. |
| `O5=A` | Prioritize [governance preparation](#d5-review) to surface distribution blockers early. | Separately scope a verifiable file and notice inventory with owners and unresolved conditions. No build or grant. |

**D1 · Exact selection.** For each image digest, independently select the SHA-256 of the original authenticated statement bytes for sign/v1, CycloneDX SBOM, SLSA provenance and verification results. Bind each to its original signed representation, signature, bundle and approved context. Preserve `golden-path-v1`, its seven checks and past observations. Version the future selection and authorization contract and receipt separately. Reject JSON reserialization, envelope-hash substitution, cross-type substitution, registry order, newest or arbitrary matches and unrelated PASS results. A selected FAIL stands. Reject proven absence or mismatch. Unavailable inputs or conflicting trusted bindings block as errors. A different statement cannot override the selected verdict. Changed selection needs fresh approval. The M2.6 single-installation configurations remain NO_GO and stronger coordination INCONCLUSIVE. A custom controller needs a separate mandate for ownership, maintenance, security review and operating cost.

**D1 · Authorization.** Validate the actor, target, workload, policy, trust and remaining scope independently on each request. A context change requires a new grant. Distinguish the permission from each delivery and its retries. Limit privileges and replicas and audit every attempt.

**D2 · Before reuse.** At trusted verification time measure database age from its upstream publication/update time and scan age from completion of the digest-specific scan. The product limit is **24 hours each**, inclusive. Enforcement of both limits remains unproven. Publishing a report later resets neither clock. Expired or unknown age or unavailable trustworthy analysis blocks use. Refresh stale inputs and reassess the exact digest on relevant advisories, policy or security input changes even within the window. Authenticate new results when the decision or its basis changes, then apply D1. Retain the HIGH and CRITICAL block with no automatic exceptions. Defer ARM64 and other architectures, new languages, continuous monitoring, comprehensive independent SBOM comparison ([#81](https://github.com/tfm-goldenpath/golden-path-lab/pull/81)), mandatory authenticated quality, dashboard and AI remediation.

**D3 · Custody.** Separate the 12-month recovery target from local eligibility windows such as seven days. The following requirements apply only after separate authorization for a final candidate. Level 1 audits integrity. Level 2 also restores and independently verifies the finalized candidate. Level 3 reproduces it with all required external inputs retained. Do not promise level 3 from hashes alone.

Keep source, engine and configuration identities, policy and contract revisions, image digest and platform, four original authenticated objects, public trust material, toolchain and vulnerability database identities, relevant favorable and unfavorable results, integrity manifest, custody confirmation and recovery instructions and inputs. Count peak, unique and transferred bytes by category. Store required immutable dependencies once across cases. Verify destination bytes, restore in isolation, reject tampering and rehearse expiry with the custodian. Protect live authorization, revocation and security state separately. An archive grants no deployment rights.

**D4 · Adoption blocked.** Require minimum effective RBAC, bounded caches, current trust and revocation, approved workloads and fail-closed dependencies. Agree availability targets and demonstrate [all exit conditions](#m27) on supported versions before replacing enforcement. Technical M2, M3 and GP-RC1 remain blocked.

**D5 · Earlier observation.** On 17 December 2026 the GitHub API reported a public repository, no recognized license and private vulnerability reporting disabled.

<a id="d5-review"></a>
<a id="d5--one-owner-review-before-distribution"></a>
#### D5 · Conditions before distribution

**[D5a and D5b approved](#owner-decisions) · execution pending.** Verify [rights](#d5-rights), [private reporting](#d5-reporting) and the [current advice for readers](../getting-started.md#sensitive-findings) together. Keep identities, reports and recovery details private.

| Open question | What would have to be verified before acting |
| --- | --- |
| What could be shared, with whom and under which terms? | Identify the exact revision, permitted audience and files, including modified starters and examples. Verify authority to license each contribution under Apache-2.0. Resolve third-party terms, attribution, changes and source obligations for the actual contents. Exclude unresolved items or stop if essential. The owner must separately authorize any grant for that exact scope. |
| Which versions would receive fixes, and at what cost? | Specify profiles, versions and end of life. Obtain agreement from primary and backup maintainers. Budget recurring time for intake, patching, disclosure and access reviews. Defer commitments if coverage or funding is missing. |
| Can a report reach the right people privately? | Require separate authority to enable and test GitHub private intake. Enabling a public repository's intake can expose the form immediately. Have staffing and rollback ready first. A rehearsal elsewhere cannot validate the real route. Require the private test below and protect any real reports throughout rollback. |
| Who can recover or withdraw the distribution? | Agree a custodian, cost ceiling, retention and recovery under D3. Require an independently verified restore and a withdrawal plan. Check the exact file list, notices and privacy again against the candidate. Require separate owner authorization for finalization and for publication to the chosen destination. |

**What can happen now?** Inspect the public design, use Issues only for non-sensitive questions and keep findings private. Retain historical evidence within its verified scope. The Linux package workflow stays in simulation. Service teams still need to review optional quality thresholds and exclusions.

**O5 · [Review the proposed source files](#distribution-rights).** Reconcile pending rights and notices before requesting any grant. Keep #81 separate.

[P00 custody and detailed review](../../../implementation/TODO.md#p00--laboratory-release-custody-before-product-restructuring) remain open, as does [P01 human acceptance](../../../implementation/TODO.md#p01--product-foundation-choreproduct-foundation). No change to M2.8, M3, hosted trust or GP-RC1.

<a id="d5-rights"></a>
#### D5 · What would travel with a copy?

**Observed on 29 December 2026.** The [repository](https://api.github.com/repos/tfm-goldenpath/golden-path-lab) was public with `license: null`. At [151b9082](https://github.com/tfm-goldenpath/golden-path-lab/tree/151b9082a3ae7c6fa473d2cdc35990c0becc9770) there was no root license. You can inspect the published design and recorded results. [GitHub visibility and forking](https://github.com/github/docs/blob/main/content/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository.md) confer no general reuse grant. Establish permission for your intended copying, modification or distribution first.

This historical sample follows tracked files at that revision. For exact coverage use the [O5 review](#distribution-rights). The [inventory](../../EN/maintainers/repository-inventory.json) assigns maintenance duties. Copyright holders and authority to license contributions still need verification. A full legal review remains outstanding.

| Material and source | What the maintainer would need to check before sharing |
| --- | --- |
| Project [engine inputs](../../../src/consumer.mjs), [policies](../../../implementation/policies/) and [guides](../README.md) | Trace contributions, employer rights and imported examples separately for code and prose. Define an explicit product file list. Exclude the laboratory and unresolved material by default. |
| [Node](../../../templates/node-http/README.md) and [Java](../../../templates/java-http/README.md) starters | `init` copies the whole starter including CI and writes `golden-path.json` separately. “You own” and “are yours” describe maintenance. No rights transfer follows. Clear templates, example settings and workflows explicitly. Keep the original revision, notices and a record of changes even in a modified fork. Check the consumer's additions separately. |
| [CycloneDX 1.7](../../../implementation/schemas/cyclonedx-1.7/README.md), [lock](../../../implementation/schemas/cyclonedx-1.7/lock.json) at `4b3f5945` | Keep its [Apache-2.0 text](../../../implementation/schemas/cyclonedx-1.7/LICENSE) with the schemas and preserve credits. The [BOM](../../../implementation/schemas/cyclonedx-1.7/bom-1.7.schema.json) credits TensorFlow Model Card Toolkit 0.0.2 and VerifyML 0.0.4 under Apache-2.0. [JSF 0.82](../../../implementation/schemas/cyclonedx-1.7/jsf-0.82.schema.json) credits Anders Rundgren under Apache-2.0. Check upstream notices and the separate provenance and terms of the [SPDX enumeration](../../../implementation/schemas/cyclonedx-1.7/spdx.schema.json) through 3.27.0. |
| Lab [L03](../../../implementation/tests/fixtures/l03/Dockerfile) copies [is-number 7.0.0](../../../implementation/tests/fixtures/l03/component-lock.json) into the image | Retain Jon Schlinkert's copyright and [MIT permission text](../../../implementation/tests/fixtures/l03/is-number/LICENSE). The [vulnerability fixtures](../../../implementation/tests/fixtures/vulnerabilities/) pin packages such as minimist 1.2.5 by reference. Inspect the resolved contents if bundled. Each license covers its respective material only. |
| Downloaded [tools](../../../implementation/tools.lock.json), [Node 24.22.1 / Alpine](../../../templates/node-http/service/Dockerfile) and [Maven 3.10.0 / Temurin 25.0.5+8](../../../templates/java-http/service/Dockerfile) | Separate build tools from shipped layers. Check each binary, base digest and installed OS package for terms, notices and source obligations. Redistribution requires its own review. |
| [npm lock](../../../implementation/tooling/package-lock.json), [Java POM](../../../templates/java-http/service/pom.xml) and [JaCoCo 0.8.16](../../../src/java-quality-toolchain.json) | Compare actual transitive and embedded dependencies with upstream texts. Check Ajv 8.20.0, fast-uri 3.1.9, the JaCoCo agent and CLI, JUnit Jupiter 6.1.3 and Maven plugins (including Surefire 3.7.0) against actual releases. The POM pins only part of the graph. External terms remain unverified. A name, lock, POM or SBOM alone cannot establish them. |
| [Trivy 0.74.0](../../../implementation/tests/fixtures/sbom/trivy-1.7.json) ([source](../../../implementation/tests/fixtures/sbom/README.md)), [frozen demo assets](../../../implementation/demo/pages-source.lock.json) and graphics in the [admission](../../../implementation/tests/integration/admission-observations/index.html) and [redeployment](../../../implementation/tests/integration/redeployment-view/index.html) viewers | Preserve originals separately. Check provenance, consent, marks and privacy for graphics, recordings and records. Exclude anything uncertain. Review generated JARs, images, SBOMs and reports against actual contents and recipients. Remove sensitive data from any permitted copy. |

**Chosen for future cleared material.** [Apache-2.0](https://www.apache.org/licenses/LICENSE-2.0) gives an explicit contributor patent grant limited to necessary claims, which can terminate for specified patent litigation. Redistribution requires the license, marking changes, retaining applicable notices and carrying relevant NOTICE attributions when supplied. **Historical alternatives.** [MIT](https://opensource.org/license/mit) is shorter and requires the copyright and permission notice in copies or substantial portions. It has no express patent grant. **Deferral** avoids a premature grant and leaves general reuse unresolved. None clears third-party rights or authorizes a release.

<a id="distribution-rights"></a>
##### O5 · Review the proposed source files

**Internal review only. Distribution is BLOCKED.** The [rules](distribution-rights.json) cover commit [69720615](https://github.com/tfm-goldenpath/golden-path-lab/tree/69720615ed527444c590f96aaef868a89ed31a76), tree `657e6559e073b91f9f13b3f7f22b5cd080bbcbd2`. The 995 paths match that revision's [maintenance inventory](https://github.com/tfm-goldenpath/golden-path-lab/blob/69720615ed527444c590f96aaef868a89ed31a76/docs/EN/maintainers/repository-inventory.json). No author, maintenance role, commit, public visibility or choice of Apache-2.0 establishes permission. Any unresolved required file blocks the product.

Use the [reader](check_distribution_rights.py) from a trusted checkout root on Linux with Python 3.11+ and system Git. It reads local Git objects without executing inspected files or following links. The examples query the fixed profile, Node, Java, an excluded third party and a notice group. The final comparison normally exits **1** on this stack.

```bash
review=docs/EN/maintainers/check_distribution_rights.py
python3 -B -I -S "$review"
python3 -B -I -S "$review" --path implementation/services/quotes-node/Dockerfile
python3 -B -I -S "$review" --path templates/node-http/.github/workflows/ci.yml
python3 -B -I -S "$review" --path templates/java-http/service/pom.xml
python3 -B -I -S "$review" --path implementation/tests/fixtures/l03/is-number/LICENSE
python3 -B -I -S "$review" --group cyclonedx
python3 -B -I -S "$review" --compare "$(git rev-parse --verify HEAD)"
```

- **0** means the pinned inventory is consistent, a query succeeded or the compared tree is identical. Every row still has `authorization=PENDING`. Inspect the Git mode and blob, snapshot profiles, group, proposed treatment, origin and basis, notice references, external pointers, responsible role and action.
- **1** means the other tree is `UNREVIEWED`. Check the compared ID and every addition, removal, mode and content change. A rename appears as removal and addition. New paths inherit nothing, including new review files and edits to the maintenance inventory itself. Uncommitted files are outside both trees.
- **2** means stop and investigate. Check the exact path or group and full lowercase commit or tree ID. Supply missing objects in a complete trusted clone separately. Shallow history works if all required objects are local. The reader has no checkout fallback and accepts up to 10,000 paths and 32 MiB of distinct blobs per tree. No exit code grants rights.

| Treatment | Files | Review boundary |
| --- | ---: | --- |
| PROPOSE | 84 | 53 engine, policy and declaration files, 19 starter files, 11 fixed service files and the canonical delivery wrapper. Clear each before inclusion. |
| ESCALATE | 58 | 7 experimental or hosted inputs, 5 vendored schema or license files, 7 root workflows, 10 reader guides and 29 setup or planning files. Resolve terms and scope, or remove safely and revalidate. |
| EXCLUDE | 853 | 243 compatibility links, one generated cache, 28 fixtures including L03, 84 demo or viewer files, 64 historical files, 269 lab or test files, 154 internal documents and 10 administration files. Preserve originals. |

**Snapshot versus copying.** [Engine selection](../../../src/consumer.mjs) examines 85 paths and skips the tracked Kyverno `__pycache__` bytecode. The effective 84 include both starters and escalated material. They differ from the 84 proposals. [Fixed capture](../../../src/delivery-source.mjs) adds 11 quotes-node files, 7 workflow policy inputs and `implementation/scripts/deliver.sh` for **103**. Capturing workflows does not authorize running them. The 39 support files sit outside capture. The guides, `doctor`, `setup-validation` and upgrade planner assume a full checkout. This review establishes no standalone build. For example, `doctor` runs [environment tests](../../../implementation/tests/environment/config.test.mjs) that read excluded `implementation/.dockerignore` and `.devcontainer/defense/` inputs. Review or replace these dependencies and retest before proposing a standalone install.

`init` copies 10 Node or 9 Java files, including hidden CI and ignore files. It generates `golden-path.json` separately. The consumer snapshot covers the service, workflows and generated configuration, leaving the copied README and root `.gitignore` outside it. Keep Dockerfile and `.dockerignore` fixed, plus the Java POM. Review edits to service sources, tests, resources, examples, workflows and optional quality configuration as new material. Respect the dependency-free Node lock and bounded Java source layout. Preserve original notices and document modifications.

**Third-party checks at this pin.** Five schema and license hashes match the CycloneDX lock. Keep the OWASP Foundation credit and the embedded credits [above](#d5-rights). Resolve the SPDX enumeration (778 identifiers) separately. All three L03 hashes match its local lock. The MIT copy stays excluded. No comparison downloaded upstream material.

The two Node service locks contain only their roots. The tooling lock includes 20 packages beyond its root. Review direct, transitive and embedded components before any bundling. Separate Maven 3.10.0 build tools from the Temurin 25.0.5+8 runtime and the eventual JAR. Verify Noble APT, glibc and Shadow inputs and Alpine BusyBox and OpenSSL packages per image digest. The review does not resolve dependencies, inspect installed layers or infer external terms.

**What to resolve next.** Engine, service, starter and documentation reviewers must trace contributions and adaptations, including employer and third-party rights. Security and tooling reviewers must separate source from downloads, build inputs, installed layers and generated outputs. Rights reviewers must reconcile applicable texts, credits, modifications and source obligations with exact originals. Keep legal records and identities private. Lab reviewers and the custodian must preserve excluded evidence and media. Only then ask the owner separately about the exact files, permitted changes, recipients, purpose and destination for any future local Linux AMD64 evaluation.

Repeat review for any change of tree, use, recipients or dependencies. Update rules and pins together in a separate review. The reader verifies both Git identities and a separate SHA-256 of the parsed rules (sorted keys, compact JSON). The rules do not hash themselves. The [tests](test_distribution_rights.py) cover drift and substitutions. Structural checks cannot verify authorship, legal adequacy, upstream correspondence or actual generated contents.

Run these tests explicitly. The existing maintenance check in CI does not run them.

```bash
python3 -B -I -S -m unittest discover -s docs/EN/maintainers -p 'test_distribution_rights.py' -v
```

**Require `Ran 16 tests` and `OK` with no skips for full coverage.** In a shallow clone without the pinned commit, `setUpClass` skips the entire `PinnedReviewTests` class (13 tests). Only three synthetic tests run. `OK (skipped=1)` counts one skipped class and gives no validation of the real inventory. Use `-v` to see the reason. The reader exits 2. Rerun both commands in a trusted clone with the pinned commit, trees and blobs available locally. Neither tool fetches objects.

<a id="distribution-scope"></a>
##### Technical scope after O5

**Internal review only. Distribution stays BLOCKED and authorization PENDING for every file.** The [scope proposals](distribution-scope.json) join the 58 unchanged O5 escalations to [main after #203](https://github.com/tfm-goldenpath/golden-path-lab/tree/0ec8b4971c233b80233a9e8459f939b58318d43a). The 995 → 998 reconciliation accounts separately for three additions and five edits in governance and documentation. No rights transfer to those paths, the 84 proposals or later changes. All 853 exclusions stand. Any future local Linux AMD64 evaluation needs separate approval of files, adaptations, recipients, purpose and terms.

Run the [offline checker](check_distribution_scope.py) in a trusted clone as above. Choose `fixed`, `node` or `java`. Inspect the Git mode and blob, references, role, operational need, consequence of removal and next test. Literal references and static sibling imports show dependencies. They cannot establish runtime reachability, a complete installation or legal sufficiency.

```bash
scope=docs/EN/maintainers/check_distribution_scope.py
python3 -B -I -S "$scope"
python3 -B -I -S "$scope" --path src/github-attestation.mjs
python3 -B -I -S "$scope" --path .github/workflows/ci.yml
python3 -B -I -S "$scope" --path implementation/schemas/cyclonedx-1.7/LICENSE
python3 -B -I -S "$scope" --path implementation/schemas/cyclonedx-1.7/spdx.schema.json
python3 -B -I -S "$scope" --path docs/ES/java-consumer-quickstart.md
python3 -B -I -S "$scope" --path implementation/tests/environment/config.test.mjs
python3 -B -I -S "$scope" --path docs/EN/maintainers/distribution-rights.json
python3 -B -I -S "$scope" --profile node
python3 -B -I -S "$scope" --compare 0ec8b4971c233b80233a9e8459f939b58318d43a
python3 -B -I -S -m unittest discover -s docs/EN/maintainers -p 'test_distribution_scope.py' -v
python3 -B -I -S "$scope" --compare "$(git rev-parse --verify HEAD)"
```

**0** means consistent or the same tree. **1** flags an unreviewed tree, expected for HEAD here. The comparison starts at #203, ignores uncommitted changes and reports renames as removal plus addition. **2** means invalid input or missing objects. Supply both pinned commits and their objects locally, including in shallow clones. No automatic fetch. Run both focused suites in Cloud, **16 O5 + 14 scope tests** without skips. Missing pins fail the new suite. Actions runs the separate repository checks. Reconcile any rule change before revising the independent scope hash.

**Review these proposals together.** Keep current snapshots intact. The 84 effective engine files include 12 escalations. The 84 O5 proposals instead include 12 fixed-only inputs. Profiles show relevance among the 58, including optional work. They overlap and exclude 14 internal files still used by the full checkout.

| Decision | Consequence and required check |
| --- | --- |
| KEEP 7 | Security must retain the shared envelope parser and the GitHub helper imported unconditionally by the [gate](../../../src/ci-verification-gate.mjs). Separate hosted loading only after local verification and hosted failure tests. Keep all five locked CycloneDX files, including the license read before schema filtering. |
| ISOLATE 12 | Five optional backend modules remain captured. Split and retest them together with engine migration and default Kyverno. Keep seven optional Node/Java planner modules internal until discovery imports are separated. Planning uses local history. Full inventory also reads excluded experimental observations. |
| RELOCATE 7 | Fixed (33 relevant) adds 11 service files, a wrapper and seven root workflows to reach 103 captured files. Move workflows out of automatic discovery only after adapting capture and Conftest together. Test identity and coverage. Copying active paths risks push, PR, schedule or dispatch execution. |
| ADAPT 18 | Documentation should extract ten localized aids by profile. Tooling must adapt eight setup inputs. Node and Java (35 relevant each) share the engine. `init` copies 10 or 9 files respectively, including each starter’s own push/PR workflow, and generates `golden-path.json` separately. Preserve consumer workflow policy and review edits. |
| OMIT 14 | Leave editor extras, environment tests and maintenance automation internal. First replace checkout-only dependencies. Removing those files today can break setup. |

<a id="product-preflight"></a>
##### Product prerequisites after #207

The [maintainer image](../../../implementation/.devcontainer/Dockerfile) still copies Debian sources, version pins, the tool installer, Codex manifests, tool lock and security installer. Its post-create hook and doctor still require repository tests, defense inputs and editor tooling. Keep them on the full checkout.

The local [setup and preflight](../legitimate-delivery.md#prerequisites-and-invocation) use host tools. No Docker context or COPY is needed for setup. The only npm inputs are two projected files. The new `src/preflight.mjs` and `src/setup.mjs` raise historical engine and fixed captures from 84 and 103 to 86 and 105.

The existing producer runs doctor and the [internal exercise](../../../implementation/tests/integration/product-preflight.py) before delivery. Reproduce in the pinned environment with `python3 -B -I -S implementation/tests/integration/product-preflight.py`. Only selected blobs and their Git ancestry within the tree enter temporary projections. No full checkout, history, publishing or delivery from them. Success tests prerequisites with provisioned tools. It cannot certify independent installation or authorize distribution.

**Primary sources.** At the lock revision all five Git blobs match the originals and the local SHA-256 values match the lock ([LICENSE](https://github.com/CycloneDX/specification/blob/4b3f59453366e27c8073fd24e98bf21ef8892c8e/LICENSE), [BOM](https://github.com/CycloneDX/specification/blob/4b3f59453366e27c8073fd24e98bf21ef8892c8e/schema/bom-1.7.schema.json), [cryptography](https://github.com/CycloneDX/specification/blob/4b3f59453366e27c8073fd24e98bf21ef8892c8e/schema/cryptography-defs.schema.json), [JSF](https://github.com/CycloneDX/specification/blob/4b3f59453366e27c8073fd24e98bf21ef8892c8e/schema/jsf-0.82.schema.json), [SPDX](https://github.com/CycloneDX/specification/blob/4b3f59453366e27c8073fd24e98bf21ef8892c8e/schema/spdx.schema.json)). No NOTICE filename appeared in that tree. Rights reviewers must still verify changes, notices, OWASP, TensorFlow Model Card Toolkit, VerifyML and OpenKeyStore credits. The [generator](https://github.com/CycloneDX/specification/blob/4b3f59453366e27c8073fd24e98bf21ef8892c8e/tools/src/main/java/org/cyclonedx/tools/SpdxXsdGenerator.java) references SPDX 3.27.0. Sorting the [699 license IDs](https://github.com/spdx/license-list-data/blob/d46e94e2c78ceede1cfc63cfa0396472d2798d4c/json/licenses.json) and [79 exception IDs](https://github.com/spdx/license-list-data/blob/d46e94e2c78ceede1cfc63cfa0396472d2798d4c/json/exceptions.json) together gives the same 778 identifiers as the sorted enum. Review data terms separately. The offline tool checks recorded identities without contacting upstream. The owner and rights reviewers must clear contributions and third-party conditions before considering a grant.

<a id="product-scope-review"></a>
##### Product review after #211

**Internal review · distribution BLOCKED · authorization PENDING.** Start from a trusted checkout. The [reader](check_product_scope.py) needs local objects for #199, #203, #207 and #211. It reads the [O5 rules](#distribution-rights) at #203 and the [scope rules](#distribution-scope) at #207 against #203. The new comparison ends at #211. Use these commands at the root or an absolute script path elsewhere.

```bash
review=docs/EN/maintainers/check_product_scope.py
python3 -B -I -S "$review"
python3 -B -I -S "$review" --delta 207-211
python3 -B -I -S "$review" --path .github/workflows/experimental-envelope.yml
python3 -B -I -S "$review" --profile java
python3 -B -I -S "$review" --compare 7fe5810c0bcb25ccbb27b148976386fa519da681
python3 -B -I -S "$review" --compare "$(git rev-parse HEAD)"
```

**0** means consistent or the same tree. **1** means `UNREVIEWED` relative to #211, expected for this stack including its inventory edits. **2** means invalid input, changed rules or unavailable objects. Supply a full lowercase commit or tree ID. Comparison ignores uncommitted changes, reports a rename as removal and addition and never fetches. Treat a missing cut as an error. In Cloud run both scope suites with `python3 -B -I -S -m unittest discover -s docs/EN/maintainers -p 'test_*scope.py'` and run the [O5 tests](#distribution-rights) separately. Actions checks other contracts.

Read the three deltas separately. `203-207` adds 3 and edits 5 governance paths. `207-211` adds 7 and edits 20. The five edited in both are the two plans, map, inventory and TODO. `203-211` counts them once, giving **10 additions and 20 edits**. All 30 need fresh review. Eight former ADAPT paths (six guides, Makefile and maintainer environment wrapper) and one RELOCATE workflow changed. No proposal follows changed bytes.

Choose `fixed`, `node` or `java`. Profile paths show operational or guide relevance. Query an exact path for its capture, imports and historical treatment where applicable. Both starter trees remain captured. Initialization copies 10 Node or 9 Java files and generates `golden-path.json`. The newly committed consumer selection covers 9 or 8 inputs respectively. Future consumer contents can differ.

| Proposal | Risk | Next check | Owner decision pending |
| --- | --- | --- | --- |
| Keep the 86 shared inputs for review | The 84 historical proposals share only 72 with the engine. Five of those changed. | Recheck those five, the two new modules, the seven escalated modules and five CycloneDX originals including LICENSE. Preserve static gate imports. | Which bytes and notices may proceed to rights review? |
| Keep fixed policy inputs separate | Moving the seven workflows can change discovery and Conftest. | Reconcile all 105 including 11 service inputs and the wrapper. Check the consumer's own workflow separately. | Retain or adapt the boundary? |
| Scope one clean Linux AMD64 host exercise | A provided runner hides installation, socket, network and storage assumptions. | Specify provenance and failure checks for each local prerequisite before any provisioning. | Authorize that separate exercise and its resource limits? |

**Observed.** The [#210 producer](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/53219278119/job/164814786359) checked doctor, isolated setup, preflight for all three profiles on temporary projections, legacy consumer checks and cleanup on `f35c4b92d6e8`, the #211 tree. The [separate admission job](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/53219278119/job/164816836650) verified independent Node and Java consumer deliveries on the prepared runner, including rollout, deployed digest and HTTP. The fixed matrix remains PARTIAL and F13 before issuance in admission remains NOT_EXECUTED.

**Inferred from [host sources](product_host.py).** Setup checks three committed inputs and projects two npm manifests for 19 packages without `@devcontainers/cli`. Both preflights need the local commands including Helm, system Buildx for private Docker configuration and Python 3.11+ APIs. Only the full probe checks the server and local validators. Delivery adds downloads and free space per device. Cold single-device allowances are 12.5 GiB fixed/Node and 18.5 GiB Java. Java also checks Docker, output and temporary space independently. These figures are planning thresholds. Keep the maintainer build, post-create and doctor separate.

If authorized, the next exercise would verify tool provenance, isolation and failure handling on one clean host and stop after preflight for all three profiles. Provisioning a clean host and delivering from the isolated projections remain unverified. Rights review is pending. Keep [D1–D5 and O1–O5](#owner-decisions), P00/P01 and GP-RC1 unchanged.

<a id="d5-reporting"></a>
#### D5 · Private reporting and support

**Observed on 29 December 2026.** GitHub's repository API returned `enabled: false` for private vulnerability reporting. No verified alternative, supported release or SLA is declared. Follow the [safe handling instructions](../getting-started.md#sensitive-findings) even if an intake form appears but is inaccessible or unverified.

**D5b · Operational authorization required.** The owner must separately authorize appointments, on-call coverage and backup, activation, private testing and rollback. No role, policy or channel has been activated by this review.

1. **Staff the selected route.** [GitHub Private Vulnerability Reporting](https://github.com/github/docs/blob/main/content/code-security/how-tos/report-and-fix-vulnerabilities/configure-vulnerability-reporting/configure-for-a-repository.md) keeps triage near the code but depends on account access, permissions and notification settings. Before any trial, obtain separate permission, identify the security lead and deputy, restrict recipients and integrations, and agree on confidentiality, retention, escalation and revocation.
2. **Define coverage and expiry.** GP-RC1 has not shipped. Consider only an explicitly listed version and maintenance period for the three local Linux AMD64 target profiles (fixed quotes-node, independent Node, bounded Java). Publish start and end dates, upgrade guidance and any exceptions before promising fixes. Treat unlisted and end-of-life versions as outside patch coverage. Keep the historical lab and legacy Kyverno admission isolated. Hosted trust, production operation and third-party products remain outside this proposal. For supplier issues, verify the supplier's own private process. Share only authorized minimal information and review local impact separately.
3. **Assign duties.** The lead or deputy would acknowledge receipt with a target of **five business days** and triage severity, exposure and affected versions. This target covers acknowledgment alone. There is no resolution deadline. A maintainer would prepare a private fix and an independent reviewer would check it. The disclosure lead would agree timing with reporters and affected suppliers before seeking approval for a sanitized advisory. An access administrator would revoke stale or compromised access and review notification recipients. All assignments remain open.
4. **Test privately before announcing anything · NOT_EXECUTED.** After authorization, use a harmless synthetic marker and a designated reporter. An independent authorized observer checks receipt by the lead and deputy, restricted access, absence from public views and unintended notifications, and a private reply received by the reporter. Close the test, remove temporary access and data where permitted, and check remaining copies against retention rules. A test cannot establish future availability or erase delivered notifications.
5. **Stop on any gap.** Suspend intake, withdraw affected instructions and restore prior settings under the approved rollback authority. Contain any exposure, preserve required records privately and retest after repair. Only after a successful trial and separate approval would a root [SECURITY.md](https://github.com/github/docs/blob/main/content/code-security/how-tos/report-and-fix-vulnerabilities/configure-vulnerability-reporting/add-security-policy.md) describe scope, expiry, verified routes and fallback. If no verified route is usable, keep details private.

## Backlog classification for this version

| Item | Classification | Boundary |
| --- | --- | --- |
| Existing Node/Java quality measurement | **Already implemented** (#79/#80). | Existing bounded opt-in local/CI scope only; human threshold/scope review remains separate. |
| Quality in authenticated results | **After this version** under O2. | Seven current signed checks do not include quality. |
| Independent SBOM↔image consistency | **After this version**; draft #81 is prior optional research. | Not a merged gate or general inventory guarantee; review before reuse. |
| Deployed-image vulnerability reevaluation | **After this version**. | Needs triggers, DB age, running digest and revocation policy; ordinary pre-delivery scanning already exists. |
| [Contextual redeployment](attestation-selection-contract.md#redeployment) | **D1 and D4 approved. Enforcement unproven.** | Check revocation before each write. REVERIFY under a valid, explicitly reusable grant. Without reuse require REAUTHORIZE. DENY revoked grants and block on unknown state. Continuous monitoring stays deferred. |
| Supported admission and explicit selection | **Required to close** GP-RC1. | M2; a successful spike alone is insufficient. |
| AI diagnosis → draft repair PR | **After this version**. | One future bounded opt-in repair flow; no AI delivery authorization or measured manual task. |
| Additional Kyverno and Conftest policies | **After this version**. | The owner defines expected workload and exception outcomes. |
| Manager dashboard | **After this version**. | Existing defense presentation is lab functionality, not a verified product dashboard. |
| License/security route | **D5 execution pending**. | Require a verified grant for the exact contents and private intake before distribution. |
| Context retrieval/Serena/Repomix evaluation | **After this version**, optional. | Existing pilot is INSUFFICIENT_EVIDENCE; no mandatory adoption/benchmark chain. |
| Full old-dossier custody | **Separate historical decision**. | Preserve outstanding records; not a new requirement to download old runs for M0/M1. |

## Retention policy: functional material versus historical archive

M1 implements the modes in the [operator matrix](../legitimate-delivery.md#evidence-and-retirement). Existing campaign/hosted workflows use their own retention protocols. M1 acceptance, hosted trust and remote custody remain separate review items.

**Functional material** includes SBOMs, signatures/bundles, provenance/results,
quality reports, configuration, scanner DBs and inputs a live control needs. It must
exist long enough to execute and verify every applicable control. **Historical
archive** means retained copies/packages/publications for future audit. Removing
post-run retention must never remove signature, identity, digest, policy, coverage
or admission verification. Development and finalization differ in retention, not
in authorization semantics or applicable gates.

Development retains GitHub check state and a concise PR/stack summary, not an
archive per attempt. No routine tar/ZIP, persistent raw/export/snapshot/DB copies,
artifact downloads, intermediate release upload or indefinite task workspace.
Use labelled task-owned temporary directories with declared owners, maximum bytes,
deadline and cleanup receipt. A failure retains only the diagnosis needed for its
resolution, then expires. Logs/run links can disappear; do not call them preserved
historical evidence. If an acceptance result can no longer be checked, rerun only
the relevant validation. Do not reconstruct old receipts or reassign another run.
A security incident needing exceptional retention gets a specific bounded proposal.

<a id="existing-behavior-m1-must-change"></a>

### Historical retention baseline inspected for M0

| Current producer/consumer | Automatic or retained behavior | Planned change |
| --- | --- | --- |
| `src/run-delivery.sh`, `src/lib/context.sh`, `src/lib/local-delivery.sh` | Exit/cleanup calls `delivery_package` (defined in context); evidence and package are retained even on failure. | Explicit lifecycle mode propagated to both normal and failure cleanup; no development archive. Preserve final-mode verification and first failure. |
| `implementation/scripts/lib/lab.sh`, `demo.sh` | Lab cleanup invokes `package-evidence.py` before owned-resource removal. | Apply same retention policy in lab adapter without changing Fxx/Lxx oracles or ownership. |
| `implementation/scripts/lane-a-validation.py`, `lane_a_evidence.py` | Copies packages/checksums, preserves DBs and exports. | Development uses bounded shared functional inputs, no persistent copies; final candidate records actual required inputs. |
| `implementation/scripts/smoke-environment.sh` | Keeps environment logs and diagnostic directories after resource cleanup. | Bound and retire new development outputs once dependent resources are closed. |
| `implementation/scripts/paired-rg.py`, defense/demo freeze tools | Per-arm/campaign packaging and retained export/static snapshots. | Preserve historical workflows; make new development runs explicit and ephemeral. Campaign/final publication remains a separately chosen operation, not a default dev side effect. |
| `src/quality-gate.mjs`, `src/quality-java.mjs`, consumer templates | Fresh quality reports under evidence/raw and CI artifacts; controlled scratch cleanup already exists. | Retain reports through verification, then retire according to mode; do not treat NOT_EXECUTED as PASS or drop functional reports early. |
| `.github/workflows/ci.yml`, golden-path/lane-a/paired/demo workflows | Shared CI uploads Java/Node quality and workflow artifacts; other workflows retain/publish lab outputs. | Change new development routing/retention in M1.2 without weakening required checks; keep explicit final/campaign operations distinct. M0 does not edit these workflows. |
| `src/package_evidence.py`, `src/verify_package.py`, lab/release wrappers | Existing packaging, safe-member and hash verification. | Reuse for finalization; do not build a parallel archive framework. Hash verification alone is not authenticity or a successful restore. |

### Final candidate archive

Create the auditable archive **only from a real, bounded final validation of the
identified candidate**. Preserve unfavorable outcomes/incidents that support its
acceptance or limitations. Include source/engine/configuration identities, artifact
and image digests, policy versions/thresholds, tests run/unrun, input→decision
associations, original reports needed for audit, authenticated objects/identities,
errors and limitations. Distinguish outer/internal integrity, signature/identity
verification, remote byte verification and actual recovery; one does not prove all.

Declare an **audit level** (retained material supports checking recorded decisions)
and a **reexecution level** (which inputs/toolchains/DBs/images can actually be
restored and run). Hashes and mutable/unavailable URLs alone do not promise exact
reproduction. Do not automatically include caches, node_modules, target, Docker
images, duplicate DBs or a whole workspace. Include/reference large inputs only
where the declared recovery level requires them, deduplicating by verified identity.
Test safe recovery into a fresh bounded directory and rerun the selected checks;
do not equate archive listing with restoration.

Keep existing exclusions for private keys, tokens, kubeconfigs and private run
state. Any indispensable private recovery material stays separate, minimal,
access-controlled and temporary with an owner/expiry; it is never automatically
uploaded as part of the auditable package.

Publication needs explicit destination/authority. Verify remote bytes and the
applicable trust/recovery checks before declaring custody complete or deleting
working copies. On upload failure retain the single necessary local recovery copy
temporarily, record its owner/size/deadline and report incomplete custody. No failed
upload is a successful release, and development summaries cannot reconstruct it.

## Resources, cleanup and interruption recovery

Budget: **4 vCPU, 16 GiB RAM, 32 GB disk**, one heavy lab and at most two auxiliary
workers when capacity permits. M0 observed 5 logical CPUs but a cgroup quota of 4,
32 GiB memory limit and a 63 GiB workspace filesystem with about 58 GiB free. This
is a dated observation, not an entitlement or a future-task assumption.

Before each heavy phase inspect actual cgroup/available memory, free bytes and
Docker/workspace backing filesystems; model peak build/scanner/package growth.
Preserve existing preflight gates: local delivery's 3 GiB reserve plus planned
growth: 0.5 GiB for evidence, cold Docker growth of 5 GiB Node / 7 GiB Java, and
snapshot/cache checks of 2 GiB Node / 4 GiB Java each at applicable checkpoints.
Local delivery adds the allowances by device. See the [capacity examples](../legitimate-delivery.md#prerequisites-and-invocation).
Product preflight checks prerequisites only.
Final release preparation also protects 10,000 free inodes plus output growth.
Quality and lane-specific limits remain authoritative. No smaller gate to force a
pass. Avoid duplicate DBs/contexts, and do not infer capacity from a GitHub plan.

The [operating guide](../legitimate-delivery.md#evidence-and-retirement) defines the implemented scratch, data, time and diagnostic limits. Estimate Docker and scanner growth on the actual backing filesystem before a heavy run. A stopped host can retain unresolved diagnostics until safe recovery. GitHub controls CI log expiry at repository level. M1 creates no ordinary CI artifacts and does not change repository settings. Remote publication and its proposed seven-day recovery hold remain outside M1.

Cleanup is part of execution: record immutable resource IDs plus run identity,
close/reap dependent processes before deleting their directories, and protect active
runs with ownership/liveness checks. Never follow collected/deleted symlinks, recurse
outside the owned root, remove another run's files or use global Docker prune.
Bound stdout/stderr, collection bytes and time. On interruption reconcile owned
receipts against actual resources and retire safely; do not resume protected stages
from stale state where current contracts require a fresh delivery. Idempotent
cleanup must not overwrite the first useful diagnosis or turn incomplete collection,
verification or retirement into PASS. Report functional and cleanup outcomes separately.
Some current laboratory deletion paths suppress failures with `|| true`; M1 must
make retirement outcomes honest for new development runs, not merely document success.

Cloud suitability is a precondition. In particular, Node quality's supervisor
requires `/proc/self/task/<pid>/children`; a kernel without `CONFIG_PROC_CHILDREN`
cannot validate that path even inside a container sharing that kernel. Verify tools,
Docker, proxy/CA access and this capability before choosing a runner. Unsupported
integration goes to an appropriate Actions/other runner with explicit scope and
permissions; a skipped/unrun test is not a pass. No secrets in summaries or config.

## Validation by change and M0 checks

| Change | Required evidence of correctness (scope to affected behavior) |
| --- | --- |
| Documentation/M0 | AGENTS/CONTRIBUTING consistency, exact ownership inventory and its existing fixtures, relative links/anchors, EN/ES parity, documented command/Make dry-run review, `git diff --check`. No lab or real-run packages. |
| Service/API | Existing service/unit tests; real HTTP and pinned runtime image checks when runtime behavior changes. |
| Quality runner | Relevant Node/Java unit tests and bounded real quality cases for the affected adapter; thresholds, absent opt-in, errors, unsafe output and process retirement. No relaxed assertions. |
| Evidence lifecycle/M1 | Synthetic normal/failure/interrupt/cleanup and compatibility fixtures; then smallest real scoped flow proving unchanged controls and no development archive. Finalization separately tests package/recovery and failed publication handling without an unapproved real release. |
| Contracts/policies/admission/M2 | Unit/contract, independent Rego/Kyverno policy checks and real offline cryptography as applicable; exact-image real admission and local/hosted trust cases required by the approved contract. Mocks do not establish admission. |
| Candidate/M3 | Fresh final matrix on identified source/engine/config, bounded profiles and approved admission; package integrity/authenticity/recovery plus verified authorized custody. Retain unfavorable final observations and all NOT_EXECUTED boundaries. |

For M0, from the repository root, stage only intended new documentation/inventory
files before exact tracked-path validation:

```bash
python3 docs/EN/maintainers/check_inventory.py
python3 -m unittest discover -s docs/EN/maintainers -p 'test_inventory.py'
python3 docs/EN/maintainers/check_inventory.py --summary
python3 -m unittest discover -s implementation/tests/defense_demo -p 'test_documentation.py'
make -C implementation --dry-run doctor test smoke-env
git diff --check
git diff --cached --check
```

Also check all changed Markdown links/anchors and command definitions without
executing referenced lab commands. No new test should assert literal plan text.
During M0, push and PR checks ran broader suites and uploaded artifacts automatically.
PR #83 records the tested revision and results. Its local planning checks produced
no execution archive. The M1 development workflow reports its revision, checks and
diagnostics in Actions and retires its temporary reports.

The pinned Conftest evaluator can report zero successes when it emits several
denials. M1 validates the input, evaluator accounting, original image and SBOM,
and the complete set of blocking report findings before classifying a rejection.
An incomplete evaluation remains an operational error. See the [stack review](https://github.com/tfm-goldenpath/golden-path-lab/pull/86)
for the exact revisions of the real negative and positive delivery attempts.

## Start or continue in a new cloud task

1. Read `AGENTS.md`, `CONTRIBUTING.md`, this plan, current TODO and linked decisions.
   Read the accepted stack's PR/review outcome; if unavailable, acceptance is pending.
   Do not rely on previous chat, ignored files or an old Codespace.
2. Inspect Git status and remotes, preserve others' changes, fetch current main and
   reconcile merged/open PRs. Use the existing isolated Cloud checkout; do not create
   a worktree unless requested. Use the approved branch/dependency base, not the
   historical SHA in this document. Never reset unrelated changes/local commits.
3. Confirm scope/acceptance criteria, existing tool pins, real capacity and runner
   capabilities. Use supported setup commands with verification intact; inspect
   credential presence only and use injected GitHub HTTPS authentication first.
4. Use the supported development entry points for routine work. Only final validation of a reviewed candidate may enter the explicit candidate finalizer. Review historical campaign workflows before invoking them.
5. Record a concise PR summary and temporary-resource ownership/expiry; use GitHub
   status/run links, not per-attempt versioned logs. Resolve technical issues within
   scope. If interrupted, inspect owned live resources before cleanup/retry.
6. At stack closure update plan/TODO status, summarize the cumulative diff and exact
   tested candidate, unrun checks, cleanup and decisions. Prepare the next stack's
   entry instruction and wait for human review.
