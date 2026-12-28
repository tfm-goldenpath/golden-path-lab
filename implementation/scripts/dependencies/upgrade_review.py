"""Produce a complete bounded unified diff or no patch. No Git or filesystem access."""
import difflib
import json
import re

from upgrade_git import File

# No arbitrary paths, terminal escapes, workflow commands or credential assignments.
UNSAFE = re.compile(rb'[^\t\n -~]|##\[|##vso\[|(?<![\w-])::[a-z][\w-]*(?: |::)|https?://[^/\s]+@|'
                    rb'-----BEGIN |(?:token|secret|password|credential|api[_-]?key)\s*[:=]|'
                    rb'\b(?:gh[pousr]_|github_pat_|AKIA)[a-z0-9_]+', re.I)
MAX_PATCH = 64 * 1024


def pinned(file, old, target):
    # Unique keys and the exact shape were validated on these same bytes.
    # A textual match must update that field alone, even with arbitrary ordering.
    original = json.loads(file.data)
    original['engine']['commit'] = target
    data, count = re.subn(rb'("commit"\s*:\s*")'+old.encode()+rb'"',
                          lambda match: match[1]+target.encode()+b'"', file.data)
    if count != 1 or json.loads(data) != original:
        raise ValueError
    return File(file.mode, data)


def lines(data):
    if UNSAFE.search(data):
        raise ValueError
    result = data.decode('ascii').splitlines(keepends=True)
    if len(result) > 1024 or any(len(line) > 4096 for line in result):
        raise ValueError
    return result


def unified(path, old, new, config=None):
    before, after = lines(old.data), lines(new.data)
    parts = [f'diff --git a/{path} b/{path}\n']
    if old.mode != new.mode:
        parts.append(f'old mode {old.mode}\nnew mode {new.mode}\n')
    parts.append(f'index {old.entry()[1]}..{new.entry()[1]}\n')
    for line in difflib.unified_diff(before, after, 'a/'+path, 'b/'+path, n=1 if config else 3):
        if config and line.startswith((' ', '+', '-')):
            # One context line on either side keeps the patch usable with git
            # apply. Stop if that also exposes a private or escaped JSON string.
            public = {'commit', 'engine', 'repository', 'schema', 'service', config['schema'],
                      config['engine']['repository'], config['engine']['commit'], config['target']}
            if '\\' in line or set(re.findall(r'"([^"]*)"', line)) - public:
                raise ValueError
        parts.append(line if line.endswith('\n') else line+'\n\\ No newline at end of file\n')
    return ''.join(parts)


def propose(report, current, target):
    """Emit only reviewed template-to-template changes and a surgical pin edit."""
    if report['status'] == 'incomplete':
        return ''
    blocked = {name:state for name,state in report['files'].items() if state in ('local','conflict')}
    changes, chunks = {}, []
    if report['status'] == 'plan':
        for name, state in report['files'].items():
            if state != 'update':
                continue
            old = current[name]
            try:
                if name == 'golden-path.json':
                    new = pinned(old, report['base'], report['target'])
                    context = dict(json.loads(old.data), target=report['target'])
                else:
                    new, context = target[name], None
                chunk = unified(name, old, new, context)
                if sum(map(len, chunks)) + len(chunk) > MAX_PATCH:
                    raise ValueError
                chunks.append(chunk)
                changes[name] = dict(before=old.entry(), after=new.entry())
            except ValueError:
                blocked[name] = 'manual-diff'
    if blocked:
        report.update(status='review', blocked=blocked)
        return ''
    report.update(changes=changes, patchAvailable=bool(chunks))
    return ''.join(chunks)


def guidance(report):
    reason = report.get('reason')
    if reason in ('base-history', 'base-commit', 'indirect-history'):
        return 'Check the prior pin and obtain full ancestor history outside this tool. Stop on divergence or downgrade.'
    if reason in ('partial-clone', 'split-index', 'repository-config'):
        return 'Use a separate full clone with a regular local index and no config includes.'
    if reason == 'git-version':
        return 'Use system Git 2.39 or newer on Linux.'
    if reason == 'engine-origin':
        return ('Use a separate reviewed clone from https://github.com/tfm-goldenpath/golden-path-lab '
                'without a .git suffix. Leave existing remotes unchanged.')
    if reason in ('dirty-index', 'dirty-worktree', 'changed-input'):
        return 'Reconcile the index and working files with the reviewed commits before planning again.'
    return {
        'incomplete':'Stop. Check the arguments, repository roots, history, origins and named inputs.',
        'review':'Stop. Reconcile blocked paths manually against both reviewed templates. No partial patch.',
        'plan':'Review --diff at these exact commits. Keep the pin and pending files in one commit, then check.',
        'current':'No managed edits. Run inventory and the full consumer check before delivery.'
    }[report['status']]


def summary(report):
    rows = [f"Managed files: {report['status']}"]
    for field in ('profile', 'base', 'consumer', 'target', 'origin', 'reason'):
        if field in report:
            rows.append(f'{field:>10}  {report[field]}')
    for path, state in report['files'].items():
        rows.append(f'{state:>10}  {path}')
    for path, why in report.get('blocked', {}).items():
        if why == 'manual-diff':
            rows.append(f'  Cannot safely render {path}')
    if 'workflow' in report:
        workflow = report['workflow']
        rows.append(f"Workflow ({workflow['action']}): {workflow['path']} - {workflow['comparison']}")
    rows.extend([report['next'], 'Local URL comparison only. No service validation or delivery authorization.'])
    return '\n'.join(rows)
