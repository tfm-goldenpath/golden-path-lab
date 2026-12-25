"""Detect updates, show a review plan and simulate publication without a GitHub writer."""
import argparse
from difflib import unified_diff
import json
import os
import re
import sys

from inventory import read_source
from maintenance import ROOT, FAMILIES, inventory, report_coverage, scan
from proposal import REPOSITORY, Simulation, plan_many
from sources import get
from updates import render_many


def open_pulls():
    """Bound anonymous reads. An incomplete listing cannot establish absence."""
    def unique(pairs):
        record = dict(pairs)
        if len(record) != len(pairs):
            raise ValueError('duplicate field in pull request listing')
        return record

    def reject_constant(_):
        raise ValueError('invalid open pull request JSON')

    pulls = []
    seen = set()
    for page in range(1, 11):
        raw = get(f'https://api.github.com/repos/{REPOSITORY}/pulls?state=open&per_page=100&page={page}')
        try:
            data = json.loads(raw, object_pairs_hook=unique, parse_constant=reject_constant)
        except (UnicodeError, json.JSONDecodeError, RecursionError):
            raise ValueError('invalid open pull request JSON') from None
        if not isinstance(data, list) or len(data) > 100:
            raise ValueError('invalid open pull requests')
        for pull in data:
            number = pull.get('number') if isinstance(pull, dict) else None
            if type(number) is not int or number < 1 or number in seen:
                raise ValueError('invalid or duplicate pull request number')
            seen.add(number)
            pulls.append(pull)
        if len(data) < 100:
            return pulls
    raise ValueError('incomplete open pull requests')


def preview(report, *, diff=False):
    """Treat overlapping files as one transaction, including across ecosystems."""
    results, changes = {}, {}
    for family, observation in sorted(report['families'].items()):
        kind = observation['classification']
        if observation.get('unattributedFixes'):
            results[family] = dict(action='unclassified', **observation)
        elif kind in ('current', 'pending', 'unclassified'):
            results[family] = dict(action=kind, **observation)
        else:
            changes[family] = (observation['current'], observation['candidate'], observation)
    if not changes:
        return results
    if any(v['action'] == 'unclassified' for v in results.values()):
        for family in changes:
            results[family] = dict(action='blocked', reason='unclassified-peer', **changes[family][2])
        return results
    files = render_many(ROOT, {name: data[1] for name, data in changes.items()})
    proposal = plan_many(changes, files, open_pulls())
    results[proposal['family']] = proposal
    if proposal['action'] == 'blocked':
        return results
    # A single synthetic registry exercises publication and a repeated scan
    # of the whole transaction. It has no token, filesystem or GitHub writer.
    simulation = Simulation()
    first = simulation.publish_many(proposal, changes, files, authorized=True)
    again = simulation.preview_many(changes, files)
    if first['action'] != 'create' or again['action'] != 'unchanged' or first['number'] != again['number']:
        raise ValueError('inconsistent simulation')
    proposal['repeat'] = 'unchanged'
    if diff:
        proposal['patch'] = ''.join(
            line for path, content in files.items()
            for line in unified_diff(read_source(ROOT, path).decode().splitlines(True),
                                     content.splitlines(True), 'a/' + path, 'b/' + path))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--family', choices=FAMILIES, default='all')
    parser.add_argument('--diff', action='store_true', help='include the simulated patch in JSON')
    args = parser.parse_args()
    actions = os.environ.get('GITHUB_ACTIONS') == 'true'
    phase = 'discovery'
    try:
        inv = inventory(ROOT)
        # A family filter cannot hide another withdrawn pin in the same recipe.
        scope = inv['families'].get(args.family, {}).get('ecosystem', args.family)
        report = scan(inv, scope, simulate=True)
        phase = 'proposal'
        results = preview(report, diff=args.diff)
        print(json.dumps(dict(mode='simulation', **report, proposals=results), sort_keys=True))
        if actions:
            report_coverage(report)
            for name, result in results.items():
                print(f"::notice title=Simulation::{name} {result['action']}")
            for name, entry in report['families'].items():
                # Emit only validated, bounded fields. The JSON retains the full list.
                cutoff = f" checkedSnapshot={entry['checkedSnapshot']}" if 'checkedSnapshot' in entry else ''
                print(f"::notice title=Signed package::{name} signed={entry['candidate']['version']}{cutoff}")
                pending = entry.get('pendingAdvisories', [])
                if pending:
                    first = pending[0]
                    label = f"{first.get('id', 'unattributed')} {first['fixedVersion']}"
                    if not re.fullmatch(r'[A-Za-z0-9 .:+~-]{1,160}', label):
                        label = 'see JSON'
                    print(f"::warning title=Pending package::{name} awaiting signed packages "
                          f"({len(pending)} notices, first {label})")
        return int(any(r['action'] in ('blocked', 'unclassified', 'pending') for r in results.values())
                   or any(r.get('pendingAdvisories') or r.get('unattributedFixes')
                          for r in report['families'].values()))
    except (ValueError, KeyError, TypeError, AttributeError, OSError) as exc:
        reason = str(exc) if type(exc) is ValueError else ''
        if not re.fullmatch(r'[A-Za-z0-9 .:-]{1,100}', reason):
            reason = 'invalid or inaccessible input'
        if actions:
            print(f'::error title=Simulation::{args.family} {phase} {reason}')
        print(json.dumps(dict(status='incomplete', phase=phase, reason=reason)), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
