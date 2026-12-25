"""Exercise the path from signed observations to a simulated, reviewable change."""
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts' / 'dependencies'))
import automation as auto
from maintenance import ROOT, inventory
from proposal import APK_SOURCE
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_dependency_fixtures import SNAPSHOT_FORMAT, advance, next_ubuntu_snapshot, noble_reads, response
sys.path.pop(0)


def observations():
    current = inventory(ROOT)['families']['busybox']
    candidate = advance(current)
    return dict(families={'busybox': dict(current=current, candidate=candidate, source=APK_SOURCE,
                                          classification='withdrawn', advisories=[])})


class Automation(unittest.TestCase):
    def test_incomplete_vendor_scan_never_builds_a_partial_proposal(self):
        import maintenance
        import sources

        def signed(inv, ecosystem, *, snapshot):
            rows = {name: dict(pin, available=True) for name, pin in inv['families'].items()}
            if ecosystem == 'apk':
                pin = rows['busybox']
                pin.update(advance(pin), available=False)
            return rows

        cutoff = next_ubuntu_snapshot(inventory(ROOT)['families'])
        alpine = dict(distroversion='v3.23', reponame='main', packages=[
            dict(pkg=dict(name=name, secfixes={})) for name in ('openssl', 'busybox')])
        truncated = dict(offset=0, limit=20, total_results=101, notices=[
            dict(id='USN-101-1', release_packages={'noble': [dict(name='curl', is_source=True, version='1')]})])
        for family, pages, reason in (
                ('busybox', [dict(alpine, packages=alpine['packages'][:1])], 'incomplete Alpine package coverage'),
                ('all', [alpine, truncated], 'incomplete Ubuntu notices page')):
            pages[-1]['private'] = '/private/path?token=SECRET'
            with self.subTest(family=family), patch.object(maintenance, 'manifest', return_value='ok'), \
                    patch.object(maintenance, 'datetime') as dt, \
                    patch.object(maintenance, 'discover', side_effect=signed), \
                    patch.object(sources, 'get', side_effect=[json.dumps(p).encode() for p in pages]) as get, \
                    patch.object(auto, 'open_pulls', return_value=[]) as listing, \
                    patch.object(auto, 'preview', wraps=auto.preview) as preview, \
                    patch.dict(os.environ, GITHUB_ACTIONS='true'), \
                    patch.object(sys, 'argv', ['automation.py', '--family', family, '--diff']), \
                    patch('sys.stdout', new_callable=io.StringIO) as out, patch('sys.stderr', new_callable=io.StringIO) as err:
                dt.now.return_value = datetime.strptime(cutoff, SNAPSHOT_FORMAT).replace(tzinfo=timezone.utc)
                self.assertEqual(auto.main(), 2)
                self.assertEqual(get.call_count, len(pages))
                self.assertEqual(json.loads(err.getvalue()), dict(status='incomplete', phase='discovery', reason=reason))
                self.assertEqual(out.getvalue(), f'::error title=Simulation::{family} discovery {reason}\n')
                preview.assert_not_called()
                listing.assert_not_called()

    def test_cli_applies_independent_and_coordinated_patches_from_complete_feeds(self):
        original = inventory(ROOT)
        for selected in (('apt',), ('glibc',), ('apt', 'glibc'), tuple(original['families'])):
            with self.subTest(selected=selected):
                self._check_patch(original['families'], selected)
                self.assertEqual(inventory(ROOT), original)

    def test_late_history_failure_discards_even_a_complete_alpine_change(self):
        import maintenance
        import sources

        def signed(inv, ecosystem, *, snapshot):
            return {k: dict(advance(pin) if k == 'busybox' else pin, available=True)
                    for k, pin in inv['families'].items()}

        pins = inventory(ROOT)['families']
        cutoff = next_ubuntu_snapshot(pins)
        alpine = dict(distroversion='v3.23', reponame='main', packages=[
            dict(pkg=dict(name=k, secfixes={})) for k in ('busybox', 'openssl')])
        older = dict(id='USN-9998-1', release_packages={'noble': [
            dict(name=k, is_source=True, version=pins[k]['version']) for k in ('apt', 'glibc', 'shadow')]})
        pages = [json.dumps(alpine).encode(), *noble_reads(older)]
        for error in (b'{"token":"PRIVATE",', ValueError('metadata HTTP 429')):
            with self.subTest(error=error), patch.object(maintenance, 'manifest', return_value='ok'), \
                    patch.object(maintenance, 'datetime') as dt, patch.object(maintenance, 'discover', side_effect=signed), \
                    patch.object(sources, 'get', side_effect=[*pages[:-1], error]) as get, \
                    patch.object(auto, 'open_pulls') as listing, patch.object(auto, 'preview') as preview, \
                    patch.dict(os.environ, GITHUB_ACTIONS='true'), \
                    patch.object(sys, 'argv', ['automation.py', '--family', 'all', '--diff']), \
                    patch('sys.stdout', new_callable=io.StringIO) as out, patch('sys.stderr', new_callable=io.StringIO) as err:
                dt.now.return_value = datetime.strptime(cutoff, SNAPSHOT_FORMAT).replace(tzinfo=timezone.utc)
                self.assertEqual(auto.main(), 2)
                self.assertEqual(get.call_count, len(pages))
                self.assertEqual(json.loads(err.getvalue())['status'], 'incomplete')
                self.assertRegex(out.getvalue(), r'^::error title=Simulation::all discovery (invalid advisory JSON|metadata HTTP 429)\n$')
                self.assertNotIn('PRIVATE', err.getvalue())
                preview.assert_not_called()
                listing.assert_not_called()

    def _check_patch(self, pins, selected):
        import tempfile
        import maintenance
        import sources
        from inventory import APK, DEB, SOURCES

        cutoff = next_ubuntu_snapshot(pins)
        targets = {name: advance(pins[name], cutoff, steps=2) for name in selected}
        intermediate = {name: advance(pins[name], cutoff)['version'] for name in selected}

        def discover(inv, ecosystem, *, snapshot):
            self.assertEqual(snapshot, cutoff if ecosystem == 'deb' else None)
            rows = {}
            for name, pin in inv['families'].items():
                row = dict(targets.get(name, pin), available=name not in selected or ecosystem == 'deb')
                del row['ecosystem']
                rows[name] = row
            return rows

        alpine = dict(distroversion='v3.23', reponame='main', packages=[])
        for name in APK:
            fixes = {intermediate[name]: ['CVE-2026-12345']} if name in selected else {}
            alpine['packages'].append(dict(pkg=dict(name=name, secfixes=fixes)))
        items = [dict(name=name, is_source=True, version=intermediate.get(name, pins[name]['version']))
                 for name in DEB]
        notices = [dict(id='USN-9998-1', release_packages={'noble': items})]
        if 'shadow' in selected:
            later = advance(pins['shadow'], cutoff, steps=3)['version']
            notices.insert(0, dict(id='USN-9999-1', release_packages={'noble': [
                dict(name='shadow', is_source=True, version=later)]}))
        feeds = [json.dumps(alpine).encode(), *noble_reads(*notices)]
        with patch.object(maintenance, 'manifest', return_value='ok'), patch.object(maintenance, 'datetime') as dt, \
                patch.object(maintenance, 'discover', side_effect=discover), \
                patch.object(sources, 'get', side_effect=feeds) as vendor, \
                patch.object(auto, 'get', return_value=b'[]') as listing, \
                patch.dict(os.environ, GITHUB_ACTIONS='true'), \
                patch.object(sys, 'argv', ['automation.py', '--diff']), \
                patch('sys.stdout', new_callable=io.StringIO) as stream:
            dt.now.return_value = datetime.strptime(cutoff, SNAPSHOT_FORMAT).replace(tzinfo=timezone.utc)
            self.assertEqual(auto.main(), int('shadow' in selected))
        self.assertEqual(vendor.call_count, len(feeds))
        listing.assert_called_once()
        data = json.loads(stream.getvalue().splitlines()[0])
        coverage = data['advisoryCoverage']['deb']
        self.assertEqual(coverage['status'], 'complete')
        self.assertFalse(coverage['transactional'])
        self.assertEqual((coverage['pages'], coverage['requests']), (6, 7))
        self.assertEqual(coverage['bytes'], sum(map(len, feeds[1:])))
        self.assertEqual(coverage['largestPageBytes'], max(map(len, feeds[1:])))
        self.assertGreater(coverage['processPeakKiB'], 0)
        self.assertLessEqual(coverage['addressSpaceBytes'], 512 * 1024**2)
        self.assertEqual(coverage['total'], 100 + len(notices))
        expected = dict(apt=1, glibc=1, shadow=len(notices))
        self.assertEqual(coverage['matches'], expected)
        self.assertEqual(coverage['beyond100'], expected)
        self.assertEqual(coverage['atOrBeforePin'], {name: int(name not in selected) for name in DEB})
        self.assertFalse('UNTRUSTED_NOTICE_TEXT' in stream.getvalue())
        summary, = [l for l in stream.getvalue().splitlines() if l.startswith('::notice title=Advisory coverage::')]
        self.assertIn('ubuntu.com/security/notices.json noble public-source-USN complete', summary)
        self.assertIn('apt=1/1 glibc=1/1', summary)
        self.assertIn(f"requests=7/{coverage['limits']['requests']}", summary)
        self.assertLess(len(summary), 450)
        proposal, = [p for p in data['proposals'].values() if p['action'] == 'create']
        self.assertEqual(proposal['families'], sorted(selected))
        self.assertEqual(proposal['repeat'], 'unchanged')
        # A slower scan or a larger unrelated feed cannot change a reviewed patch.
        coverage.update(bytes=coverage['bytes'] + 10, elapsedMs=coverage['elapsedMs'] + 1)
        with patch.object(auto, 'get', return_value=b'[]'):
            self.assertEqual(auto.preview(data, diff=True)[proposal['family']], proposal)
        if 'shadow' in selected:
            self.assertIn('USN-9999-1', proposal['body'])
            self.assertEqual(data['families']['shadow']['pendingAdvisories'][0]['fixedVersion'], later)
        with tempfile.TemporaryDirectory() as work:
            root = Path(work).resolve()
            for path in set(SOURCES).union(proposal['paths']):
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                (root / path).write_bytes((ROOT / path).read_bytes())
            subprocess.run(['git', 'apply', '-'], cwd=root, input=proposal['patch'], text=True, check=True,
                           env={k: v for k, v in os.environ.items() if not k.startswith('GIT_')})
            projected = inventory(root)['families']
            self.assertEqual(projected, pins | targets)
            for name in selected:
                entry = data['families'][name]
                self.assertEqual(entry['advisories'][0]['fixedVersion'], intermediate[name])
                self.assertEqual(projected[name], entry['candidate'])
                if name in DEB:
                    self.assertEqual(entry['checkedSnapshot'], cutoff)
                    self.assertEqual(entry['source'], f'https://snapshot.ubuntu.com/ubuntu/{cutoff}/')
                    self.assertEqual(projected[name]['snapshot'], cutoff)

    def test_action_distinguishes_the_signed_pin_from_the_later_notice(self):
        pins = inventory(ROOT)['families']
        shadow = pins['shadow']
        cutoff = next_ubuntu_snapshot(pins)
        pending = dict(id='USN-9999-1', fixedVersion=advance(shadow, cutoff)['version'])
        entry = dict(candidate=shadow, current=shadow, classification='pending',
                     pendingAdvisories=[pending], checkedSnapshot=cutoff)
        with patch.object(auto, 'scan', return_value=dict(families={'shadow': entry})) as scan, \
                patch.object(auto, 'get') as get, patch.dict(os.environ, GITHUB_ACTIONS='true'), \
                patch.object(sys, 'argv', ['automation.py', '--family', 'shadow']), \
                patch('sys.stdout', new_callable=io.StringIO) as stream:
            self.assertEqual(auto.main(), 1)
        get.assert_not_called()
        self.assertEqual(scan.call_args.args[1], 'deb')
        annotations = stream.getvalue().splitlines()[1:]
        self.assertTrue(any(f"signed={shadow['version']} checkedSnapshot={cutoff}" in a
                            for a in annotations))
        self.assertTrue(any(a.startswith('::warning') and 'USN-9999-1' in a
                            and pending['fixedVersion'] in a for a in annotations))

    @patch.object(auto, 'get', return_value=b'[]')
    def test_simultaneous_withdrawals_have_one_compatible_patch(self, get):
        report = observations()
        current = inventory(ROOT)['families']['openssl']
        target = advance(current)
        report['families']['openssl'] = dict(current=current, candidate=target,
                                             source=APK_SOURCE, classification='withdrawn', advisories=[])
        results = auto.preview(report, diff=True)
        self.assertEqual(len([v for v in results.values() if v['action'] == 'create']), 1)
        plan = results['coordinated']
        self.assertEqual(plan['families'], ['busybox', 'openssl'])
        self.assertEqual(plan['repeat'], 'unchanged')
        self.assertEqual(plan['patch'].count('--- a/'), 6)
        for family in plan['families']:
            new = report['families'][family]['candidate']
            for package in new['packages']:
                self.assertIn(package + '=' + new['version'], plan['patch'])
        report['families'] = dict(reversed(list(report['families'].items())))
        self.assertEqual(results, auto.preview(report, diff=True))
        get.return_value = b'[{"number":1,"head":{"ref":"automation/dependencies/busybox"}}]'
        self.assertEqual(auto.preview(report)['coordinated']['action'], 'blocked')
        get.reset_mock()
        report['families']['openssl']['classification'] = 'unclassified'
        self.assertEqual(auto.preview(report)['busybox']['action'], 'blocked')
        get.assert_not_called()

    def test_pending_notice_is_visible_and_never_opens_a_pr(self):
        report = observations()
        item = report['families']['busybox']
        item.update(candidate=item['current'], classification='pending', pendingAdvisories=[
            dict(id='CVE-2026-12345', url='https://security.alpinelinux.org/vuln/CVE-2026-12345',
                 fixedVersion='1.38.0-r0')])
        with patch.object(auto, 'get') as get:
            result = auto.preview(report)['busybox']
        self.assertEqual(result['action'], 'pending')
        self.assertEqual(result['pendingAdvisories'], item['pendingAdvisories'])
        self.assertNotIn('patch', result)
        get.assert_not_called()

    def test_automation_uses_one_scan_for_overlapping_runtime_files(self):
        workflow = (ROOT / '.github/workflows/dependency-maintenance.yml').read_text()
        self.assertNotIn('matrix.family', workflow)
        self.assertIn("inputs.family || 'all'", workflow)

    def test_preview_renders_coordinated_diff_and_exercises_idempotency(self):
        with patch.object(auto, 'get', return_value=b'[]') as get:
            report = auto.preview(observations(), diff=True)
        self.assertIn('https://api.github.com/repos/tfm-goldenpath/golden-path-lab/pulls?', get.call_args.args[0])
        item = report['busybox']
        self.assertEqual((item['action'], item['repeat']), ('create', 'unchanged'))
        self.assertEqual(item['patch'].count('--- a/'), 6)
        self.assertIn('busybox-binsh=', item['patch'])
        self.assertFalse(item['draft'] or item['autoMerge'])

    def test_manual_review_or_current_does_not_read_pulls(self):
        for state in ['current', 'unclassified']:
            report = observations()
            report['families']['busybox']['classification'] = state
            with patch.object(auto, 'get') as get:
                self.assertEqual(auto.preview(report)['busybox']['action'], state)
            get.assert_not_called()

    def test_cli_requires_a_complete_unambiguous_open_pull_listing(self):
        def page(first, count):
            return json.dumps([dict(number=n, head=dict(ref=f'other/{n}'))
                               for n in range(first, first + count)]).encode()

        full = page(1, 100)
        match = b'[{"number":101,"head":{"ref":"automation/dependencies/busybox"}}]'
        ambiguous = b'[{"number":1,"head":{"ref":"automation/dependencies/busybox","ref":"other"}}]'
        for label, pages, code in (
                ('complete', [full, page(101, 1)], 0),
                ('collision', [full, match], 1),
                ('overlap', [full, page(100, 2)], 2),
                ('exhausted', [page(i, 100) for i in range(1, 1001, 100)], 2),
                ('forbidden', [ValueError('metadata HTTP 403')], 2),
                ('rate limit', [full, ValueError('metadata HTTP 429')], 2),
                ('object', [b'{}'], 2), ('oversize', [page(1, 101)], 2),
                ('invalid JSON', [b'['], 2), ('missing head', [b'[{"number":1}]'], 2),
                ('missing number', [b'[{"head":{"ref":"other"}}]'], 2), ('zero', [page(0, 1)], 2),
                ('boolean', [b'[{"number":true,"head":{"ref":"other"}}]'], 2),
                ('blank ref', [b'[{"number":1,"head":{"ref":" "}}]'], 2),
                ('invalid ref', [b'[{"number":1,"head":{"ref":" automation/dependencies/busybox"}}]'], 2),
                ('control', [b'[{"number":1,"head":{"ref":"other\\u0000"}}]'], 2),
                ('non-JSON constant', [b'[{"number":1,"head":{"ref":"other"},"x":NaN}]'], 2),
                ('duplicate field', [ambiguous], 2), ('nesting', [b'[' * 10000 + b']' * 10000], 2)):
            with self.subTest(case=label), patch.object(auto, 'scan', return_value=observations()), \
                    patch.object(auto, 'get', side_effect=pages) as get, \
                    patch.dict(os.environ, GITHUB_ACTIONS='false'), \
                    patch.object(sys, 'argv', ['automation.py', '--diff']), \
                    patch('sys.stdout', new_callable=io.StringIO) as out, \
                    patch('sys.stderr', new_callable=io.StringIO) as err:
                self.assertEqual(auto.main(), code)
                self.assertEqual(get.call_count, len(pages))
                if code == 2:
                    self.assertEqual(out.getvalue(), '')
                    error = json.loads(err.getvalue())
                    self.assertEqual((error['status'], error['phase']), ('incomplete', 'proposal'))
                else:
                    proposal = json.loads(out.getvalue())['proposals']['busybox']
                    self.assertEqual(proposal['action'], 'blocked' if code else 'create')
                    self.assertEqual('patch' in proposal, code == 0)

    def test_interrupted_second_page_never_produces_a_patch(self):
        first = json.dumps([dict(number=n, head=dict(ref=f'other/{n}')) for n in range(1, 101)]).encode()
        for header, body in [('Content-Length: 192', b'[]'), ('Transfer-Encoding: chunked', b'2\r\n[]\r\n')]:
            with self.subTest(header=header), patch.object(auto, 'scan', return_value=observations()), \
                    patch('sources.build_opener') as opener, patch.dict(os.environ, GITHUB_ACTIONS='false'), \
                    patch.object(sys, 'argv', ['automation.py', '--diff']), \
                    patch('sys.stdout', new_callable=io.StringIO) as out, \
                    patch('sys.stderr', new_callable=io.StringIO) as err:
                request = opener.return_value.open
                request.side_effect = [response(first), response(body, header, 'X-Private: SECRET')]
                self.assertEqual(auto.main(), 2)
                self.assertEqual(request.call_count, 2)
                self.assertTrue(request.call_args.args[0].endswith('&page=2'))
                self.assertEqual(out.getvalue(), '')
                self.assertEqual(json.loads(err.getvalue()), dict(
                    status='incomplete', phase='proposal', reason='metadata transport error'))

    def test_scheduled_and_on_demand_job_has_no_mutation_capabilities(self):
        path = ROOT / '.github/workflows/dependency-maintenance.yml'
        workflow = json.loads(subprocess.check_output(
            ['conftest', 'parse', '--parser', 'yaml', str(path)], timeout=20))
        events = workflow.get('on', workflow.get('true'))
        self.assertEqual(set(events), {'schedule', 'workflow_dispatch', 'pull_request'})
        self.assertTrue(any('cron' in entry for entry in events['schedule']))
        self.assertIn('resolution-failure', events['workflow_dispatch']['inputs']['reason']['options'])
        self.assertEqual(workflow['permissions'], {'contents': 'read'})
        self.assertEqual(set(workflow['jobs']), {'verify'})
        job = workflow['jobs']['verify']
        self.assertEqual(job.get('permissions', workflow['permissions']), {'contents': 'read'})
        self.assertNotRegex(json.dumps(workflow), r'(?i)\b(?:secrets|token|github_token|gh_token|write)\b|upload-artifact')
        checkout, = [step for step in job['steps'] if 'uses' in step]
        self.assertTrue(checkout['uses'].startswith('actions/checkout@'))
        self.assertEqual(checkout['with'], {'persist-credentials': False})
        self.assertIs(checkout['with']['persist-credentials'], False)
        self.assertTrue(any('automation.py' in step.get('run', '') for step in job['steps']))
        self.assertTrue(any(step.get('if') == 'always()' for step in job['steps']))


if __name__ == '__main__':
    unittest.main()
