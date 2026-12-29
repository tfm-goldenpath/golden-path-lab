# Getting started

[Guide index](README.md) · [Español](../ES/getting-started.md)

## Find the implementation

Read [the stages and controls](how-it-works.md), then use the
[architecture module table](../../implementation/docs/EN/architecture.md#implemented-modules-and-dependencies)
to follow one digest through the engine. These read-only commands locate the
canonical implementation and its retained inputs:

```bash
git ls-files bin src implementation/services/quotes-node implementation/policies implementation/schemas implementation/tooling
# Compatibility and laboratory adapters:
git ls-files implementation/scripts/lib
```

`bin/deliver` is the entry; `src/run-delivery.sh` sequences the shared engine and
owns cleanup. `implementation/scripts/lib/` contains compatibility imports and
laboratory behavior, not a second engine. Policies, schemas, selected service and
pinned tooling still live under `implementation/`.

## Run the available local delivery

Follow [the operator guide](legitimate-delivery.md) for prerequisites, capacity,
`bash bin/deliver local`, results and cleanup. Linux AMD64, pinned tools, Docker,
network access and committed source are required. The devcontainer requests
4 cores / 16 GB RAM / 32 GB disk; actual free capacity determines whether a run fits.
See [current scope](legitimate-delivery.md#current-scope) for limitations.

<a id="read-and-inspect-without-a-cluster"></a>
<a id="deliberately-run-the-laboratory"></a>

## Explore existing research

The [laboratory route](../../lab/README.md) owns demo/reference execution,
scenario runbooks, measurements and presentation procedures. For reading without
a cluster, follow its [recorded observations](../../lab/README.md) and the
[readiness matrix](../../implementation/docs/EN/evaluation-readiness.md).
Record source SHA, lane, run ID and boundary before interpreting a result.
A code path, green CI or merge is not a new scenario execution or human acceptance.
Reading an archive hash does not reauthenticate signatures; use reviewed tools,
not code recovered from the archive.

<a id="consumer-template-planned"></a>

<a id="next-implementation-step"></a>
## Independent consumers

The [Node starter](consumer-quickstart.md) and [bounded Java trial](java-consumer-quickstart.md)
use the same pinned engine from separate repositories. Check [current limits](../../implementation/TODO.md#blocked)
before planning an evaluation.

## Reuse and support

There is no repository-wide license or support commitment. The choice of
Apache-2.0 for future cleared product files grants no rights today. Check the
[scope of reuse and third-party notices](maintainers/cloud-execution-plan.md#d5-rights)
before copying code, documentation or examples. Use [public issues](https://github.com/tfm-goldenpath/golden-path-lab/issues)
only for non-sensitive questions and non-sensitive defects.

<a id="sensitive-findings"></a>
### If you suspect a security problem

**Keep the details private.** This project has no verified private intake.
Do not post findings, user data, secrets, logs, sensitive steps, examples or
proofs in issues, pull requests, discussions or public forms. This includes
attachments and links. If unsure, treat the finding as sensitive.

At most, ask for a verified private channel without revealing anything about
the finding. If none is verified and accessible to you, stop. Keep any necessary
information under restricted access and follow your organization's approved
internal process where applicable. Do not send details to an unverified contact.

The selected [GitHub private reporting route](maintainers/cloud-execution-plan.md#d5-reporting)
remains disabled and untested. For ordinary changes see [CONTRIBUTING](../../CONTRIBUTING.md)
or [propose a use case](use-case-intake.md).
