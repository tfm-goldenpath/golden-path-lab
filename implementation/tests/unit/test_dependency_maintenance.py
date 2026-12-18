"""Synthetic scan inputs plus the live checkout's local contract."""
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = ROOT/'implementation/scripts/dependencies'
sys.path.insert(0, str(SCRIPTS))
import maintenance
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

    def test_missing_source_is_incomplete(self):
        with patch.object(maintenance, 'manifest', side_effect=ValueError('bad manifest')), \
             patch.object(maintenance, 'discover') as packages:
            with self.assertRaisesRegex(ValueError, 'manifest'):
                maintenance.scan(inventory(ROOT), 'shadow', simulate=True)
            packages.assert_not_called()


if __name__ == '__main__':
    unittest.main()
