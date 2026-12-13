"""Classify an exact Git change and check local Markdown links in changed guides."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
from urllib.parse import unquote

SHA = re.compile(r'[a-f0-9]{40}')


def changed(base, head):
    if any(not SHA.fullmatch(s) or s == '0' * 40 for s in (base, head)):
        return None
    diff = subprocess.run(['git', 'diff', '--name-only', '--no-renames', '-z', base, head, '--'],
                          capture_output=True)
    if diff.returncode:
        return None
    return [p.decode(errors='surrogateescape') for p in diff.stdout.split(b'\0') if p]


def stack_paths(base, tested, head):
    """Cover both the event diff and all inherited changes in this tested merge."""
    if any(not SHA.fullmatch(s) or s == '0' * 40 for s in (base, tested, head)):
        return None
    def git(*args):
        result = subprocess.run(['git', *args], text=True, capture_output=True)
        return result.stdout.strip() if result.returncode == 0 else None
    if git('show', '-s', '--format=%P', tested) != base + ' ' + head:
        return None
    ancestor = git('merge-base', 'refs/remotes/origin/main', tested)
    if not ancestor:
        return None
    immediate, cumulative = changed(base, tested), changed(ancestor, tested)
    if immediate is None or cumulative is None:
        return None
    return sorted(set(immediate) | set(cumulative))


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


def envelope_jobs(paths, requested='auto'):
    """Select by tested inputs. Branch labels carry no validation semantics."""
    if requested == 'all' or (requested == 'auto' and paths is None):
        return list(ENVELOPE_JOBS)
    if requested != 'auto':
        if requested not in ENVELOPE_JOBS:
            raise ValueError('Unknown envelope validation profile')
        return [requested]
    selected = set()
    for path in paths:
        if guide(path):
            continue
        if path == 'implementation/scripts/check-inventory-consistency.mjs':
            selected.add('admission')
            continue
        if path.startswith(('src/', 'bin/', 'templates/', 'implementation/services/', 'implementation/policies/',
                            'implementation/schemas/')) or path in {
                'implementation/tests/scenarios/l01.sh',
                'implementation/tests/integration/experimental-controller-trial.sh',
                'implementation/scripts/lane-a-validation.py', 'implementation/scripts/codespaces-network.py'}:
            selected.add('admission')
        if (path.startswith('implementation/tests/integration/experimental-envelope-')
                and not path.endswith(('-crypto.py', '-delivery.sh'))):
            selected.add('admission')
        if path in {'.github/workflows/experimental-envelope.yml', 'implementation/scripts/ci-scope.py',
                    'implementation/scripts/install-security-tools.sh', 'implementation/versions.env',
                    'implementation/tools.lock.json', 'src/evidence-lifecycle.py'} or path.startswith(
                    ('implementation/tooling/', '.devcontainer/', 'implementation/tests/integration/experimental-envelope-capacity.')):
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
        elif not (path.startswith('implementation/tests/integration/experimental-envelope-')
                  or path == 'implementation/tests/scenarios/l01.sh'):
            # No known isolated scope. An unfamiliar input must not shrink a mixed diff.
            return list(ENVELOPE_JOBS)
    return [job for job in ENVELOPE_JOBS if job in selected]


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
    parser.add_argument('--pr-head', default='')
    parser.add_argument('--envelope', choices=('auto','all',*ENVELOPE_JOBS))
    args = parser.parse_args()
    paths = (stack_paths(args.base, args.head, args.pr_head) if args.pr_head
             else changed(args.base, args.head))
    if args.envelope:
        selected = envelope_jobs(paths, args.envelope)
        print('lanes=' + json.dumps(selected, separators=(',', ':')))
        if summary := os.environ.get('GITHUB_STEP_SUMMARY'):
            with open(summary, 'a', encoding='utf-8') as stream:
                for job in ENVELOPE_JOBS:
                    print(f"- {job} — {'selected' if job in selected else 'NOT_EXECUTED (outside selected inputs)'}", file=stream)
    elif args.check_links:
        root = Path(subprocess.check_output(['git', 'rev-parse', '--show-toplevel'], text=True).strip())
        # An unavailable baseline selects full CI and the canonical documentation suite.
        errors = check_links(root, paths)
        if errors:
            raise SystemExit('\n'.join(errors))
    else:
        print(profile(paths))


if __name__ == '__main__':
    main()
