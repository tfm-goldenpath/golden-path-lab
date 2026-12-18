"""Detect updates, show a review plan and simulate publication without a GitHub writer."""
import argparse
from difflib import unified_diff
import json
import os
import re
import sys

from inventory import read_source
from maintenance import ROOT, FAMILIES, inventory, scan
from proposal import REPOSITORY, Simulation, plan
from sources import get
from updates import render


def open_pulls():
    """Bound anonymous reads. An incomplete listing cannot establish absence."""
    pulls = []
    for page in range(1, 11):
        data = json.loads(get(f'https://api.github.com/repos/{REPOSITORY}/pulls?state=open&per_page=100&page={page}'))
        if not isinstance(data, list) or len(data) > 100:
            raise ValueError('invalid open pull requests')
        pulls.extend(data)
        if len(data) < 100:
            return pulls
    raise ValueError('incomplete open pull requests')


def preview(report, *, diff=False):
    existing = None
    results = {}
    for family, observation in report['families'].items():
        kind = observation['classification']
        if kind in ('current', 'unclassified'):
            results[family] = dict(action=kind, **observation)
            continue
        candidate = observation['candidate']
        files = render(ROOT, family, candidate)
        args = family, observation['current'], candidate, files, observation
        if existing is None:
            existing = open_pulls()
        proposal = plan(*args, existing)
        results[family] = proposal
        if proposal['action'] == 'blocked':
            continue
        # The synthetic registry has no access to tokens, Git, files or the network.
        simulation = Simulation()
        first = simulation.publish(proposal, *args, authorized=True)
        if first['action'] != 'create' or simulation.preview(*args)['action'] != 'unchanged':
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
        report = scan(inventory(ROOT), args.family, simulate=True)
        phase = 'proposal'
        results = preview(report, diff=args.diff)
        print(json.dumps(dict(mode='simulation', images=report['images'], proposals=results), sort_keys=True))
        if actions:
            for name, result in results.items():
                print(f"::notice title=Simulation::{name} {result['action']}")
        return int(any(r['action'] in ('blocked', 'unclassified') for r in results.values()))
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
