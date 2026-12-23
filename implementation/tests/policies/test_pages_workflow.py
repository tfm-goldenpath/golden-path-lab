"""Real Conftest evaluation of the Pages workflow and synthetic unsafe mutations."""
import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('workflow_evaluation', ROOT/'scripts/workflow-evaluation.py')
E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)


class PagesWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Same pinned parser as the production workflow checker.
        cls.path = ROOT.parent / '.github/workflows/demo-pages.yml'
        parsed = subprocess.run(
            ['conftest', 'parse', '--parser', 'yaml', str(cls.path)],
            capture_output=True, text=True, check=True, timeout=30,
        )
        cls.workflow = json.loads(parsed.stdout)
        # Conftest exposes YAML 1.1's unquoted `on` as the JSON key `true`.
        cls.workflow['on'] = cls.workflow.pop('true', cls.workflow.get('on'))

    def evaluate(self, value):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'workflow.json'; path.write_text(json.dumps(value))
            return E.evaluate(path, ROOT/'policies/conftest/workflow.rego')

    def test_real_pages_workflow(self):
        result = E.evaluate(self.path, ROOT/'policies/conftest/workflow.rego')
        self.assertEqual(result['classification'], 'ACCEPT', result)

    def assert_reviewed_checkout(self, checkout):
        self.assertEqual(set(checkout), {'name', 'uses', 'with'})
        self.assertRegex(checkout['uses'], r'^actions/checkout@[0-9a-f]{40}\Z')
        self.assertEqual(checkout['with'], {'persist-credentials': False})
        self.assertIs(checkout['with']['persist-credentials'], False)

    def test_checkout_rejects_source_overrides_and_extra_configuration(self):
        checkout = self.workflow['jobs']['validate']['steps'][0]
        for inputs in ({'ref': 'other'}, {'repository': 'other/repo'}, {'path': 'nested'},
                       {'persist-credentials': 0}):
            with self.subTest(inputs=inputs), self.assertRaises(AssertionError):
                self.assert_reviewed_checkout({**checkout, 'with': {**checkout['with'], **inputs}})
        with self.assertRaises(AssertionError):
            self.assert_reviewed_checkout({**checkout, 'env': {'EXTRA': '1'}})

    def test_only_verified_site_reaches_the_composite(self):
        checkout, verify, upload = self.workflow['jobs']['validate']['steps']
        self.assert_reviewed_checkout(checkout)
        self.assertEqual(set(verify), {'name', 'run', 'env'})
        self.assertEqual(verify['env'], {'GH_TOKEN': '${{ github.token }}'})
        tool = 'python3 implementation/scripts/defense-demo/pages.py'
        self.assertEqual(verify['run'].splitlines(), [
            f'{tool} fetch "$RUNNER_TEMP/demo-download"',
            f'{tool} unpack "$RUNNER_TEMP/demo-download/demo-site-v1.tar.gz" "$RUNNER_TEMP/demo-site"',
        ])
        self.assertEqual(set(upload), {'name', 'uses', 'with'})
        self.assertTrue(upload['uses'].startswith('actions/upload-pages-artifact@'))
        self.assertEqual(upload['with'], {'path': '${{ runner.temp }}/demo-site', 'include-hidden-files': False})
        self.assertIs(upload['with']['include-hidden-files'], False)

    def test_manual_main_guard_and_permissions_cannot_be_bypassed(self):
        mutations = [
            lambda w: w.update(on={'pull_request':None}),
            lambda w: w.update(on={'push':None}),
            lambda w: w.update(on={'pull_request_target':None}),
            lambda w: w.update(permissions={'pages':'write'}),
            lambda w: w['jobs']['deploy'].update(permissions='write-all'),
            lambda w: w['jobs']['deploy']['permissions'].update(contents='write'),
            lambda w: w['jobs']['validate']['permissions'].update(pages='write'),
            lambda w: w['jobs']['deploy'].update({'if':"github.ref == 'refs/heads/other'"}),
            lambda w: w['jobs']['validate'].pop('if'),
            lambda w: w['jobs']['deploy'].pop('needs'),
            lambda w: w['jobs']['deploy']['steps'].append({'run':'echo unsafe'}),
            lambda w: w['jobs']['deploy']['steps'][1].update(uses='actions/deploy-pages@v5'),
            lambda w: w['jobs']['deploy']['steps'][0].update(uses='actions/configure-pages@v6'),
            lambda w: w['jobs']['deploy']['steps'][0].update(uses='actions/configure-pages@' + '0'*40),
            lambda w: w['jobs']['deploy']['steps'][1].update(uses='actions/deploy-pages@' + '0'*40),
            lambda w: w['jobs']['deploy']['steps'][0].update(env={'NODE_OPTIONS':'--require untrusted.js'}),
            lambda w: w['jobs']['deploy']['steps'].append({'uses':'actions/checkout@' + '0'*40}),
            lambda w: w['jobs']['deploy'].update(needs='unreviewed'),
            lambda w: w['jobs']['deploy'].update({'if':'always()'}),
            lambda w: w['jobs']['deploy']['steps'][0]['with'].update(enablement=True),
            lambda w: w['jobs']['deploy'].update(env={'NODE_OPTIONS':'--require untrusted.js'}),
            lambda w: w['jobs']['deploy'].update(container='attacker/image'),
            lambda w: w['jobs']['deploy'].update({'runs-on':'self-hosted'}),
            lambda w: w.update(env={'NODE_OPTIONS':'--require untrusted.js'}),
        ]
        for index, mutate in enumerate(mutations):
            value = copy.deepcopy(self.workflow); mutate(value)
            with self.subTest(index=index):
                self.assertEqual(self.evaluate(value)['classification'], 'DENY')

class WorkflowPackagingTests(unittest.TestCase):
    def test_cache_is_explicitly_disabled_and_node_remains_pinned(self):
        for name in ('ci', 'golden-path', 'paired-rg'):
            path = ROOT.parent / f'.github/workflows/{name}.yml'
            workflow = json.loads(subprocess.check_output(
                ['conftest', 'parse', '--parser', 'yaml', str(path)], text=True))
            setups = [s for j in workflow['jobs'].values() for s in j.get('steps', [])
                      if s.get('uses', '').startswith('actions/setup-node@')]
            self.assertTrue(setups)
            for step in setups:
                with self.subTest(workflow=name):
                    self.assertIs(step['with'].get('package-manager-cache'), False)
                    self.assertNotIn('cache', step['with'])
                    self.assertEqual(step['with']['node-version'], '${{ steps.versions.outputs.node }}')


if __name__ == '__main__': unittest.main()
