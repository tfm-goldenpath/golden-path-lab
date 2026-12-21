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


class Maintenance(unittest.TestCase):
    def test_inventory_read_only(self):
        output = subprocess.check_output([sys.executable, '-B', str(SCRIPTS/'maintenance.py'), 'inventory'])
        self.assertEqual(json.loads(output)['inventory'], inventory(ROOT))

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
