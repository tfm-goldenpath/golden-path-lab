"""Admission diagnostic and receipt oracles, independent of a container runtime."""
import importlib.util
import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch
from contextlib import redirect_stdout
import io

FILE = Path(__file__).parents[1] / 'integration/experimental-envelope-matrix.py'
spec = importlib.util.spec_from_file_location('envelope_matrix', FILE)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def result(text, status=1):
    return subprocess.CompletedProcess(['kubectl'],status,'',text)


class MatrixTests(unittest.TestCase):
    def test_exact_native_policy_and_binding(self):
        message = "Error from server (Forbidden): ValidatingAdmissionPolicy 'gp-envelope-pods' with binding 'gp-envelope-pods' denied request: RUNTIME: restricted container security context required"
        args = ('gp-envelope-pods','RUNTIME:')
        self.assertEqual(m.classify(result(message), *args),m.REJECT)
        for changed in [message.replace('binding \'gp-envelope-pods','binding \'other'),message + '\n' + message,
                        message + '\nInternal error',message.replace('RUNTIME:','IMAGE_REPOSITORY:'),'timeout']:
            self.assertEqual(m.classify(result(changed), *args),m.ERROR)
        self.assertEqual(m.classify(result('',0), *args),m.ACCEPT)

    def test_rbac_is_distinct_from_enforcement(self):
        message = 'pods "p" is forbidden: User "' + m.ACTOR + '" cannot patch resource "pods/ephemeralcontainers" in API group "" in the namespace "tfm-golden"'
        self.assertEqual(m.classify(result(message),'RBAC','cannot patch resource "pods/ephemeralcontainers"'),m.REJECT)
        self.assertEqual(m.classify(result(message),'gp-envelope-pods-ephemeralcontainers','EPHEMERAL:'),m.ERROR)
        self.assertEqual(m.classify(result(message.replace(m.ACTOR,'admin')),'RBAC','cannot patch'),m.ERROR)

    def test_diagnostic_hides_query_payload_and_extra_lines(self):
        message = 'registry at https://localhost:5000/path?token=secrethere returned invalid data: {"key":"private"}\nfollow-up'
        self.assertEqual(m.short_diagnostic(result(message)), 'registry at https://localhost:5000/path?')
        self.assertLessEqual(len(m.short_diagnostic(result('reason ' * 200))), 280)

    def test_workload_rbac_uses_the_run_time_account_and_its_groups(self):
        matrix = object.__new__(m.Matrix)
        matrix.kube = '/fixture/kubeconfig'
        matrix.cluster = 'tfm-delivery-fixture'
        matrix.workload_user = 'system:serviceaccount:tfm-golden:app-account'
        with patch.object(m.subprocess, 'run', return_value=result('')) as run:
            matrix.k('get', 'pod', workload=True)
        flags = run.call_args.args[0]
        self.assertIn(matrix.workload_user, flags)
        self.assertTrue({'--as-group=system:serviceaccounts', '--as-group=system:authenticated',
                         '--as-group=system:serviceaccounts:tfm-golden'} <= set(flags))
        self.assertNotIn(m.ACTOR, flags)
        with self.assertRaisesRegex(ValueError, 'Ambiguous'):
            matrix.k('get', 'pod', actor=True, workload=True)

    def test_missing_requires_matching_one_policy_webhook_and_type(self):
        policy = 'gp-envelope-a'
        text = 'admission webhook "policy.sigstore.dev" denied the request: validation failed: failed policy: ' + policy + ': spec.containers[0].image\nno matching attestations with type ' + m.TYPES['sbom'] + ', checked the following predicateTypes: example'
        identify = lambda message:m.missing_decision(result(message),'policy.sigstore.dev',policy,'sbom')
        self.assertEqual(identify(text),m.REJECT)
        for other in [text.replace('gp-envelope-a','another'),text.replace(m.TYPES['sbom'],m.TYPES['provenance']),text + ' timeout',text.replace('policy.sigstore.dev','other')]:
            self.assertEqual(identify(other),m.ERROR)

    def test_unattributed_failure_does_not_confirm_expected_integration_failure(self):
        matrix = object.__new__(m.Matrix)
        matrix.rows = {}; matrix.profile = 'fixed'
        with redirect_stdout(io.StringIO()) as output:
            matrix.record('outage',m.ERROR,m.ERROR,'unattributed')
        self.assertFalse(json.loads(output.getvalue())['matched'])
        with self.assertRaises(ValueError):
            matrix.record('outage',m.ERROR,m.ERROR,'controller')

    def test_intact_update_checks_uid_generation_and_spec(self):
        state = {'metadata':{'uid':'1','generation':1,'resourceVersion':'2'},'spec':{'replicas':0}}
        updated = {**state,'metadata':{**state['metadata'],'resourceVersion':'3'}}
        self.assertEqual(m.protected_spec(state),m.protected_spec(updated))
        for changed in [{**updated,'spec':{'replicas':1}}, {**updated,'metadata':{**updated['metadata'],'uid':'2'}}]:
            self.assertNotEqual(m.protected_spec(state),m.protected_spec(changed))


class NoticeTests(unittest.TestCase):
    def test_many_cases_leave_room_for_lifecycle(self):
        import contextlib
        import io
        import json
        import tempfile
        module = m.module('experimental_profile_report', m.HERE / 'experimental-envelope-profile.py')
        with tempfile.TemporaryDirectory() as work:
            note = Path(work) / 'note'
            lines = ['fixed ' + json.dumps({'schema':'experimental-envelope-admission-case/v1',
                     'case':'test-' + str(i), 'observed':'ACCEPT','control':'server-dry-run','matched':True})
                     for i in range(25)]
            lines.append('fixed ' + json.dumps({'schema':'evidence-lifecycle-summary/v1',
                         'mode':'development','retained':False,'cleanupStatus':0}))
            note.write_text('\n'.join(lines))
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                module.report_ci(note)
        messages = output.getvalue().splitlines()
        groups = [json.loads(msg.split('fixed::')[1]) for msg in messages]
        self.assertLess(len(messages), 10)
        self.assertTrue(all(len(msg.encode()) < 4096 for msg in messages))
        self.assertEqual(sum(len(group.get('cases',{})) for group in groups),25)
        self.assertFalse(groups[0]['evidence-lifecycle-summary']['retained'])


class ReviewedConsumerTests(unittest.TestCase):
    def test_scoped_alpine_variant_preserves_stage_and_requires_exact_base(self):
        import shutil
        import tempfile
        module = m.module('reviewed_node_profile', m.HERE / 'experimental-envelope-profile.py')
        with tempfile.TemporaryDirectory() as work:
            dockerfile = Path(work) / 'Dockerfile'
            original = module.ENGINE / 'templates/node-http/service/Dockerfile'
            shutil.copyfile(original,dockerfile)
            pins = module.apply_reviewed_alpine_fixes(dockerfile)
            self.assertEqual(len(pins),5)
            inserted = 'RUN apk add --no-cache --upgrade ' + ' '.join(pins) + '\n'
            self.assertEqual(dockerfile.read_text().replace(inserted,''),original.read_text())
            with self.assertRaisesRegex(ValueError, 'already contains'):
                module.apply_reviewed_alpine_fixes(dockerfile)
            dockerfile.write_text(original.read_text().replace('24.22.1','24.22.0'))
            with self.assertRaisesRegex(ValueError, 'identical Alpine base'):
                module.apply_reviewed_alpine_fixes(dockerfile)
