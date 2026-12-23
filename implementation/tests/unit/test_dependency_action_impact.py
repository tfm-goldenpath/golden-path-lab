"""Offline GitHub Actions proposal fixtures and release lookups."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts' / 'dependencies'))
import action_impact as actions

CI = '.github/workflows/ci.yml'
TEMPLATE = 'templates/node-http/.github/workflows/ci.yml'
JAVA = 'templates/java-http/.github/workflows/ci.yml'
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

    def test_child_and_cumulative_git_comparisons_agree_on_final_pins(self):
        # A parent updates just the tagged root. Both starters omit comments.
        original = {**self.base, JAVA: workflow(NODE, OLD)}
        parent = {**original, CI: self.head[CI]}
        child = {p: text.replace(OLD, NEW).replace('v7.1.0', 'v7.2.0') for p, text in parent.items()}
        layer = self.assert_completed_stack(original, parent, child)
        self.assertEqual((layer['currentSha'], layer['current']), (None, None))
        self.assertEqual(layer['baseShas'], [OLD, NEW])

    def assert_completed_stack(self, original, parent, child):
        with tempfile.TemporaryDirectory() as directory:
            def commit(files):
                for path, content in files.items():
                    target = Path(directory) / path
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(content)
                subprocess.run(['git', 'add', '.'], cwd=directory, check=True)
                subprocess.run(['git', '-c', 'user.name=Fixture', '-c', 'user.email=test@example.invalid',
                                'commit', '-qm', 'fixture'], cwd=directory, check=True)

            subprocess.run(['git', 'init', '-q', '-b', 'main'], cwd=directory, check=True)
            for files in (original, parent, child):
                commit(files)
            script = Path(actions.__file__).with_name('impact.py')
            command = [sys.executable, '-B', '-I', '-S', str(script), '--base', 'HEAD^', '--head', 'HEAD',
                       '--stack-base', 'HEAD~2', '--format']
            report = json.loads(subprocess.check_output([*command, 'json'], cwd=directory, timeout=15))
            markdown = subprocess.check_output([*command, 'markdown'], cwd=directory, timeout=15, text=True)
        self.assertTrue(report['humanReviewRequired'])
        layer, = report['dependencies']
        cumulative, = report['cumulative']['dependencies']
        for row in (layer, cumulative):
            self.assertEqual((row['status'], row['missing']), ('REVIEW_REQUIRED', []))
            self.assertEqual((row['proposedSha'], row['proposed']), (NEW, '7.2.0'))
            self.assertTrue(row['humanReviewRequired'])
        self.assertEqual((cumulative['currentSha'], cumulative['current']), (OLD, '7.1.0'))
        self.assertEqual(markdown.count('REVIEW_REQUIRED'), 2)
        self.assertNotIn('Pending coordination', markdown)
        return layer

    def test_partial_child_identifies_only_remaining_template_and_guards(self):
        parent = {**self.head, JAVA: workflow(NODE, OLD)}
        first = {**parent, JAVA: workflow(NODE, NEW)}
        child = {**first, TEMPLATE: workflow(NODE, NEW)}
        row, = actions.analyze(parent, first, {JAVA})
        self.assertEqual(row['status'], 'INCOMPLETE')
        self.assertCountEqual(row['missing'], [TEMPLATE, actions.LANE, actions.PINS])
        row, = actions.analyze(parent, child, {JAVA, TEMPLATE})
        self.assertEqual(row['status'], 'REVIEW_REQUIRED')
        self.assertCountEqual(row['missing'], [actions.LANE, actions.PINS])
        with patch.object(actions, '_api') as request, self.assertRaises(ValueError):
            actions.patch(parent, first, {JAVA}, NODE)
        request.assert_not_called()

    def test_reverting_parent_and_removing_a_template_are_distinct(self):
        self.assertEqual(actions.analyze(self.base, self.base, set()), [])
        reverted, = actions.analyze(self.head, self.base, {CI})
        self.assertEqual((reverted['status'], reverted['proposedSha'], reverted['missing']),
                         ('REVIEW_REQUIRED', OLD, []))
        removed = self.head.copy()
        del removed[TEMPLATE]
        deleted, = actions.analyze(self.head, removed, {TEMPLATE})
        self.assertEqual(deleted['status'], 'INCOMPLETE')
        self.assertIn(TEMPLATE, deleted['missing'])
        self.assertNotIn(CI, deleted['missing'])

    def test_template_label_alone_cannot_establish_a_release_for_suggestions(self):
        candidate = {**self.base, TEMPLATE: workflow(NODE, NEW, '7.2.0')}
        parent = {**self.base, TEMPLATE: workflow(NODE, OLD, '7.1.0')}
        with patch.object(actions, '_api') as request:
            with self.assertRaises(ValueError):
                actions.patch(parent, candidate, {TEMPLATE}, NODE)
            request.assert_not_called()

    def test_starter_cannot_supply_a_missing_historical_root_label(self):
        parent = {**self.base, CI: workflow(NODE, OLD), TEMPLATE: workflow(NODE, OLD, '7.1.0')}
        candidate = {**parent, CI: self.head[CI]}
        row, = actions.analyze(parent, candidate, {CI})
        self.assertIsNone(row['current'])
        self.assertEqual(row['status'], 'INCOMPLETE')
        with patch.object(actions, '_api') as request, self.assertRaises(ValueError):
            actions.patch(parent, candidate, {CI}, NODE)
        request.assert_not_called()

    def test_one_stale_starter_does_not_invalidate_the_other_or_the_root(self):
        original = {**self.base, JAVA: workflow(NODE, OLD)}
        parent = {p: text.replace(OLD, NEW).replace('v7.1.0', 'v7.2.0') for p, text in original.items()}
        for path in (TEMPLATE, JAVA):
            for stale in (original[path], workflow(NODE, NEW, '7.1.0'), workflow(NODE, OLD, '7.2.0')):
                with self.subTest(path=path, stale=stale), patch.object(actions, '_api') as request:
                    child = {**parent, path: stale}
                    row, = actions.analyze(parent, child, {path})
                    self.assertEqual((row['status'], row['missing']), ('INCOMPLETE', [path]))
                    self.assertTrue(row['humanReviewRequired'])
                    for before, after in ((parent, child), (child, parent)):
                        with self.assertRaises(ValueError):
                            actions.patch(before, after, {path}, NODE)
                    request.assert_not_called()
                    # The next layer restores only this starter. The root and both guards stay put.
                    self.assert_completed_stack(original, child, parent)

    def test_conflicting_versions_shas_and_missing_identity_are_conservative(self):
        other = '.github/workflows/other.yml'
        for before, after in (
            (self.base, {**self.base, other: workflow(NODE, OLD, '7.2.0')}),
            (self.base, {**self.base, CI: workflow(NODE, OLD), TEMPLATE: workflow(NODE, OLD, '7.1.0')}),
            (self.base, {**self.base, CI: workflow(NODE, OLD, '7.2.0')}),
            (self.head, {**self.head, CI: workflow(NODE, NEW, '7.3.0'), TEMPLATE: workflow(NODE, NEW)}),
            (self.head, {**self.head, CI: workflow(NODE, 'c' * 40, '7.2.0'), TEMPLATE: workflow(NODE, 'c' * 40)}),
            (self.head, {**self.head, CI: workflow(NODE, NEW), TEMPLATE: workflow(NODE, NEW)}),
            (self.head, {**self.head, JAVA: workflow(NODE, 'c' * 40, '7.3.0')}),
        ):
            with self.subTest(root=after[CI]):
                row, = actions.analyze(before, after, {CI, TEMPLATE, JAVA})
                self.assertEqual(row['status'], 'INCOMPLETE')
                self.assertTrue(row['missing'])
                with patch.object(actions, '_api') as request, self.assertRaises(ValueError):
                    actions.patch(before, after, {CI, TEMPLATE, JAVA}, NODE)
                request.assert_not_called()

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
