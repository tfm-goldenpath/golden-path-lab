# Dependency updates and ownership

[Español](../../ES/maintainers/dependabot-tooling.md) · [Roadmap](cloud-execution-plan.md#m271) · [TODO](../../../implementation/TODO.md) · [Scan and recovery](cloud-execution-plan.md#proposal-review) · [Pilot limits](cloud-execution-plan.md#update-pilot)

## Who proposes each change?

Read versions from the declarations below and use the [container inventory](cloud-execution-plan.md#m271) for repeated image and package pins. Paths starting with `I/` are under `implementation/`. The `implementacion/` compatibility links, test expectations and guide examples follow the canonical source. They never get another updater. Each row assigns one version proposer. Detection can come from several sources. CI verifies the proposal and a person decides.

| Dependency and ecosystem | Canonical declaration → coupled references | Proposer and status | Verification, rationale and remaining risk |
| --- | --- | --- | --- |
| npm · AJV, formats, Dev Containers CLI | `I/tooling/package.json` → lock, SBOM and Lane A guards below | Dependabot · active | Check direct pins and transitive integrity with `npm ci`. A valid lock can still fail an independent guard. |
| npm · quotes-node and Node starter | `I/services/quotes-node/`, `templates/node-http/service/` → package and lock in each | Maintainer · no external packages | Test both on Node 24. Revisit ownership before adding a dependency. |
| npm · optional Codex | `I/.devcontainer/codex/` → lock, install-tools.sh and image probe | Maintainer · separate | Verify platform packages and CLI offline. Outside delivery, separate from the launcher. |
| Maven · JUnit Jupiter and five plugins | [Starter POM](../../../templates/java-http/service/pom.xml) → consumer POM, engine pin, Java quality tests | Dependabot · configured | Keep exact versions and exercise Java 25. Transitives have no complete lock. |
| Actions · checkout, setup-node, upload-artifact, attest, devcontainers/ci and three Pages actions | [Root workflows](../../../.github/workflows/) → both starter CI files, Lane A tests, Pages policy | Dependabot · configured | Check official tag and full SHA, F01/F02, templates and packaging. Root discovery misses nested copies. |
| Docker · service, Java builder/runtime and development bases | `I/versions.env`, `src/java-toolchain.json` → four Dockerfiles, environment probe and independent consumers | Maintainer · coordinated | Verify linux/amd64 tag, index, digest, signed packages, builds, SBOM and Trivy. Docker support alone cannot synchronize JSON and shell pins. |
| APK · BusyBox/OpenSSL and APT · apt/glibc/shadow | Two Node recipes and Java Dockerfile → Ubuntu snapshots, hashes, experimental observations and tests | [M2.7.1](cloud-execution-plan.md#m271) · simulation | Signed resolution and migrations. Withdrawals, late notices and incomplete advisory history remain possible. |
| Development OS and Dev Containers | `I/.devcontainer/{Dockerfile,debian.sources}`, three `devcontainer.json` files including `.devcontainer/{defense,implementation}/` → three locks, environment tests | Maintainer · coordinated | Inspect dated Debian sources and installed packages separately. Native Features updates maintain locks but target major pins. Require exact Docker-in-Docker Feature, Docker and Buildx across all three. |
| Node/npm, Docker/Buildx, kind, kubectl and Kubernetes | `I/versions.env` → install scripts, Feature options, kind image and environment guards | Maintainer · manual | Verify archives, npm integrity, cluster compatibility and image digests together. Retired binaries can prevent rebuilding. |
| JDK, Maven engine, JaCoCo | `src/java{,-quality}-toolchain.json` → builder/runtime, quality runner, tests and quickstart | Maintainer · manual | Verify downloaded archives, both JARs and coverage behavior. POM updates cannot validate those hashes. |
| [Trivy](security-toolchain-refresh-validation.md#trivy-patch), Cosign, Kyverno, Conftest, Helm, act, Kyverno chart/images, BuildKit and Zot | `I/tools.lock.json` → installers, `src/check-tool-versions.py`, policies and tests | Maintainer · manual | Review publisher, URL, checksum, platform and signer independently. Verify deployed versions and scanner DB coverage. No separate Syft pin. |
| Experimental Sigstore controller and tester | `src/envelope-controller.py` → chart, image, CRDs, root, tester installer and trial | Maintainer · isolated | Verify signatures, digests, RBAC and recovery. No adoption implied. |
| Schema, demo and laboratory controls | `I/schemas/cyclonedx-1.7/lock.json`, `I/demo/pages-source.lock.json`, `I/tests/fixtures/`, scenario fixtures and historical evidence | Excluded from routine updates | Review vendor and demo hashes separately. Preserve intentional vulnerable inputs and their oracles. Triage alerts without rewriting history. |

## Updater choice

[GitHub ecosystems](https://docs.github.com/en/code-security/reference/supply-chain-security/supported-ecosystems-and-repositories) and [options](https://docs.github.com/en/code-security/reference/supply-chain-security/dependabot-options-reference) cover npm locks, Maven declarations and SHA-based Actions proposals with per-directory limits and grouping. The existing hosted service needs no additional writer here. Neither grouping nor digest support proves compatibility across policies, shell, JSON and checksum files.

[Renovate rules](https://docs.renovatebot.com/configuration-options/) can group managers, filter paths, maintain locks and pin digests. [Custom regex managers](https://docs.renovatebot.com/modules/manager/regex/) could link unusual declarations. A separate trial could test a single binary and checksum against signed upstream metadata. It would need review of extraction and replacement, fixture exclusions, hosted app permissions or self-hosted runner isolation, secrets and upkeep. Transfer ownership first to avoid competing PRs. No Renovate installation or configuration.

<a id="package-governance"></a>
## Who may publish a package proposal?

**Today.** The [workflow](../../../.github/workflows/dependency-maintenance.yml) has read-only checkout without persisted credentials. Discovery reads public PRs anonymously. The adapter verifies signed indexes and simulates a patch. A maintainer must independently reproduce and submit any change. Keep the table's single proposer per declaration. Update derived locks and starter copies with their source. Coordinate with an existing PR before touching shared files. Never let a version proposer change independent checksums, policy or test logic to make a candidate pass.

**[O1](cloud-execution-plan.md#owner-decisions) · Detection and simulation only.** Keep human submission for Linux packages. Dependabot operates separately. No automatic writing pilot is authorized. Manual review can delay repairs but avoids delegating repository-wide write access.

**Historical alternative.** A dedicated GitHub App could reduce repetitive work for those five Linux families only. It adds key custody, race handling and incident response. Merging this design grants no authority. A pilot needs separate explicit owner approval, including a named revocation owner.

### Minimum access for a possible pilot

Use separate identities and [endpoint permissions](https://docs.github.com/en/rest/authentication/permissions-required-for-github-apps) on this repository alone.

| Role | Operations and permissions |
| --- | --- |
| Reader | For authenticated reads, Git refs, commits, trees and blobs need `Contents: read`, listing PRs needs `Pull requests: read` and applicable branch rules need `Metadata: read`. Keep discovery and PR tests read-only. |
| Publisher | Creating Git objects and creating or advancing proposal refs need `Contents: write`. Opening or editing PRs needs `Pull requests: write`. Both include read access. |
| CI observer | Read runs, jobs and artifact counts with `Actions: read`, checks and annotations with `Checks: read`. Add `Commit statuses: read` only for the status endpoint. |

[Isolate signing](https://docs.github.com/en/apps/creating-github-apps/about-creating-github-apps/best-practices-for-creating-a-github-app) outside PR jobs. Restrict each [installation token](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-an-installation-access-token-for-a-github-app) explicitly to this repository ID and required permissions. Omission inherits installation scope. Tokens expire after one hour. [Branch protections](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches) still apply. Contents write grants no native confinement to a branch prefix or path. Assume no path filter. Reject bypass, administration, workflow writes, PATs and privileged execution of PR input via `pull_request_target`.

[Events from GITHUB_TOKEN](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/trigger-a-workflow) suppress new runs on push. `workflow_dispatch` and `repository_dispatch` are exceptions. For `pull_request`, opened, synchronize and reopened can queue runs awaiting approval by someone with write access. Other activities such as edited do not. App events can trigger normal workflows subject to filters and rules. Verify actual events, [PR merge SHA](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#pull_request), checkout and completed checks independently. A green push cannot establish PR coverage.

### Before any future write

1. Run only protected `main` logic in an isolated, authorized environment. Check actor, App, installation and repository IDs. Never trust PR commands, branches, comments, diffs, caches or artifacts. Recompute from verified Git and signed inputs. Require exactly the [union of paths](../../../implementation/scripts/dependencies/updates.py), regular file modes and exact regenerated bytes. Allow only declared data substitutions, including in shared observations and tests. Combine overlapping families into one proposal.
2. Serialize per repository. Immediately recheck policy, base, expected head or absence, identity, exact patch and all competing refs and PRs. Require atomic creation or an expected-head guard. [Fast-forward alone](https://docs.github.com/en/rest/git/refs#update-a-reference) cannot compare the old SHA. Stop on uncertainty. Never push to main, force, approve or merge. Recheck after each operation. On drift or a partial write freeze the proposal for human reconciliation without overwriting work.
3. Before reuse, independently authenticate publication state. [Simulation](../../../implementation/scripts/dependencies/proposal.py) uses bot ID 1 and the first 40 characters of `contentDigest` as a fictitious head. The fingerprint ignores equivalent Ubuntu query times. The exact plan digest includes the snapshot. Neither proves a Git commit. Bind verified repository, installation, actor, PR, branch, base and real head SHAs, tree, family set and both digests to the authorized policy. Recompute wherever possible. Missing, stale, revoked or conflicting bindings block reuse even with identical text. Trusted storage, invalidation and recovery remain design decisions. No record is persisted here.

<a id="notice-coverage"></a>
### Reading Ubuntu history

Use the [read-only commands and recovery procedure](cloud-execution-plan.md#proposal-review).
Only `simulate` and `automation.py` read advisories. `inventory` stays offline.
`verify` checks signed package resolution. The CLI chooses the UTC query cutoff
(`checkedSnapshot`). The signed index authenticates versions and hashes at that
cutoff. An unchanged version keeps its original snapshot. A notice can classify
a candidate but cannot supply one.

For Noble, read the [public API](https://github.com/canonical/ubuntu-com-security-api/blob/430f9ee4b193a07c67cf27d59af2b85889dbcb8e/webapp/views.py#L727-L814)
in [pages of 20](https://github.com/canonical/ubuntu-com-security-api/blob/430f9ee4b193a07c67cf27d59af2b85889dbcb8e/webapp/schemas.py#L262-L312).
Use the reported total and check each page. Text search, dates, USN numbers and
the first occurrence of the pin cannot establish coverage. Adjacent pages share
one record. Compare its ID and selected source fixes, reject other duplicate
IDs and recheck the first page after a multi-page scan. Require evidence for
every requested origin. Keep distinct USNs for the same fix.

Read `advisoryCoverage.deb` in the JSON or **Advisory coverage** in Actions.
`complete` means every position in the reported public Noble result was checked.
`matches/beyond100` gives each origin's source USNs and how many lay beyond
the former window. `atOrBeforePin` counts prior and equal fixes. Compare
`advisories` (after the pin through the candidate) and `pendingAdvisories`
(after the candidate) using Debian ordering, including epochs. The scan does
not establish a transactional snapshot. Cache lag, undetectable edits between
pages, hidden or unpublished notices and other releases remain outside that guarantee.

**Synthetic example.** With glibc pinned to `2.39-0ubuntu8.13`, a fix at
position 101 for a signed `2.39-0ubuntu8.14` is now attributed to that update.
If the signed candidate is still `.13`, the fix remains pending. Stop and
review even if a different family has a patch.

[A hosted read](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/51843777950/job/160280403351)
on 25 December 2026 checked 2,062 notices. Of 13 source matches, 11 were outside
the first 100 (apt 1/1, glibc 11/10, shadow 1/0, total/beyond). All 13 fixes
were at or before the pin. All five families were current with no pending fixes.
The simulation step took 265 s and the whole job took 296 s.

| Noble reader | Observed | Stop limit |
| --- | ---: | ---: |
| Pages / requests including head check | 109 / 110 | 256 / 257 |
| Largest / cumulative body bytes | 6,799,972 / 96,233,475 | 16 / 128 MiB |
| Distinct source and version pairs | 13 | 256 |
| Reader elapsed time | 245.267 s | 480 s |

The byte ceiling was 72% used. Read one identity-encoded page at a time,
without decompression or a persistent index. Keep only IDs, page comparisons
and selected fixes across reads. The Linux process peaked at 80,368 KiB RSS.
The separate address-space ceiling is 512 MiB or a tighter inherited limit.
The [first simulation](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/51842261352)
took 315 s including resolution. The reader budget leaves 12 minutes of the
20-minute job for other work. Reassess growth before increasing any limit.

On `incomplete`, discard all families and inspect the failing phase. Follow the
[retry rules](cloud-execution-plan.md#proposal-review). Confirm a complete
read, signed resolution, expected origin counts and probe cleanup before reuse.
To roll back, revert the reader and its callers and tests together, keeping
pins and security checks intact. Treat the former window as incomplete and
review missing history manually until full coverage is restored.

## Proposals observed on 21 December 2026

At `8c40068` the [npm job](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/50799988731) had an existing [CLI proposal #120](https://github.com/tfm-goldenpath/golden-path-lab/pull/120). [Maven](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/50799989581) proposed Surefire 3.7.0 in #125. [Actions](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/50799988742) proposed setup-node 7.2.0 in #126 and upload-pages-artifact 5.0.1 in #127. All three jobs succeeded. Compatibility remains a separate decision for each proposal. #23 and #72 closed without merging. Main already had AJV 8.20.0, fast-uri 3.1.9 and CLI 0.92.0.

`chore/devcontainer-cli-compatibility` carries the [original two-file patch](https://github.com/tfm-goldenpath/golden-path-lab/commit/b0c9c95508021d7550495db0cb60729e7000ce99) plus the independent launcher authorization and tests. The 0.93.0 [published package](https://registry.npmjs.org/@devcontainers%2fcli/0.93.0) matched the SHA-512 of the downloaded bytes. [Upstream changes](https://github.com/devcontainers/cli/compare/v0.92.0...v0.93.0) include Docker types and WSL/Podman handling. Node ≥22.12.0 and the lock's transitive packages are unchanged. Both CLI versions passed isolated installation, reinstallation and configuration reads on Linux. To roll back, revert the coordinated change including authorization, tests and both npm files, then revalidate. Stack #131 integrated this change. #120 is closed.

## Inspect a proposal without installing it

Use the [analyzer](../../../implementation/scripts/dependencies/impact.py) from a trusted checkout with complete history and Git supporting `--no-lazy-fetch`. Fetch the candidate as a Git object and substitute its commit for `HEAD`. For a stale bot branch use the unique `git merge-base origin/main HEAD` as base. For a stack use the lower branch tip as base (`HEAD^` below assumes one commit in the current layer).

```bash
review=implementation/scripts/dependencies/impact.py
python3 -B -I -S "$review" --base origin/main --head HEAD
python3 -B -I -S "$review" --base HEAD^ --head HEAD --stack-base origin/main --format json
```

Markdown is the default. JSON includes changed, added and removed paths, consumers, guards and checks. The cumulative comparison shows the net change since the stack base. For synthetic merges, pass the event base as `--base`, the tested merge as `--head` and the event head as `--pr-head`. Keep the separate conservative CI selector for intermediate changes.

Three cases need special attention during review.

- A child PR can finish an Actions update across workflows and both starters. A mixed base has multiple `baseShas` and no single current release. Check the final root tag, SHA, remaining calls and independent pins. Even with no pending files the result is `REVIEW_REQUIRED`. Mechanical suggestions require an unambiguous original release.
- Check the environment against unchanged consumers. Development and service Node images use different distributions. Docker Engine is an option of a separately locked Feature. When the Feature changes, check the fresh digest in all three locks and both version assertions in `config.test.mjs`. The kind node image follows Kubernetes. The Java builder uses Maven and the JDK major, while the runtime uses the full JDK build. Verify checksums and publisher identities separately.
- A known Maven version bump can also change the build. An additional `UNSUPPORTED` POM row calls for inspection of configuration, coordinates and execution order. The analyzer ignores indentation and comments. The independent build and consumer checks still apply.

| Static result | Next step |
| --- | --- |
| `CONSISTENT` | Recognized declarations agree. Verify provenance, advisories and runtime separately. |
| `INCOMPLETE` | Coordinate missing references and repeat the comparison. |
| `REVIEW_REQUIRED` | Review compatibility, authorization and consumers. |
| `UNSUPPORTED` or no known change | Inspect uncovered inputs manually. An empty list gives no assurance. |
| `ERROR` | Invalid, ambiguous or excessive input. Exit 2 and keep full validation. |

Other results exit 0 and still require a human decision. The offline reader examines at most 64 known files per tree, 256 KiB each and 2 MiB total. It rejects unsafe paths, symlink changes and comparisons above 160 changed paths.

For a setup-node review like the original #126, add `--suggest-action actions/setup-node` to the two-ref command. This explicit option uses read-only GitHub CLI access to check the official stable release and tag commit, then prints a zero-context diff for recognized stale workflow calls only. Inspect it manually. Review the two starter templates, Node and cache policy, and independently authorize the pins in the Actions and Lane A tests. Ambiguous changes stop the proposal. Never copy a proposed SHA into an authorization list based on this check alone.

### Reading the CI summary

On a PR, shared tests and link validation use the event base, head and tested merge. A documentation-only top layer inherits functional changes below it, including changes reverted in another layer. Only a proven editorial scope qualifies for `docs`. Uncertain history triggers full tests and link checks across tracked guides. Pushes compare directly with the previous revision. A new branch receives full checks.

[Golden Path tests](../../../.github/workflows/ci.yml) writes a [job summary](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-commands#adding-a-job-summary) before running tests. Discovery uses only the PR base's analyzer, or the one on `origin/main` for pushes. A new branch compares from the common ancestor. If the trusted version lacks the analyzer, expect `NOT_EXECUTED`, full CI and manual review. Comparison errors also require full CI. The diagnostic never grants approval or changes enforcement.

For example, #120 shows `@devcontainers/cli | 0.92.0 | 0.93.0 | INCOMPLETE` with the launcher and its test pending. A coordinated proposal can show `CONSISTENT` under **Cumulative stack** even when the current PR only edits CI. **Observed checks** lists the current job's actual outcomes, including documented skips or blocks after failures. Follow its run link for the first failure. Confirm experimental verification and Lane A independently.

## Scheduled version proposals

[Configuration](../../../.github/dependabot.yml) · Weekly at 08:00 Europe/Madrid. The limits below apply to open **version** PRs per ecosystem.

| Day | Scope | Limit | Review unit |
| --- | --- | --- | --- |
| Monday | npm `/implementation/tooling` | 3 | `increase`, AJV and its two formats plugins grouped only for minor/patch version updates. Keep majors and the CLI separate. |
| Tuesday | Maven `/templates/java-http/service` | 2 | One declaration at a time. JUnit and build plugins have distinct failure modes. |
| Wednesday | GitHub Actions `/` | 2 | One action across root workflows. Review attestations and Pages separately from build changes. |

The [Maven parser](https://github.com/dependabot/dependabot-core/blob/f34ccb45913947c899d7bc478b9359c60b2955d8/maven/lib/dependabot/maven/file_parser.rb) selects explicit dependencies and plugins. This POM declares JUnit Jupiter plus clean, resources, compiler, surefire and jar. The [Actions directory](https://docs.github.com/en/code-security/how-tos/secure-your-supply-chain/secure-your-dependencies/auto-update-actions) selects the seven files in `.github/workflows` and would include a root `action.yml` or `action.yaml` if introduced. The [fetcher](https://github.com/dependabot/dependabot-core/blob/f34ccb45913947c899d7bc478b9359c60b2955d8/github_actions/lib/dependabot/github_actions/file_fetcher.rb) does not walk into the two starter directories.

The dependency graph inventories recognized manifests and resolved dependencies where available. Alerts signal known advisories. Security updates can propose fixes under a separate GitHub limit. Repository settings for alerts and security updates were inaccessible (403), and graph completeness is unknown. Trivy checks the built image. The signed package adapter handles OS pins. No change to administrative settings, ignores or credentials.

## Reviewing npm

1. Inspect release notes, advisories and the manifest/lock diff, including resolved
   integrity and transitive changes. Preserve exact pins and the directory boundary.
2. Check AJV/plugin compatibility together. Current accepted versions are AJV
   **8.20.0**, formats **3.0.1**, international formats **1.6.1**.
3. Deliberately review/update the independent installed-version guard in
   [validate-sbom-schema.mjs](../../../src/validate-sbom-schema.mjs),
   [SBOM tests](../../../implementation/tests/unit/sbom-schema.test.mjs) and
   [CycloneDX guide](../../../implementation/schemas/cyclonedx-1.7/README.md) when needed.
   Preserve offline resolution, schema hashes, mismatch rejection, full/international
   formats and no coercion/default insertion. Never derive accepted versions from
   the bot-edited manifest or delete guards to obtain green CI.
4. Run the SBOM, launcher and shared suites. [Lane A tests](../../../implementation/tests/unit/lane_a_validation_test.py) check CLI **0.93.0** independently. Verify the three configurations with the pinned CLI and exercise the [implementation launcher](../../../implementation/docs/EN/lane-a-validation.md) in development mode.
5. Merge only after review. A package-only bot PR may correctly fail existing
   guards: diagnose the failing contract, add an explicitly reviewed compatibility
   adjustment or reject/defer the upgrade. Do not bypass CI or approve automatically.

## Reviewing Maven and Actions

1. Inspect upstream notes, advisories and the whole diff. Reject an incomplete proposal or complete it in a reviewed change with the coupled files below. Do not remove guards to fix a failed check.
2. **Maven.** Require exact numeric versions. Preserve Java 25, the build timestamp, executable JAR, Surefire test and memory controls and the JaCoCo transformation. Rebuild and test the independent consumer. Migrate its `service/pom.xml` with the engine commit. The builder, runtime, engine Maven and JaCoCo have separate pins.
3. **Actions.** Compare the publisher's release, tag (peel annotated tags), commit, `action.yml`, Node runtime and nested actions before editing the [reviewed SHA/tag pairs](../../../implementation/tests/policies/test_dependabot_actions.py). Reject untagged commits. [GitHub](https://docs.github.com/en/code-security/reference/supply-chain-security/supported-ecosystems-and-repositories) may advance an untagged pin to the latest commit. Keep 40 hex characters, check inline versions and synchronize all occurrences, including both starter workflows for checkout and setup-node and `lane_a_validation_test.py` where pinned. Review token scope and disable checkout credential persistence. The current JS actions use Node 24. Check the [coordinated review](github-actions-refresh.md) for the nested Pages pin, direct uploads and rollback.
4. **Pages.** Dependabot may propose the change. Review configure-pages and deploy-pages against the separate [Rego allowlist](../../../implementation/policies/conftest/workflow.rego) before updating it. Test F01/F02, the real Pages policy and offline packaging. Never dispatch publication for validation.

From the repository root in the pinned environment, run the following checks

```bash
make -C implementation setup-validation
python3 -B -I -S -m unittest discover -s implementation/tests/policies -p 'test_dependabot*.py'
python3 -B -I -S implementation/tests/unit/test_ci_scope.py
make -C implementation test
```

The first tests use temporary synthetic patches. They verify the contracts without contacting a resolver. Shared CI checks policies, guards, packaging and real Node/Java quality. An isolated schedule, updater test or Pages workflow edit needs no experimental cluster. A POM change selects producer and admission. Tooling, unknown inputs and mixed configuration with runtime inputs retain full experimental checks. [Dependabot PRs](https://docs.github.com/en/code-security/reference/supply-chain-security/dependabot-on-actions) use read-only validation without Actions secrets. Never run PR code with deployment permissions.

## After merge and rollback

Check **Insights → Dependency graph → Dependabot** on the default branch. For each directory inspect the job revision, logs, recognized inputs, errors and PRs. Verify every generated diff and its checks. An empty set of proposals may be legitimate. If a scope proves unsafe, revert that schedule and its configuration expectations in a reviewed PR. Keep the independent guards, npm baseline, alerts and existing history. Review outstanding PRs separately.

## Tooling decision · 14 December 2026

[CLI changes](https://github.com/devcontainers/cli/blob/v0.92.0/CHANGELOG.md) cover tag and digest references and symlinks in 0.90, Docker arguments and OCI diagnostics in 0.91, then dependencies and [Node ≥22.12.0](https://github.com/devcontainers/cli/blob/v0.92.0/package.json) in 0.92. Use 0.92.0 directly. The independent 0.89.0 assertion explains the [#97 test failure](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/49235447771/job/151469097701). The separate registry timeout on its older base did not establish a CLI regression.

**15 December 2026.** Stack #102 merged at `4c19967`. [Main CI](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/49484318014) passed. Dependabot closed #82 and #97. The owner can retire #72 (CLI 0.90.0) and #23 after confirming the current lock still has CLI 0.92.0, AJV 8.20.0 and fast-uri 3.1.9. Keep #81 independent.

## Historical PR #23 inspection · November 2026

Read-only inspection found [PR #23](https://github.com/tfm-goldenpath/golden-path-lab/pull/23)
still OPEN at `7d5734000e2b3a71d4585c463c1aead004b9a26d`. Its two-file patch upgrades
AJV 8.17.1 → 8.20.0. Its manifest already equals current main; its lock retains
fast-uri **3.1.8**, whereas main has **3.1.9**. That is the only differing package
entry in the inspected locks. Main already includes the validator guard, tests
and documentation from the [dependency refresh](dependency-refresh-validation.md).
Recommendation: the owner should review and close #23 as superseded, rather than
merge its stale lock. This task neither closes, merges nor comments on it.

Raw API responses, comparison and local check logs are retained outside Git in
`implementacion/evidence/raw/dependabot-tooling-20261103/`. The configuration test
uses pinned Conftest YAML parsing and stdlib unittest, including negative scope,
group, ignore/credential and duplicate-updater mutations. It checks exact-pin
shape/lock consistency without replacing independent accepted-version guards.
These are configuration tests, not a dependency resolver or real bot execution.
Local validation passed with `PATH="$PWD/implementacion/.tools/bin:$PATH"`:
5 configuration tests, 13 SBOM tests, 16 Lane A tests, `make doctor`, complete
`make test` (9 environment, 1,000 service/unit, 124 Python policy, 153 defense,
22 release tests plus Rego/Kyverno, F01/F02 and local Cosign), exact inventory of
538 paths, 10 inventory tests, 179 local links and `git diff --check`. The initial
configuration test failed because the file was absent, then passed after creation.
Execution-source hashes identify the tested working tree; normal final-commit
push/PR CI results are recorded in the PR; the first observed service
job remains pending after merge. Configuration correctness alone establishes
neither dependency compatibility nor a completed Dependabot run.

## First observed service execution — inspected 4 November 2026

Read-only run metadata and logs confirm [Dependabot run 41696607430, job 126128707139](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/41696607430/job/126128707139)
completed successfully on 3 November, at configuration/source
`3e5a41c0d94ab8e68b152cc47991812b61e066f0` (merged PR #71). The service created
[PR #72](https://github.com/tfm-goldenpath/golden-path-lab/pull/72), still open at
`b5d07d3011ac04854f3f1a5f5efedaf4011bce07`, proposing `@devcontainers/cli`
**0.89.0 → 0.90.0**. Logs report no update needed for `ajv` **8.20.0**,
`ajv-formats` **3.0.1** or `ajv-formats-draft2019` **1.6.1**.
[Main CI 41696597287](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/41696597287)
also completed successfully on the same main revision; it does not test #72's
candidate. This closes the service-observation follow-up above, not compatibility
validation or acceptance of the proposed dependency change. Those require separate
checks and human review under the existing version guards. #23 remains open at its
previously recorded head; neither PR was changed, approved, closed or commented on.
No update job was dispatched and no dependency was changed for this observation.
