# Static workflow trials: F01 / F02

Read the [oracle](record.md) and [observed validation](../../../../registros/f01_f02_workflows_EN.md).
From the repository root in the supplied devcontainer/Codespaces:

```bash
# Installed pinned tools are normally on PATH. For the repository-local tools:
export PATH="$PWD/implementation/.tools/bin:$PATH"
make -C implementation test-workflows
# Optional functional output: choose a NEW directory and retire it after use.
make -C implementation test-workflows WORKFLOW_EVIDENCE=/absolute/fresh-workflow-review
# Focused software regressions and the shared suite:
python3 -m unittest discover -s implementation/tests/policies -p test_workflow_scenarios.py
make -C implementation test
```

Only Python 3, Git and locked Conftest 0.71.1 are required by `test-workflows`.
It checks the Conftest version before evaluating, without calling Docker,
kubectl, registries, signers or OIDC. Do not run the full environment doctor as a
prerequisite for this static command. The shared suite has its usual additional
tools and local HTTP socket requirements.

Without `WORKFLOW_EVIDENCE` (or direct `--output`), the command uses an owned
temporary directory, verifies its reports and retires it before returning. This
also applies to the usual `make test`; it creates no historical workflow archive.
It returns zero only for accepted L01 plus exact isolated F01/F02 denials, successful
verification and successful retirement. The
trusted scenario oracle is separate from candidate data; the shared evaluator
calls the production `workflow.rego`. The pinned YAML parser maps unquoted `on`
to `true`, so the production policy reads both keys. External Action/reusable
workflow SHA rules and local `./` exemption retain their existing scope.

With explicit output, inspect `result.json`, `*-evaluation.json`, `*-stdout.log`, `*-stderr.log`,
`tool.json`, `hashes.json`, the three `.yaml` inputs, `*-diff.txt`, and the retained
`workflow.rego.txt`. Commands use argv directly; fixture commands and expressions
are never evaluated. No image digest or delivery observation is fabricated.
Before retirement the runner re-reads the complete hash inventory and original
stdout/stderr, reclassifies each recorded evaluator response and compares the
decisions with the fixed oracles. Tool, parsing, compilation, timeout, output-shape,
unexpected acceptance and extra-denial failures cannot count as successful detection.
The console summary records the source revision, dirty-tree flag, implementation
hashes, reached cases, functional exit,
verification and retirement independently. `RETIRED` means the bytes are no longer
available; the summary is not a historical archive.

Default temporary output is also retired after preparation/evaluation errors and
handled SIGINT/SIGTERM, after the evaluator has stopped. A retirement failure is
nonzero and identifies the remaining recovery directory. SIGKILL or host loss can
leave temporary state: confirm ownership and producer absence before retiring it;
do not remove unrelated `gp-workflows-*` directories. No resume is implied.
An explicit output retains partial reports on failure and belongs to the caller,
who must review and retire them. Existing paths and symlinked destinations are refused.
Historical campaign/defense callers continue to request and manage explicit output
under their existing protocols; ordinary development neither packages nor publishes it.

Ordinary PR/push CI runs `make test`, including these trials, and still checks
actual `.github/workflows/` through `check-policies.sh`. It keeps the static
records only while its required checks use them, then retires its own report
directory without an ordinary artifact upload. A candidate's successful expected
rejection makes the scenario
test pass; submitting that same invalid workflow to the normal repository check
fails that check. Trusted CI and externally configured repository rulesets own
merge enforcement. Test files do not configure protections or protect their own
checks from proposed edits.

Never copy the fixtures into `.github/workflows/`, dispatch, source or execute
them, in either R or G. F01 is conservative event prohibition, not a general
untrusted-data-flow analysis or a compromise demonstration. F02 neither executes
an external Action nor changes its upstream tag. These are actual static policy
observations, separate from software regressions, live delivery and campaign
measurements. F09/F10/L05 and F13/F14 live gaps remain open.
