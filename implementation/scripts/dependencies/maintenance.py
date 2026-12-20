"""Read the pinned Linux AMD64 inventory, verify availability or simulate changes."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys

from inventory import APK, DEB, inventory, consumer_status
from packages import discover
from sources import manifest, advisories, assess

ROOT = Path(__file__).resolve().parents[3]
FAMILIES = ('all', 'apk', 'deb', *APK, *DEB)


def scan(inv, family, *, simulate):
    """Refuse partial source data. Keep selection independent of the PR branch name."""
    selected = {k:v for k,v in inv['families'].items() if family in ('all', k, v['ecosystem'])}
    if not selected:
        raise ValueError('unknown package family')
    result = {'images': {}, 'families': {}}
    for ecosystem, roles in [('apk', ['node']), ('deb', ['builder', 'runtime'])]:
        groups = {k:v for k,v in selected.items() if v['ecosystem'] == ecosystem}
        if not groups:
            continue
        for role in roles:
            result['images'][role] = manifest(inv['images'][role])
        date = None
        if simulate and ecosystem == 'deb':
            date = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
            if any(group['snapshot'] > date for group in groups.values()):
                raise ValueError('future Ubuntu snapshot')
        rows = discover(dict(inv, families=groups), ecosystem, snapshot=date)
        if rows.keys() != groups.keys():
            raise ValueError('incomplete package discovery')
        notices = advisories(ecosystem, groups) if simulate else {}
        for name, current in groups.items():
            observation = rows[name]
            finding = assess(name, current, observation, notices)
            if date:
                # This is the authenticated query cutoff, distinct from the pin
                # retained when the fresh index still has identical payloads.
                finding['checkedSnapshot'] = date
            if not simulate and not observation['available']:
                raise ValueError(f'{name}: withdrawn pin')
            candidate = {k: v for k, v in observation.items() if k != 'available'}
            candidate['ecosystem'] = ecosystem
            result['families'][name] = dict(current=current, candidate=candidate, **finding) if simulate else {
                'available': True, 'version': current['version']}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['inventory', 'verify', 'simulate'])
    parser.add_argument('--family', choices=FAMILIES, default='all')
    parser.add_argument('--consumer', type=Path)
    args = parser.parse_args()
    if args.mode == 'inventory' and args.family != 'all':
        parser.error('inventory covers every declared family')
    report = {'mode': args.mode, 'platform': 'linux/amd64'}
    try:
        inv = inventory(ROOT)
        if args.consumer:
            report['consumer'] = consumer_status(ROOT, args.consumer)
        if args.mode == 'inventory':
            report['inventory'] = inv
        else:
            report.update(scan(inv, args.family, simulate=args.mode == 'simulate'))
        print(json.dumps(report, sort_keys=True))
        review = any(item.get('pendingAdvisories') or item.get('unattributedFixes')
                     or item.get('classification') == 'unclassified'
                     for item in report.get('families', {}).values())
        return int(review or report.get('consumer', {}).get('status') == 'stale')
    except (ValueError, KeyError, TypeError, AttributeError, OSError) as exc:
        # Keep remote responses, credentials and paths out of CI notices.
        reason = str(exc) if type(exc) is ValueError else 'invalid or inaccessible input'
        if os.environ.get('GITHUB_ACTIONS') == 'true':
            # Only bounded, single-line categories from the adapters are public.
            safe = reason if re.fullmatch(r'[A-Za-z0-9 .:-]{1,100}', reason) else 'invalid or inaccessible input'
            print(f'::error title=Dependency verification::{args.family} {safe}')
        print(json.dumps({'status': 'incomplete', 'reason': reason[:160]}), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
