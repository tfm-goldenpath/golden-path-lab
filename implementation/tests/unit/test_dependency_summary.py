"""Run the actual CI summary steps with synthetic Git objects and step outcomes."""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from test_dependency_impact import GitFixture, ROOT, CLI, MANIFEST
from test_dependency_action_impact import CI, JAVA, NODE, TEMPLATE, actions, workflow


class SummaryTests(GitFixture):
    @classmethod
    def setUpClass(cls):
        data = subprocess.check_output(['conftest', 'parse', '--combine', '--parser', 'yaml',
                                        '.github/workflows/ci.yml'], cwd=ROOT, timeout=20)
        sequence = json.loads(data)[0]['contents']['jobs']['tests']['steps']
        cls.steps = {step.get('id'): step for step in sequence}
        cls.order = list(cls.steps)

    def setUp(self):
        super().setUp()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.runner = Path(temp.name)
        self.summary = self.runner / 'summary'
        self.output = self.runner / 'output'

    def execute(self, step, expected=0, diagnostic=None, **env):
        values = dict(os.environ, GITHUB_STEP_SUMMARY=str(self.summary), GITHUB_OUTPUT=str(self.output),
                      RUNNER_TEMP=str(self.runner), GITHUB_SERVER_URL='https://github.com',
                      GITHUB_REPOSITORY='tfm-goldenpath/golden-path-lab', GITHUB_RUN_ID='123',
                      GITHUB_EVENT_NAME='pull_request' if env.get('PR_HEAD') else 'push',
                      GITHUB_RUN_ATTEMPT='1', GITHUB_SHA=self.git('rev-parse', 'HEAD'))
        result = subprocess.run(['bash', '-eo', 'pipefail', '-c', self.steps[step]['run']],
                                cwd=self.root / self.steps[step].get('working-directory', 'implementation'),
                                env={**values, **env}, timeout=20, text=True, capture_output=True)
        self.assertEqual(result.returncode, expected, result.stderr)
        if diagnostic:
            self.assertIn(diagnostic, result.stderr)
        return self.summary.read_text() if self.summary.exists() else ''

    def trusted_base(self, replace_analyzer=True):
        scripts = 'implementation/scripts/'
        for name in ('ci-scope', 'dependencies/impact', 'dependencies/action_impact',
                     'dependencies/component_impact', 'dependencies/inventory', 'dependencies/updates'):
            path = scripts + name + '.py'
            self.write(path, (ROOT / path).read_text())
        self.base = self.commit()
        self.git('update-ref', 'refs/remotes/origin/main', self.base)
        if replace_analyzer:
            self.write(scripts + 'dependencies/impact.py', 'raise SystemExit("untrusted analyzer executed")')

    def merge(self, first, head):
        return self.git('-c', 'user.name=Fixture', '-c', 'user.email=test@example.invalid',
                        'commit-tree', 'HEAD^{tree}', '-p', first, '-p', head, '-m', 'merge')

    def event(self, *changes):
        self.trusted_base(replace_analyzer=False)
        merged = head = self.base
        for path, content in changes:
            base = head
            if content is None:
                (self.root / path).unlink()
            else:
                self.write(path, content)
            head = self.commit()
            merged = self.merge(merged, head)
        self.git('update-ref', 'HEAD', merged)
        return dict(BASE_SHA=base, PR_HEAD=head)

    def assert_profile(self, expected, **event):
        self.output.unlink(missing_ok=True)
        self.execute('impact', **event)
        full = 'full=true' in self.output.read_text() if self.output.exists() else False
        self.execute('scope', REQUIRE_FULL='true' if full else '', **event)
        self.assertIn('scope=' + expected, self.output.read_text().splitlines())

    def test_readme_only_top_layer_inherits_dependency_and_analyzer(self):
        analyzer = 'implementation/scripts/dependencies/impact.py'
        event = self.event((MANIFEST, '{"dependencies": {}}'),
                           (analyzer, (ROOT / analyzer).read_text() + '# analyzer change\n'),
                           ('README.md', 'documentation'))
        self.assert_profile('full', **event)
        self.assertIn('Cumulative stack', self.summary.read_text())

    def test_validation_layer_inherits_both_coordinated_actions(self):
        # Historical proposals on a synthetic stack, independent of live authorizations.
        pages = 'actions/upload-pages-artifact'
        node_old = ('949feb2413d6458794dcd2491c4babbbce0c15c1', '7.1.0')
        node_new = ('8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce', '7.2.0')
        pages_old = ('fc324d3547104276b827a68afc52ff2a11cc49c9', '5.0.0')
        pages_new = ('184611a949513b20f61dfa428290541c8711cfdf', '5.0.1')

        def pins(node, upload):
            self.write(CI, workflow(NODE, *node))
            for path in (JAVA, TEMPLATE):
                self.write(path, workflow(NODE, node[0]))
            self.write('.github/workflows/demo-pages.yml', workflow(pages, *upload))
            self.write(actions.LANE, f"self.assertEqual(step, '{NODE}@{node[0]}')\n")
            self.write(actions.PINS, ''.join(f"    '{name}': ('{sha}', 'v{tag}'),\n"
                                             for name, (sha, tag) in [(NODE, node), (pages, upload)]))

        pins(node_old, pages_old)
        self.trusted_base(replace_analyzer=False)
        merged = self.base
        for upload in (pages_old, pages_new):
            pins(node_new, upload)
            base = self.commit()
            merged = self.merge(merged, base)
        self.write('README.md', 'Review the coordinated releases')
        head = self.commit()
        self.git('update-ref', 'HEAD', self.merge(merged, head))
        report = self.cli('--pr-head', head, base=base)
        self.assertEqual(report, self.cli('--stack-base', self.base, base=base))
        self.assertEqual(report['dependencies'], [])
        self.assertTrue(report['humanReviewRequired'])
        rows = report['cumulative']['dependencies']
        self.assertCountEqual([row['dependency'] for row in rows], [NODE, pages])
        for row in rows:
            self.assertEqual((row['status'], row['missing']), ('REVIEW_REQUIRED', []))
            self.assertTrue(row['humanReviewRequired'])
        self.assert_profile('full', BASE_SHA=base, PR_HEAD=head)
        self.assertEqual(self.summary.read_text().count('REVIEW_REQUIRED'), 2)

    def test_readme_layer_inherits_intermediate_ci_change_even_if_reverted(self):
        workflow = '.github/workflows/ci.yml'
        event = self.event(('README.es.md', 'guide'), (workflow, 'jobs: {}'), (workflow, None),
                           ('README.md', 'documentation'))
        self.assert_profile('full', **event)

    def test_documentation_stack_stays_narrow_and_inherited_links_are_checked(self):
        event = self.event(('README.es.md', '[link](missing.md)'), ('README.md', 'documentation'))
        self.assert_profile('docs', **event)
        # Isolate the link command from other suites in the same workflow step.
        self.write('implementation/tests/unit/test_ci_scope.py', '')
        self.write('docs/EN/maintainers/check_inventory.py', '')
        for path in ('docs/EN/maintainers/test_inventory.py', 'implementation/tests/defense_demo/test_documentation.py'):
            self.write(path, 'import unittest\nclass Fixture(unittest.TestCase):\n    def test_stub(self): pass')
        self.execute('docs', expected=1, diagnostic='README.es.md: missing missing.md', **event)
        self.execute('docs', expected=1, diagnostic='README.es.md: missing missing.md', BASE_SHA='0' * 40, PR_HEAD='')
        self.write('README.es.md', 'repaired')
        self.execute('docs', **event)

    def test_pr_event_bindings_and_invalid_history_fallback(self):
        for key in ('scope', 'docs'):
            env = self.steps[key]['env']
            self.assertIn('github.event.pull_request.base.sha', env['BASE_SHA'])
            self.assertIn('github.event.pull_request.head.sha', env.get('PR_HEAD', ''))
        event = self.event(('README.md', 'documentation'))
        self.assert_profile('docs', **event)
        self.assert_profile('full', BASE_SHA=event['BASE_SHA'], PR_HEAD=self.base)
        self.assertIn('invalid-parents', self.summary.read_text())

    def test_pushes_compare_directly_and_new_branch_runs_full(self):
        self.trusted_base(replace_analyzer=False)
        self.write('README.md', 'docs')
        self.commit()
        self.assert_profile('docs', BASE_SHA=self.base, PR_HEAD='')
        self.assert_profile('full', BASE_SHA='0' * 40, PR_HEAD='')
        self.assertIn('New branch push', self.summary.read_text())

    def test_missing_or_failed_analyzer_overrides_editorial_scope(self):
        selector = 'implementation/scripts/ci-scope.py'
        self.write(selector, (ROOT / selector).read_text())
        base = self.commit()
        self.git('update-ref', 'refs/remotes/origin/main', base)
        self.write('README.md', 'documentation')
        self.commit()
        self.assert_profile('full', BASE_SHA=base, PR_HEAD='')
        self.assertIn('NOT_EXECUTED', self.summary.read_text())

        self.trusted_base(replace_analyzer=False)
        (self.root / 'README.md').unlink()
        (self.root / 'README.md').symlink_to('README.es.md')
        self.commit()
        self.assert_profile('full', BASE_SHA=self.base, PR_HEAD='')
        self.assertIn('ERROR', self.summary.read_text())

    def test_pr_summary_precedes_tests_and_uses_base_code(self):
        self.assertEqual(self.order[:3], ['checkout', 'impact', 'scope'])
        self.trusted_base()
        candidate = self.bump()
        merge = self.merge(self.base, candidate)
        self.git('update-ref', 'HEAD', merge)
        text = self.execute('impact', BASE_SHA=self.base, PR_HEAD=candidate)
        for word in (CLI, 'INCOMPLETE', 'Pending coordination', 'launcher-integrity', MANIFEST + ':1'):
            self.assertIn(word, text)
        self.assertNotIn('PASS', text)
        self.assertFalse(any(f.is_dir() for f in self.runner.iterdir()))

    def test_push_bootstrap_and_malformed_inputs_preserve_full_validation(self):
        self.git('update-ref', 'refs/remotes/origin/main', self.base)
        self.bump()
        self.assertIn('NOT_EXECUTED', self.execute('impact', BASE_SHA='0' * 40, PR_HEAD=''))
        self.assertIn('full=true', self.output.read_text())
        self.trusted_base()
        self.write(MANIFEST, '{"private-canary":')
        self.commit()
        self.output.unlink()
        text = self.execute('impact', BASE_SHA='0' * 40, PR_HEAD='')
        self.assertIn('ERROR', text)
        self.assertNotIn('canary', text)
        self.assertIn('full=true', self.output.read_text())
        self.assertIn('steps.impact.outputs.full', self.steps['scope']['env']['REQUIRE_FULL'])

    def test_missing_trunk_or_partial_analyzer_never_preempts_the_shared_suite(self):
        self.trusted_base()
        (self.root / 'implementation/scripts/dependencies/updates.py').unlink()
        partial = self.commit()
        self.git('update-ref', 'refs/remotes/origin/main', partial)
        for scenario in ('partial', 'no trunk'):
            if scenario == 'no trunk':
                self.git('update-ref', '-d', 'refs/remotes/origin/main')
            self.summary.unlink(missing_ok=True)
            self.output.unlink(missing_ok=True)
            text = self.execute('impact', BASE_SHA=self.base, PR_HEAD='')
            self.assertIn('ERROR', text)
            self.assertIn('full=true', self.output.read_text())
            self.assertFalse(any(f.is_dir() for f in self.runner.iterdir()))

    def outcomes(self, scope, area='', **states):
        step = self.steps['outcomes']
        self.assertEqual(self.order[-1], 'outcomes')
        self.assertEqual(step['if'], 'always()')
        def value(match):
            self.assertIn(match[1], self.steps)
            return states.get(match[1], 'success')
        data = re.sub(r'\$\{\{ steps\.(\w+)\.outcome \}\}', value, step['env']['CHECKS'])
        self.assertNotIn(r'$' + '{{', data)
        return self.execute('outcomes', CHECKS=data, PROFILE=scope, REVIEW='success', FAILURE_AREA=area)

    def test_failed_shared_check_preserves_status_and_shows_pending_controls(self):
        self.trusted_base()
        self.bump()
        self.execute('impact', BASE_SHA=self.base, PR_HEAD='')
        self.write('implementation/scripts/check-tool-versions.py', '')
        self.write('bin/make', '#!/bin/sh\necho "FAIL: test_launcher (__main__.ValidationTests)"\nexit 17\n')
        (self.root / 'bin/make').chmod(0o700)
        self.execute('shared', expected=17, GP_CI_DIR=str(self.runner),
                     PATH=str(self.root / 'bin') + os.pathsep + os.environ['PATH'])
        self.assertIn('area=launcher', self.output.read_text())
        summary = self.outcomes('full', area='launcher', shared='failure', java='skipped', retire='success')
        for word in ('INCOMPLETE', 'Failed', 'launcher', 'Blocked', '/actions/runs/123', 'Human review'):
            self.assertIn(word, summary)
        self.assertNotIn('test_launcher', summary)
        self.assertNotIn('continue-on-error', self.steps['shared'])

    def test_docs_skip_is_distinct_from_cancelled_and_success(self):
        summary = self.outcomes('docs', shared='skipped', retire='skipped', docs='cancelled')
        for word in ('Skipped', 'docs', 'Cancelled', 'Succeeded'):
            self.assertIn(word, summary)
        self.assertNotIn('Blocked', summary)

    def test_install_failure_retains_the_exit_status_and_initial_review(self):
        self.trusted_base()
        self.bump()
        self.execute('impact', BASE_SHA=self.base, PR_HEAD='')
        self.write('bin/npm', '#!/bin/sh\nexit 13\n')
        (self.root / 'bin/npm').chmod(0o700)
        self.execute('install', expected=13, PATH=str(self.root / 'bin') + os.pathsep + os.environ['PATH'])
        summary = self.outcomes('full', install='failure', shared='skipped')
        self.assertIn('INCOMPLETE', summary)
        self.assertIn('npm install and tool checksums | Failed', summary)
        self.assertIn('Shared suite | Blocked', summary)
        self.assertNotIn('Shared failure observed', summary)
        self.assertNotIn('continue-on-error', self.steps['install'])
