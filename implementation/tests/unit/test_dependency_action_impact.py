"""Offline GitHub Actions proposal fixtures and release lookups."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts' / 'dependencies'))
import action_impact as actions

CI = '.github/workflows/ci.yml'
TEMPLATE = 'templates/node-http/.github/workflows/ci.yml'
NODE = 'actions/setup-node'
OLD, NEW = 'a' * 40, 'b' * 40


def workflow(name, sha, version=''):
    label = ' # v' + version if version else ''
    return f'jobs:\n  test:\n    steps:\n      - uses: {name}@{sha}{label}\n'


class ActionImpactTests(unittest.TestCase):
    def setUp(self):
        self.base = {
            CI: workflow(NODE, OLD, '7.1.0'),
            TEMPLATE: workflow(NODE, OLD) + '        with:\n          other: private-text\n',
            actions.PINS: f"    '{NODE}': ('{OLD}', 'v7.1.0'),\n",
            actions.LANE: f"self.assertEqual(step, '{NODE}@{OLD}')\n",
        }
        self.head = {**self.base, CI: workflow(NODE, NEW, '7.2.0')}

    def test_partial_update_only_suggests_checked_workflow_edits(self):
        row, = actions.analyze(self.base, self.head, {CI})
        self.assertEqual((row['current'], row['proposed'], row['status']), ('7.1.0', '7.2.0', 'INCOMPLETE'))
        self.assertCountEqual(row['missing'], [TEMPLATE, actions.LANE, actions.PINS])
        self.assertIn(TEMPLATE + ':4', row['locations'])
        with patch.object(actions, '_api', side_effect=[
                ['v7.2.0', False, False], ['tag', 'c' * 40], ['commit', NEW]]):
            diff = actions.patch(self.base, self.head, {CI}, NODE)
        self.assertEqual(diff, f'--- a/{TEMPLATE}\n+++ b/{TEMPLATE}\n@@ -4 +4 @@\n'
                               f'-      - uses: {NODE}@{OLD}\n+      - uses: {NODE}@{NEW}\n')
        self.assertIn(OLD, self.head[TEMPLATE])

    def test_release_mismatch_or_ambiguous_pin_stops_suggestions(self):
        for result in ([['v7.2.0', False, False], ['commit', OLD]], [['v7.2.0', False, True]]):
            with patch.object(actions, '_api', side_effect=result), self.assertRaises(ValueError):
                actions.patch(self.base, self.head, {CI}, NODE)
        for ref in (workflow(NODE, 'v7'), workflow(NODE, NEW, '7.1.0'),
                    workflow(NODE, NEW, '7.2.0') + workflow(NODE, 'c' * 40, '7.3.0')):
            altered = {**self.head, CI: ref}
            with patch.object(actions, '_api') as request, self.assertRaises(ValueError):
                actions.patch(self.base, altered, {CI}, NODE)
            request.assert_not_called()

    def test_version_label_cannot_stay_fixed_when_sha_changes(self):
        before = {CI: workflow(NODE, OLD, '7.1.0')}
        after = {CI: workflow(NODE, NEW, '7.1.0')}
        row, = actions.analyze(before, after, {CI})
        self.assertEqual(row['status'], 'INCOMPLETE')
        self.assertIn(CI, row['missing'])

    def test_rejects_ambiguous_contexts_and_unbounded_input_before_lookup(self):
        for extra in ('      - uses: thirdparty/tool@v1\n',
                      '      - uses: "actions/setup-node@mutable"\n',
                      '      - uses: actions/setup-node@' + OLD + ' # private-text\n'):
            base = {**self.base, TEMPLATE: self.base[TEMPLATE] + extra}
            after = {**self.head, TEMPLATE: base[TEMPLATE]}
            with patch.object(actions, '_api') as request, self.assertRaises(ValueError):
                actions.patch(base, after, {CI}, NODE)
            request.assert_not_called()
        with self.assertRaises(ValueError):
            actions.analyze({}, {CI: workflow(NODE, NEW) * 500}, {CI})

    def test_scalar_text_and_duplicate_steps_are_never_patch_targets(self):
        for body in ('name: |\n    steps:\n', 'jobs:\n  name: |\n    steps:\n',
                     'jobs:\n  test:\n    steps:\n      - |\n',
                     'jobs:\n  test:\n    steps:\n    steps:\n'):
            fake = body + f'        uses: {NODE}@{OLD}\n'
            before, after = {**self.base, TEMPLATE: fake}, {**self.head, TEMPLATE: fake}
            with self.subTest(body=body), patch.object(actions, '_api') as request:
                with self.assertRaises(ValueError):
                    actions.patch(before, after, {CI}, NODE)
                request.assert_not_called()

    def test_moved_reference_requires_review_even_with_same_pin_and_count(self):
        for text in (self.base[TEMPLATE].replace('test:', 'other:'), '\n' + self.base[TEMPLATE]):
            after = {**self.head, TEMPLATE: text}
            with patch.object(actions, '_api') as request, self.assertRaises(ValueError):
                actions.patch(self.base, after, {CI, TEMPLATE}, NODE)
            request.assert_not_called()

    def test_page_upload_and_deploy_have_distinct_authorization(self):
        for name in ('actions/upload-pages-artifact', 'actions/deploy-pages', 'actions/configure-pages'):
            before = {CI: workflow(name, OLD, '5.0.0')}
            after = {CI: workflow(name, NEW, '5.0.1')}
            row, = actions.analyze(before, after, {CI})
            self.assertEqual(row['status'], 'REVIEW_REQUIRED')
            self.assertEqual(actions.REGO in row['missing'], name != 'actions/upload-pages-artifact')
            self.assertIn(actions.PINS, row['missing'])

    def test_conflicting_comments_unknown_or_removed_declarations(self):
        head = {**self.head, TEMPLATE: workflow(NODE, NEW, '7.2.1')}
        row, = actions.analyze(self.base, head, {CI, TEMPLATE})
        self.assertEqual(row['status'], 'INCOMPLETE')
        deleted, = actions.analyze(self.base, {CI: self.base[CI]}, {TEMPLATE})
        self.assertIn(TEMPLATE, deleted['missing'])
        unknown, = actions.analyze({}, {CI: workflow('unknown/action', 'private-token')}, {CI})
        self.assertEqual(unknown['status'], 'UNSUPPORTED')
        self.assertNotIn('private-token', str(unknown))


if __name__ == '__main__':
    unittest.main()
