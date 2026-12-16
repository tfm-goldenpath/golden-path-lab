# Tooling version-update schedule

[Español](../../ES/maintainers/dependabot-tooling.md) · [TODO](../../../implementation/TODO.md)

Baseline: merged main `9e68811b13cb202bc0231ba1b9b0de3e8f592ae4`, inspected on
3 November 2026. Branch `chore/dependabot-tooling`. Repository-local checks found
no existing Dependabot YAML, Renovate JSON/JSON5/rc configuration or embedded
package configuration. This adds one updater definition, not another updater.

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
   [validate-sbom-schema.mjs](../../../implementation/scripts/validate-sbom-schema.mjs),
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
