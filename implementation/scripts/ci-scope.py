"""Classify an exact Git change and check local Markdown links in changed guides."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
from typing import NamedTuple
from urllib.parse import unquote

SHA = re.compile(r'[a-f0-9]{40}')


# Includes the tested merge. Bound both Git subprocesses and stack traversal.
MAX_STACK_DEPTH = 8
TRUNK = 'refs/remotes/origin/main'


class Comparison(NamedTuple):
    paths: list[str] | None
    reason: str
    ancestor: str | None = None


class UncertainHistory(Exception):
    pass


def valid_sha(value):
    return SHA.fullmatch(value) and value != '0' * 40


def git(*args):
    try:
        return subprocess.run(['git', '--no-replace-objects', *args], capture_output=True,
                              check=True, timeout=15).stdout
    except (OSError, subprocess.SubprocessError) as error:
        raise UncertainHistory('git-error') from error


def changed(base, head):
    if not all(map(valid_sha, (base, head))):
        return None
    try:
        diff = git('diff', '--name-only', '--no-renames', '--ignore-submodules=none', '-z', base, head, '--')
    except UncertainHistory:
        return None
    return [p.decode(errors='surrogateescape') for p in diff.split(b'\0') if p]


def commit(sha):
    # Reject tags even if they peel to the expected commit.
    if git('cat-file', '-t', sha).strip() != b'commit':
        raise UncertainHistory('not-commit')
    tree, *parents = git('show', '-s', '--no-show-signature', '--format=%T %P', sha).decode('ascii').split()
    return tree, parents


def common_base(left, right):
    bases = git('merge-base', '--all', left, right).decode('ascii').split()
    if len(bases) != 1:
        raise UncertainHistory('ambiguous-ancestry')
    return bases[0]


def stack_layers(first, base, head, ancestor):
    """Prove each lower merge joins the preceding layer to its actual branch tip."""
    layers = []
    upper = head
    while first != ancestor:
        if len(layers) >= MAX_STACK_DEPTH - 1:
            raise UncertainHistory('depth-limit')
        tree, parents = commit(first)
        if len(parents) != 2:
            raise UncertainHistory('invalid-chain')
        earlier, lower = parents
        # The immediate lower tip is supplied by the event. Deeper tips must be
        # the unique common ancestor of that merge and the branch above it.
        if (not layers and lower != base) or lower == upper or common_base(first, upper) != lower:
            raise UncertainHistory('invalid-chain')
        if tree != commit(lower)[0]:
            raise UncertainHistory('invalid-chain')
        layers.append((earlier, first))
        first, upper = earlier, lower
    if not layers or upper == ancestor or common_base(ancestor, upper) != ancestor:
        raise UncertainHistory('invalid-chain')
    return layers


def direct_layers(base, ancestor):
    """A direct parent can also be a lower PR tip. Bound its linear history."""
    layers = []
    while base != ancestor:
        if len(layers) >= MAX_STACK_DEPTH - 1:
            raise UncertainHistory('depth-limit')
        _, parents = commit(base)
        if len(parents) != 1:
            raise UncertainHistory('invalid-chain')
        layers.append((parents[0], base))
        base = parents[0]
    return layers


def compare_stack(base, tested, head):
    """Bound the scope of the exact PR checkout. Uncertainty requires all jobs."""
    if not all(map(valid_sha, (base, tested, head))):
        return Comparison(None, 'invalid-sha')
    try:
        if git('rev-parse', '--is-shallow-repository').strip() != b'false':
            raise UncertainHistory('shallow')
        trunk = git('show-ref', '--verify', '--hash', TRUNK).decode('ascii').strip()
        for sha in (trunk, base, head):
            commit(sha)
        tested_tree, parents = commit(tested)
        if len(parents) != 2 or parents[1] != head or parents[0] == head:
            raise UncertainHistory('invalid-parents')
        first = parents[0]
        ancestor = common_base(trunk, tested)
        comparisons = [(base, tested), (ancestor, tested)]
        if first == base:
            # A fast-forwardable synthetic merge cannot legitimately drop head inputs.
            if common_base(base, head) == base and tested_tree != commit(head)[0]:
                raise UncertainHistory('invalid-chain')
            comparisons.extend(direct_layers(base, ancestor))
            reason = 'ordinary'
        else:
            if tested_tree != commit(head)[0]:
                raise UncertainHistory('invalid-chain')
            comparisons.extend(stack_layers(first, base, head, ancestor))
            reason = 'stack'

        # Keep intermediate changes even if another layer reverted them.
        paths = set()
        for before, after in dict.fromkeys(comparisons):
            delta = changed(before, after)
            if delta is None:
                raise UncertainHistory('git-error')
            paths.update(delta)
        return Comparison(sorted(paths), reason, ancestor)
    except UncertainHistory as error:
        return Comparison(None, str(error))


def stack_paths(base, tested, head):
    return compare_stack(base, tested, head).paths


def guide(path):
    return path.endswith('.md') and (path.startswith(('docs/', 'implementation/docs/')) or
                                     path in ('README.md', 'README.es.md', 'implementation/TODO.md',
                                              'lab/README.md', 'lab/README.es.md'))


# Other Markdown includes campaign records and inputs consumed by lab tools.
EDITORIAL = {'README.md', 'README.es.md', 'lab/README.md', 'lab/README.es.md', 'implementation/TODO.md'}
for language in ('EN', 'ES'):
    for name in ('README.md', 'legitimate-delivery.md', 'consumer-quickstart.md', 'java-consumer-quickstart.md',
                 'getting-started.md', 'maintainers/cloud-execution-plan.md', 'maintainers/repository-map.md'):
        EDITORIAL.add(f'docs/{language}/{name}')
    for name in ('architecture.md', 'delivery-contracts.md'):
        EDITORIAL.add(f'implementation/docs/{language}/{name}')


def profile(paths):
    return 'docs' if paths and all(path in EDITORIAL for path in paths) else 'full'


ENVELOPE_JOBS = ('selection', 'producer', 'controller', 'admission')

# Shared CI covers updater contracts, manual Pages packaging and repository
# inventory. None of these files is consumed by an experimental deployment.
SHARED_CI_ONLY = {
    '.github/dependabot.yml',
    '.github/workflows/demo-pages.yml',
    'docs/EN/maintainers/repository-inventory.json',
    'implementation/tests/policies/test_dependabot.py',
    'implementation/tests/policies/test_dependabot_actions.py',
    'implementation/tests/policies/test_dependabot_maven.py',
    'implementation/tests/policies/test_dependabot_proposals.py',
}

# Only reviewed helpers have a narrow scope. An unfamiliar name falls through
# to full validation even if it shares a prefix or suffix with one of these.
ADMISSION_ONLY = {
    'implementation/scripts/check-inventory-consistency.mjs',
    'implementation/tests/scenarios/l01.sh',
    'implementation/tests/integration/experimental-envelope-admission.sh',
    'implementation/tests/integration/experimental-envelope-authentication.mjs',
    'implementation/tests/integration/experimental-envelope-evidence.mjs',
    'implementation/tests/integration/experimental-envelope-f13.mjs',
    'implementation/tests/integration/experimental-envelope-f13.sh',
    'implementation/tests/integration/experimental-envelope-matrix.py',
    'implementation/tests/integration/experimental-envelope-resilience.py',
    'implementation/tests/integration/experimental-envelope-retirement.py',
    'implementation/tests/integration/experimental-envelope-rotation.mjs',
    'implementation/tests/integration/experimental-envelope-rotation.py',
}


def envelope_jobs(paths, requested='auto'):
    """Select by tested inputs. Branch labels carry no validation semantics."""
    if requested == 'all' or (requested == 'auto' and paths is None):
        return list(ENVELOPE_JOBS)
    if requested != 'auto':
        if requested not in ENVELOPE_JOBS:
            raise ValueError('Unknown envelope validation profile')
        return [requested]
    # Apply the exception only to whole changes. Mixed inputs retain full fallback.
    inputs = {path for path in paths if not guide(path)}
    if inputs <= SHARED_CI_ONLY:
        return []
    selected = set()
    for path in inputs:
        # The producer's APK preflight imports the same contract as admission.
        if path in {'implementation/tests/integration/experimental-envelope-profile.py',
                    'implementation/tests/integration/experimental-envelope-observations.py'}:
            selected.update(('producer', 'admission'))
            continue
        if path in ADMISSION_ONLY:
            selected.add('admission')
            continue
        if path.startswith(('src/', 'bin/', 'templates/', 'implementation/services/', 'implementation/policies/',
                            'implementation/schemas/')) or path in {
                'implementation/tests/integration/experimental-controller-trial.sh',
                'implementation/scripts/lane-a-validation.py', 'implementation/scripts/codespaces-network.py'}:
            selected.add('admission')
        if path in {'.github/workflows/experimental-envelope.yml', 'implementation/scripts/ci-scope.py',
                    'implementation/scripts/install-security-tools.sh', 'implementation/versions.env',
                    'implementation/tools.lock.json', 'src/evidence-lifecycle.py',
                    'implementation/tests/integration/experimental-envelope-capacity.py'} or path.startswith(
                    ('implementation/tooling/', '.devcontainer/')):
            selected.update(ENVELOPE_JOBS)
        elif path in {'src/envelope-controller.py', 'implementation/tests/integration/experimental-controller-trial.sh'}:
            selected.add('controller')
        elif path in {'implementation/tests/integration/experimental-envelope-crypto.py',
                      'implementation/tests/integration/admission-selection-feasibility.py',
                      'implementation/tests/integration/kyverno-cel-capabilities.py',
                      'implementation/tests/integration/install-envelope-tester.sh', 'src/envelope-authorization.mjs',
                      'src/envelope-policy.mjs', 'src/envelope-publication.mjs', 'src/bundle-envelope.mjs',
                      'src/contracts.mjs', 'src/consumer.mjs', 'src/consumer-profiles.mjs',
                      'src/ci-verification-gate.mjs', 'src/github-attestation.mjs', 'src/verified-bundle-statement.mjs',
                      'src/download-bundle-inventory.mjs', 'src/validate-sbom-schema.mjs'} or path.startswith('implementation/schemas/'):
            selected.update(('selection', 'producer'))
        elif path.startswith('src/lib/') or path in {'src/run-delivery.sh', 'implementation/scripts/codespaces-network.py'}:
            selected.update(('producer', 'controller'))
        elif path.startswith(('src/', 'bin/', 'templates/', 'implementation/services/', 'implementation/policies/')) or path in {
                'implementation/tests/integration/experimental-envelope-delivery.sh',
                'implementation/scripts/lane-a-validation.py'}:
            selected.add('producer')
        else:
            # No known isolated scope. An unfamiliar input must not shrink a mixed diff.
            return list(ENVELOPE_JOBS)
    return [job for job in ENVELOPE_JOBS if job in selected]


def dependency_checks(paths, jobs):
    """Resolve everything a selected job deploys. Narrow only extra migration tests."""
    if 'admission' not in jobs:
        return ('apk', 'apk') if 'producer' in jobs else ('none', 'none')
    # Admission always deploys both consumers, even for an isolated change.
    inputs = {path for path in paths or () if not guide(path)}
    shared = {
        'implementation/tests/integration/experimental-envelope-observations.py',
        'implementation/tests/policies/test_experimental_envelope_observations.py',
        'implementation/tests/policies/test_experimental_envelope_matrix.py',
    }
    for kind, recipes, test in (
            ('apk', {'implementation/services/quotes-node/Dockerfile', 'templates/node-http/service/Dockerfile'},
             'implementation/tests/unit/consumer-template.test.mjs'),
            ('deb', {'templates/java-http/service/Dockerfile'}, 'implementation/tests/unit/java-consumer.test.mjs')):
        if inputs & recipes and inputs <= shared | recipes | {test}:
            return 'all', kind
    return 'all', 'all'


def check_links(root, paths):
    errors = []
    for name in paths or ():
        document = root / name
        if not guide(name) or not document.is_file():
            continue
        markdown = re.sub(r'^```.*?^```[^\n]*', '', document.read_text(), flags=re.M | re.S)
        for link in re.findall(r'\]\(([^\s()]+)\)', markdown):
            if re.match(r'[a-zA-Z][\w+.-]*:|^//', link):
                continue
            target, _, anchor = unquote(link).partition('#')
            path = document.parent / target if target else document
            if not path.exists():
                errors.append(f'{name}: missing {link}')
            elif anchor and path.suffix == '.md':
                content = path.read_text()
                explicit = set(re.findall(r'<a\s+(?:id|name)="([^"]+)"', content))
                headings = re.findall(r'^#{1,6}\s+(.+)$', content, re.M)
                slugs = [re.sub(r'[^\w -]', '', h.lower()).replace(' ', '-') for h in headings]
                if anchor not in explicit and anchor not in slugs:
                    errors.append(f'{name}: missing anchor {link}')
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('base')
    parser.add_argument('head')
    parser.add_argument('--check-links', action='store_true')
    parser.add_argument('--pr-head')
    parser.add_argument('--envelope', choices=('auto','all',*ENVELOPE_JOBS))
    parser.add_argument('--dependencies', action='store_true', help='include resolution and migration test scopes')
    args = parser.parse_args()
    comparison = None
    if args.pr_head is not None and args.envelope in (None, 'auto'):
        comparison = compare_stack(args.base, args.head, args.pr_head)
        paths = comparison.paths
    else:
        paths = changed(args.base, args.head)
    if args.envelope:
        selected = envelope_jobs(paths, args.envelope)
        print('lanes=' + json.dumps(selected, separators=(',', ':')))
        if args.dependencies:
            resolve, migrations = dependency_checks(paths, selected)
            print(f'resolve={resolve}')
            print(f'migrations={migrations}')
        if summary := os.environ.get('GITHUB_STEP_SUMMARY'):
            with open(summary, 'a', encoding='utf-8') as stream:
                mode = comparison.reason if comparison else 'direct' if args.envelope == 'auto' else 'manual'
                print(f'Experimental scope · {args.envelope} · {mode}', file=stream)
                if comparison:
                    for label, value in [('Base', args.base), ('Head', args.pr_head), ('Merge', args.head),
                                         ('Common ancestor', comparison.ancestor)]:
                        if value and valid_sha(value):
                            print(f'- {label} `{value}`', file=stream)
                for job in ENVELOPE_JOBS:
                    print(f"- {job} — {'selected' if job in selected else 'NOT_EXECUTED (outside selected inputs)'}", file=stream)
    elif args.check_links:
        root = Path(subprocess.check_output(['git', 'rev-parse', '--show-toplevel'], text=True).strip())
        # A missing baseline still requires link checks, including on a new branch.
        if paths is None:
            paths = git('ls-files', '--full-name', '-z', '--', ':/').decode(errors='surrogateescape').split('\0')
        errors = check_links(root, paths)
        if errors:
            raise SystemExit('\n'.join(errors))
    else:
        if summary := os.environ.get('GITHUB_STEP_SUMMARY'):
            reason = comparison.reason if comparison else 'direct' if paths is not None else 'unavailable baseline'
            fallback = ' · full validation and all tracked guides' if paths is None else ''
            with open(summary, 'a', encoding='utf-8') as stream:
                print(f'Shared comparison · {reason}{fallback}', file=stream)
        print(profile(paths))


if __name__ == '__main__':
    main()
