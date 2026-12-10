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
