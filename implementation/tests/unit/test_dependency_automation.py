"""Exercise the path from signed observations to a simulated, reviewable change."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts' / 'dependencies'))
import automation as auto
from maintenance import ROOT, inventory
from proposal import APK_SOURCE


def observations():
    current = inventory(ROOT)['families']['busybox']
    base, _, revision = current['version'].rpartition('-r')
    candidate = dict(current, version=f'{base}-r{int(revision) + 1}')
    return dict(families={'busybox': dict(current=current, candidate=candidate, source=APK_SOURCE,
                                          classification='withdrawn', advisories=[])})


class Automation(unittest.TestCase):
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

    def test_untrusted_or_truncated_listing_prevents_creation(self):
        pages = [json.dumps([{'head': {'ref': 'other'}}] * 100).encode(),
                 b'[{"head":{"ref":"automation/dependencies/busybox"}}]']
        with patch.object(auto, 'get', side_effect=pages):
            self.assertEqual(auto.preview(observations())['busybox']['action'], 'blocked')
        for data in [pages[0], b'{}', b'[{}]']:
            with patch.object(auto, 'get', return_value=data), self.assertRaises(ValueError):
                auto.preview(observations())

    def test_scheduled_and_on_demand_job_has_no_mutation_capabilities(self):
        workflow = (ROOT / '.github/workflows/dependency-maintenance.yml').read_text()
        for token in ('cron:', 'workflow_dispatch:', 'resolution-failure', 'automation.py',
                      'contents: read', 'persist-credentials: false', 'if: always()'):
            self.assertIn(token, workflow)
        for token in ('pull_request_target', 'write', 'secrets.', 'github.token', 'upload-artifact'):
            self.assertNotIn(token, workflow)


if __name__ == '__main__':
    unittest.main()
