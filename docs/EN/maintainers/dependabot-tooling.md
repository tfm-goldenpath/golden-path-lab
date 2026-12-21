# Dependency updates and ownership

[Español](../../ES/maintainers/dependabot-tooling.md) · [Roadmap](cloud-execution-plan.md#m271) · [TODO](../../../implementation/TODO.md)

## Who proposes each change?

Read versions from the declarations below and use the [container inventory](cloud-execution-plan.md#m271) for repeated image and package pins. Paths starting with `I/` are under `implementation/`. The `implementacion/` compatibility links, test expectations and guide examples follow the canonical source. They never get another updater. Each row assigns one version proposer. Detection can come from several sources. CI verifies the proposal and a person decides.

| Dependency and ecosystem | Canonical declaration → coupled references | Proposer and status | Verification, rationale and remaining risk |
| --- | --- | --- | --- |
| npm · AJV, formats, Dev Containers CLI | `I/tooling/package.json` → lock, SBOM and Lane A guards below | Dependabot · active | Check direct pins and transitive integrity with `npm ci`. A valid lock can still fail an independent guard. |
| npm · quotes-node and Node starter | `I/services/quotes-node/`, `templates/node-http/service/` → package and lock in each | Maintainer · no external packages | Test both on Node 24. Revisit ownership before adding a dependency. |
| npm · optional Codex | `I/.devcontainer/codex/` → lock, install-tools.sh and image probe | Maintainer · separate | Verify platform packages and CLI offline. Outside delivery, separate from the launcher. |
| Maven · JUnit Jupiter and five plugins | [Starter POM](../../../templates/java-http/service/pom.xml) → consumer POM, engine pin, Java quality tests | Dependabot · candidate | Keep exact versions and exercise Java 25. Transitives have no complete lock. |
| Actions · checkout, setup-node, upload-artifact, attest, devcontainers/ci and three Pages actions | [Root workflows](../../../.github/workflows/) → both starter CI files, Lane A tests, Pages policy | Dependabot · candidate | Check official tag and full SHA, F01/F02, templates and packaging. Root discovery misses nested copies. |
| Docker · service, Java builder/runtime and development bases | `I/versions.env`, `src/java-toolchain.json` → four Dockerfiles, environment probe and independent consumers | Maintainer · coordinated | Verify linux/amd64 tag, index, digest, signed packages, builds, SBOM and Trivy. Docker support alone cannot synchronize JSON and shell pins. |
| APK · BusyBox/OpenSSL and APT · apt/glibc/shadow | Two Node recipes and Java Dockerfile → Ubuntu snapshots, hashes, experimental observations and tests | [M2.7.1](cloud-execution-plan.md#m271) · simulation | Signed resolution and migrations. Withdrawals, late notices and incomplete advisory history remain possible. |
| Development OS and Dev Containers | `I/.devcontainer/{Dockerfile,debian.sources}`, three `devcontainer.json` files including `.devcontainer/{defense,implementation}/` → three locks, environment tests | Maintainer · coordinated | Inspect dated Debian sources and installed packages separately. Native Features updates maintain locks but target major pins. Require exact Docker-in-Docker Feature, Docker and Buildx across all three. |
| Node/npm, Docker/Buildx, kind, kubectl and Kubernetes | `I/versions.env` → install scripts, Feature options, kind image and environment guards | Maintainer · manual | Verify archives, npm integrity, cluster compatibility and image digests together. Retired binaries can prevent rebuilding. |
| JDK, Maven engine, JaCoCo | `src/java{,-quality}-toolchain.json` → builder/runtime, quality runner, tests and quickstart | Maintainer · manual | Verify downloaded archives, both JARs and coverage behavior. POM updates cannot validate those hashes. |
| Trivy, Cosign, Kyverno, Conftest, Helm, act, Kyverno chart/images, BuildKit and Zot | `I/tools.lock.json` → installers, `src/check-tool-versions.py`, policies and tests | Maintainer · manual | Review publisher, URL, checksum, platform and signer independently. Verify deployed versions and scanner DB coverage. No separate Syft pin. |
| Experimental Sigstore controller and tester | `src/envelope-controller.py` → chart, image, CRDs, root, tester installer and trial | Maintainer · isolated | Verify signatures, digests, RBAC and recovery. No adoption implied. |
| Schema, demo and laboratory controls | `I/schemas/cyclonedx-1.7/lock.json`, `I/demo/pages-source.lock.json`, `I/tests/fixtures/`, scenario fixtures and historical evidence | Excluded from routine updates | Review vendor and demo hashes separately. Preserve intentional vulnerable inputs and their oracles. Triage alerts without rewriting history. |

## Updater choice

[GitHub ecosystems](https://docs.github.com/en/code-security/reference/supply-chain-security/supported-ecosystems-and-repositories) and [options](https://docs.github.com/en/code-security/reference/supply-chain-security/dependabot-options-reference) cover npm locks, Maven declarations and SHA-based Actions proposals with per-directory limits and grouping. The existing hosted service needs no additional writer here. Neither grouping nor digest support proves compatibility across policies, shell, JSON and checksum files.

[Renovate rules](https://docs.renovatebot.com/configuration-options/) can group managers, filter paths, maintain locks and pin digests. [Custom regex managers](https://docs.renovatebot.com/modules/manager/regex/) could link unusual declarations. A separate trial could test a single binary and checksum against signed upstream metadata. It would need review of extraction and replacement, fixture exclusions, hosted app permissions or self-hosted runner isolation, secrets and upkeep. Transfer ownership first to avoid competing PRs. No Renovate installation or configuration.

## Proposals observed on 21 December 2026

At `995ff0f`, retire [#23](https://github.com/tfm-goldenpath/golden-path-lab/pull/23) and [#72](https://github.com/tfm-goldenpath/golden-path-lab/pull/72) after owner review. Main has AJV 8.20.0 with fast-uri 3.1.9 and CLI 0.92.0. The old locks would restore fast-uri 3.1.8 or older CLI versions. The [npm job](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/50751363722) proposed CLI 0.93.0 in [#120](https://github.com/tfm-goldenpath/golden-path-lab/pull/120). The lock agrees with the package but [CI](https://github.com/tfm-goldenpath/golden-path-lab/actions/runs/50751483911) rejects the unreviewed launcher pin. Assess CLI version and integrity in `I/scripts/lane-a-validation.py`, all three configurations, launcher tests and the Lane A guide together in a separate change.

## Scope and operation

[dependabot.yml](../../../.github/dependabot.yml) checks npm only in
[`/implementation/tooling`](../../../implementation/tooling/package.json) every Monday at 08:00
`Europe/Madrid`, with three open version-update PRs and `versioning-strategy: increase`.
Only `ajv`, `ajv-formats` and `ajv-formats-draft2019` minor/patch **version updates**
join `schema-validation`. Majors and all `@devcontainers/cli` updates remain
individual PRs. No ignore rules, registry credentials, automerge or approval
workflow is added. Existing exact pins and all dependency files remain unchanged.

The [official options reference](https://docs.github.com/en/code-security/reference/supply-chain-security/dependabot-options-reference),
checked on 3 November, supports these settings. `increase` raises requirements;
it does not convert an existing range into an exact pin. Reviewers must preserve
exact pins. The three-PR limit concerns version updates; security PRs have a
separate GitHub-managed limit (currently ten). Directory scope bounds this
schedule, **not repository-wide alerts or pre-existing security-update behavior**.
No repository settings or security-update configuration were changed.

Vulnerability/scenario fixtures, service examples, historical evidence, optional
Codex manifests and devcontainer configuration lie outside the selected directory.
No global advisory suppression protects fixtures; their intentional vulnerabilities
and review requirements remain intact. No Actions/Docker/devcontainer/Codex
schedule is added; updating the tooling CLI is a separate npm dependency proposal.

Merging into the default branch enables version-update proposals. After merge,
inspect **Insights → Dependency graph → Dependabot** for the npm location, last
job and update logs, following [GitHub's operation guide](https://docs.github.com/en/code-security/how-tos/secure-your-supply-chain/secure-your-dependencies/configure-version-updates).
Record the actual job identity, configuration revision, outcome and any generated
PRs; an empty update set may be legitimate. Do not infer a service run from local
parsing/CI or trigger upgrades merely to demonstrate activity.

## Reviewing a future bot PR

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
4. Run the SBOM, launcher and shared suites. [Lane A tests](../../../implementation/tests/unit/lane_a_validation_test.py) check CLI **0.92.0** independently. Verify the three configurations with the pinned CLI and exercise the [implementation launcher](../../../implementation/docs/EN/lane-a-validation.md) in development mode.
5. Merge only after review. A package-only bot PR may correctly fail existing
   guards: diagnose the failing contract, add an explicitly reviewed compatibility
   adjustment or reject/defer the upgrade. Do not bypass CI or approve automatically.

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

## Rollback and review

To retire this schedule, remove `.github/dependabot.yml` in a reviewed PR and
update its contract test/inventory accordingly, retaining these observations.
Do not delete evidence, suppress alerts or change security-update settings. Existing
security PRs and repository-wide alert behavior are a separate concern. No new
credentials, packages, images or persistent services were created. Codex assisted
configuration, tests and documentation; human review remains pending. P00/P01,
admission and experimental acceptance gates remain unchanged.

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
