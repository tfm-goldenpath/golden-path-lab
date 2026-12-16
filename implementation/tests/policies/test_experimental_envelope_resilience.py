"""Synthetic ownership, recovery and attribution regressions. No cluster is used."""
import copy
from contextlib import nullcontext
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch


SPEC = importlib.util.spec_from_file_location('envelope_resilience', Path(__file__).parents[1] /
                                             'integration/experimental-envelope-resilience.py')
resilience = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(resilience)


def result(code=0, stderr=''):
    return subprocess.CompletedProcess(['fixture'], code, '', stderr)


def metrics(failed=4, seconds=25.002, policy=2, calling=2):
    duration = 'apiserver_admission_webhook_admission_duration_seconds_'
    counter = 'apiserver_admission_webhook_rejection_count'
    hook = 'name="policy.sigstore.dev",operation="CREATE",type="validating"'
    rejected = '{' + hook + ',rejected="true"}'
    accepted = rejected.replace('true', 'false')
    return '\n'.join((
        'process_start_time_seconds 1.777e+09',
        duration + 'count' + rejected + ' ' + str(failed),
        duration + 'sum' + rejected + ' ' + str(seconds),
        duration + 'count' + accepted + ' 21',
        duration + 'sum' + accepted + ' 2.45',
        counter + '{' + hook + ',error_type="no_error",rejection_code="403"} ' + str(policy),
        counter + '{' + hook + ',error_type="calling_webhook_error",rejection_code="503"} ' + str(calling)))


def sample(**values):
    matrix = Mock(webhook='policy.sigstore.dev')
    matrix.k.return_value = subprocess.CompletedProcess([], 0, metrics(**values), '')
    return resilience.create_samples(matrix)


class ControllerFixture:
    def __init__(self):
        release = {'meta.helm.sh/release-name':'gp-envelope', 'meta.helm.sh/release-namespace':'gp-envelope-system'}
        self.meta = {'name':'controller', 'namespace':'gp-envelope-system', 'annotations':release, 'uid':'controller-uid',
                     'generation':1}
        self.spec = {'replicas':1, 'template':{'metadata':{'labels':{'controller':'fixture'}}}}
        self.patches = []

    def get(self, resource, *_args):
        obj = {'metadata':self.meta, 'spec':self.spec, 'status':{'replicas':self.spec['replicas'],
               'readyReplicas':self.spec['replicas'], 'observedGeneration':self.meta['generation']}}
        if resource == 'deployments':
            return {'items':[copy.deepcopy(obj)]}
        if resource == 'deployment':
            return copy.deepcopy(obj)
        if resource == 'service':
            return {'metadata':{**self.meta,'uid':'service-uid'}, 'spec':{'selector':{'controller':'fixture'}}}
        if resource == 'replicasets':
            return {'items':[{'metadata':{'uid':'rs-uid','ownerReferences':[{'controller':True,'kind':'Deployment','uid':'controller-uid'}]}}]}
        if resource == 'pods':
            pod = {'metadata':{'uid':'pod-uid','labels':{'controller':'fixture'},'ownerReferences':[
                {'controller':True,'kind':'ReplicaSet','uid':'rs-uid'}]}}
            if getattr(self,'terminating',False):
                pod['metadata']['deletionTimestamp'] = 'now'
            return {'items':[pod] if self.spec['replicas'] or getattr(self,'terminating',False) else []}
        if resource == 'endpointslices.discovery.k8s.io':
            return {'items':[{'endpoints':[{'conditions':{'ready':True}}] if self.spec['replicas'] else []}]}
        raise AssertionError(resource)

    def system_get(self, resource, name=None):
        resource = {'services':'service','endpointslices':'endpointslices.discovery.k8s.io'}.get(resource, resource)
        if resource == 'deployments' and name:
            resource = 'deployment'
        return self.get(resource)

    def k(self, *args):
        patch_ops = json.loads(args[-1])
        if patch_ops[:2] != [{'op':'test','path':'/metadata/uid','value':self.meta['uid']},
                             {'op':'test','path':'/spec','value':self.spec}]:
            raise AssertionError('Missing preconditions on the exact Deployment')
        update = patch_ops[2]
        self.assert_patch(update)
        self.spec = {**self.spec, 'replicas':update['value']}
        self.meta['generation'] += 1
        self.patches.append(self.spec['replicas'])
        return result()

    @staticmethod
    def assert_patch(operation):
        if operation != {'op':'replace','path':'/spec/replicas','value':operation['value']}:
            raise AssertionError('Changed additional controller state')


class ResilienceTests(unittest.TestCase):
    def test_recovery_keeps_first_result_and_never_retries_semantic_or_unknown_errors(self):
        semantic = ('admission webhook "policy.sigstore.dev" denied the request: validation failed: '
                    'failed policy: gp-envelope-a: failed evaluating rego policy for type results: policy is not compliant')
        refused = ('failed calling webhook "policy.sigstore.dev": Post "https://webhook.gp-envelope-system.svc:443/validate": '
                   'dial tcp 10.96.5.2:443: connect: connection refused')
        service = {'spec':{'clusterIP':'10.96.5.2','ports':[{'port':443}]}}
        for message, observed, control, cause in [
                (semantic, 'POLICY_REJECTED', 'policy.sigstore.dev', 'policy is not compliant'),
                (refused, 'INTEGRATION_ERROR', 'apiserver/webhook-endpoints', 'connection refused'),
                ('unexpected private string', 'INTEGRATION_ERROR', 'unattributed', 'unattributed')]:
            with self.subTest(case=control):
                matrix = Mock(webhook='policy.sigstore.dev')
                matrix.cip = {'metadata':{'name':'gp-envelope-a'}}
                matrix.diagnostic = resilience.short_diagnostic
                with patch.object(resilience, 'probe', return_value=result(7, message)) as call:
                    with self.assertRaisesRegex(RuntimeError,'controller-restored'):
                        resilience.after_restore(matrix, 'controller-restored', service)
                self.assertEqual(call.call_count, 1)
                self.assertEqual(call.call_args.args, (matrix, 'controller-restored'))
                row = matrix.record.call_args.args
                self.assertEqual(row[:4],('controller-restored','ACCEPT',observed,control))
                for detail in ('phase=recovery', 'Pod CREATE', 'exit=7', 'attempt=1', 'elapsedMs=', cause):
                    self.assertIn(detail, row[4])

    def test_only_exact_restored_socket_refusal_can_recover_and_preserves_every_attempt(self):
        import contextlib
        import io
        service = {'spec':{'clusterIP':'10.96.5.2','ports':[{'port':443}]}}
        refusal = ('Error from server (InternalError): error when creating "STDIN": Internal error occurred: '
                   'failed calling webhook "policy.sigstore.dev": failed to call webhook: '
                   'Post "https://webhook.gp-envelope-system.svc:443/validate?timeout=10s": '
                   'dial tcp 10.96.5.2:443: connect: connection refused')
        matrix = Mock(webhook='policy.sigstore.dev')
        matrix.cip = {'metadata':{'name':'gp-envelope-a'}}
        matrix.diagnostic = resilience.short_diagnostic
        for stderr in (refusal.replace('10.96.5.2','10.96.5.3'), refusal+' unrelated', refusal+' x509'):
            self.assertFalse(resilience.restored_socket_refused(matrix, result(1,stderr), service))
        trace = io.StringIO()
        with patch.object(resilience, 'probe', side_effect=[result(1,refusal), result(0,'')]) as call, \
                patch.object(resilience.time, 'sleep') as pause, contextlib.redirect_stdout(trace):
            resilience.after_restore(matrix, 'controller-restored', service)
        pause.assert_called_once_with(1)
        self.assertEqual(call.call_count, 2)
        records = [json.loads(line) for line in trace.getvalue().splitlines()]
        self.assertEqual([(r['attempt'],r['exit'],r['observed']) for r in records],
                         [(1,1,'INTEGRATION_ERROR'),(2,0,'ACCEPT')])
        self.assertIn('connection refused',records[0]['cause'])
        self.assertIn('after initial connection refusal', matrix.record.call_args.args[-1])
        with patch.object(resilience, 'probe', return_value=result(1,refusal)) as call, \
                patch.object(resilience.time,'sleep'), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(RuntimeError):
                resilience.after_restore(matrix, 'controller-restored', service)
            self.assertEqual(call.call_count, 4)

    def test_late_acceptance_is_recorded_outside_the_recovery_budget(self):
        import contextlib
        import io
        matrix = Mock()
        with patch.object(resilience, 'probe', return_value=result(0,'')), \
                patch.object(resilience.time, 'monotonic', side_effect=[10, 10, 23]), \
                contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError,'outside 12-second'):
                resilience.after_restore(matrix, 'controller-restored', {'spec':{}})
        self.assertEqual(matrix.record.call_args.args[2:4], ('INTEGRATION_ERROR','recovery-deadline'))

    def test_outage_requires_named_hook_and_verified_service_socket(self):
        service = {'spec':{'clusterIP':'10.96.5.2', 'ports':[{'port':443}]}}
        prefix = 'failed calling webhook "policy.sigstore.dev": failed to call webhook: '
        url = 'Post "https://webhook.gp-envelope-system.svc:443/validate?timeout=25s": '
        refusal = 'dial tcp 10.96.5.2:443: connect: connection refused'
        check = lambda text:resilience.endpoint_failure(text, 'policy.sigstore.dev', service)
        self.assertTrue(check(prefix + 'no endpoints available for service "webhook"'))
        self.assertTrue(check(prefix + url + refusal))
        self.assertFalse(check(prefix + url + refusal.replace('10.96.5.2','10.96.5.3')))
        self.assertFalse(check(prefix.replace('policy.sigstore.dev','other') + url + refusal))
        self.assertFalse(check(prefix + url + 'context deadline exceeded'))

    def test_zero_endpoint_drain_waits_for_terminating_pod_before_total_outage(self):
        matrix = ControllerFixture()
        phases = []
        def drain():
            matrix.terminating = True
            phases.append('draining')
        def finish(_):
            phases.append('waited-for-pod-uid')
            matrix.terminating = False
        with patch.object(resilience.time,'sleep',side_effect=finish):
            with resilience.stopped_controller(matrix, drain):
                self.assertEqual(matrix.get('pods')['items'], [])
                phases.append('stopped')
        self.assertEqual(phases,['draining','waited-for-pod-uid','stopped'])
        self.assertEqual(matrix.patches,[0,1])

    def test_service_selector_cannot_adopt_foreign_pod(self):
        matrix = ControllerFixture()
        deployment = matrix.get('deployment')
        service = matrix.get('service')
        old = matrix.get
        def changed(resource,*args):
            if resource == 'pods':
                return {'items':[{'metadata':{'uid':'foreign','labels':{'controller':'fixture'}}}]}
            return old(resource,*args)
        matrix.get = changed
        with self.assertRaisesRegex(RuntimeError,'Pod ownership'):
            resilience.serving_pods(matrix,deployment,service,set())

    def test_controller_recovery_after_interruption(self):
        matrix = ControllerFixture()
        original = copy.deepcopy(matrix.spec)
        with self.assertRaisesRegex(ValueError, 'interrupted'):
            with resilience.stopped_controller(matrix):
                self.assertEqual(matrix.spec['replicas'], 0)
                raise ValueError('interrupted')
        self.assertEqual(matrix.patches, [0, 1])
        self.assertEqual(matrix.spec, original)

    def test_foreign_replacement_is_never_scaled(self):
        matrix = ControllerFixture()
        with self.assertRaisesRegex(RuntimeError, 'identity changed'):
            with resilience.stopped_controller(matrix):
                matrix.meta['uid'] = 'another-controller'
        self.assertEqual(matrix.patches, [0])

    def test_registry_recovery_uses_same_owned_id_for_loopback_and_pause(self):
        for pause in (False, True):
            with self.subTest(pause=pause), tempfile.TemporaryDirectory() as output:
                matrix = Mock(image='10.1.2.3:5000/example@sha256:example')
                matrix.state = Path(output)
                original = '{"http":{"address":"0.0.0.0","port":"5000"},"storage":{"rootDirectory":"/var/lib/registry"}}'
                configs = []
                identifier = 'a' * 64
                (matrix.state / 'state.json').write_text(json.dumps({'registry':'owned', 'ownedContainers':{'owned':identifier}}))
                state = {'Status':'running'}
                info = {'State':state, 'NetworkSettings':{'Networks':{'kind':{'IPAddress':'10.1.2.3'}}},
                        'HostConfig':{'AutoRemove':False, 'RestartPolicy':{'Name':'no'}}}
                order = []
                def restart(_matrix):
                    order.append('restart')
                    self.assertEqual(state['Status'], 'running')
                    return nullcontext()
                def ready(_matrix, case, _original):
                    order.append('ready')
                    self.assertEqual(case, 'deadline-webhook-ready' if pause else 'registry-webhook-ready')
                    self.assertEqual(state['Status'], 'running')
                    return True
                def docker(*args):
                    order.append(args[1])
                    self.assertEqual(args[0], 'docker')
                    if args[1] == 'cp':
                        target = identifier + ':/etc/zot/config.json'
                        if args[2] == target:
                            Path(args[3]).write_text(original)
                        else:
                            self.assertEqual(args[3], target)
                            self.assertEqual(state['Status'], 'exited')
                            configs.append(Path(args[2]).read_text())
                        return result()
                    self.assertEqual(args[-1], identifier)
                    state['Status'] = {'stop':'exited','pause':'paused','start':'running','unpause':'running'}[args[1]]
                    return result()
                with patch.dict(os.environ, GP_RUN_PRIVATE=output), patch.object(resilience, 'container', return_value=info), \
                        patch.object(resilience,'run',side_effect=docker) as commands, \
                        patch.object(resilience,'original_fixture') as verified, patch.object(resilience, 'stopped_controller', side_effect=restart), \
                        patch.object(resilience,'controller_configuration'), patch.object(resilience,'registry_webhook_ready',side_effect=ready):
                    with self.assertRaisesRegex(ValueError, 'interrupted'):
                        with resilience.interrupted_registry(matrix, pause=pause):
                            self.assertEqual(state['Status'], 'paused' if pause else 'running')
                            if not pause:
                                self.assertEqual(json.loads(configs[0]), {**json.loads(original),
                                                  'http':{'address':'127.0.0.1','port':'5000'}})
                            raise ValueError('interrupted')
                self.assertEqual(state['Status'], 'running')
                self.assertEqual(verified.call_count, 2)
                operations = ['pause','unpause'] if pause else ['cp','stop','cp','start','stop','cp','start']
                self.assertEqual(order, ['restart', 'ready', *operations])
                if not pause:
                    self.assertEqual(configs[1], original)
                self.assertEqual(list(matrix.state.iterdir()), [matrix.state/'state.json'])
                if not pause:
                    matrix.image = '10.1.2.4:5000/example@sha256:example'
                    configs.clear()
                    with patch.dict(os.environ, GP_RUN_PRIVATE=output), patch.object(resilience, 'container', return_value=info), \
                            patch.object(resilience,'run',side_effect=docker):
                        with self.assertRaisesRegex(RuntimeError, 'address or state changed'):
                            with resilience.loopback_registry(matrix, identifier, 'owned'):
                                self.fail('Changed address reached admission')
                    self.assertEqual(configs[-1], original)
                    self.assertEqual(state['Status'], 'running')
                with patch.object(resilience,'container',return_value=info), patch.object(resilience,'run') as command, \
                        patch.object(resilience,'original_fixture'), patch.object(resilience,'stopped_controller',side_effect=restart), \
                        patch.object(resilience,'controller_configuration'), patch.object(resilience,'registry_webhook_ready',return_value=False):
                    with resilience.interrupted_registry(matrix, pause=pause) as established:
                        self.assertFalse(established)
                    command.assert_not_called()

    def test_registry_readiness_proves_named_schema_and_original_policy_without_workload_admission(self):
        matrix = Mock(webhook='policy.sigstore.dev')
        policy = {'apiVersion':'policy.sigstore.dev/v1beta1', 'kind':'ClusterImagePolicy',
                  'metadata':{'name':'original', 'uid':'original-uid', 'resourceVersion':'42'},
                  'spec':{'images':[{'glob':'private@digest'}]}}
        matrix.cip = copy.deepcopy(policy)
        workload = {'name':matrix.webhook, 'failurePolicy':'Fail', 'clientConfig':{'caBundle':'fixture',
                    'service':{'name':'webhook','namespace':'gp-envelope-system','port':443,'path':'/verify'}}}
        original = {'webhook':('workload-uid',[workload])}
        schema = copy.deepcopy(workload)
        schema['name'] = resilience.CIP_VALIDATOR
        schema['clientConfig']['service']['path'] = '/validate-policy'
        matrix.get.side_effect = lambda resource, _: {'webhooks':[schema]} if resource == 'validatingwebhookconfiguration' else policy
        denied = result(1, f'admission webhook "{resilience.CIP_VALIDATOR}" denied the request: missing field(s): spec.images')
        accepted = subprocess.CompletedProcess(['fixture'], 0, json.dumps(policy), '')
        wrong = subprocess.CompletedProcess(['fixture'], 0, json.dumps({**policy,'spec':{}}), '')
        with patch.object(resilience,'controller_configuration', return_value=original):
            for responses, expected, why in [([denied, accepted],True,'prepared-policy-accepted'),
                                             ([denied, wrong],False,'identity-or-spec-mismatch'),
                                             ([result(1,'unknown secret ::error::')],False,'unattributed'),
                                             ([result(1,denied.stderr.replace(resilience.CIP_VALIDATOR,'elsewhere'))],False,'admission webhook'),
                                             ([result(0)],False,'accepted')]:
                with self.subTest(why=why):
                    matrix.k.reset_mock()
                    matrix.k.side_effect = responses
                    self.assertEqual(resilience.registry_webhook_ready(matrix,'registry-webhook-ready',original),expected)
                    self.assertEqual(matrix.k.call_count,len(responses))
                    self.assertTrue(all(call.kwargs['obj']['kind'] == 'ClusterImagePolicy'
                                        and '--dry-run=server' in call.args for call in matrix.k.call_args_list))
                    self.assertEqual(matrix.k.call_args_list[0].kwargs['obj']['spec']['images'], [])
                    if len(responses) == 2:
                        self.assertEqual(matrix.k.call_args_list[1].args[0], 'replace')
                        self.assertEqual(matrix.k.call_args_list[1].kwargs['obj'], policy)
                    row = matrix.record.call_args.args
                    self.assertEqual(row[3], 'sigstore/CIP-schema' if expected else 'unattributed')
                    self.assertIn(why,row[4])
                    self.assertNotIn('secret', row[4])
                    self.assertIn('phase=pre-interruption',row[4])
                    self.assertIn('elapsedMs=', row[4])
            schema['clientConfig']['service']['port'] = 444
            with self.assertRaisesRegex(RuntimeError,'share the verified'):
                resilience.registry_webhook_ready(matrix,'registry-webhook-ready',original)
        matrix.pod.assert_not_called()
        matrix.create.assert_not_called()

    def test_registry_fault_requires_exact_named_destination_and_keeps_safe_diagnostics(self):
        matrix = Mock(webhook='policy.sigstore.dev',image='10.1.2.3:5000/example@sha256:example')
        matrix.cip = {'metadata':{'name':'gp-test'}}
        denied = 'admission webhook "policy.sigstore.dev" denied the request: '
        dial = 'dial tcp 10.1.2.3:5000: connect: connection refused'
        cases = [(denied+dial,'INTEGRATION_ERROR','sigstore/owned-registry-transport','dial=owned-registry'),
                 (denied+dial.replace('10.1.2.3','10.1.2.4'),'INTEGRATION_ERROR','unattributed','dial=other'),
                 ('failed calling webhook "policy.sigstore.dev": context deadline exceeded',
                  'INTEGRATION_ERROR','unattributed','dial=absent'),
                 ('failed calling webhook "policy.sigstore.dev": '+dial,'INTEGRATION_ERROR','unattributed','webhook-call'),
                 (denied+'failed policy: gp-test failed evaluating rego policy for type results: policy is not compliant',
                  'POLICY_REJECTED',matrix.webhook,'policy is not compliant'),
                 ('secret ::error::','INTEGRATION_ERROR','unattributed','stderr fingerprint')]
        for message, observed, control, mark in cases:
            with self.subTest(control=control,mark=mark), \
                    patch.object(resilience,'interrupted_registry', return_value=nullcontext(True)), \
                    patch.object(resilience,'probe', return_value=result(1,message)), \
                    patch.object(resilience.time,'monotonic', side_effect=[100, 100.2]), \
                    patch.object(resilience,'after_restore') as restored:
                resilience.registry_outage(matrix)
                row = matrix.record.call_args.args
                self.assertEqual(row[:4],('registry-unavailable','INTEGRATION_ERROR',observed,control))
                self.assertIn('phase=registry-loopback operation=Pod-CREATE-dry-run exit=1 elapsedMs=200', row[4])
                self.assertIn(mark,row[4])
                self.assertNotRegex(row[4],r'10\.1\.2|secret|::error::')
                restored.assert_called_once_with(matrix,'registry-restored')

    def test_timeout_evidence_requires_server_identity_duration_and_endpoint(self):
        url = 'https://webhook.gp-envelope-system.svc:443/validate?timeout=10s'
        diagnostic = f'failed calling webhook "policy.sigstore.dev": Post "{url}": context deadline exceeded'
        variants = [(diagnostic, 10.1, 1, True), (diagnostic, 2, 1, False), (diagnostic, 10.1, 124, False),
                    (diagnostic.replace('policy.sigstore.dev','other.example'),10.1,1,False),
                    ('Client timed out waiting for apiserver',10.1,1,False)]
        for message, elapsed, code, attributed in variants:
            with self.subTest(message=message, elapsed=elapsed, code=code):
                matrix = Mock(webhook='policy.sigstore.dev')
                matrix.get.return_value = {'items':[{'webhooks':[{'name':matrix.webhook, 'failurePolicy':'Fail',
                    'timeoutSeconds':10, 'clientConfig':{'service':{'name':'webhook','namespace':'gp-envelope-system'}}}]}]}
                matrix.k.return_value = result(code, message)
                with patch.object(resilience, 'interrupted_registry', return_value=nullcontext(True)), \
                        patch.object(resilience, 'create_samples', side_effect=[sample(failed=3, seconds=15, calling=1),
                                                                               sample()]), \
                        patch.object(resilience.time, 'monotonic', side_effect=[100, 100 + elapsed]), \
                        patch.object(resilience, 'interrupt_client') as interrupt, \
                        patch.object(resilience, 'endpoint_ready', return_value=True), patch.object(resilience, 'after_restore'):
                    resilience.deadline_expired(matrix)
                self.assertEqual(matrix.record.call_args.args[3] != 'unattributed', attributed)
                self.assertEqual(interrupt.called, attributed)

    def test_deadline_is_a_positive_control_and_failed_recovery_is_never_retried(self):
        message = ('failed calling webhook "policy.sigstore.dev": Post '
                   '"https://webhook.gp-envelope-system.svc:443/validate?timeout=25s": context deadline exceeded')
        initial = sample(failed=3, seconds=0.1, calling=1)
        for last, expected in [(sample(), True), (initial, False), (sample(policy=3, calling=1), False),
                               (sample(seconds=0.101), False), (sample(seconds=100), False),
                               (sample(calling=1), False), (sample(failed=6, calling=4), False)]:
            matrix = Mock(webhook='policy.sigstore.dev')
            matrix.get.return_value = {'items':[{'webhooks':[{'name':matrix.webhook, 'failurePolicy':'Fail',
                'timeoutSeconds':25, 'clientConfig':{'service':{'name':'webhook','namespace':'gp-envelope-system'}}}]}]}
            matrix.k.return_value = result(1, message)
            matrix.diagnostic = resilience.short_diagnostic
            with self.subTest(sample=last), \
                    patch.object(resilience,'interrupted_registry',return_value=nullcontext(True)), \
                    patch.object(resilience,'create_samples',side_effect=[initial,last]), \
                    patch.object(resilience,'endpoint_ready',return_value=True), \
                    patch.object(resilience.time,'monotonic',side_effect=[100,125,126,126,127]), \
                    patch.object(resilience,'interrupt_client') as interrupt, \
                    patch.object(resilience,'probe',return_value=result(1, 'recovery failed')) as probe, \
                    self.assertRaisesRegex(RuntimeError,'timeout-restored'):
                resilience.deadline_expired(matrix)
            self.assertEqual(interrupt.called, expected)
            self.assertEqual(matrix.record.call_args_list[0].args[3] == 'apiserver/webhook-deadline', expected)
            self.assertEqual(matrix.record.call_args.args[2], 'INTEGRATION_ERROR')
            self.assertEqual(probe.call_count, 1)

    def test_interruption_requires_exact_validating_create_metrics(self):
        matrix = Mock(webhook='policy.sigstore.dev')
        data = metrics()
        matrix.k.return_value = subprocess.CompletedProcess([],0,data + '\n' +
            data.splitlines()[-1].replace(matrix.webhook, 'other.webhook'), '')
        self.assertEqual(resilience.create_samples(matrix).rejections,
                         {('no_error','403'):2, ('calling_webhook_error','503'):2})
        lines = data.splitlines()
        for invalid in (data+'\n'+lines[-1], data+'\n'+lines[1], data.replace('CREATE','UPDATE'),
                        data.replace('validating','admit'), data.replace('25.002','NaN'),
                        data.replace(matrix.webhook,'wrong.webhook'), data.replace('name=', 'extra="x",name='),
                        data.replace('503','601'), data.replace('403','403",rejection_code="403'),
                        data.replace('no_error','other'), data.replace('503"} 2', '503"} 1.5'),
                        *['\n'.join(lines[:i] + lines[i+1:]) for i in range(len(lines))]):
            matrix.k.return_value.stdout = invalid
            with self.assertRaises((KeyError, ValueError)):
                resilience.create_samples(matrix)

    def test_client_clock_stops_before_metrics_and_observation_stops_at_first_change(self):
        baseline = sample()
        # The webhook may record cancellation just after kubectl has returned.
        changed = baseline._replace(failed=5, failed_seconds=baseline.failed_seconds + 4.125)
        for delayed, first_change, expected_ms in [(False, 5, 5000), (True, 4.5, 4500), (False, 5.9999, 5999)]:
            matrix = Mock()
            matrix.pod.return_value = {'metadata':{'name':'dry-run','namespace':'tfm-golden'}}
            matrix.get.return_value = {'metadata':{'uid':'a','generation':1},'spec':{}}
            matrix.k.return_value = result()
            clock = Mock(return_value=10)
            def create(*args, **kwargs):
                clock.return_value += 4
                return result(124, 'Client timed out waiting for apiserver')
            matrix.create.side_effect = create
            readings = iter(([(4.125, baseline)] if delayed else []) +
                            [(first_change, changed), (7, changed)])
            def scrape(_):
                offset, current = next(readings)
                clock.return_value = 10 + offset
                return current
            with self.subTest(delayed=delayed, observed=first_change), \
                    patch.object(resilience.time, 'monotonic', clock), \
                    patch.object(resilience.time, 'sleep') as sleep, \
                    patch.object(resilience, 'create_samples', side_effect=scrape), \
                    patch.object(resilience, 'endpoint_ready', return_value=True):
                resilience.interrupt_client(matrix, 6, baseline)
                self.assertEqual(sleep.call_count, int(delayed))
                interrupted = matrix.record.call_args_list[0].args
                self.assertEqual(interrupted[3], 'apiserver/interrupted-pod-create')
                self.assertIn(f'clientElapsedMs=4000 webhookMs=4125 observationElapsedMs={expected_ms} ', interrupted[4])

    def test_slow_scrape_cannot_mask_early_return_or_missing_observation(self):
        baseline = sample()
        changed = sample(failed=5, seconds=29)
        matrix = Mock()
        matrix.pod.return_value = {'metadata':{'name':'dry-run','namespace':'tfm-golden'}}
        matrix.get.return_value = {'metadata':{'uid':'a','generation':1},'spec':{}}
        matrix.create.return_value = result(124, 'Client timed out waiting for apiserver')
        matrix.k.return_value = result()
        for last, client, observed in [(changed, 3.9999, 4.5), (changed, 4.5, 4.1),
                                       (changed, 4, 25), (baseline, 4, 10)]:
            with self.subTest(client=client, observed=observed), \
                    patch.object(resilience.time, 'monotonic', side_effect=[0, client, observed]), \
                    patch.object(resilience, 'create_samples', return_value=last), \
                    patch.object(resilience, 'endpoint_ready', return_value=True):
                resilience.interrupt_client(matrix, 25, baseline)
                interrupted = matrix.record.call_args_list[-2].args
                self.assertEqual(interrupted[3], 'unattributed')
                if last == baseline:
                    self.assertIn('observationElapsedMs=unknown', interrupted[4])

    def test_cancelled_client_needs_one_slow_call_no_accept_and_intact_workload(self):
        base = sample()
        cancelled = sample(failed=5, seconds=29)
        def extra(kind, code):
            return cancelled._replace(rejections={**base.rejections, (kind, code):1})
        for last, code, changed, present, valid in (
                (cancelled,124,False,'',True), (cancelled._replace(failed=6),124,False,'',False),
                (cancelled._replace(accepted=22),124,False,'',False),
                (cancelled._replace(accepted_seconds=1),124,False,'',False),
                (cancelled._replace(failed_seconds=25.1),124,False,'',False),
                (cancelled._replace(failed_seconds=50),124,False,'',False),
                (cancelled._replace(started=1),124,False,'',False),
                (sample(failed=5,seconds=29,policy=3),124,False,'',False),
                (sample(failed=5,seconds=29,calling=3),124,False,'',False),
                (sample(failed=5,seconds=29,policy=1,calling=3),124,False,'',False),
                (extra('no_error','400'),124,False,'',False),
                (extra('apiserver_internal_error','0'),124,False,'',False),
                (extra('calling_webhook_error','500'),124,False,'',False),
                (cancelled,1,False,'',False), (cancelled,124,True,'',False),
                (cancelled,124,False,'pod/unexpected',False)):
            matrix = Mock()
            matrix.pod.return_value = {'metadata':{'name':'dry-run','namespace':'tfm-golden'}}
            deployment = {'metadata':{'uid':'a','generation':1},'spec':{}}
            matrix.get.side_effect = [deployment,dict(deployment,spec={'replicas':2}) if changed else deployment]
            matrix.create.return_value = result(code, 'Client timed out waiting for apiserver')
            matrix.k.return_value = subprocess.CompletedProcess([],0,present,'')
            with self.subTest(last=last, code=code, changed=changed, present=present), \
                    patch.object(resilience, 'create_samples', return_value=last), \
                    patch.object(resilience.time, 'monotonic', side_effect=[10,14,14.2]), \
                    patch.object(resilience, 'endpoint_ready', return_value=True):
                resilience.interrupt_client(matrix,25,base)
            matrix.create.assert_called_once_with(matrix.pod.return_value, actor=True, timeout=4)
            interrupted, intact = matrix.record.call_args_list
            self.assertEqual(interrupted.args[3]=='apiserver/interrupted-pod-create', valid)
            self.assertEqual(intact.args[2]=='ACCEPT', not (changed or present))
            if valid:
                self.assertIn('accepted=0 rejectionSeries=2 changed=none', interrupted.args[4])

    def test_late_counter_increment_prevents_attribution_even_after_duration_matches(self):
        matrix = Mock(webhook='policy.sigstore.dev')
        matrix.pod.return_value = {'metadata':{'name':'dry-run','namespace':'tfm-golden'}}
        matrix.get.return_value = {'metadata':{'uid':'a','generation':1},'spec':{}}
        matrix.create.return_value = result(124, 'Client timed out waiting for apiserver')
        matrix.k.side_effect = [subprocess.CompletedProcess([],0,metrics(failed=5,seconds=29),''),
                                result(), subprocess.CompletedProcess([],0,metrics(failed=5,seconds=29,policy=3),'')]
        with patch.object(resilience.time, 'monotonic', side_effect=[10,14,14.2]), \
                patch.object(resilience, 'endpoint_ready', return_value=True):
            resilience.interrupt_client(matrix,25,sample())
        self.assertEqual(matrix.record.call_args_list[0].args[3], 'unattributed')

    def test_invalid_cip_is_submitted_as_admin_dry_run_and_remains_separate_from_workload(self):
        matrix = Mock()
        matrix.cip = {'apiVersion':'policy.sigstore.dev/v1beta1', 'spec':{'images':[{'glob':'private@digest'}]}}
        matrix.k.return_value = result(1, 'admission webhook "validating.clusterimagepolicy.sigstore.dev" denied the request: missing field(s): spec.images')
        original = copy.deepcopy(matrix.cip)
        resilience.invalid_policy(matrix)
        self.assertEqual(matrix.cip, original)
        self.assertIn('--dry-run=server', matrix.k.call_args.args)
        self.assertEqual(matrix.k.call_args.kwargs['obj']['spec']['images'], [])
        self.assertEqual(matrix.record.call_args.args[2:4], ('POLICY_REJECTED', 'sigstore/CIP-schema'))


class RetirementDrillTests(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location('envelope_retirement',
            Path(__file__).parents[1] / 'integration/experimental-envelope-retirement.py')
        self.drill = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.drill)

    def test_refuses_foreign_recovery_path(self):
        receipt = {'runId': 'delivery-' + 'a' * 32, 'retained': True, 'recoveryDirectory': '/foreign'}
        with patch.object(self.drill, 'observe', return_value=(143, receipt, receipt['runId'], 1)) as observe:
            with self.assertRaisesRegex(ValueError, 'Recovery path differs'):
                self.drill.drill()
        self.assertEqual(observe.call_count, 1)

    def test_expected_signal_without_retained_resources_cannot_pass_drill(self):
        with patch.object(self.drill, 'observe', return_value=(143, {'retained': False}, None, 1)):
            with self.assertRaisesRegex(ValueError, 'did not retain'):
                self.drill.drill()


if __name__ == '__main__':
    unittest.main()
