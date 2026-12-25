"""Synthetic scan inputs plus the live checkout's local contract."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = ROOT/'implementation/scripts/dependencies'
sys.path.insert(0, str(SCRIPTS))
import maintenance
import sources
from inventory import inventory
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_dependency_fixtures import noble_reads
sys.path.pop(0)


class Maintenance(unittest.TestCase):
    def test_inventory_read_only(self):
        output = subprocess.check_output([sys.executable, '-B', str(SCRIPTS/'maintenance.py'), 'inventory'])
        self.assertEqual(json.loads(output)['inventory'], inventory(ROOT))

    def test_simulate_attributes_historical_fixes_without_choosing_the_candidate(self):
        from datetime import datetime, timezone
        inv = inventory(ROOT)
        # Synthetic prior pin and signed result model the #147 version transition.
        glibc = inv['families']['glibc']
        glibc.update(version='2.39-0ubuntu8.13', snapshot='20261210T150000Z',
                     hashes={name: str(i) * 64 for i, name in enumerate(glibc['packages'])})
        signed = dict(glibc, version='2.39-0ubuntu8.14', available=True, snapshot='20261224T232803Z',
                      hashes={name: str(i) * 64 for i, name in enumerate(glibc['packages'], 4)})

        def usn(code, revision):
            return dict(id=code, release_packages={'noble': [
                dict(name='glibc', is_source=True, version=f'2.39-0ubuntu8.{revision}')]})

        old = usn('USN-8910-1', 9)
        at_pin = usn('USN-9000-1', 13)
        fix = usn('USN-9923-1', 14)
        late = usn('USN-9700-2', 14)
        future = usn('USN-9900-1', 15)
        for extra, code in (([], 0), ([late], 0), ([future, late], 1)):
            reads = noble_reads(old, at_pin, fix, *extra)
            with self.subTest(extra=extra), patch.object(maintenance, 'manifest', return_value='ok'), \
                    patch.object(maintenance, 'inventory', return_value=inv), patch.object(maintenance, 'datetime') as dt, \
                    patch.object(maintenance, 'discover', return_value={'glibc': signed}), \
                    patch.object(sources, 'get', side_effect=reads), patch.dict(os.environ, GITHUB_ACTIONS='true'), \
                    patch.object(sys, 'argv', ['maintenance.py', 'simulate', '--family', 'glibc']), \
                    patch('sys.stdout', new_callable=io.StringIO) as out:
                dt.now.return_value = datetime(2026, 12, 24, 23, 28, 3, tzinfo=timezone.utc)
                self.assertEqual(maintenance.main(), code)
            raw, annotation = out.getvalue().splitlines()
            report = json.loads(raw)
            entry = report['families']['glibc']
            self.assertEqual(entry['classification'], 'security')
            self.assertEqual(entry['candidate'], {k: v for k, v in signed.items() if k != 'available'})
            self.assertEqual({a['id'] for a in entry['advisories']},
                             {'USN-9923-1', 'USN-9700-2'} if extra else {'USN-9923-1'})
            self.assertEqual([a['id'] for a in entry['pendingAdvisories']], ['USN-9900-1'] if code else [])
            self.assertEqual(report['advisoryCoverage']['deb']['atOrBeforePin'], {'glibc': 2})
            self.assertIn(f"glibc={3 + len(extra)}/{3 + len(extra)}", annotation)
            self.assertNotIn('UNTRUSTED_NOTICE_TEXT', out.getvalue())

    def test_unavailable_history_blocks_simulate_but_verify_uses_only_signed_inputs(self):
        from datetime import datetime, timezone
        inv = inventory(ROOT)
        pin = inv['families']['shadow']
        pin['snapshot'] = '20261217T100000Z'
        with patch.object(maintenance, 'manifest', return_value='ok'), \
                patch.object(maintenance, 'inventory', return_value=inv), patch.object(maintenance, 'datetime') as dt, \
                patch.object(maintenance, 'discover', return_value={'shadow': dict(pin, available=True)}), \
                patch.object(sources, 'get', side_effect=ValueError('metadata HTTP 503')) as get, \
                patch.object(sys, 'argv', ['maintenance.py', 'verify', '--family', 'shadow']), \
                patch('sys.stdout', new_callable=io.StringIO) as out, patch('sys.stderr', new_callable=io.StringIO) as err:
            dt.now.return_value = datetime(2026, 12, 24, tzinfo=timezone.utc)
            self.assertEqual(maintenance.main(), 0)
            get.assert_not_called()
            self.assertNotIn('advisoryCoverage', json.loads(out.getvalue()))
            sys.argv[1] = 'simulate'
            self.assertEqual(maintenance.main(), 2)
            self.assertEqual(json.loads(err.getvalue()), dict(status='incomplete', phase='discovery',
                                                             reason='metadata HTTP 503'))
            get.assert_called_once()

    def test_dry_run_and_strict_validation_differ_on_retirement(self):
        inv = inventory(ROOT)
        family = inv['families']['busybox']
        version = family['version']
        family['version'] = '1.37.0-r33'
        candidate = dict(packages=family['packages'], version=version, available=False)
        with patch.object(maintenance, 'manifest', return_value='sha256:'+'1'*64), \
             patch.object(maintenance, 'discover', return_value={'busybox':candidate}), \
             patch.object(maintenance, 'advisories', return_value={}) as vendor:
            with self.assertRaisesRegex(ValueError, 'withdrawn'):
                maintenance.scan(inv, 'busybox', simulate=False)
            vendor.assert_not_called()
            result = maintenance.scan(inv, 'busybox', simulate=True)
            self.assertEqual(result['families']['busybox']['classification'], 'withdrawn')
            self.assertEqual(result['families']['busybox']['candidate']['version'], version)
            self.assertEqual(inv['families']['busybox']['version'], '1.37.0-r33')

    def test_probe_uses_scan_time_and_never_promotes_a_notice_without_signed_hashes(self):
        from datetime import datetime, timezone
        clock = datetime(2026, 12, 20, 15, 16, 17, tzinfo=timezone.utc)
        inv = inventory(ROOT)
        pinned = inv['families']['shadow']
        pinned['snapshot'] = '20261217T100000Z'
        fixed = pinned['version'] + '1'
        usn = dict(id='USN-9999-1', url='https://ubuntu.com/security/notices/USN-9999-1')
        with patch.object(maintenance, 'datetime') as dt, patch.object(maintenance, 'manifest', return_value='ok'), \
                patch.object(maintenance, 'discover', return_value={'shadow': dict(pinned, available=True)}) as query, \
                patch.object(maintenance, 'advisories', return_value={('shadow', fixed): [usn]}):
            dt.now.return_value = clock
            result = maintenance.scan(inv, 'shadow', simulate=True)['families']['shadow']
            self.assertEqual(query.call_args.kwargs['snapshot'], '20261220T151617Z')
            self.assertEqual(result['checkedSnapshot'], '20261220T151617Z')
            self.assertEqual(result['candidate'], pinned)
            self.assertEqual(result['classification'], 'pending')
            self.assertEqual(result['pendingAdvisories'][0]['id'], usn['id'])

    def test_future_pin_cannot_be_reported_as_an_authenticated_cutoff(self):
        inv = inventory(ROOT)
        pinned = inv['families']['shadow']
        pinned['snapshot'] = '29991231T235959Z'
        with patch.object(maintenance, 'manifest', return_value='ok'), \
                patch.object(maintenance, 'discover', return_value={'shadow': dict(pinned, available=True)}), \
                patch.object(maintenance, 'advisories', return_value={}), self.assertRaisesRegex(ValueError, 'future'):
            maintenance.scan(inv, 'shadow', simulate=True)

    def test_missing_source_is_incomplete(self):
        with patch.object(maintenance, 'manifest', side_effect=ValueError('bad manifest')), \
             patch.object(maintenance, 'discover') as packages:
            with self.assertRaisesRegex(ValueError, 'manifest'):
                maintenance.scan(inventory(ROOT), 'shadow', simulate=True)
            packages.assert_not_called()

    def test_incomplete_feed_blocks_simulation_but_not_availability(self):
        private = '/private/path?token=SECRET'
        data = dict(distroversion='v3.23', reponame='main', packages=[
            dict(pkg=dict(name='openssl', secfixes={}), extra=private)])
        pin = inventory(ROOT)['families']['busybox']
        with patch.object(maintenance, 'manifest', return_value='ok'), \
                patch.object(maintenance, 'discover', return_value={'busybox': dict(pin, available=True)}), \
                patch.object(sources, 'get', return_value=json.dumps(data).encode()) as get, \
                patch.dict(os.environ, GITHUB_ACTIONS='true'), \
                patch.object(sys, 'argv', ['maintenance.py', 'simulate', '--family', 'busybox']), \
                patch('sys.stdout', new_callable=io.StringIO) as out, patch('sys.stderr', new_callable=io.StringIO) as err:
            self.assertEqual(maintenance.main(), 2)
            self.assertEqual(json.loads(err.getvalue()), dict(status='incomplete', phase='discovery',
                                                             reason='incomplete Alpine package coverage'))
            self.assertIn('::error', out.getvalue())
            self.assertNotIn(private, out.getvalue() + err.getvalue())
            self.assertNotIn('current', out.getvalue())
            sys.argv[1] = 'verify'
            self.assertEqual(maintenance.main(), 0)
            get.assert_called_once()


if __name__ == '__main__':
    unittest.main()
