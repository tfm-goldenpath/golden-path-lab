"""Admission diagnostic and receipt oracles, independent of a container runtime."""
import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch
from contextlib import redirect_stdout
import io

FILE = Path(__file__).parents[1] / 'integration/experimental-envelope-matrix.py'
spec = importlib.util.spec_from_file_location('envelope_matrix', FILE)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def result(text, status=1):
    return subprocess.CompletedProcess(['kubectl'],status,'',text)


class WorkloadIdentityTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.matrix = object.__new__(m.Matrix)
        self.matrix.state = Path(work.name)
        self.matrix.image = 'fixture@sha256:' + '1'*64
        self.matrix.rows, self.matrix.identity = {}, {}
        self.replacement = 'fixture@sha256:' + '2'*64
        self.valid = dict(serviceAccountName='default', automountServiceAccountToken=False)
        self.invalid = [dict(self.valid, serviceAccountName='deployer'), dict(automountServiceAccountToken=False),
                        dict(serviceAccountName='default')]
        self.invalid.extend(dict(self.valid, automountServiceAccountToken=v) for v in (True, None, 0, 'false'))

    def revision(self, image):
        def owner(kind, name):
            return dict(apiVersion='apps/v1', controller=True, kind=kind, name=name, uid=name)
        spec = dict(replicas=3, template=dict(spec=dict(containers=[dict(name='quotes-node', image=image)])))
        deployment = dict(metadata=dict(uid='quotes-node', generation=2), spec=spec)
        rs = dict(metadata=dict(uid='rs', ownerReferences=[owner('Deployment', 'quotes-node')]), spec=spec)
        pods = [dict(metadata=dict(name=name, uid=name, ownerReferences=[owner('ReplicaSet', 'rs')]),
                     spec=self.valid.copy()) for name in ('p1','p2','p3')]
        return deployment, rs, pods

    def test_node_packages_match_the_deployed_image_and_its_sbom(self):
        # A change in the observation contract must not silently update the fixture.
        expected = {'busybox': '1.37.0-r34', 'busybox-binsh': '1.37.0-r34', 'ssl_client': '1.37.0-r34',
                    'libcrypto3': '3.5.10-r0', 'libssl3': '3.5.10-r0'}
        packages = [dict(name=name, version=v) for name,v in expected.items()]
        components = [dict(p, purl=f"pkg:apk/alpine/{p['name']}@{p['version']}?arch=x86_64") for p in packages]
        sbom = dict(metadata=dict(component=dict(name=self.matrix.image)), components=components)
        report = dict(Metadata=dict(Reference=self.matrix.image), Results=[dict(Type='alpine')])
        files = {'sbom.cdx.json': sbom, 'vulnerabilities.json': report}
        self.matrix.file = Mock(side_effect=files.__getitem__)
        self.matrix.generated_pod = 'owned-pod'
        self.matrix.k = Mock(return_value=subprocess.CompletedProcess([], 0, json.dumps(packages), ''))
        self.assertEqual(self.matrix.node_packages(), expected)
        self.assertIn('--no-network', self.matrix.k.call_args.args)
        self.assertIn('--installed', self.matrix.k.call_args.args)
        self.assertCountEqual(self.matrix.k.call_args.args[-5:], expected)
        for invalid in (dict(Results=[]), dict(Results=[dict(Type='ubuntu')]),
                        dict(Metadata=dict(Reference=self.replacement))):
            files['vulnerabilities.json'] = dict(report, **invalid)
            with self.subTest(scan=invalid), self.assertRaisesRegex(ValueError, 'Alpine scan'):
                self.matrix.node_packages()
        files['vulnerabilities.json'] = report
        stale = dict(components[0], version='1.37.0-r33', purl='pkg:apk/alpine/busybox@1.37.0-r33?arch=x86_64')
        for reason, bad in (
                ('missing', components[1:]),
                ('duplicate', components + [components[0]]),
                ('conflicting duplicate', components + [stale]),
                ('old release', [stale, *components[1:]]),
                ('wrong version', [dict(components[0], version=stale['version']), *components[1:]]),
                ('wrong PURL', [dict(components[0], purl=stale['purl']), *components[1:]])):
            files['sbom.cdx.json'] = dict(sbom, components=bad)
            with self.subTest(sbom=reason), self.assertRaisesRegex(ValueError, 'SBOM'):
                self.matrix.node_packages()
        files['sbom.cdx.json'] = sbom
        self.assertEqual(len(packages), 5)
        for name in ('busybox', 'busybox-binsh', 'ssl_client'):
            installed = [dict(p, version='1.37.0-r33') if p['name'] == name else p for p in packages]
            self.matrix.k.return_value.stdout = json.dumps(installed)
            with self.subTest(installed=name), self.assertRaisesRegex(ValueError, 'installed'):
                self.matrix.node_packages()
        self.matrix.k.return_value.stdout = json.dumps(packages[1:])
        with self.assertRaisesRegex(ValueError, 'installed'):
            self.matrix.node_packages()
        self.matrix.k.return_value.stdout = json.dumps(packages)
        sbom['metadata']['component']['name'] = self.replacement
        with self.assertRaisesRegex(ValueError, 'image'):
            self.matrix.node_packages()

    def test_baseline_requires_default_account_and_explicit_boolean_false(self):
        deployment, rs, pods = self.revision(self.matrix.image)
        receipt = dict(toImage=self.matrix.image, status='PASS', pods=[p['metadata'] for p in pods])
        steps = {step:dict(image=self.matrix.image, status='PASS') for step in ('deploy','rollout','deployedDigest','http')}
        for invalid in self.invalid:
            with self.subTest(invalid=invalid), redirect_stdout(io.StringIO()):
                self.matrix.rows = {}
                pods[1]['spec'] = invalid
                self.matrix.file = Mock(side_effect=[steps, receipt])
                self.matrix.get = Mock(side_effect=[deployment, pods[0], rs, pods[1], rs, pods[2], rs])
                with self.assertRaisesRegex(ValueError, 'service account'):
                    self.matrix.baseline()
                self.assertFalse(self.matrix.rows['generated-pods']['matched'])

    def test_l01_checks_every_active_pod_in_both_revisions(self):
        for image in (self.matrix.image, self.replacement):
            deployment, rs, pods = self.revision(image)
            verified = dict(pods=[p['metadata'] for p in pods])
            pods.append(dict(metadata=dict(deletionTimestamp='2026-01-01T00:00:00Z'), spec={}))
            rollout = subprocess.CompletedProcess([], 0, json.dumps(verified), '')
            with self.subTest(image=image), patch.object(m.subprocess, 'run', return_value=rollout):
                self.matrix.get = Mock(side_effect=[deployment, dict(items=pods), rs, rs, rs])
                self.assertEqual(set(m.live_revision(self.matrix, image)['pods']), {'p1','p2','p3'})
                for bad in self.invalid:
                    pods[1]['spec'] = bad
                    self.matrix.get = Mock(side_effect=[deployment, dict(items=pods), rs, rs, rs])
                    with self.subTest(invalid=bad), self.assertRaisesRegex(ValueError, 'service account'):
                        m.live_revision(self.matrix, image)

    def observe(self, stage, changed_after=None, mutate=None):
        # Synthetic API snapshots, real rollout validator. A mutation after
        # UPDATE disappears as soon as the second request is sent.
        image = self.matrix.image if stage == 'initial' else self.replacement
        deployment, rs, pods = self.revision(image)
        generation = 1 if stage == 'initial' else 2
        deployment['metadata'].update(name='quotes-node', namespace=m.NAMESPACE, generation=generation)
        deployment['status'] = dict(observedGeneration=generation, replicas=3, updatedReplicas=3,
                                    readyReplicas=3, availableReplicas=3)
        for pod in pods:
            pod['metadata'].update(namespace=m.NAMESPACE, labels=dict(app='quotes-node'))
            pod['spec']['containers'] = [dict(name='quotes-node', image=image)]
            pod['status'] = dict(phase='Running', conditions=[dict(type='Ready', status='True')],
                                 containerStatuses=[dict(name='quotes-node', ready=True, imageID=image,
                                                         state=dict(running={}))])
        live = dict(deployment=deployment, replicaset=rs, pods=dict(items=pods))
        damaged = copy.deepcopy(live)
        if mutate:
            mutate(damaged)
        self.samples = []

        def read(resource, *args):
            step = self.matrix.k.call_count
            if resource == 'deployment':
                self.samples.append(step)
            return (damaged if step == changed_after else live)[resource]

        def denial(name):
            return result(f"ValidatingAdmissionPolicy '{name}' with binding '{name}' denied request: IMAGE_REPOSITORY: unprepared")

        self.matrix.rows = {}
        self.matrix.k = Mock(side_effect=[denial('gp-envelope-deployments'), denial('gp-envelope-pods')])
        self.matrix.get = read
        self.matrix.verify_policy = Mock()
        self.matrix.template = deployment
        files = {'envelope-publication.json':dict(replacement=dict(image=self.replacement)),
                 'deployed-image.json':dict(toImage=image, status='PASS', pods=[p['metadata'] for p in pods]),
                 'deployment.json':deployment,
                 'pair-initial.json':dict(deployment='quotes-node', generation=1, replicasets=['old'], pods=['old-pod'],
                                          spec=self.revision(self.matrix.image)[0]['spec'])}
        self.matrix.file = files.__getitem__
        with tempfile.TemporaryDirectory(dir=self.matrix.state) as state, patch.object(self.matrix, 'state', Path(state)), \
                patch.object(m, 'Matrix', return_value=self.matrix), patch.object(m, 'pair_receipt', return_value={}), \
                redirect_stdout(io.StringIO()):
            (Path(state)/'admission.log').write_text('deployment.apps/quotes-node created\n')
            m.observe_pair(stage)

    def test_l01_samples_the_same_revision_after_each_rejection(self):
        for stage in ('initial', 'replacement'):
            with self.subTest(stage=stage):
                self.observe(stage)
                self.assertEqual(self.samples, [0, 1, 2])
                update, pod = self.matrix.k.call_args_list
                third = 'fixture@sha256:' + '3'*64
                self.assertEqual(json.loads(update.args[-1])[-1]['value'], third)
                self.assertEqual(pod.args[:2], ('create', '--dry-run=server'))
                self.assertEqual(pod.kwargs['obj']['spec']['containers'][0]['image'], third)
                self.assertTrue(update.kwargs['actor'] and pod.kwargs['actor'])
                row = self.matrix.rows['l01-' + stage + '-intact']
                self.assertEqual(row['control'], 'live-revision-after-update-and-pod')
                self.assertEqual(row['detail'], 'checkpoints=update,pod-dry-run')

    def test_l01_never_hides_a_transient_change_or_continues_after_failure(self):
        for stage in ('initial', 'replacement'):
            for step in (1, 2):
                with self.subTest(stage=stage, step=step):
                    with self.assertRaisesRegex(ValueError, 'changed'):
                        self.observe(stage, step, lambda live: live['deployment']['spec'].update(minReadySeconds=1))
                    self.assertEqual(self.matrix.k.call_count, step)
                    self.assertNotIn('l01-' + stage + '-intact', self.matrix.rows)

    def test_l01_resamples_identity_after_rejecting_i3(self):
        def pod(live):
            return live['pods']['items'][1]

        def advance(live):
            live['deployment']['metadata']['generation'] += 1
            live['deployment']['status']['observedGeneration'] += 1

        for fault, mutate, reason in (
                ('generation', advance, 'changed'),
                ('replicaset', lambda d: d['replicaset']['metadata'].update(uid='other'), 'does not belong'),
                ('pod', lambda d: pod(d)['metadata'].update(uid='other'), 'changed'),
                ('account', lambda d: pod(d)['spec'].update(serviceAccountName='deployer'), 'service account'),
                ('mount', lambda d: pod(d)['spec'].update(automountServiceAccountToken=True), 'token mount'),
                ('numeric', lambda d: pod(d)['spec'].update(automountServiceAccountToken=0), 'token mount'),
                ('missing', lambda d: d['pods']['items'].pop(), 'verify running image'),
                ('unready', lambda d: pod(d)['status']['conditions'][0].update(status='False'), 'verify running image'),
                ('digest', lambda d: pod(d)['status']['containerStatuses'][0].update(imageID='sha256:'+'3'*64),
                 'verify running image')):
            with self.subTest(fault=fault):
                with self.assertRaisesRegex((ValueError, RuntimeError), reason):
                    self.observe('replacement', 2, mutate)
                self.assertIn('l01-replacement-i3-pod-dry-run', self.matrix.rows)
                self.assertNotIn('l01-replacement-intact', self.matrix.rows)


class JavaRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.matrix = object.__new__(m.Matrix)
        self.matrix.image = 'fixture@sha256:' + '1'*64
        self.matrix.generated_pod = 'owned-pod'
        self.container = dict(name='quotes-node', image=self.matrix.image,
                              securityContext=dict(runAsUser=10001, runAsNonRoot=True),
                              resources=dict(limits=dict(memory='192Mi')))
        spec = dict(containers=[self.container])
        self.matrix.template = dict(spec=dict(template=dict(spec=copy.deepcopy(spec))))
        self.matrix.get = Mock(return_value=dict(spec=spec))
        self.packages = {'apt':'2.8.4ubuntu0.1', 'libapt-pkg6.0t64':'2.8.4ubuntu0.1',
                         'libc6':'2.39-0ubuntu8.14', 'libc-bin':'2.39-0ubuntu8.14', 'locales':'2.39-0ubuntu8.14',
                         'login':'1:4.13+dfsg1-4ubuntu3.4', 'passwd':'1:4.13+dfsg1-4ubuntu3.4'}
        self.components = []
        for name, version in self.packages.items():
            arch = 'all' if name == 'locales' else 'amd64'
            # Trivy keeps the epoch on the component and moves it to a PURL qualifier.
            release = '4.13%2Bdfsg1-4ubuntu3.4' if name in ('login', 'passwd') else version
            purl = f'pkg:deb/ubuntu/{name}@{release}?arch={arch}&distro=ubuntu-24.04'
            self.components.append(dict(name=name, version=version, purl=purl + ('&epoch=1' if release != version else '')))
        self.sbom = dict(metadata=dict(component=dict(name=self.matrix.image)), components=self.components)
        self.report = dict(Metadata=dict(Reference=self.matrix.image), Results=[dict(Type='ubuntu')])
        self.matrix.file = Mock(side_effect={'sbom.cdx.json':self.sbom, 'vulnerabilities.json':self.report}.__getitem__)
        self.outputs = {
            '/usr/bin/dpkg-query': ''.join(f'{name}\t{version}\tinstall ok installed\n' for name,version in self.packages.items()),
            '/usr/bin/readlink': '/opt/java/openjdk/bin/java\n',
            '/opt/java/openjdk/release': 'JAVA_RUNTIME_VERSION="25.0.5+8-LTS"\n',
            '/proc/1/status': 'Name:\tjava\nUid:\t10001\t10001\t10001\t10001\n',
            '/proc/1/cmdline': ('java\0-Xms16m\0-Xmx64m\0-Xss256k\0-XX:MaxMetaspaceSize=48m\0'
                                '-XX:ReservedCodeCacheSize=24m\0-XX:+UseSerialGC\0-XX:ActiveProcessorCount=2\0'
                                '-XX:-UsePerfData\0-jar\0/app/application.jar\0'),
        }
        self.matrix.k = Mock(side_effect=self.execute)

    def execute(self, *args):
        self.assertEqual(args[:7], ('exec', '-n', m.NAMESPACE, 'owned-pod', '-c', 'quotes-node', '--'))
        command = args[7]
        if command == '/usr/bin/dpkg-query':
            self.assertCountEqual(args[-7:], self.packages)
        if command == '/usr/bin/readlink':
            self.assertEqual(args[8:], ('/proc/1/exe',))
        output = self.outputs[args[8] if command == '/usr/bin/cat' else command]
        return subprocess.CompletedProcess([], 0, output, '')

    def test_java_runtime_matches_installed_packages_sbom_and_live_process(self):
        self.assertEqual(self.matrix.java_runtime(), dict(installedDeb=self.packages, javaVersion='25.0.5+8',
                                                         uid=10001, memoryLimit='192Mi', maxHeap='64m',
                                                         advisories={'CVE-2026-150246':'ABSENT'}))
        self.matrix.get.assert_called_once_with('pod', 'owned-pod', '-n', m.NAMESPACE)

    def test_java_requires_ubuntu_scan_for_same_digest_and_no_shadow_finding_at_any_severity(self):
        affected = dict(VulnerabilityID='CVE-2026-150246', Severity='LOW')
        for change in (dict(Metadata=dict(Reference='other')), dict(Results=[dict(Type='jar')]),
                       dict(Results=[dict(Type='ubuntu', Vulnerabilities=[affected])])):
            with patch.dict(self.report, change), self.assertRaisesRegex(ValueError, 'Ubuntu scan|CVE-2026-150246'):
                self.matrix.java_runtime()

    def test_java_runtime_rejects_missing_duplicate_wrong_or_unconfigured_packages(self):
        dpkg = '/usr/bin/dpkg-query'
        rows = self.outputs[dpkg].splitlines(keepends=True)
        for row in rows:
            for bad in ('', row+row, row.replace('\t', '\t0', 1), row.replace('installed', 'unpacked')):
                with patch.dict(self.outputs, {dpkg:self.outputs[dpkg].replace(row,bad)}), self.assertRaisesRegex(ValueError, 'installed'):
                    self.matrix.java_runtime()

    def test_java_runtime_binds_each_glibc_version_and_architecture_to_the_sbom(self):
        for name in ('libc-bin', 'libc6', 'locales'):
            item = next(c for c in self.components if c['name'] == name)
            others = [c for c in self.components if c is not item]
            purl = item['purl']
            arch = 'arch=all' if name == 'locales' else 'arch=amd64'
            for reason, replacement in [
                ('absent', []),
                ('old version', [dict(item, version='2.39-0ubuntu8.13')]),
                ('old PURL', [dict(item, purl=purl.replace(item['version'], '2.39-0ubuntu8.13'))]),
                ('missing arch', [dict(item, purl=purl.replace(arch + '&', ''))]),
                ('wrong arch', [dict(item, purl=purl.replace(arch, 'arch=arm64'))]),
            ]:
                with self.subTest(package=name, reason=reason), patch.dict(self.sbom, components=others + replacement):
                    with self.assertRaisesRegex(ValueError, 'Unexpected SBOM package: ' + name):
                        self.matrix.java_runtime()

    def test_java_runtime_rejects_inconsistent_sbom_or_other_digest(self):
        passwd = self.components[-1]
        for bad in ([], [passwd, passwd], [dict(passwd, version='0')],
                    [dict(passwd, purl=passwd['purl'].replace('&epoch=1', ''))],
                    [dict(passwd, purl=passwd['purl'].replace('3.4', '3.2'))]):
            self.sbom['components'] = self.components[:-1] + bad
            with self.assertRaisesRegex(ValueError, 'SBOM'):
                self.matrix.java_runtime()
        self.sbom['components'] = self.components
        self.sbom['metadata']['component']['name'] = 'another-image'
        with self.assertRaisesRegex(ValueError, 'image'):
            self.matrix.java_runtime()

    def test_java_runtime_rejects_wrong_pod_or_process_without_echoing_input(self):
        for change in (dict(image='another'), dict(securityContext=dict(runAsUser=0, runAsNonRoot=False)),
                       dict(resources=dict(limits=dict(memory='256Mi')))):
            with patch.dict(self.container, change), self.assertRaises(ValueError):
                self.matrix.java_runtime()
        for path, text in (('/proc/1/status', 'Uid:\t10001\t0\t10001\t10001'),
                           ('/proc/1/cmdline', self.outputs['/proc/1/cmdline'].replace('-Xmx64m','-Xmx96m')),
                           ('/opt/java/openjdk/release', 'JAVA_RUNTIME_VERSION="25.0.5+7-LTS"'),
                           ('/usr/bin/readlink', '/tmp/java'), ('/usr/bin/dpkg-query', '::notice::untrusted')):
            with patch.dict(self.outputs, {path:text}), self.assertRaises(ValueError) as error:
                self.matrix.java_runtime()
            self.assertNotIn('untrusted', str(error.exception))


class MatrixTests(unittest.TestCase):
    def test_l01_replacement_requires_generation_new_replicaset_and_new_pods(self):
        def spec(image, replicas=1):
            return {'replicas': replicas, 'template': {'spec': {'containers': [{'name':'quotes-node', 'image':image}]}}}
        before = {'deployment':'deployment', 'generation':1, 'replicasets':['first'], 'pods':['pod1'], 'spec':spec('I1')}
        after = dict(before, generation=2, replicasets=['second'], pods=['pod2'], spec=spec('I2'))
        m.check_transition(before, after)
        for change in (dict(generation=1), dict(generation=3), dict(deployment='different'), dict(replicasets=['first']),
                       dict(pods=['pod1']), dict(pods=[]), dict(replicasets=[]), dict(spec=spec('I1')), dict(spec=spec('I2', 2))):
            with self.subTest(change=change), self.assertRaises(ValueError):
                m.check_transition(before, {**after, **change})

    def test_pair_receipt_binds_the_two_published_images_and_all_four_associations(self):
        matrix = object.__new__(m.Matrix)
        matrix.identity = dict(runId='delivery-' + '1'*32, revision='a'*40)
        first, second = ['fixture@sha256:' + digit*64 for digit in ('1', '2')]
        matrix.image = first
        matrix.catalog = dict(images=[dict(image=image, evidence=dict.fromkeys(('signature','sbom','provenance','results')),
            consumerBinding=dict(profile='node-http-consumer/v1', engineCommit='a'*40)) for image in (first, second)])
        publication = dict(image=first, replacement=dict(image=second))
        receipt = m.pair_receipt(matrix, publication)
        self.assertEqual(receipt, dict(**matrix.identity, schema='experimental-envelope-pair/v1', profile='pair',
                                      initial=first.split('@')[1], replacement=second.split('@')[1]))
        replacement = matrix.catalog['images'][1]
        for invalid in (first, 'fixture@sha256:abc', 'other@sha256:'+'2'*64):
            replacement['image'] = invalid
            with self.assertRaises(ValueError):
                m.pair_receipt(matrix, dict(image=first, replacement=dict(image=invalid)))
        replacement['image'] = second
        for change in (dict(evidence={}), dict(consumerBinding=dict(profile='node-http-consumer/v1', engineCommit='b'*40)),
                       dict(image=first)):
            matrix.catalog['images'][1] = {**replacement, **change}
            with self.assertRaises(ValueError):
                m.pair_receipt(matrix, publication)

    def test_l01_rejects_owner_in_another_api_group(self):
        ref = {'kind':'Deployment', 'apiVersion':'other/v1', 'controller':True}
        with self.assertRaises(ValueError):
            m.controller_reference({'metadata':{'ownerReferences':[ref]}}, 'Deployment')

    def test_l01_replacement_failure_keeps_parent_cleanup_owner(self):
        script = FILE.with_name('experimental-envelope-admission.sh').read_text()
        body = script[script.index('  verify_replacement()'):script.index('  exit 0',script.index('  verify_replacement()'))]
        command = """set -eu
state_dir=primary
consumer_root=primary
probe_workspace=temporary
trap 'echo "$state_dir"' EXIT
load_delivery_context() { :; }
delivery_source_recheck() { exit 27; }
""" + body
        result = subprocess.run(['bash','-c',command], capture_output=True, text=True, timeout=5)
        self.assertEqual((result.returncode, result.stdout), (27, 'primary\n'))

    def test_l01_rejection_needs_one_named_native_policy(self):
        control = 'gp-envelope-deployments'
        denial = f"ValidatingAdmissionPolicy '{control}' with binding '{control}' denied request: IMAGE_REPOSITORY: unprepared"
        m.require_image_denial(result(denial), control)
        for response in (result(denial, 0), result(denial, 124), result('failed to fetch layer'),
                         result(denial + '\nfailed calling webhook'),
                         result(denial + '\n' + denial), result(denial.replace(control, 'other')),
                         result(denial.replace('IMAGE_REPOSITORY:', 'RUNTIME:'))):
            with self.assertRaises(RuntimeError):
                m.require_image_denial(response, control)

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
        message = ('Error from server: failed calling webhook "policy.sigstore.dev": '
                   'Post "https://user:password@webhook.gp-envelope-system.svc:443/?token=private": '
                   'x509: certificate signed by unknown authority\n::warning::sensitive\r'
                   '\x1b[31mBearer secret_token {"data":"secret-body"}')
        detail = m.short_diagnostic(result(message))
        self.assertIn('certificate signed by unknown authority', detail)
        for hidden in ('private','password','warning','Bearer','secret','\n','\r','\x1b','::'):
            self.assertNotIn(hidden, detail)
        self.assertLessEqual(len(m.short_diagnostic(result('reason ' * 200)).encode()), 280)

    def test_checked_kubernetes_response_includes_operation_exit_and_safe_cause(self):
        with self.assertRaisesRegex(RuntimeError, r'read Pod.*exit 23.*connection refused'):
            m.as_json(result('dial tcp: connection refused', 23), 'read Pod')
        with self.assertRaisesRegex(ValueError, 'read Pod.*invalid JSON'):
            m.as_json(result('', 0), 'read Pod')

    def test_report_preserves_primary_error_when_recovery_also_fails(self):
        try:
            try:
                raise RuntimeError('primary probe failed')
            finally:
                raise RuntimeError('restore failed')
        except RuntimeError as err:
            with patch.object(m.sys,'stderr', new_callable=io.StringIO) as stream:
                m.report_errors(err)
        lines = stream.getvalue().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertIn('primary', lines[0])
        self.assertIn('primary probe failed', lines[0])
        self.assertIn('recovery/cleanup', lines[1])
        self.assertIn('restore failed', lines[1])

    def test_external_command_diagnostics_do_not_repeat_credentials_or_objects(self):
        message = 'kubectl failed (4): TLS handshake timeout token=abc ::warning::hi\n{"secret":"body"}'
        with patch.object(m.sys,'stderr', new_callable=io.StringIO) as stream:
            m.report_errors(RuntimeError(message))
        self.assertIn('kubectl exit=4 TLS handshake timeout',stream.getvalue())
        for secret in ('abc','::warning','body'):
            self.assertNotIn(secret,stream.getvalue())

    def test_runtime_negative_changes_only_readonly_field(self):
        matrix = object.__new__(m.Matrix)
        matrix.template = {'spec':{'template':{'spec':{'containers':[{'image':'prepared','securityContext':
                           {'readOnlyRootFilesystem':True}}]}}}}
        with patch.object(matrix,'create',return_value=result('')) as create, patch.object(matrix,'decision') as decision:
            matrix.runtime_negative('java-runtime-rejected')
        submitted = create.call_args.args[0]
        self.assertFalse(submitted['spec']['containers'][0]['securityContext']['readOnlyRootFilesystem'])
        self.assertTrue(matrix.pod('java-runtime-restored')['spec']['containers'][0]['securityContext']['readOnlyRootFilesystem'])
        self.assertEqual(submitted['spec']['containers'][0]['image'],'prepared')
        self.assertEqual(decision.call_args.args[2:],(m.REJECT,'gp-envelope-pods','RUNTIME:'))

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
        matrix.rows = {}
        matrix.identity = dict(profile='fixed', revision='a'*40, digest='sha256:'+'1'*64, runId='delivery-'+'2'*32)
        with redirect_stdout(io.StringIO()) as output:
            matrix.record('outage',m.ERROR,m.ERROR,'unattributed')
        row = json.loads(output.getvalue())
        self.assertFalse(row['matched'])
        self.assertEqual(matrix.identity, {key:row[key] for key in matrix.identity})
        with self.assertRaises(ValueError):
            matrix.record('outage',m.ERROR,m.ERROR,'controller')

    def test_intact_update_checks_uid_generation_and_spec(self):
        state = {'metadata':{'uid':'1','generation':1,'resourceVersion':'2'},'spec':{'replicas':0}}
        updated = {**state,'metadata':{**state['metadata'],'resourceVersion':'3'}}
        self.assertEqual(m.protected_spec(state),m.protected_spec(updated))
        for changed in [{**updated,'spec':{'replicas':1}}, {**updated,'metadata':{**updated['metadata'],'uid':'2'}}]:
            self.assertNotEqual(m.protected_spec(state),m.protected_spec(changed))


class NoticeTests(unittest.TestCase):
    def test_native_diagnostics_keep_snapshot_status_and_hide_untrusted_values(self):
        module = m.module('profile_filter', m.HERE / 'experimental-envelope-profile.py')
        self.assertEqual(module.public_diagnostic(
            '#8 W: Failed to fetch https://snapshot.ubuntu.com/ubuntu/20261109T000000Z/private?token=SECRET  502 Bad Gateway'),
            'Ubuntu snapshot 20261109T000000Z HTTP 502')
        self.assertNotIn('SECRET', module.public_diagnostic('Error: ::warning:: Authorization: Bearer SECRET'))

    def test_ci_reports_installation_and_apt_without_tool_payload(self):
        module = m.module('profile_diagnostics', m.HERE / 'experimental-envelope-profile.py')
        message = 'Java APT diagnostic phase=index exit=100 cause=http-502 attempt=2/2'
        self.assertEqual(module.public_diagnostic('#11 0.123 ' + message), message)
        self.assertNotIn('private', module.public_diagnostic(message + ' private'))
        raw = {'operation':'authorized-readiness-positive', 'exit':1, 'observed':'INTEGRATION_ERROR',
               'control':'unattributed', 'diagnostic':'connection refused private'}
        clean = module.install_observation('Experimental admission ' + json.dumps(raw))
        self.assertEqual(clean['diagnostic'], 'connection refused')
        raw.update(operation='render-selected-policy', observed='CONFIGURATION_ERROR', diagnostic='unattributed (empty stderr)')
        self.assertEqual(module.install_observation('Experimental admission ' + json.dumps(raw))['observed'],
                         'CONFIGURATION_ERROR')
        raw['operation'] = 'private'
        self.assertIsNone(module.install_observation('Experimental admission ' + json.dumps(raw)))

    def test_rejected_scan_retains_only_bounded_public_findings_and_original_exit(self):
        import tempfile
        module = m.module('experimental_profile_report', m.HERE / 'experimental-envelope-profile.py')
        row = {'id':'CVE-2026-123456', 'package':'org.example:artifact', 'installed':'1.2.3',
               'fixed':'1.3.0', 'severity':'CRITICAL', 'ecosystem':'jar', 'advisorySource':'ghsa',
               'severitySource':'nvd', 'Description':'PRIVATE_TOKEN', 'URL':'https://user:PRIVATE_TOKEN@host'}
        bad = {**row, 'id':'::error::PRIVATE_TOKEN', 'package':'https://user@host/PRIVATE_TOKEN',
               'fixed':'1.2\n::warning::PRIVATE_TOKEN', 'advisorySource':'https://github.com/token/PRIVATE_TOKEN'}
        data = {'scanner':'trivy', 'status':'BLOCKED', 'count':8, 'truncated':True, 'findings':[row, bad] + [row]*6}
        with tempfile.TemporaryDirectory() as work:
            note = Path(work) / 'note'
            lifecycle = {'schema':'evidence-lifecycle-summary/v1', 'functionalExitStatus':1, 'cleanupStatus':0, 'retained':False}
            note.write_text('java Development analysis ' + json.dumps(data) + '\njava ' + json.dumps(lifecycle))
            output = io.StringIO()
            with redirect_stdout(output):
                module.report_ci(note, ['java'])
        self.assertNotIn('PRIVATE_TOKEN', output.getvalue())
        notices = [json.loads(msg.split('java::')[1]) for msg in output.getvalue().splitlines()]
        summary = next(n for n in notices if n['section']=='blockingAnalysis')
        self.assertEqual((summary['status'], summary['count'], len(summary['findings']), summary['truncated']),('BLOCKED',8,6,True))
        self.assertEqual(summary['findings'][0]['advisorySource'],'ghsa')
        self.assertEqual(summary['findings'][0]['severitySource'],'nvd')
        self.assertIsNone(summary['findings'][1]['id'])
        self.assertIsNone(summary['findings'][1]['fixed'])
        self.assertEqual(next(n for n in notices if n['section']=='outcome')['evidence-lifecycle-summary']['functionalExitStatus'],1)

    def test_java_test_projection_preserves_safe_classifications(self):
        module = m.module('profile_java_projection', m.HERE / 'experimental-envelope-profile.py')
        for phase, category in (('preparation','insufficient-capacity'), ('execution','out-of-memory'),
                                ('download','dependency-resolution'), ('tests','assertion-failure'),
                                ('verification','invalid-report'), ('execution','unknown')):
            with self.subTest(category=category):
                data = {'phase':phase, 'category':category, 'reason':'::error::PRIVATE',
                        'diagnostic':{'surefire':'verified', 'tests':3, 'assertionsFailed':1,
                                      'truncated':True, 'coordinate':'org.example:PRIVATE:1.0'}}
                kind, item = module.java_test_observation('Java test diagnostic '+json.dumps(data))
                self.assertEqual((kind, item['phase'], item['category']), ('diagnostic', phase, category))
                self.assertEqual(item['diagnostic'], {'surefire':'verified', 'tests':3, 'assertionsFailed':1,
                                                       'truncated':True})
        data = {'phase':'tests','category':'success','processExitCode':0,'commandExitCode':0,
                'collection':'complete','cleanup':'complete','temporaries':'retired'}
        for key, bad in (('commandExitCode', True), ('processExitCode', -500), ('phase', ['tests']),
                         ('category','::warning::PRIVATE'), ('cleanup', 'closed')):
            self.assertIsNone(module.java_test_observation('Java test summary '+json.dumps({**data, key:bad})))
        for line in ('Java test diagnostic []', 'Java test summary {', '::error title=Java test summary::{}',
                     'Java test diagnostic '+json.dumps({**data, 'padding':'x'*2048})):
            self.assertIsNone(module.java_test_observation(line))

    def test_docker_projection_only_for_failure_and_never_copies_client_text(self):
        project = m.module('java_projection', m.HERE / 'experimental-envelope-profile.py').java_test_observation
        data = dict(phase='preparation', category='preparation-failure', operation='image-acquisition',
                    symptom='http-429', processExitCode=None, commandExitCode=1, cleanup='pending',
                    temporaries='recovery-pending', collection='not-executed')
        def summary(**overrides):
            return project('Java test summary '+json.dumps({**data, 'reason':'::error::PRIVATE', **overrides}))[1]
        self.assertEqual(summary(), data)
        for invalid in (dict(operation='::error::PRIVATE'), dict(symptom=['http-429']),
                        dict(operation='start'), dict(commandExitCode=0)):
            self.assertNotIn('symptom', summary(**invalid))
            self.assertNotIn('operation', summary(**invalid))

    def test_resolution_projection_rejects_untrusted_aliases_and_contradictions(self):
        project = m.module('java_projection', m.HERE / 'experimental-envelope-profile.py').java_test_observation
        prefix = 'Java test diagnostic '
        detail = dict(resolutionScope='plugin', component='maven-clean-plugin', failureKind='http-server-error',
                      httpStatus=503)
        value = dict(phase='download', category='dependency-resolution', diagnostic=detail)
        self.assertEqual(project(prefix+json.dumps(value))[1], value)
        for bad in (dict(component='::error::PRIVATE'), dict(component=['maven-clean-plugin']),
                    dict(resolutionScope='PRIVATE'), dict(failureKind='PRIVATE'), dict(httpStatus=404),
                    dict(httpStatus=True), dict(httpStatus=503.0), dict(failureKind='read-timeout')):
            with self.subTest(bad=bad):
                projected = project(prefix+json.dumps(dict(value, diagnostic={**detail,**bad})))[1]
                self.assertNotIn('diagnostic', projected)
        duplicate = json.dumps(value).replace('"httpStatus":', '"httpStatus": 502, "httpStatus":')
        self.assertIsNone(project(prefix+duplicate))

    def test_f13_diagnostics_do_not_infer_completion_or_mix_candidates(self):
        import tempfile
        module = m.module('profile_f13_ci', m.HERE / 'experimental-envelope-profile.py')
        record = {'schema':'experimental-envelope-f13/v1', 'case':'f13-ci', 'profile':'node',
                  'digest':'sha256:' + '1' * 64, 'revision':'a' * 40, 'observed':'MISSING_RESULTS'}
        with tempfile.TemporaryDirectory() as work:
            note = Path(work) / 'note'
            note.write_text('f13 ' + json.dumps(record) + '\nf13 F13 integration error: recovery transport failure\n')
            output = io.StringIO()
            with redirect_stdout(output):
                module.report_ci(note, ['f13'])
            sections = [json.loads(line.split('f13::')[1]) for line in output.getvalue().splitlines()]
            self.assertEqual(next(r for r in sections if r['section']=='outcome')['missingObservations'],
                             ['f13-admission', 'f13-recovery'])
            self.assertIn('recovery transport failure', output.getvalue())
            for bad in (record, dict(record, case='f13-recovery', digest='sha256:'+'2'*64),
                        dict(record, case='f13-recovery', revision='c'*40)):
                note.write_text(''.join('f13 ' + json.dumps(entry) + '\n' for entry in (record,bad)))
                with redirect_stdout(io.StringIO()):
                    self.assertNotEqual(module.report_ci(note, ['f13']), 0)

    def test_java_test_failure_survives_workflow_filter_and_retirement(self):
        import tempfile
        module = m.module('profile_java_ci', m.HERE / 'experimental-envelope-profile.py')
        # Execute the workflow's actual capture filter, including its limit for incidental messages.
        workflow = (m.ROOT / '.github/workflows/experimental-envelope.yml').read_text()
        capture = workflow.split("""awk -v note="$note" -v profile="$profile" '""", 1)[1].split("' || result=$?", 1)[0]
        fields = dict(surefire='missing', log='examined', resolutionScope='plugin', component='maven-surefire-plugin',
                      failureKind='http-rate-limit', httpStatus=429)
        diagnostic = {'phase':'download','category':'dependency-resolution', 'reason':'::error::PRIVATE',
                      'diagnostic':{**fields, 'coordinate':'org.example:PRIVATE:1'}}
        summary = {**diagnostic, 'processExitCode':1, 'commandExitCode':1, 'cleanup':'complete',
                   'temporaries':'retired', 'collection':'complete'}
        lifecycle = {'schema':'evidence-lifecycle-summary/v1', 'functionalExitStatus':1, 'cleanupStatus':0, 'retained':False}
        lines = ['Error: PRIVATE']*45 + ['::error title=Java test summary::PRIVATE', 'Java test summary '+'x'*2050,
                 'Java test diagnostic '+json.dumps(diagnostic), 'Java test summary '+json.dumps(summary)]
        # Repeated cleanup or producer lines must not replace the first diagnosis or flood the notice.
        lines.extend(['Java test summary '+json.dumps({**summary, 'category':'cleanup-failure'})]*8)
        lines.append(json.dumps(lifecycle))
        with tempfile.TemporaryDirectory() as work:
            note = Path(work) / 'note'
            subprocess.run(['awk','-v','profile=java','-v','note='+str(note),capture],
                           input='\n'.join(lines),text=True,check=True)
            self.assertEqual(note.read_text().count('java Java test summary'), 4)
            output = io.StringIO()
            with redirect_stdout(output):
                module.report_ci(note, ['java'])
        notices = output.getvalue().splitlines()
        self.assertNotIn('PRIVATE', output.getvalue())
        self.assertTrue(all(len(line.encode()) < 4096 for line in notices))
        published = [json.loads(line.split('java::')[1]) for line in notices]
        tests = next(r['observations'] for r in published if r['section'] == 'javaTests')
        self.assertEqual(tests['diagnostic'], {'phase':'download','category':'dependency-resolution',
                                               'diagnostic':fields})
        self.assertEqual(tests['summary'], {**tests['diagnostic'], 'processExitCode':1, 'commandExitCode':1,
                                            'cleanup':'complete', 'temporaries':'retired','collection':'complete'})
        self.assertEqual(next(r for r in published if r['section']=='outcome')['evidence-lifecycle-summary'], lifecycle)

    def test_projection_preserves_which_pinned_material_failed(self):
        module = m.module('profile_material_report', m.HERE / 'experimental-envelope-profile.py')
        message = 'Java APT diagnostic phase=verify-payload exit=66 cause=unexpected-deb attempt=2/2 material=glibc'
        self.assertEqual(module.public_diagnostic('#9 2.45 '+message), message)
        self.assertEqual(module.public_diagnostic('#7 0.6 Java APT verified material=apt'), 'Java APT verified material=apt')
        self.assertNotIn('private', module.public_diagnostic(message + ' private'))

    def test_installer_attempt_records_the_admin_operation_and_timing(self):
        module = m.module('profile_install_attempt', m.HERE / 'experimental-envelope-profile.py')
        receipt = {'operation':'selected-policy-dry-run-2', 'exit':0, 'observed':'ACCEPT',
                   'control':'admin/CIP-dry-run', 'diagnostic':'completed', 'attempt':2, 'durationMs':93, 'totalMs':1217}
        self.assertEqual(module.install_observation('Experimental admission ' + json.dumps(receipt)), receipt)
        receipt['totalMs'] = 'untrusted'
        self.assertIsNone(module.install_observation('Experimental admission ' + json.dumps(receipt)))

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
        outcome = next(g for g in groups if g['section'] == 'outcome')
        self.assertFalse(outcome['evidence-lifecycle-summary']['retained'])
        self.assertEqual(outcome['stopped'],['actual-stage'])
        self.assertEqual(outcome['lastCompleted'],['one'])
