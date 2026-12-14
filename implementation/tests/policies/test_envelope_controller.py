"""Ownership, runtime pinning and fail-closed installer checks without a cluster."""
import copy
import io
import importlib.util
import json
import subprocess
from pathlib import Path
import unittest
import tarfile
import tempfile
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location('envelope_controller', ROOT / 'src/envelope-controller.py')
backend = importlib.util.module_from_spec(spec)
spec.loader.exec_module(backend)


class EnvelopeControllerTests(unittest.TestCase):
    def test_running_controller_cannot_use_another_service_account(self):
        self.pod['spec']['serviceAccountName'] = 'default'
        with self.assertRaisesRegex(ValueError, 'service account'):
            backend.check_pod(self.pod, self.version)

    def test_roles_reject_wildcards_extra_rights_aggregation_and_wrong_scope(self):
        role = {'rules': [{'apiGroups':[''], 'resources':['secrets'], 'verbs':['get']}]}
        backend.check_role(role, role['rules'])
        with self.assertRaises(ValueError):
            backend.check_role(dict(role, aggregationRule={}), role['rules'])
        for key in ('apiGroups', 'resources', 'verbs'):
            expanded = copy.deepcopy(role)
            expanded['rules'][0][key].append('*')
            with self.subTest(key=key), self.assertRaises(ValueError):
                backend.check_role(expanded, expanded['rules'])
        writer = {'rules':[{'apiGroups':[group], 'resources':[name],
                            'verbs':['get','list','watch','create','update','patch']}
                           for group,name in [('', 'pods'), ('apps', 'deployments')]]}
        backend.check_writer(writer)
        for extra in ({'resources':['pods','secrets']}, {'apiGroups':['apps']}, {'verbs':['*']},
                      {'resourceNames':['another']}):
            changed = copy.deepcopy(writer)
            changed['rules'][0].update(extra)
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                backend.check_writer(changed)

    def test_inherited_discovery_roles_cannot_grant_resource_access(self):
        rules = [{'verbs':['get'],'nonResourceURLs':['/apis/*']},
                 {'verbs':['create'],'apiGroups':['authentication.k8s.io'],'resources':['selfsubjectreviews']}]
        backend.check_bootstrap({'rules':rules})
        for extra in ({'verbs':['*'],'nonResourceURLs':['/apis/*']},
                      {'verbs':['get'],'nonResourceURLs':['/*']},
                      {'verbs':['get'],'apiGroups':[''],'resources':['secrets']},
                      {'verbs':['create'],'apiGroups':['authorization.k8s.io'],'resources':['subjectaccessreviews']}):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                backend.check_bootstrap({'rules':rules+[extra]})

    def test_bindings_include_both_scopes_and_exclude_indirect_grants(self):
        def binding(namespace, name, subject_ns, account):
            return {'metadata':{'name':name, 'namespace':namespace},
                    'roleRef':{'name':name, 'apiGroup':'rbac.authorization.k8s.io',
                               'kind':'Role' if namespace else 'ClusterRole'},
                    'subjects':[{'kind':'ServiceAccount', 'namespace':subject_ns, 'name':account}]}
        controller = binding('',backend.ROLE,backend.SYSTEM,backend.ROLE)
        local = binding(backend.SYSTEM,backend.ROLE,backend.SYSTEM,backend.ROLE)
        actor = binding(backend.WORKLOAD,'deployment-writer',backend.WORKLOAD,'deployer')
        discovery = binding('', 'system:discovery', '', '')
        discovery['subjects'] = [{'kind':'Group','name':'system:authenticated','apiGroup':'rbac.authorization.k8s.io'}]
        cluster, namespaced = [controller,discovery], [local,actor]
        self.assertEqual(backend.check_bindings(cluster, namespaced), {'system:discovery'})
        with self.assertRaises(ValueError):
            backend.check_bindings(cluster+[local], [actor])
        for bad in ([actor], [local], [local,actor,actor],
                    [dict(local, roleRef=controller['roleRef']),actor],
                    [dict(local, subjects=actor['subjects']),actor],
                    [local,dict(actor, subjects=actor['subjects']+local['subjects'])]):
            with self.assertRaises(ValueError):
                backend.check_bindings(cluster, bad)
        for subject in ({'kind':'Group','name':'system:serviceaccounts:'+backend.WORKLOAD},
                        {'kind':'Group','name':'system:authenticated'},
                        {'kind':'User','name':'system:serviceaccount:'+backend.SYSTEM+':'+backend.ROLE},
                        {'kind':'ServiceAccount','name':'default','namespace':backend.WORKLOAD}):
            extra = dict(binding('elsewhere','extra','',''), subjects=[subject])
            with self.subTest(subject=subject), self.assertRaises(ValueError):
                backend.check_bindings(cluster, namespaced+[extra])
        with self.assertRaises(ValueError):
            backend.check_bindings([controller,dict(discovery,roleRef=controller['roleRef'])],namespaced)

    def test_effective_review_requires_unambiguous_api_decision(self):
        cluster = object.__new__(backend.Cluster)
        for status in ({}, {'allowed':0}, {'allowed':True}, {'allowed':False,'evaluationError':'incomplete'}):
            def response(*args, data, **kwargs):
                return json.dumps(dict(json.loads(data),status=status))
            cluster.k = response
            with self.subTest(status=status), self.assertRaisesRegex(ValueError,'access review'):
                cluster.review_access('workload','get','secrets',backend.SYSTEM)
        for malformed in ([], {'status':'wrong type'}):
            cluster.k = Mock(return_value=json.dumps(malformed))
            with self.assertRaisesRegex(ValueError, 'access review'):
                cluster.review_access('controller','get','secrets',backend.SYSTEM,allowed=True)
        cluster.k = Mock(side_effect=RuntimeError('transport failure'))
        with self.assertRaisesRegex(RuntimeError,'transport failure'):
            cluster.review_access('deployer','create','pods',backend.SYSTEM)

    def test_review_uses_owned_admin_and_service_account_groups_without_reading_secrets(self):
        cluster = object.__new__(backend.Cluster)
        seen = set()
        def response(*args, data, **kwargs):
            request = json.loads(data)
            spec = request['spec']
            kind = request['kind']
            self.assertEqual(args, ('create','--raw','/apis/authorization.k8s.io/v1/'+kind.lower()+'s','-f','-'))
            attr = spec['resourceAttributes']
            user, action = spec.get('user'), (attr['verb'], attr['resource'], attr.get('namespace'))
            if user:
                self.assertEqual(kind,'SubjectAccessReview')
                self.assertEqual(set(spec['groups']),{'system:authenticated','system:serviceaccounts',
                                 'system:serviceaccounts:'+user.split(':')[2]})
                seen.add((user,action))
                allow = ((user.endswith(':deployer') and action[1] in ('pods','deployments') and action[2]==backend.WORKLOAD)
                         or (user.endswith(':'+backend.ROLE) and (action[1] in ('clusterimagepolicies','trustroots') and
                             action[0] in ('patch','update') or action[1]=='secrets' and
                             (action[0]=='get' or action[2]==backend.SYSTEM))))
            else:
                self.assertEqual(kind,'SelfSubjectAccessReview')
                allow = True
            return json.dumps(dict(request,status={'allowed':allow}))
        cluster.k = response
        counts = cluster.review_permissions()
        self.assertEqual(set(counts), {'installer','preparer','controller','deployer','workload'})
        for ns, name in [(backend.SYSTEM,backend.ROLE),(backend.WORKLOAD,'deployer'),(backend.WORKLOAD,'default')]:
            user = 'system:serviceaccount:'+ns+':'+name
            for action in [('get','secrets',backend.WORKLOAD), ('bind','clusterroles',None),
                           ('impersonate','users',None), ('escalate','clusterroles',None),
                           ('patch','clusterimagepolicies',None), ('patch','validatingadmissionpolicies',None)]:
                self.assertIn((user,action),seen)

    def test_foreign_replacement_is_rejected_before_policy_creation(self):
        controller = object.__new__(backend.Cluster)
        controller.state = dict(imageRepository='fixture', digest='sha256:' + 'a'*64, ownedContainers={'registry':'a'*64},
                                cluster='owned', private='own', registry='local', registryNetwork='kind',
                                identity='local-development-key', mode='local')
        for field in ('cluster', 'private', 'registry', 'registryNetwork', 'identity', 'mode', 'ownedContainers'):
            replacement = {**controller.state, 'digest':'sha256:' + 'b'*64, field:'foreign'}
            with self.assertRaisesRegex(ValueError, 'invalid replacement receipt'):
                controller.install_selected_policy({}, replacement)

    def setUp(self):
        self.run_id = 'delivery-' + 'f' * 32
        self.cluster = 'tfm-' + self.run_id
        self.registry = 'tfm-zot-' + self.run_id
        self.node_name = self.cluster + '-control-plane'
        self.receipt = {'runId': self.run_id, 'mode': 'development', 'privateDirectory': '/private'}
        self.state = {'mode': 'local', 'profile': 'delivery-v1', 'private': '/private', 'cluster': self.cluster,
                      'registry': self.registry, 'registryNetwork': 'kind',
                      'ownedContainers': {self.node_name: 'a' * 64, self.registry: 'b' * 64},
                      'imageRepository': '172.18.0.3:5000/quotes-node-' + self.run_id}
        self.node = {'Id': 'a' * 64, 'Name': '/' + self.node_name, 'State': {'Running': True},
                     'Config': {'Labels': {'io.x-k8s.kind.cluster': self.cluster, 'io.x-k8s.kind.role': 'control-plane'}}}
        self.container = {'Id': 'b' * 64, 'Name': '/' + self.registry, 'State': {'Running': True},
                          'Config': {'Labels': {'tfm.lab': self.cluster}},
                          'NetworkSettings': {'Networks': {'kind': {'IPAddress': '172.18.0.3'}}}}
        self.pod = {'spec': {'serviceAccountName':backend.ROLE, 'containers': [{'name': 'webhook', 'image': backend.IMAGE}]},
                    'status': {'containerStatuses': [{'name': 'webhook', 'ready': True, 'imageID': backend.REPO + '@' + backend.PLATFORM}]}}
        self.version = json.dumps({'gitVersion': backend.BINARY_VERSION, 'gitCommit': backend.COMMIT, 'platform': 'linux/amd64'}, indent=2)

    def test_readiness_uses_exact_native_denial_and_preserves_ambiguous_failures(self):
        message = ("Error from server (Forbidden): ValidatingAdmissionPolicy 'gp-envelope-deployments' "
                   "with binding 'gp-envelope-deployments' denied request: "
                   "RUNTIME: restricted namespaces and RuntimeDefault seccomp required")
        classify = lambda code, text: backend.readiness_report('native-readiness-negative', code, text)
        self.assertEqual(classify(1,message)['control'],'gp-envelope-deployments')
        for wrong in [message.replace("binding 'gp-envelope-deployments'", "binding 'other'"),
                      message + ' admission webhook "other" denied the request', message + '\n' + message]:
            report = classify(1,wrong)
            self.assertEqual((report['control'],report['observed']),('unattributed','INTEGRATION_ERROR'))
        self.assertEqual(classify(0,message)['observed'],'ACCEPT')

    def test_readiness_cli_checks_negative_result_before_accepting_positive(self):
        command = ['python3', str(ROOT/'src/envelope-controller.py'), 'diagnose', 'native-readiness-negative']
        for code, text in [(0,''),(1,'Internal error occurred: connection refused'),(1,'x' * 8193)]:
            proc = subprocess.run(command + [str(code)],input=text,text=True,capture_output=True)
            self.assertNotEqual(proc.returncode,0)
            report = json.loads(proc.stderr.removeprefix('Experimental admission '))
            self.assertEqual(report['exit'],code)
            self.assertEqual(report['operation'],'native-readiness-negative')

    def test_shell_step_preserves_command_status_without_echoing_credentials(self):
        with tempfile.TemporaryDirectory() as work:
            script = 'source "$1"; engine_root=$2; envelope_stderr="$3/private"; target() { echo "failed calling webhook: connection refused Bearer secret ::warning::injected" >&2; return 33; }; envelope_checked_step authorized-readiness-positive target'
            proc = subprocess.run(['bash','-c',script,'test',str(ROOT/'src/lib/local-delivery.sh'),
                                   str(ROOT/'src'),work],capture_output=True,text=True)
            self.assertEqual(proc.returncode,33)
            self.assertEqual(proc.stdout,'')
            report = json.loads(proc.stderr.removeprefix('Experimental admission '))
            self.assertEqual((report['operation'],report['exit'],report['observed']),
                             ('authorized-readiness-positive',33,'INTEGRATION_ERROR'))
            self.assertIn('connection refused',report['diagnostic'])
            for secret in ('Bearer','secret','::warning','injected'):
                self.assertNotIn(secret,proc.stderr)

    def test_installer_reports_verb_with_safe_stderr_and_bounded_timeout(self):
        cmd = ['kubectl','--kubeconfig','/private','patch','deployment','-p','private patch']
        failure = subprocess.CompletedProcess(cmd,7,b'',b'connection refused; token=private')
        with patch.object(backend.subprocess,'run',return_value=failure), self.assertRaises(RuntimeError) as raised:
            backend.run(*cmd)
        self.assertEqual(str(raised.exception),'kubectl-patch exit=7 connection refused')
        with patch.object(backend.subprocess,'run',side_effect=subprocess.TimeoutExpired(cmd,5)), self.assertRaises(RuntimeError) as raised:
            backend.run(*cmd,timeout=5)
        self.assertEqual(str(raised.exception),'kubectl-patch exit=124 timed out after 5s')

    def test_official_download_retries_only_observed_transient_outcomes(self):
        data = b'official pinned fixture'
        digest = backend.hashlib.sha256(data).hexdigest()
        component = 'sigstore-trusted-root.json'
        cases = [
            ([(22,503),(22,429),(0,200)], True, ['retry','retry','verified']),
            ([(7,0),(28,0),(0,200)], True, ['retry','retry','verified']),
            ([(22,504)] * 3, False, ['retry','retry','failed']),
            ([(22,403)], False, ['failed']), ([(22,404)], False, ['failed']),
            ([(60,0)], False, ['failed']), ([(0,206)], False, ['failed']),
            ([(0,200)], False, ['checksum-mismatch'])]
        for replies, success, outcomes in cases:
            with self.subTest(replies=replies, outcomes=outcomes), tempfile.TemporaryDirectory() as work:
                destination = Path(work)/component
                attempts = iter(replies)
                def respond(command, **kwargs):
                    self.assertEqual(command[0:2], ['curl','--disable'])
                    self.assertEqual(command[-1], backend.ROOT_URL)
                    self.assertNotIn('--retry', command)
                    body = Path(command[command.index('--output')+1])
                    code, http = next(attempts)
                    body.write_bytes(data if not code and outcomes[-1] != 'checksum-mismatch' else b'partial')
                    return subprocess.CompletedProcess(command, code, f'{http:03d}'.encode(),
                                                       b'untrusted token ::warning::payload')
                with patch.object(backend.subprocess,'run',side_effect=respond) as run, \
                        patch.object(backend.time,'sleep') as delay, \
                        patch.object(backend.sys,'stderr', new_callable=io.StringIO) as log:
                    if success:
                        self.assertEqual(backend.fetch_verified(backend.ROOT_URL,digest,destination),data)
                        self.assertEqual(destination.read_bytes(),data)
                    else:
                        with self.assertRaises((ValueError,RuntimeError)):
                            backend.fetch_verified(backend.ROOT_URL,digest,destination)
                        self.assertFalse(destination.exists())
                self.assertEqual(run.call_count,len(replies))
                self.assertEqual(delay.call_count,len(replies)-1)
                rows = [json.loads(line.removeprefix('Experimental download ')) for line in log.getvalue().splitlines()]
                self.assertEqual([r['result'] for r in rows],outcomes)
                self.assertEqual([r['attempt'] for r in rows],list(range(1,len(replies)+1)))
                self.assertEqual([(r['exit'],r['http']) for r in rows],replies)
                self.assertTrue(all(r['component']==component for r in rows))
                self.assertNotIn('warning',log.getvalue())
                self.assertNotIn('untrusted',log.getvalue())

    def test_prepared_cip_uses_verified_socket_only_and_one_material_create(self):
        controller = object.__new__(backend.Cluster)
        controller.state = {'imageRepository':'fixture', 'digest':'sha256:example'}
        controller.kubectl = ['kubectl','--kubeconfig','/private','--context','owned']
        name = 'gp-envelope-' + backend.hashlib.sha256(b'fixture@sha256:example').hexdigest()[:40]
        policy = {'apiVersion':'policy.sigstore.dev/v1beta1', 'kind':'ClusterImagePolicy',
                  'metadata':{'name':name}, 'spec':{'images':[{'glob':'private-image'}]}}
        marks = {'meta.helm.sh/release-name':backend.RELEASE,'meta.helm.sh/release-namespace':backend.SYSTEM}
        service = {'metadata':{'name':'webhook','namespace':backend.SYSTEM,'uid':'service-uid','annotations':marks},
                   'spec':{'clusterIP':'10.96.5.2','ports':[{'port':443,'protocol':'TCP'}]}}
        rule = {'apiGroups':['policy.sigstore.dev'],'apiVersions':['v1beta1'],'operations':['CREATE'],
                'resources':['clusterimagepolicies']}
        resources = {'webhook':service}
        for kind, hook in backend.CIP_HOOKS:
            resources[hook] = {'metadata':{'uid':hook+'-uid', 'name':hook, 'annotations':marks},
                'webhooks':[{'name':hook, 'failurePolicy':'Fail', 'admissionReviewVersions':['v1'], 'rules':[rule],
                    'clientConfig':{'caBundle':'fixture','service':{'name':'webhook','namespace':backend.SYSTEM,
                                    'port':443,'path':'/'+hook.split('.')[0]}}}]}
        controller.get = lambda _kind, name, *_args, **_kwargs: resources[name]
        def refusal(hook):
            return (f'Error from server (InternalError): error when creating "STDIN": Internal error occurred: '
                    f'failed calling webhook "{hook}": failed to call webhook: '
                    f'Post "https://webhook.{backend.SYSTEM}.svc:443/{hook.split(".")[0]}?timeout=10s": '
                    'dial tcp 10.96.5.2:443: connect: connection refused')
        denied = 'admission webhook "validating.clusterimagepolicy.sigstore.dev" denied the request: invalid policy'
        rejected = refusal(backend.CIP_HOOKS[0][1])
        recovered = [(1,rejected),(1,refusal(backend.CIP_HOOKS[1][1])),(0,'')]
        for responses, creates in [(recovered,1), ([(0,'')],1), ([(1,rejected)]*4,0),
                ([(1,denied)],0), ([(1,'untrusted tokensecret ::error::')],0),
                ([(1,rejected+' x509: certificate signed by unknown authority')],0),
                ([(1,rejected.replace('10.96.5.2', '10.96.5.7'))],0),
                ([(1,rejected.replace('/validating?', '/other?'))],0),
                ([(1,rejected.replace('validating.clusterimagepolicy', 'foreign'))],0),
                ([(1,rejected.replace(':443',':444'))],0), ([(124,'timed out')],0), ([(1,'x'*8193)],0)]:
            with self.subTest(responses=responses):
                requests = []
                dry = iter(responses)
                def command(argv, *, input, stdout, stderr, timeout):
                    self.assertEqual(argv[:len(controller.kubectl)],controller.kubectl)
                    self.assertIn('create',argv)
                    self.assertTrue(0 < timeout <= (12 if '--dry-run=server' in argv else 70))
                    requests.append((input,'--dry-run=server' in argv))
                    code, text = next(dry) if requests[-1][1] else (0,'')
                    return subprocess.CompletedProcess(argv,code,b'',text.encode())
                with patch.object(backend.subprocess,'run',side_effect=command), patch.object(backend.time,'sleep') as delay, \
                        patch.object(backend.sys,'stderr',new_callable=io.StringIO) as log:
                    if creates:
                        controller.install_selected_policy(policy)
                    else:
                        with self.assertRaises(RuntimeError):
                            controller.install_selected_policy(policy)
                self.assertEqual([dry_run for _,dry_run in requests],[True]*len(responses)+[False]*creates)
                self.assertTrue(all(data == json.dumps(policy).encode() for data,_ in requests))
                self.assertEqual(delay.call_count, len(responses)-1)
                rows = [json.loads(line.removeprefix('Experimental admission ')) for line in log.getvalue().splitlines()]
                self.assertEqual([r['exit'] for r in rows],[code for code,_ in responses])
                self.assertEqual([r['attempt'] for r in rows],list(range(1,1+len(responses))))
                self.assertTrue(all(r['totalMs'] >= r['durationMs'] >= 0 for r in rows))
                self.assertEqual(rows[-1]['observed'],'ACCEPT' if creates else 'INTEGRATION_ERROR')
                if creates:
                    self.assertEqual(rows[-1]['control'],'admin/CIP-dry-run')
                if len(responses) > 1:
                    self.assertEqual(rows[0]['control'],'apiserver/CIP-webhook-socket')
                self.assertNotRegex(log.getvalue(),r'10\.96|private-image|tokensecret|::error::')

        with patch.object(controller,'selected_create',side_effect=[(0,''),(1,rejected)]) as cmd, \
                patch.object(backend.sys,'stderr',new_callable=io.StringIO) as log:
            with self.assertRaises(SystemExit) as halted:
                controller.install_selected_policy(policy)
            self.assertEqual(halted.exception.code,1)
            self.assertEqual([call.kwargs['dry_run'] for call in cmd.call_args_list],[True,False])
            self.assertIn('"operation":"install-selected-policy"',log.getvalue())
        # A new Service with the same socket, or a foreign release, is not a retry target.
        def replace_on_delay(_):
            service['metadata']['uid'] = 'replacement'
        with patch.object(controller,'selected_create',return_value=(1,rejected)) as cmd, \
                patch.object(backend.time,'sleep',side_effect=replace_on_delay), \
                patch.object(backend.sys,'stderr',new_callable=io.StringIO):
            with self.assertRaisesRegex(ValueError,'identity or route changed'):
                controller.install_selected_policy(policy)
            self.assertEqual(cmd.call_count, 1)
        service['metadata']['annotations'] = {}
        with self.assertRaisesRegex(ValueError,'owner'):
            controller.cip_routes(backend.time.monotonic()+12)

    def test_only_the_two_unconditional_chart_templates_are_excluded(self):
        members = {'templates/crds/clusterimagepolicy.yaml': b'old cip',
                   'templates/crds/trustroots.yaml': b'old roots',
                   'templates/webhook/deployment_webhook.yaml': b'original workload bytes'}
        with tempfile.TemporaryDirectory() as root:
            source, filtered = Path(root) / 'source.tgz', Path(root) / 'workload.tgz'
            with tarfile.open(source, 'w:gz') as archive:
                for name, data in members.items():
                    member = tarfile.TarInfo('policy-controller/' + name)
                    member.size = len(data)
                    archive.addfile(member, io.BytesIO(data))
            backend.chart_without_legacy_crds(source, filtered)
            with tarfile.open(filtered, 'r:gz') as archive:
                name = 'policy-controller/templates/webhook/deployment_webhook.yaml'
                self.assertEqual(archive.getnames(), [name])
                self.assertEqual(archive.extractfile(name).read(), b'original workload bytes')
            with self.assertRaisesRegex(ValueError, 'expected pair'):
                backend.chart_without_legacy_crds(filtered, Path(root) / 'invalid.tgz')

    def test_exact_owned_node_and_private_registry(self):
        backend.checked_node(self.receipt, self.state, self.node)
        backend.check_registry(self.state, self.run_id, self.container)
        with self.assertRaisesRegex(ValueError, 'ownership'):
            backend.checked_node(self.receipt, self.state, dict(self.node, Id='e' * 64))
        with self.assertRaisesRegex(ValueError, 'development'):
            backend.checked_node(dict(self.receipt, mode='candidate'), self.state, self.node)
        with self.assertRaisesRegex(ValueError, 'ownership'):
            backend.check_registry(self.state, self.run_id, dict(self.container, Id='c' * 64))
        for addr in ('127.0.0.1', '169.254.169.254', '8.8.8.8'):
            self.container['NetworkSettings']['Networks']['kind']['IPAddress'] = addr
            state = dict(self.state, imageRepository=addr + ':5000/quotes-node-' + self.run_id)
            with self.subTest(addr=addr), self.assertRaisesRegex(ValueError, 'private M1 registry'):
                backend.check_registry(state, self.run_id, self.container)

    def test_image_id_and_reported_version_are_independent(self):
        status = self.pod['status']['containerStatuses'][0]
        for image_id in (backend.REPO + '@' + backend.INDEX, backend.REPO + '@' + backend.PLATFORM,
                         'containerd://' + backend.CONFIG):
            status['imageID'] = image_id
            self.assertEqual(backend.check_pod(self.pod, 'controller start\n' + self.version), image_id)
        with self.assertRaisesRegex(ValueError, 'version/commit'):
            backend.check_pod(self.pod, self.version.replace(backend.BINARY_VERSION, backend.TAG))
        for image_id in ('docker://sha256:' + '0' * 64, 'wrong.example/test@' + backend.PLATFORM):
            status['imageID'] = image_id
            with self.assertRaisesRegex(ValueError, 'imageID'):
                backend.check_pod(self.pod, self.version)

    def test_review_only_reaches_expected_selectors_rules_and_service(self):
        rules = [{'apiGroups': [group], 'apiVersions': ['v1'], 'resources': [name], 'operations': ['CREATE', 'UPDATE']}
                 for group, name in [('', 'pods'), ('apps', 'deployments')]]
        resource = {'webhooks': [{'name': backend.HOOK, 'failurePolicy': 'Fail', 'namespaceSelector': backend.selector(False),
                                 'clientConfig': {'service': {'name': 'webhook', 'namespace': backend.SYSTEM,
                                                             'path': '/validations'}, 'caBundle': 'Y2E='},
                                 'admissionReviewVersions': ['v1'], 'rules': rules}]}
        backend.check_hook(resource, 'validatingwebhookconfiguration', backend.HOOK)
        for update in ({'failurePolicy': 'Ignore'}, {'rules': rules[:1]}, {'namespaceSelector': {}},
                       {'clientConfig': {'service': {'name': 'outside', 'namespace': backend.SYSTEM}}}):
            wrong = copy.deepcopy(resource)
            wrong['webhooks'][0].update(update)
            with self.subTest(update=update), self.assertRaises(ValueError):
                backend.check_hook(wrong, 'validatingwebhookconfiguration', backend.HOOK)
        with self.assertRaisesRegex(ValueError, 'selector'):
            backend.check_hook(resource, 'mutatingwebhookconfiguration', backend.HOOK)
        resource['webhooks'][0]['namespaceSelector'] = backend.selector(True)
        backend.check_hook(resource, 'mutatingwebhookconfiguration', backend.HOOK)
        self.assertIn({'key': 'kubernetes.io/metadata.name', 'operator': 'NotIn', 'values': [backend.WORKLOAD]},
                      backend.selector(True)['matchExpressions'])

    def test_empty_crd_inventory_must_come_from_successful_list(self):
        instance = backend.Cluster.__new__(backend.Cluster)
        instance.k = Mock(return_value=b'{"kind":"List","items":[]}')
        self.assertEqual(instance.list_items('clusterimagepolicies.policy.sigstore.dev'), [])
        instance.k.assert_called_once_with('get', 'clusterimagepolicies.policy.sigstore.dev', '-o', 'json')
        for invalid in (b'', b'{}', b'{"items":null}'):
            instance.k.return_value = invalid
            with self.assertRaises(ValueError):
                instance.list_items('clusterimagepolicies.policy.sigstore.dev')

    def test_drain_keeps_foreign_deployment_untouched_and_waits_for_pods(self):
        instance = backend.Cluster.__new__(backend.Cluster)
        instance.k = Mock()
        instance.get = Mock(return_value={'metadata': {'annotations': {}}})
        instance.list_items = Mock(side_effect=[[{'metadata': {'name': 'terminating'}}], []])
        with self.assertRaisesRegex(ValueError, 'foreign deployment'):
            instance.drain_controller()
        instance.k.assert_not_called()
        instance.get.return_value['metadata']['annotations'] = {'meta.helm.sh/release-name': backend.RELEASE,
                                                                'meta.helm.sh/release-namespace': backend.SYSTEM}
        with patch.object(backend.time, 'sleep') as pause:
            instance.drain_controller()
        instance.k.assert_called_once_with('scale', '-n', backend.SYSTEM, 'deployment/' + backend.ROLE, '--replicas=0')
        pause.assert_called_once()
        self.assertEqual(instance.list_items.call_count, 2)

    def test_diagnostics_return_only_ownership_and_condition_metadata(self):
        instance = backend.Cluster.__new__(backend.Cluster)
        instance.run_id = self.run_id
        instance.get = Mock(return_value={'metadata': {'uid': 'ns1', 'labels': {backend.OWNER: self.run_id}},
                            'spec': {'finalizers': ['kubernetes']}, 'status': {'conditions': [
                                {'type': 'NamespaceContentRemaining', 'status': 'True', 'reason': 'SomeResourcesRemain',
                                 'message': 'untrusted message'}]}})
        instance.k = Mock(return_value=b'Pod webhook pid1 <none>\n')
        with self.assertRaisesRegex(ValueError, 'unavailable'):
            instance.retirement_diagnostic('another')
        instance.k.assert_not_called()
        report = instance.retirement_diagnostic('ns1')
        self.assertEqual(report['remaining'], ['Pod webhook pid1 <none>'])
        self.assertNotIn('message', report['conditions'][0])
        self.assertIn('custom-columns=KIND:.kind,NAME:.metadata.name,UID:.metadata.uid,FINALIZERS:.metadata.finalizers',
                      instance.k.call_args.args)

    def test_foreign_namespace_or_claimed_crd_stops_before_delete(self):
        instance = backend.Cluster.__new__(backend.Cluster)
        instance.run_id = self.run_id
        instance.k = Mock()
        instance.list_items = Mock(return_value=[{'metadata': {'name': 'existing'}}])
        for objects in ([{'metadata': {'labels': {backend.OWNER: 'another'}}}],
                        [None, {'metadata': {'labels': {backend.OWNER: 'another'}}}],
                        [None, {'metadata': {'labels': {backend.OWNER: self.run_id}}}]):
            instance.get = Mock(side_effect=objects)
            with self.assertRaises(ValueError), patch.object(backend, 'run') as command:
                instance.remove()
            command.assert_not_called()
            instance.k.assert_not_called()


if __name__ == '__main__':
    unittest.main()
