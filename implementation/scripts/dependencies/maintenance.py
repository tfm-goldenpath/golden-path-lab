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
from sources import NOBLE_ORIGINS, manifest, advisories, assess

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
        coverage = {}
        notices = advisories(ecosystem, groups, coverage=coverage) if simulate else {}
        if coverage:
            result['advisoryCoverage'] = coverage
            coverage['deb']['atOrBeforePin'] = {}
        for name, current in groups.items():
            observation = rows[name]
            finding = assess(name, current, observation, notices)
            if coverage:
                # Each USN has one validated fix per source. assess partitions
                # later fixes with dpkg. Keep prior counts out of proposal identity.
                prior = coverage['deb']['matches'][name] - len(finding['advisories']) - len(finding['pendingAdvisories'])
                coverage['deb']['atOrBeforePin'][name] = prior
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


def report_coverage(report):
    """Only locally defined labels and counters belong in an Actions annotation."""
    data = report.get('advisoryCoverage', {}).get('deb')
    if not data:
        return
    caps = data['limits']
    counts = ' '.join(f"{name}={data['matches'][name]:d}/{data['beyond100'][name]:d}"
                      for name in sorted(NOBLE_ORIGINS.intersection(data['matches'])))
    print(f"::notice title=Advisory coverage::ubuntu.com/security/notices.json noble public-source-USN "
          f"complete nontransactional total={data['total']:d} matches/beyond100 {counts} "
          f"pages={data['pages']:d}/{caps['pages']:d} requests={data['requests']:d}/{caps['requests']:d} "
          f"bytes={data['bytes']:d}/{caps['bytes']:d} largest={data['largestPageBytes']:d}/{caps['responseBytes']:d} "
          f"fixes={data['distinctFixes']:d}/{caps['distinctFixes']:d} ms={data['elapsedMs']:d}/{caps['seconds'] * 1000:d} "
          f"processPeakKiB={data['processPeakKiB']:d} addressSpaceBytes={data['addressSpaceBytes']:d}")


def main():
    if sys.argv[1:2] == ['plan-consumer']:
        from consumer_upgrade import command
        return command(ROOT, sys.argv[2:])
    parser = argparse.ArgumentParser(description=__doc__, epilog='Offline comparison: plan-consumer --help')
    parser.add_argument('mode', choices=['inventory', 'verify', 'simulate'])
    parser.add_argument('--family', choices=FAMILIES, default='all')
    parser.add_argument('--consumer', type=Path)
    args = parser.parse_args()
    if args.mode == 'inventory' and args.family != 'all':
        parser.error('inventory covers every declared family')
    report = {'mode': args.mode, 'platform': 'linux/amd64'}
    phase = 'inventory'
    try:
        inv = inventory(ROOT)
        if args.consumer:
            report['consumer'] = consumer_status(ROOT, args.consumer)
        if args.mode == 'inventory':
            report['inventory'] = inv
        else:
            phase = 'discovery'
            report.update(scan(inv, args.family, simulate=args.mode == 'simulate'))
        print(json.dumps(report, sort_keys=True))
        if os.environ.get('GITHUB_ACTIONS') == 'true':
            report_coverage(report)
        review = any(item.get('pendingAdvisories') or item.get('unattributedFixes')
                     or item.get('classification') == 'unclassified'
                     for item in report.get('families', {}).values())
        return int(review or report.get('consumer', {}).get('status') == 'stale')
    except (ValueError, KeyError, TypeError, AttributeError, OSError) as exc:
        # Keep remote responses, credentials and paths out of CI notices.
        reason = str(exc) if type(exc) is ValueError else ''
        if not re.fullmatch(r'[A-Za-z0-9 .:-]{1,100}', reason):
            reason = 'invalid or inaccessible input'
        if os.environ.get('GITHUB_ACTIONS') == 'true':
            print(f'::error title=Dependency verification::{args.family} {phase} {reason}')
        print(json.dumps(dict(status='incomplete', phase=phase, reason=reason)), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
