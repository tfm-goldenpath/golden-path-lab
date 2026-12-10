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
    def test_controller_list_is_typed_namespaced_and_empty_only_on_success(self):
        matrix = object.__new__(m.Matrix)
        response = lambda obj:subprocess.CompletedProcess([],0,json.dumps(obj),'')
        cases = [('pods','PodList','v1','/api/v1/namespaces/gp-envelope-system/pods'),
                 ('replicasets','ReplicaSetList','apps/v1','/apis/apps/v1/namespaces/gp-envelope-system/replicasets'),
                 ('endpointslices','EndpointSliceList','discovery.k8s.io/v1',
                  '/apis/discovery.k8s.io/v1/namespaces/gp-envelope-system/endpointslices?labelSelector=kubernetes.io%2Fservice-name%3Dwebhook')]
        for collection,kind,version,path in cases:
            with self.subTest(collection=collection):
                document = {'apiVersion':version,'kind':kind,'items':[]}
                with patch.object(matrix,'k',return_value=response(document)) as client:
                    self.assertEqual(matrix.system_get(collection)['items'],[])
                    client.assert_called_once_with('get','--raw',path)
                for invalid in [{**document,'kind':'List'}, {**document,'items':None},
                                {**document,'items':[{'metadata':{'uid':'x','namespace':'tfm-golden'}}]}]:
                    with patch.object(matrix,'k',return_value=response(invalid)), self.assertRaises(ValueError):
                        matrix.system_get(collection)

    def test_readonly_retry_preserves_forbidden_and_unavailable_diagnostics(self):
        matrix = object.__new__(m.Matrix)
        unavailable = result('Error from server: conversion webhook: no endpoints available for service "webhook"')
        success = subprocess.CompletedProcess([],0,'{"metadata":{"uid":"cip"}}','')
        with patch.object(matrix,'k',side_effect=[unavailable,success]) as client, patch.object(m.time,'sleep') as delay:
            self.assertEqual(matrix.get('clusterimagepolicy','policy')['metadata']['uid'],'cip')
            self.assertEqual(client.call_count,2)
            delay.assert_called_once()
        denied = result('Error from server (Forbidden): cannot list Pods')
        with patch.object(matrix,'k',return_value=denied) as client, self.assertRaisesRegex(RuntimeError,'pods/.*Forbidden'):
            matrix.system_get('pods')
        self.assertEqual(client.call_count,1)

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
            lines.append('fixed Development checks ' + json.dumps({'status':'ERROR','completed':['one'] * 80,
                                                                   'stopped':['actual-stage']}))
            lines.append('node Development checks ' + json.dumps({'status':'PASS','completed':[],'stopped':[]}))
            note.write_text('\n'.join(lines))
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                module.report_ci(note, ['fixed'])
        messages = output.getvalue().splitlines()
        groups = [json.loads(msg.split('fixed::')[1]) for msg in messages]
        self.assertLess(len(messages), 10)
        self.assertTrue(all(len(msg.encode()) < 4096 for msg in messages))
        self.assertEqual(sum(len(group.get('cases',{})) for group in groups),25)
        self.assertFalse(groups[0]['evidence-lifecycle-summary']['retained'])
        self.assertEqual(groups[0]['stopped'],['actual-stage'])
        self.assertEqual(groups[0]['lastCompleted'],['one'])
