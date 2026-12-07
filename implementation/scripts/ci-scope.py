"""Classify an exact Git change and check local Markdown links in changed guides."""
import argparse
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
    args = parser.parse_args()
    paths = changed(args.base, args.head)
    if args.check_links:
        root = Path(subprocess.check_output(['git', 'rev-parse', '--show-toplevel'], text=True).strip())
        # An unavailable baseline selects full CI and the canonical documentation suite.
        errors = check_links(root, paths)
        if errors:
            raise SystemExit('\n'.join(errors))
    else:
        print(profile(paths))


if __name__ == '__main__':
    main()
