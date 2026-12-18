#!/usr/bin/env python3
"""Observe the opted-in controller in a single active development delivery."""
import argparse
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
NAMESPACE = 'tfm-golden'
ACTOR = 'system:serviceaccount:tfm-golden:deployer'
CONTROL_NS = 'gp-envelope-system'



def module(name, file):
    spec = importlib.util.spec_from_file_location(name, file)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


observations = module('envelope_observations', HERE / 'experimental-envelope-observations.py')
TYPES = observations.TYPES
ACCEPT, REJECT, ERROR, PENDING = observations.ACCEPT, observations.REJECT, observations.ERROR, observations.PENDING
fault = module('envelope_matrix_resilience', HERE / 'experimental-envelope-resilience.py')
short_diagnostic = fault.short_diagnostic


def as_json(result, operation):
    raw = fault.checked(result, operation)
    try:
        return json.loads(raw)
    except ValueError as exc:
        raise ValueError(operation + ' returned invalid JSON') from exc


def report_errors(error):
    # A failing finally clause carries the original fault in __context__.
    # Record both before M1 retires the run, without echoing subprocess argv,
    # response bodies, chained parser input or other untrusted text.
    errors = [error]
    while errors[-1].__context__ is not None and not errors[-1].__suppress_context__ and len(errors) < 6:
        errors.append(errors[-1].__context__)
    for index, exc in enumerate(reversed(errors)):
        role = 'primary' if index == 0 else 'recovery/cleanup'
        if isinstance(exc, subprocess.TimeoutExpired):
            detail = 'subprocess timed out after ' + str(exc.timeout) + ' seconds'
        elif isinstance(exc, subprocess.SubprocessError):
            detail = type(exc).__name__ + ' exit=' + str(getattr(exc, 'returncode', 'unknown'))
        elif isinstance(exc, (KeyError, json.JSONDecodeError)):
            detail = type(exc).__name__ + ' in API or fixture response'
        else:
            message = str(exc)
            # The imported installer may raise its own command + raw stderr.
            external = re.match(r'^(docker|kubectl|kind|helm|cosign|curl) failed \((-?\d+)\):', message)
            if external:
                proc = subprocess.CompletedProcess([], int(external[2]), '', message[external.end():])
                detail = external[1] + ' exit=' + external[2] + ' ' + short_diagnostic(proc)
            else:
                line = message.split('\n', 1)[0]
                if re.search(r'Bearer |Authorization:|password|token[=:]|-----BEGIN|[?].*?=|::|##\[|\x1b|https?://|[{}]', line, re.I):
                    detail = short_diagnostic(subprocess.CompletedProcess([], 1, '', line))
                else:
                    detail = re.sub(r'[^ -~]', ' ', line)[:400]
        print('Admission matrix integration error: ' + role + ' ' + detail, file=sys.stderr, flush=True)


def classify(result, control, marker, *, principal=ACTOR):
    """Only a single named policy/binding or the exact RBAC decision is a rejection."""
    if result.returncode == 0:
        return ACCEPT
    text = result.stderr
    if re.search(r'failed calling webhook|timed? out|context deadline exceeded|connection refused|Internal error|certificate signed by unknown|failed to fetch', text, re.I):
        return ERROR
    if control == 'RBAC':
        return REJECT if f'User "{principal}" cannot ' in text and marker in text and 'is forbidden:' in text and 'denied the request' not in text else ERROR
    vap = re.findall(r"ValidatingAdmissionPolicy '([^']+)' with binding '([^']+)' denied request: ([^\n]+)", text)
    if vap:
        return REJECT if len(vap) == 1 and vap[0][:2] == (control, control) and vap[0][2].startswith(marker) and 'admission webhook' not in text else ERROR
    return ERROR


def missing_decision(result, webhook, policy, requirement):
    if result.returncode == 0:
        return ACCEPT
    text = result.stderr
    if text.count('admission webhook "' + webhook + '" denied the request:') != 1:
        return ERROR
    if re.findall(r'failed policy: ([a-z0-9.-]+)', text) != [policy]:
        return ERROR
    matches = re.findall(r'no matching attestations with type (\S+?), checked the following predicateTypes:', text)
    if matches != [TYPES[requirement]] or re.search(r'connection refused|timeout|failed fetching|unauthorized|x509:|ValidatingAdmissionPolicy', text, re.I):
        return ERROR
    return REJECT


def controller_reference(obj, kind):
    matches = [r for r in obj['metadata'].get('ownerReferences', []) if r.get('controller') and r.get('kind') == kind]
    if len(matches) != 1 or matches[0].get('apiVersion') != 'apps/v1':
        raise ValueError('Ambiguous workload owner')
    return matches[0]


def protected_spec(obj):
    return [obj['metadata']['uid'], obj['metadata']['generation'], obj['spec']]


def workload_identity_matches(pod):
    # Check the effective Pod, including after I3. Equality alone accepts 0 as False.
    spec = pod.get('spec')
    return (isinstance(spec, dict) and spec.get('serviceAccountName') == 'default'
            and spec.get('automountServiceAccountToken') is False)


class Matrix:
    namespace = NAMESPACE
    diagnostic = staticmethod(short_diagnostic)

    def __init__(self, profile, context='context'):
        self.rows = {}
        self.state = Path(os.environ['GP_RUN_STATE'])
        backend = module('envelope_matrix_controller', ROOT / 'src/envelope-controller.py')
        lifecycle = backend.lifecycle
        receipt = lifecycle.inspect(self.state)
        state = self.file('state.json')
        owner = receipt['owner']
        producer = lifecycle.regular_json(Path(receipt['rootDirectory']) / 'producer.json')
        if os.getpgrp() != producer['processGroup'] or not lifecycle.live(producer['owner']):
            raise ValueError('Admission matrix is outside the active M1 producer group')
        if (receipt['mode'] != 'development' or os.environ['GP_RUN_MODE'] != 'development'
                or os.environ['GP_RUN_RECOVERY'] != '0' or str(owner['pid']) != os.environ.get('GP_RUN_SUPERVISOR_PID')
                or not lifecycle.live(owner)):
            raise ValueError('An active development delivery is required')
        if (not re.fullmatch(r'delivery-[a-f0-9]{32}', receipt['runId']) or state['cluster'] != 'tfm-' + receipt['runId']
                or receipt['privateDirectory'] != os.environ['GP_RUN_PRIVATE'] or state['private'] != receipt['privateDirectory']):
            raise ValueError('Run ownership differs from the M1 receipt')
        # Revalidate the kind node ID, isolated registry, and exact admin kubeconfig
        # against the live daemon before any lab mutation. M1 retires the copy.
        scratch = Path(receipt['privateDirectory']) / ('envelope-matrix-' + context)
        scratch.mkdir(mode=0o700)
        self.kube = str(backend.Cluster(receipt,state,scratch).config)
        expected_profile = 'delivery-v1' if profile == 'fixed' else 'consumer-v1'
        if (state['profile'] != expected_profile or (profile != 'fixed' and
                state.get('consumerBinding', {}).get('profile') != profile + '-http-consumer/v1')):
            raise ValueError('Selected profile differs from trusted delivery')
        revision = state['sourceCommit'] if profile == 'fixed' else state['consumerBinding']['engineCommit']
        self.identity = {'profile':profile, 'revision':revision, 'runId':receipt['runId'], 'digest':state['digest']}
        self.cluster = state['cluster']
        self.image = state['imageRepository'] + '@' + state['digest']
        self.build_tag = state['buildTag']
        self.template = self.file('tfm-golden.json')
        self.catalog = self.file('envelope-catalog.json')
        publication = self.file('envelope-publication.json')
        raw = (self.state / 'envelope-catalog.json').read_bytes()
        if (publication['image'] != self.image or hashlib.sha256(raw).hexdigest() != publication['catalogSha256']
                or self.catalog['admission'] != {'namespace': NAMESPACE, 'context': self.cluster}):
            raise ValueError('Prepared input differs from active image or context')
        self.cip = self.verify_policy(self.image, publication)
        for kind in ('validatingwebhookconfiguration','mutatingwebhookconfiguration'):
            backend.check_hook(self.get(kind,backend.HOOK),kind,backend.HOOK)
        if self.get('namespace',NAMESPACE)['metadata']['labels'].get('policy.sigstore.dev/include') != 'true':
            raise ValueError('Workload namespace is outside the validating webhook selector')
        self.webhook = backend.HOOK

    def verify_policy(self, image, publication):
        expected = 'gp-envelope-' + hashlib.sha256(image.encode()).hexdigest()[:40]
        cip = self.get('clusterimagepolicy.policy.sigstore.dev', expected)
        # Compare the entire live spec after Kubernetes performs its defaulting.
        # The comparison input is freshly rendered from the publication receipt.
        rendered = subprocess.run(['node', str(ROOT/'src/envelope-policy.mjs'), str(self.state/'envelope-catalog.json'),
                                   publication['catalogSha256'], image], capture_output=True, text=True, timeout=30)
        if rendered.returncode:
            raise ValueError('Unable to render the publication receipt for comparison')
        desired = json.loads(rendered.stdout)
        if desired['metadata']['name'] != expected or cip['spec']['mode'] != 'enforce':
            raise ValueError('Expected enforcing CIP for the published digest')
        desired['metadata']['resourceVersion'] = cip['metadata']['resourceVersion']
        dry_run = as_json(self.k('replace', '--dry-run=server', '-f', '-', '-o', 'json', obj=desired),
                          'compare rendered ClusterImagePolicy by server-side dry run')
        if dry_run['metadata']['uid'] != cip['metadata']['uid'] or dry_run['spec'] != cip['spec']:
            raise ValueError('Live CIP authority, selection or policy differs from trusted preparation')
        return cip

    def file(self, name):
        return json.loads((self.state / name).read_bytes())

    def k(self, *args, actor=False, workload=False, obj=None, timeout=40):
        cmd = ['kubectl', '--kubeconfig', self.kube, '--context', 'kind-' + self.cluster, '--request-timeout=30s']
        if actor and workload:
            raise ValueError('Ambiguous admission identity')
        if actor:
            cmd += ['--as', ACTOR]
        if workload:
            cmd += ['--as', self.workload_user, '--as-group=system:authenticated',
                    '--as-group=system:serviceaccounts', '--as-group=system:serviceaccounts:' + NAMESPACE]
        try:
            return subprocess.run(cmd + list(args), input=json.dumps(obj) if obj is not None else None,
                                  text=True, capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return subprocess.CompletedProcess(cmd, 124, '', 'Client timed out waiting for apiserver')

    def read_api(self, label, args):
        # After a complete controller restart, kubectl discovery/CRD conversion
        # can briefly fail while the matching Deployment is already ready.
        # Retry only unavailable reads. Absence, RBAC and invalid data still fail.
        deadline = time.monotonic() + 50
        for attempt in range(5):
            result = self.k('get', *args)
            if not result.returncode:
                try:
                    obj = json.loads(result.stdout)
                    if not isinstance(obj, dict):
                        raise ValueError('not an object')
                    return obj
                except ValueError as exc:
                    raise ValueError(label + ': API returned invalid JSON object') from exc
            text = result.stderr
            transient = (result.returncode == 124 or re.search(
                r'connection refused|connection reset|unexpected EOF|no endpoints available for service|'
                r'serviceunavailable|server is currently unable to handle|context deadline exceeded|'
                r'i/o timeout|TLS handshake timeout|connection to the server .* was refused', text, re.I))
            if not transient or attempt == 4 or time.monotonic() >= deadline:
                raise RuntimeError(label + ' failed, exit ' + str(result.returncode) + ': ' + short_diagnostic(result))
            time.sleep(2)

    def get(self, *args):
        return self.read_api('kubectl get ' + ' '.join(args), [*args, '-o', 'json'])

    def system_get(self, resource, name=None):
        # Use fixed, typed API collections in the controller namespace. Ordinary
        # kubectl get emits a generic List and performs discovery; the raw API
        # gives an unambiguous resource-specific List even with zero endpoints.
        resources = {'services': ('v1', 'Service'), 'pods': ('v1', 'Pod'),
                     'replicasets': ('apps/v1', 'ReplicaSet'), 'deployments': ('apps/v1', 'Deployment'),
                     'endpointslices': ('discovery.k8s.io/v1', 'EndpointSlice')}
        version, kind = resources[resource]
        path = ('/api/' if version == 'v1' else '/apis/') + version + '/namespaces/' + CONTROL_NS + '/' + resource
        if name is not None:
            if not re.fullmatch(r'[a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?', name):
                raise ValueError('Invalid controller resource name')
            path += '/' + name
        elif resource == 'endpointslices':
            path += '?labelSelector=kubernetes.io%2Fservice-name%3Dwebhook'
        obj = self.read_api('controller namespace GET ' + resource + '/' + (name or '(list)'), ['--raw', path])
        if obj.get('apiVersion') != version or obj.get('kind') != kind + ('List' if name is None else ''):
            raise ValueError('Unexpected controller API version/kind for ' + resource)
        items = obj.get('items') if name is None else [obj]
        if not isinstance(items, list):
            raise ValueError('Invalid controller API list for ' + resource)
        for item in items:
            meta = item.get('metadata', {})
            if meta.get('namespace') != CONTROL_NS or not meta.get('uid') or (name and meta.get('name') != name):
                raise ValueError('Controller resource identity/namespace mismatch for ' + resource)
        return obj

    def pod(self, name):
        return {'apiVersion':'v1', 'kind':'Pod', 'metadata':{'name':name, 'namespace':NAMESPACE},
                'spec':copy.deepcopy(self.template['spec']['template']['spec'])}

    def create(self, obj, actor=True, timeout=40):
        return self.k('create', '--dry-run=server', '-f', '-', '-o','json', actor=actor, obj=obj, timeout=timeout)

    def record(self, case, expected, observed, control, detail=''):
        if case in self.rows or observed not in (ACCEPT, REJECT, ERROR, PENDING, 'CONFIGURATION_ERROR'):
            raise ValueError('Invalid or duplicate observation ' + case)
        row = dict(case=case, expected=expected, observed=observed, control=control,
                   matched=observed != PENDING and observed == expected and control != 'unattributed')
        if expected == 'OBSERVATION_ONLY':
            row['matched'] = None
        if detail:
            row['detail'] = str(detail)[:280]
        self.rows[case] = row
        print(json.dumps({'schema':'experimental-envelope-admission-case/v1',**self.identity,**row},separators=(',',':')), flush=True)

    def decision(self, name, result, expected, control, marker):
        observed = classify(result,control,marker)
        detail = short_diagnostic(result) if observed != expected else 'kubectl exit ' + str(result.returncode)
        self.record(name,expected,observed,control if observed != ERROR else 'unattributed', detail)

    def baseline(self):
        steps = self.file('delivery-steps.json')
        for case, step in [('deployment-create','deploy'),('rollout','rollout'),('deployed-digest','deployedDigest'),('http','http')]:
            receipt = steps[step]
            self.record(case,ACCEPT,ACCEPT if receipt['status'] == 'PASS' and receipt['image'] == self.image else ERROR,'delivery/' + step)
        deployment = self.get('deployment','quotes-node','-n',NAMESPACE)
        observed = self.file('deployed-image.json')
        pods = observed['pods']
        owned = bool(pods) and observed['status'] == 'PASS' and observed['toImage'] == self.image
        for index, item in enumerate(pods):
            pod = self.get('pod',item['name'],'-n',NAMESPACE)
            owned = workload_identity_matches(pod) and owned
            replica = controller_reference(pod,'ReplicaSet')
            rs = self.get('replicaset',replica['name'],'-n',NAMESPACE)
            owned = owned and pod['metadata']['uid'] == item['uid'] and replica['uid'] == rs['metadata']['uid'] and controller_reference(rs,'Deployment')['uid'] == deployment['metadata']['uid']
            if index == 0:
                self.generated_pod = pod['metadata']['name']
        self.record('generated-pods',ACCEPT,ACCEPT if owned else ERROR,'deployment-replicaset-pod-ownership')
        if not owned:
            raise ValueError('Unexpected workload owner, service account or token mount')
        self.workload_user = 'system:serviceaccount:' + NAMESPACE + ':default'
        self.decision('pod-create',self.create(self.pod('envelope-pod-create')),ACCEPT,'server-dry-run','')
        update = copy.deepcopy(deployment)
        update['metadata'].setdefault('annotations',{})['tfm-goldenpath.dev/experimental-probe'] = 'authorized-update'
        self.decision('authorized-deployment-update',self.k('replace','--dry-run=server','-f','-',actor=True,obj=update),ACCEPT,'server-dry-run','')
        for case, resource, name, endpoint in (
                ('actor-cannot-change-policy', 'clusterimagepolicies', self.cip['metadata']['name'],
                 '/apis/policy.sigstore.dev/v1beta1/clusterimagepolicies/'),
                ('actor-cannot-change-expectations', 'validatingadmissionpolicies', 'gp-envelope-pods',
                 '/apis/admissionregistration.k8s.io/v1/validatingadmissionpolicies/'),
                ('actor-cannot-change-namespace', 'namespaces', NAMESPACE, '/api/v1/namespaces/')):
            # kubectl patch starts with a GET, which is independently forbidden
            # to these identities. The raw dry-run PUT tests the update verb.
            changed = self.get(resource, name)
            changed['metadata'].setdefault('annotations', {})['tfm-goldenpath.dev/experimental-probe'] = 'rbac'
            put = ('replace', '--raw', endpoint + name + '?dryRun=All', '-f', '-')
            marker = 'cannot update resource "' + resource + '"'
            self.decision(case,self.k(*put,actor=True,obj=changed),REJECT,'RBAC',marker)
            if case in ('actor-cannot-change-policy','actor-cannot-change-expectations'):
                # Probe the identity of the actual Pods as well as the separate
                # service account which requested their Deployment.
                attempted = self.k(*put,workload=True,obj=changed)
                observed = classify(attempted, 'RBAC', marker, principal=self.workload_user)
                detail = self.workload_user if observed == REJECT else short_diagnostic(attempted)
                self.record(case.replace('actor-', 'workload-', 1), REJECT, observed,
                            'RBAC' if observed != ERROR else 'unattributed', detail)
        other = self.pod('envelope-cross-namespace')
        other['metadata']['namespace'] = 'default'
        self.decision('actor-outside-namespace',self.create(other),REJECT,'RBAC','cannot create resource "pods"')

    def node_packages(self):
        """Compare the rolled-out Pod's offline APK database with its digest-bound SBOM."""
        expected = observations.NODE_APK
        sbom = self.file('sbom.cdx.json')
        if sbom['metadata']['component']['name'] != self.image:
            raise ValueError('SBOM belongs to a different image')
        for name, version in expected.items():
            prefix = f'pkg:apk/alpine/{name}@'
            matches = [c for c in sbom['components'] if c.get('purl', '').startswith(prefix)]
            if (len(matches) != 1 or matches[0]['name'] != name or matches[0]['version'] != version
                    or matches[0]['purl'].split('?')[0] != prefix + version):
                raise ValueError('Unexpected SBOM package: ' + name)
        installed = as_json(self.k('exec', '-n', NAMESPACE, self.generated_pod, '-c', 'quotes-node',
                                   '--', '/sbin/apk', 'query', '--no-network', '--installed', '--fields',
                                   'name,version', '--format', 'json', *expected), 'read installed APK versions')
        versions = {row['name']: row['version'] for row in installed}
        if len(installed) != len(expected) or versions != expected:
            raise ValueError('Unexpected installed APK versions')
        report = self.file('vulnerabilities.json')
        if (report['Metadata']['Reference'] != self.image
                or not any(r.get('Type') == 'alpine' for r in report['Results'])):
            raise ValueError('Missing Alpine scan for deployed image')
        return versions

    def java_runtime(self):
        """Check the deployed JVM and installed Debian packages without starting a second JVM."""
        pod = self.get('pod', self.generated_pod, '-n', NAMESPACE)
        container, = pod['spec']['containers']
        template, = self.template['spec']['template']['spec']['containers']
        uid = container['securityContext']['runAsUser']
        limit = container['resources']['limits']['memory']
        if (container['name'] != 'quotes-node' or container['image'] != self.image
                or container['securityContext']['runAsNonRoot'] is not True
                or uid != 10001 or uid != template['securityContext']['runAsUser']
                or limit != '192Mi' or limit != template['resources']['limits']['memory']):
            raise ValueError('Unexpected Java Pod image, UID or memory limit')

        def probe(*args):
            result = self.k('exec', '-n', NAMESPACE, self.generated_pod, '-c', 'quotes-node', '--', *args)
            return fault.checked(result, 'read Java runtime')

        expected = observations.JAVA_DEB
        rows = probe('/usr/bin/dpkg-query', '-W', r'-f=${Package}\t${Version}\t${Status}\n', *expected).splitlines()
        versions = {}
        for row in rows:
            fields = row.split('\t')
            if len(fields) != 3 or fields[2] != 'install ok installed':
                raise ValueError('Unexpected installed Debian package status')
            versions[fields[0]] = fields[1]
        if len(rows) != len(expected) or versions != expected:
            raise ValueError('Unexpected installed Debian versions')
        sbom = self.file('sbom.cdx.json')
        if sbom['metadata']['component']['name'] != self.image:
            raise ValueError('SBOM belongs to a different image')
        for name, version in versions.items():
            # Trivy emits the full version in CycloneDX and encodes the epoch separately in the PURL.
            epoch, _, release = version.rpartition(':')
            arch = 'all' if name == 'locales' else 'amd64'
            prefix = f'pkg:deb/ubuntu/{name}@'
            purl = f'{prefix}{quote(release)}?arch={arch}&distro=ubuntu-24.04'
            if epoch:
                purl += '&epoch=' + epoch
            matches = [c for c in sbom['components'] if c.get('purl', '').startswith(prefix)]
            if (len(matches) != 1 or matches[0]['name'] != name or matches[0]['version'] != version
                    or matches[0]['purl'] != purl):
                raise ValueError('Unexpected SBOM package: ' + name)

        # Inspect the unfiltered report too, in case the advisory changes severity.
        report = self.file('vulnerabilities.json')
        if (report['Metadata']['Reference'] != self.image
                or not any(r.get('Type') == 'ubuntu' for r in report['Results'])):
            raise ValueError('Missing Ubuntu scan for deployed image')
        if any(v['VulnerabilityID'] == 'CVE-2026-150246' for r in report['Results'] for v in r.get('Vulnerabilities', [])):
            raise ValueError('CVE-2026-150246 still present')

        if probe('/usr/bin/readlink', '/proc/1/exe').strip() != '/opt/java/openjdk/bin/java':
            raise ValueError('Unexpected Java process executable')
        release = probe('/usr/bin/cat', '/opt/java/openjdk/release')
        java = observations.JAVA_RUNTIME['javaVersion']
        if not re.search(r'^JAVA_RUNTIME_VERSION="' + re.escape(java) + r'(?:-LTS)?"$', release, re.M):
            raise ValueError('Unexpected Java runtime version')
        status = probe('/usr/bin/cat', '/proc/1/status')
        if not re.search(r'^Uid:(?:[ \t]+' + str(uid) + r'){4}$', status, re.M):
            raise ValueError('Unexpected Java process UID')
        argv = probe('/usr/bin/cat', '/proc/1/cmdline').removesuffix('\0').split('\0')
        dockerfile = (ROOT / 'templates/java-http/service/Dockerfile').read_text()
        entrypoint, = re.findall(r'^ENTRYPOINT (.+)$', dockerfile, re.M)
        heap = [arg[4:] for arg in argv if arg.startswith('-Xmx')]
        if argv != json.loads(entrypoint) or heap != ['64m']:
            raise ValueError('Unexpected Java entrypoint or memory constraints')
        return dict(installedDeb=versions, javaVersion=java, uid=uid, memoryLimit=limit, maxHeap=heap[0],
                    advisories={'CVE-2026-150246':'ABSENT'})

    def runtime_negative(self, case):
        # A dry-run on the prepared image changes only the protected read-only
        # root filesystem field. The next baseline request uses the original.
        pod = self.pod(case)
        pod['spec']['containers'][0]['securityContext']['readOnlyRootFilesystem'] = False
        self.decision(case, self.create(pod), REJECT, 'gp-envelope-pods', 'RUNTIME:')

    def defensive(self):
        for case, reference in [('mutable-reference',self.build_tag),('unprepared-digest',self.image.split('@')[0] + '@sha256:' + '0'*64)]:
            obj = self.pod('envelope-' + case)
            obj['spec']['containers'][0]['image'] = reference
            self.decision(case,self.create(obj),REJECT,'gp-envelope-pods','IMAGE_REPOSITORY:')
        self.runtime_negative('restricted-container')
        obj = self.pod('envelope-host-path')
        obj['spec']['volumes'] = [{'name':'probe','hostPath':{'path':'/nonexistent-golden-path-test','type':'Directory'}}]
        self.decision('host-path',self.create(obj),REJECT,'gp-envelope-pods','HOST_PATH:')
        container = self.template['spec']['template']['spec']['containers'][0]
        pod = self.get('pod',self.generated_pod,'-n',NAMESPACE)
        pod['spec'].setdefault('ephemeralContainers', []).append(
            {'name':'envelope-probe','image':self.image,'securityContext':container['securityContext']})
        endpoint = '/api/v1/namespaces/' + NAMESPACE + '/pods/' + self.generated_pod + '/ephemeralcontainers?dryRun=All'
        for case, restricted, control, marker in [('ephemeral-rbac',True,'RBAC','cannot update resource "pods/ephemeralcontainers"'),
                                                  ('ephemeral-runtime',False,'gp-envelope-pods-ephemeralcontainers','EPHEMERAL:')]:
            result = self.k('replace','--raw',endpoint,'-f','-',obj=pod,actor=restricted)
            self.decision(case,result,REJECT,control,marker)
        # Persist only a zero-replica probe, so an unexpected UPDATE acceptance
        # cannot start the relaxed test template. It belongs to this M1 cluster.
        fixture = copy.deepcopy(self.template)
        name = 'envelope-update-probe'
        fixture['metadata']['name'] = name
        spec = fixture['spec']
        spec['replicas'] = 0
        spec['selector']['matchLabels']['app'] = name
        spec['template']['metadata']['labels']['app'] = name
        before = as_json(self.k('create','-f','-','-o','json',obj=fixture,actor=True),
                         'create zero-replica Deployment for UPDATE check')
        field = '/spec/template/spec/containers/0/securityContext/readOnlyRootFilesystem'
        patch = [{'op':'test','path':'/metadata/uid','value':before['metadata']['uid']},
                 {'op':'test','path':'/metadata/generation','value':before['metadata']['generation']},
                 {'op':'test','path':field,'value':True}, {'op':'replace','path':field,'value':False}]
        result = self.k('patch','deployment',name,'-n',NAMESPACE,'--type=json','-p',json.dumps(patch),actor=True)
        self.decision('rejected-update',result,REJECT,'gp-envelope-deployments','RUNTIME:')
        after = self.get('deployment',name,'-n',NAMESPACE)
        intact = self.rows['rejected-update']['matched'] and protected_spec(before) == protected_spec(after)
        self.record('live-update-intact',ACCEPT,ACCEPT if intact else ERROR,'persisted-uid-generation-and-spec')
        with ThreadPoolExecutor(max_workers=2) as pool:
            requests = list(pool.map(lambda i:self.create(self.pod('envelope-concurrent-' + str(i))),range(2)))
        self.record('concurrent-authorized',ACCEPT,ACCEPT if all(r.returncode == 0 for r in requests) else ERROR,'two-concurrent-server-dry-runs')
        self.decision('repeated-authorized',self.create(self.pod('envelope-concurrent-0')),ACCEPT,'repeated-server-dry-run','')

    def evidence(self, helper, cases):
        def fixture(mode):
            result = subprocess.run(['node',str(HERE/helper),str(self.state),mode],
                                    text=True,capture_output=True,timeout=220)
            if result.returncode:
                raise ValueError('Failed registry fixture ' + mode + ': ' + short_diagnostic(result))
            return json.loads(result.stdout)
        fixture('check')
        try:
            for mode in cases[:-1]:
                current = fixture(mode)
                res = self.create(self.pod('envelope-' + mode))
                missing = mode[5:] if mode.startswith('omit-') else 'results' if mode in ('corrupt-results','foreign-results') else None
                if missing:
                    observed = missing_decision(res, self.webhook, self.cip['metadata']['name'], missing)
                    expected = REJECT
                else:
                    observed = ACCEPT if res.returncode == 0 else ERROR
                    expected = ACCEPT
                detail = current['classicManifestDigest'] if observed == expected else short_diagnostic(res)
                self.record(mode,expected,observed,self.webhook if observed != ERROR else 'unattributed',detail)
        finally:
            restored = fixture('restore')
            if not restored['originalRestored']:
                raise ValueError('Original registry inventory was not restored')
        self.decision(cases[-1],self.create(self.pod('envelope-original-restored')),ACCEPT,'restored-classic-manifest','')


def require_image_denial(result, control):
    if result.returncode != 1 or classify(result, control, 'IMAGE_REPOSITORY:') != REJECT:
        raise RuntimeError('Expected immutable reference rejection at ' + control + ': ' + short_diagnostic(result))


def check_transition(before, after):
    expected = copy.deepcopy(before['spec'])
    source = expected['template']['spec']['containers'][0]
    target = after['spec']['template']['spec']['containers'][0]
    if source['name'] != 'quotes-node' or source['image'] == target['image']:
        raise ValueError('Expected a change of the quotes-node image')
    source['image'] = target['image']
    if (after['deployment'] != before['deployment'] or after['generation'] != before['generation'] + 1
            or expected != after['spec']
            or any(not after[key] or not before[key] or set(before[key]) & set(after[key])
                   for key in ('pods', 'replicasets'))):
        raise ValueError('Replacement must advance the same Deployment with new owners and Pods')


def live_revision(matrix, image):
    deployment = matrix.get('deployment', 'quotes-node', '-n', NAMESPACE)
    pods = matrix.get('pods', '-l', 'app=quotes-node', '-n', NAMESPACE)
    # Use the product validator on the same pair of reads used for UID checks.
    # This profile builds a single linux/amd64 manifest with --provenance=false
    # and --sbom=false. A different imageID cannot prove an index association.
    directory = matrix.state / 'pair-live'
    directory.mkdir(mode=0o700, exist_ok=True)
    for name, value in [('deployment', deployment), ('pods', pods)]:
        (directory / (name + '.json')).write_text(json.dumps(value))
    previous = '--same-image' if image == matrix.image else matrix.image
    result = subprocess.run(['node', str(ROOT/'src/check-image-rollout.mjs'), previous, image,
                             str(directory/'deployment.json'), str(directory/'pods.json')],
                            capture_output=True, text=True, timeout=30)
    verified = as_json(result, 'verify running image and replicas')
    owners = set()
    members = {}
    for pod in pods['items']:
        if pod['metadata'].get('deletionTimestamp'):
            continue
        if not workload_identity_matches(pod):
            raise ValueError('Unexpected workload service account or token mount')
        replica = controller_reference(pod, 'ReplicaSet')
        rs = matrix.get('replicaset', replica['name'], '-n', NAMESPACE)
        owner = controller_reference(rs, 'Deployment')
        if (replica['uid'] != rs['metadata']['uid'] or owner['uid'] != deployment['metadata']['uid']
                or owner['name'] != 'quotes-node' or rs['spec']['replicas'] < 1
                or rs['spec']['template']['spec']['containers'][0]['image'] != image):
            raise ValueError('Pod does not belong to the live Deployment revision')
        owners.add(replica['uid'])
        members[pod['metadata']['uid']] = pod['spec']
    if (len(owners) != 1 or len(members) != deployment['spec']['replicas']
            or set(members) != {item['uid'] for item in verified['pods']}):
        raise ValueError('Unexpected active owner or Pod set')
    return {'deployment':deployment['metadata']['uid'], 'generation':deployment['metadata']['generation'],
            'spec':deployment['spec'], 'replicasets':sorted(owners), 'pods':members}


def pair_receipt(matrix, publication):
    images = matrix.catalog['images']
    prepared = [publication['image'], publication['replacement']['image']]
    if (prepared[0] != matrix.image or [entry['image'] for entry in images] != prepared
            or any(set(entry['evidence']) != {'signature', 'sbom', 'provenance', 'results'}
                   or entry['consumerBinding']['profile'] != 'node-http-consumer/v1'
                   or entry['consumerBinding']['engineCommit'] != matrix.identity['revision'] for entry in images)):
        raise ValueError('Unexpected prepared pair')
    first, second = [image.split('@') for image in prepared]
    if (len(first) != 2 or len(second) != 2 or first[0] != second[0] or first == second
            or any(not re.fullmatch(r'sha256:[a-f0-9]{64}', entry[1]) for entry in (first, second))):
        raise ValueError('Invalid pair digest')
    return dict(schema='experimental-envelope-pair/v1', profile='pair', revision=matrix.identity['revision'],
                runId=matrix.identity['runId'], initial=first[1], replacement=second[1])


def observe_pair(stage):
    matrix = Matrix('node', stage)
    publication = matrix.file('envelope-publication.json')
    receipt = pair_receipt(matrix, publication)
    replacement = publication['replacement']['image']
    matrix.verify_policy(replacement, publication)
    if stage == 'initial':
        print(json.dumps(receipt, separators=(',', ':')), flush=True)
    image = matrix.image if stage == 'initial' else replacement
    matrix.identity.update(profile='pair', digest=image.split('@')[1])
    initial = live_revision(matrix, image)
    if stage == 'initial':
        deployed = matrix.file('deployed-image.json')
        original = matrix.file('deployment.json')
        applied = (matrix.state/'admission.log').read_text().splitlines()
        if (applied.count('deployment.apps/quotes-node created') != 1 or initial['generation'] != 1
                or deployed.get('toImage') != image or deployed.get('status') != 'PASS'
                or {p['uid'] for p in deployed['pods']} != set(initial['pods'])
                or protected_spec(original) != [initial['deployment'], initial['generation'], initial['spec']]):
            raise ValueError('I1 differs from the original rollout receipt')
        matrix.record('l01-initial-rollout', ACCEPT, ACCEPT, 'restricted-actor-and-deployed-digest')
        with (matrix.state/'pair-initial.json').open('x') as out:
            json.dump(initial, out)
    else:
        check_transition(matrix.file('pair-initial.json'), initial)
        matrix.record('l01-update', ACCEPT, ACCEPT, 'deployment-generation-replicaset-pods-digest')
    # Only the immutable reference changes. The native policy must reject
    # admission before any registry operation could supply a failure oracle.
    third = matrix.image.split('@')[0] + '@sha256:' + '3'*64
    if third in (matrix.image, replacement):
        raise ValueError('Third image is already authorized')
    checkpoints = []

    def check_rejection(result, operation, control):
        require_image_denial(result, control)
        matrix.record('l01-' + stage + '-i3-' + operation, REJECT, REJECT, control)
        # Compare both reads with the authorized baseline. Stop before the
        # next request can conceal a transient change after the first denial.
        if initial != live_revision(matrix, image):
            raise ValueError('Rejected I3 ' + operation + ' changed the workload or active Pods')
        checkpoints.append(operation)

    field = '/spec/template/spec/containers/0/image'
    patch = [{'op':'test','path':'/metadata/uid','value':initial['deployment']},
             {'op':'test','path':'/metadata/generation','value':initial['generation']},
             {'op':'test','path':field,'value':image},
             {'op':'replace','path':field,'value':third}]
    result = matrix.k('patch', 'deployment', 'quotes-node', '-n', NAMESPACE, '--type=json',
                      '-p', json.dumps(patch), actor=True)
    check_rejection(result, 'update', 'gp-envelope-deployments')
    pod = matrix.pod('l01-unprepared')
    pod['spec']['containers'][0]['image'] = third
    check_rejection(matrix.create(pod), 'pod-dry-run', 'gp-envelope-pods')
    matrix.record('l01-' + stage + '-intact', ACCEPT, ACCEPT, 'live-revision-after-update-and-pod',
                  'checkpoints=' + ','.join(checkpoints))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation',choices=['observe','unreached','initial','replacement'])
    parser.add_argument('--profile',required=True,choices=['fixed','node','java'])
    args = parser.parse_args()
    if args.operation in ('initial', 'replacement'):
        try:
            if args.profile != 'node':
                raise ValueError('The pair probe requires the independent Node consumer')
            observe_pair(args.operation)
            return 0
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, KeyError, IndexError, TypeError) as error:
            report_errors(error)
            return 1
    rotation = module('envelope_matrix_rotation',HERE/'experimental-envelope-rotation.py')
    cases = observations.expectations(args.profile)
    matrix = None
    installed = None
    node_db = None
    java_runtime = None
    failed = True
    try:
        if args.operation == 'unreached':
            return 1
        matrix = Matrix(args.profile)
        matrix.baseline()
        if args.profile in ('fixed', 'node'):
            analysis = matrix.file('analysis.json')
            observations.require(analysis, 'Node scan', image=matrix.image, status='PASS')
            node_db = observations.token('[a-f0-9]{64}', analysis['database']['sha256']['trivy.db'], 'Trivy database')
            installed = matrix.node_packages()
        if args.profile == 'java':
            java_runtime = matrix.java_runtime()
            matrix.runtime_negative('java-runtime-rejected')
            fault.after_restore(matrix, 'java-runtime-restored')
        if args.profile == 'fixed':
            matrix.defensive()
            matrix.evidence('experimental-envelope-evidence.mjs', observations.EVIDENCE_CASES)
            matrix.evidence('experimental-envelope-authentication.mjs', observations.AUTH_CASES)
            rotation.exercise(matrix, fault.stopped_controller)
            fault.exercise(matrix)
        observed_mismatch = any(row['matched'] is False and row['observed'] != PENDING for row in matrix.rows.values())
        required_missing = matrix.rows.keys() != cases.keys()
        failed = observed_mismatch or required_missing
        return int(failed)
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError,KeyError,IndexError,TypeError) as error:
        report_errors(error)
        return 1
    finally:
        rows = matrix.rows if matrix else {}
        pending = dict(observations.UNEXERCISED) if args.profile == 'fixed' else {}
        pending.update({name:'Prerequisite was not observed' for name in cases if name not in rows})
        pending.update({name:row.get('detail','Prerequisite was not observed') for name,row in rows.items() if row['observed'] == PENDING})
        summary = {'schema':'experimental-envelope-admission-summary/v1','profile':args.profile,
                   'runId':matrix.identity['runId'] if matrix else None,
                   'digest':matrix.identity['digest'] if matrix else None,
                   'candidate':subprocess.check_output(['git','-C',str(ROOT),'rev-parse','HEAD'],text=True).strip(),
                   'observed':{name:row['observed'] for name,row in rows.items() if row['observed'] != PENDING},
                   'notExecuted':pending,'integrationStatus':('FAILED' if failed else 'PARTIAL' if pending else 'OBSERVED'),
                   'cleanup':'see enclosing evidence-lifecycle-summary/v1'}
        if installed is not None:
            summary['installedApk'] = installed
            summary['nodeDatabaseSha256'] = node_db
        if java_runtime is not None:
            summary['javaRuntime'] = java_runtime
        print(json.dumps(summary,separators=(',',':')),flush=True)


if __name__ == '__main__':
    sys.exit(main())
