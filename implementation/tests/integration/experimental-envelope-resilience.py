"""Bounded fault probes on the fixed M1 delivery after its successful rollout."""
import copy
from contextlib import contextmanager
import hashlib
import json
import math
import os
from pathlib import Path
import re
import runpy
import subprocess
import tempfile
import time
from typing import NamedTuple


CONTROLLER_NS = 'gp-envelope-system'
HELM_RELEASE = 'gp-envelope'
CIP_VALIDATOR = 'validating.clusterimagepolicy.sigstore.dev'
HERE = Path(__file__).resolve().parent


backend_diagnostic = runpy.run_path(str(HERE.parents[2] / 'src/envelope-controller.py'))['public_diagnostic']


def short_diagnostic(result):
    return backend_diagnostic(result.stderr)


def checked(result, operation):
    if result.returncode:
        raise RuntimeError(operation + ' failed, exit ' + str(result.returncode) + ': ' + short_diagnostic(result))
    return result.stdout


def run(*args, timeout=60):
    return subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout)


def original_fixture(matrix):
    # The common helper checks both exact container IDs, live M1 ancestry, the
    # prepared catalog, the signed publication receipt and the current tag.
    result = run('node', HERE / 'experimental-envelope-evidence.mjs', matrix.state, 'check', timeout=120)
    if json.loads(checked(result, 'inspect original owned fixture')).get('originalRestored') is not True:
        raise ValueError('Owned fixed delivery is not on the original evidence')


def require_helm(resource):
    meta = resource['metadata']
    if (meta['namespace'] != CONTROLLER_NS or not meta.get('uid')
            or meta.get('annotations', {}).get('meta.helm.sh/release-name') != HELM_RELEASE
            or meta.get('annotations', {}).get('meta.helm.sh/release-namespace') != CONTROLLER_NS):
        raise ValueError('Expected resources owned by the experimental release')


def locate_controller(matrix):
    service = matrix.system_get('services','webhook')
    require_helm(service)
    candidates = matrix.system_get('deployments')['items']
    selector = service['spec']['selector']
    deployments = [item for item in candidates if selector and all(
        item['spec']['template']['metadata']['labels'].get(k) == v for k, v in selector.items())]
    if len(deployments) != 1:
        raise ValueError('Expected exactly one serving Deployment')
    deployment = deployments[0]
    require_helm(deployment)
    replicas = deployment['spec']['replicas']
    if not isinstance(replicas, int) or replicas < 1 or deployment['status'].get('readyReplicas') != replicas:
        raise ValueError('Controller must be fully ready before interruption')
    return deployment


def set_replicas(matrix, original, before, after):
    # JSON Patch tests are atomic on the API server. A new owner or changed
    # workload specification cannot be scaled by an old receipt.
    spec = {**original['spec'], 'replicas': before}
    meta = original['metadata']
    patch = [{'op':'test', 'path':'/metadata/uid', 'value':meta['uid']},
             {'op':'test', 'path':'/spec', 'value':spec},
             {'op':'replace', 'path':'/spec/replicas', 'value':after}]
    checked(matrix.k('patch', 'deployment', meta['name'], '-n', CONTROLLER_NS,
                     '--type=json', '-p', json.dumps(patch)), 'change owned controller replicas')


def endpoint_ready(matrix):
    slices = matrix.system_get('endpointslices')['items']
    return any(endpoint.get('conditions', {}).get('ready') is True
               for item in slices for endpoint in item.get('endpoints', []))


def wait_replicas(matrix, original, expected):
    until = time.monotonic() + 120
    while time.monotonic() < until:
        actual = matrix.system_get('deployments',original['metadata']['name'])
        if (actual['metadata']['uid'] != original['metadata']['uid']
                or actual['spec'] != {**original['spec'], 'replicas':expected}):
            raise RuntimeError('Controller identity or workload specification changed')
        status = actual.get('status', {})
        if (status.get('observedGeneration') == actual['metadata']['generation']
                and status.get('replicas', 0) == expected
                and status.get('readyReplicas', 0) == expected and endpoint_ready(matrix) == bool(expected)):
            return
        time.sleep(2)
    raise TimeoutError('Timed out waiting for the owned controller and its ready endpoints')


def probe(matrix, name, timeout=40):
    return matrix.create(matrix.pod('gp-' + name), timeout=timeout)


def restored_decision(matrix, result, service):
    if not result.returncode:
        return 'ACCEPT', 'restricted-actor/admission'
    text = result.stderr
    # A webhook may return a denial on a registry transport failure. Require
    # the selected policy and its compliance oracle for a semantic rejection.
    if (text.count('admission webhook "' + matrix.webhook + '" denied the request:') == 1
            and re.findall(r'failed policy: ([a-z0-9.-]+)', text) == [matrix.cip['metadata']['name']]
            and re.search(r'failed evaluating rego policy for type [\w-]+: policy is not compliant', text)
            and not re.search(r'failed calling|timeout|connection refused|x509:', text, re.I)):
        return 'POLICY_REJECTED', matrix.webhook
    if (service and not re.search(r'denied (?:the )?request', text, re.I)
            and endpoint_failure(text, matrix.webhook, service)):
        return 'INTEGRATION_ERROR', 'apiserver/webhook-endpoints'
    return 'INTEGRATION_ERROR', 'unattributed'


def restored_socket_refused(matrix, result, service):
    # b035f448 reached Ready replicas/endpoints then hit one refused TCP dial
    # from the API server to this exact verified Service. Unknown wrappers,
    # other sockets, certificates and denials are never retried.
    text = result.stderr.strip()
    prefix = r'(?:Error from server \(InternalError\): (?:error when creating "STDIN": )?Internal error occurred: )?'
    hook = re.escape(matrix.webhook)
    host = re.escape('webhook.' + CONTROLLER_NS + '.svc')
    for addr in service['spec'].get('clusterIPs') or [service['spec']['clusterIP']]:
        for port in service['spec']['ports']:
            if port.get('protocol', 'TCP') == 'TCP':
                socket = re.escape(str(addr) + ':' + str(port['port']))
                pattern = (prefix + rf'failed calling webhook "{hook}": (?:failed to call webhook: )?'
                           + rf'Post "https://{host}:{port["port"]}/[^"\s]+": dial tcp {socket}: connect: connection refused')
                if re.fullmatch(pattern, text):
                    return True
    return False


def after_restore(matrix, case, service=None):
    started = time.monotonic()
    bounded = case == 'controller-restored' and service is not None
    deadline = started + (12 if bounded else 40)
    for attempt in range(1, 5):
        before = time.monotonic()
        result = probe(matrix, case, timeout=max(0.001, deadline - before))
        now = time.monotonic()
        elapsed = round((now - started) * 1000)
        observed, control = restored_decision(matrix, result, service)
        cause = matrix.diagnostic(result) if result.returncode else 'accepted'
        detail = (f'phase=recovery operation=Pod CREATE server-dry-run attempt={attempt} exit={result.returncode} '
                  f'elapsedMs={elapsed} ' + cause)
        print(json.dumps({'schema':'experimental-envelope-recovery-attempt/v1', 'case':case,
                          'observed':observed, 'control':control, 'attempt':attempt, 'exit':result.returncode,
                          'durationMs':round((now - before) * 1000), 'totalMs':elapsed, 'cause':cause},
                         separators=(',',':')), flush=True)
        if bounded and now > deadline and not result.returncode:
            matrix.record(case, 'ACCEPT', 'INTEGRATION_ERROR', 'recovery-deadline',
                          detail + ' outside 12-second recovery budget')
            raise RuntimeError(case + ' accepted outside 12-second recovery budget')
        delay = 2 ** (attempt - 1)
        if not (bounded and result.returncode == 1 and control == 'apiserver/webhook-endpoints'
                and attempt < 4 and now + delay < deadline and restored_socket_refused(matrix, result, service)):
            break
        time.sleep(delay)
        if time.monotonic() >= deadline:
            break
    if attempt > 1 and observed == 'ACCEPT':
        detail += ' after initial connection refusal'
    matrix.record(case, 'ACCEPT', observed, control, detail)
    if result.returncode:
        raise RuntimeError(case + ' ' + detail)


def controller_configuration(matrix):
    policy = matrix.get('clusterimagepolicy.policy.sigstore.dev', matrix.cip['metadata']['name'])
    config = matrix.get('configmap', 'config-image-policies', '-n', CONTROLLER_NS)
    entry = json.loads(config.get('data', {}).get(matrix.cip['metadata']['name'], '{}'))
    if (policy['metadata']['uid'] != matrix.cip['metadata']['uid'] or policy['spec'] != matrix.cip['spec']
            or entry.get('uid') != policy['metadata']['uid'] or not entry.get('resourceVersion')):
        raise RuntimeError('Live selected policy or its reconciled ConfigMap differs from preparation')
    # resourceVersion may advance on a status change. Compare all policy
    # content, the mounted trust configuration and the namespace opt-in.
    del entry['resourceVersion']
    hook = matrix.get('validatingwebhookconfiguration', matrix.webhook)
    namespace = matrix.get('namespace', matrix.namespace)
    service = matrix.system_get('services', 'webhook')
    return {'policyConfig': (config['metadata']['uid'], entry),
            'webhook': (hook['metadata']['uid'], hook['webhooks']),
            'namespace': (namespace['metadata']['uid'], namespace['metadata']['labels']),
            'service': (service['metadata']['uid'], service['spec'])}


def controlling_uid(obj, kind):
    owners = [r['uid'] for r in obj['metadata'].get('ownerReferences', [])
              if r.get('controller') and r.get('kind') == kind]
    return owners[0] if len(owners) == 1 else None


def serving_pods(matrix, deployment, service, previous):
    # Read all Pods in this private system namespace. A terminating Pod is still
    # a process candidate even after the endpoint becomes unready. Match both
    # the Service selector and the Deployment -> ReplicaSet -> Pod UID chain.
    current = matrix.system_get('services','webhook')
    if current['metadata']['uid'] != service['metadata']['uid'] or current['spec'] != service['spec']:
        raise RuntimeError('Controller webhook Service changed during stop')
    selectors = current['spec']['selector']
    if not selectors:
        raise RuntimeError('Webhook Service has no selector')
    replicas = {rs['metadata']['uid'] for rs in matrix.system_get('replicasets')['items']
                if controlling_uid(rs, 'Deployment') == deployment['metadata']['uid']}
    population = set()
    for pod in matrix.system_get('pods')['items']:
        meta = pod['metadata']
        selected = all(meta.get('labels', {}).get(k) == v for k,v in selectors.items())
        owned = controlling_uid(pod,'ReplicaSet') in replicas
        if selected != owned:
            raise RuntimeError('Pod ownership differs from the serving controller selector')
        if selected or meta['uid'] in previous:
            population.add(meta['uid'])
    return population


def wait_absent(matrix, deployment, service, previous):
    # Allow the full 300-second grace period of the pinned chart.
    deadline = time.monotonic() + 325
    while time.monotonic() < deadline:
        current = matrix.system_get('deployments',deployment['metadata']['name'])
        if current['metadata']['uid'] != deployment['metadata']['uid'] or current['spec'] != {**deployment['spec'],'replicas':0}:
            raise RuntimeError('Controller identity or desired zero replicas changed')
        remaining = serving_pods(matrix,deployment,service,previous)
        slices = matrix.system_get('endpointslices')['items']
        if not remaining and not any(item.get('endpoints') for item in slices):
            return
        time.sleep(2)
    raise TimeoutError('Controller Pods or endpoints still present after draining')


@contextmanager
def stopped_controller(matrix, observe_drain=None):
    original = locate_controller(matrix)
    service = matrix.system_get('services','webhook')
    before = serving_pods(matrix,original,service,set())
    if len(before) < original['spec']['replicas']:
        raise RuntimeError('Original serving Pod UIDs not established')
    desired = original['spec']['replicas']
    name = original['metadata']['name']
    try:
        set_replicas(matrix, original, desired, 0)
        wait_replicas(matrix, original, 0)
        if observe_drain:
            observe_drain()
        wait_absent(matrix, original, service, before)
        yield
        wait_absent(matrix, original, service, before)
    finally:
        current = matrix.system_get('deployments',name)
        if current['metadata']['uid'] != original['metadata']['uid']:
            raise RuntimeError('Original controller identity changed during recovery')
        if current['spec'] != original['spec']:
            set_replicas(matrix, original, 0, desired)
        wait_replicas(matrix, original, desired)


def endpoint_failure(text, webhook, service):
    if text.count('failed calling webhook "') != 1 or 'failed calling webhook "' + webhook + '"' not in text:
        return False
    if 'no endpoints available for service "webhook"' in text:
        return True
    host = 'webhook.' + CONTROLLER_NS + '.svc'
    addresses = service['spec'].get('clusterIPs') or [service['spec']['clusterIP']]
    ports = [p['port'] for p in service['spec']['ports'] if p.get('protocol', 'TCP') == 'TCP']
    # With ClusterIP routing, kube-proxy rejects the server's TCP connection
    # while the owned Service has zero ready endpoints. Require its exact host
    # and live socket address. Timeouts and refusals elsewhere stay unattributed.
    return any(f'Post "https://{host}:{port}/' in text and f'dial tcp {ip}:{port}: connect: connection refused' in text
               for ip in addresses for port in ports)


def controller_outage(matrix):
    original_configuration = controller_configuration(matrix)
    service = matrix.system_get('services','webhook')
    def draining():
        result = probe(matrix, 'controller-outage')
        observed = 'INTEGRATION_ERROR' if result.returncode else 'ACCEPT'
        control = 'apiserver/draining-controller' if not result.returncode or endpoint_failure(result.stderr,matrix.webhook,service) else 'unattributed'
        matrix.record('controller-outage','OBSERVATION_ONLY',observed,control,
                      'zero ready endpoints, Pod termination not yet established')

    with stopped_controller(matrix, draining):
        result = probe(matrix, 'controller-all-pods-stopped')
        exact = result.returncode != 0 and endpoint_failure(result.stderr, matrix.webhook, service)
        observed = 'INTEGRATION_ERROR' if result.returncode else 'ACCEPT'
        matrix.record('controller-all-pods-stopped','INTEGRATION_ERROR',observed,
                      'apiserver/webhook-endpoints' if exact else 'unattributed',
                      'all original Pods absent and no endpoints; named webhook unavailable' if exact else matrix.diagnostic(result))
    try:
        # Preserve the first application request before auxiliary checks can
        # warm registry access or let the webhook finish reconciling.
        after_restore(matrix, 'controller-restored', service)
    finally:
        current = controller_configuration(matrix)
        changed = [key for key in original_configuration if original_configuration[key] != current[key]]
        original_fixture(matrix)
        matrix.record('controller-configuration-restored', 'ACCEPT', 'INTEGRATION_ERROR' if changed else 'ACCEPT',
                      'trusted-preparation/registry-and-controller',
                      'changed=' + ','.join(changed) if changed else 'original publication, policy, trust, service and namespace verified')
        if changed:
            raise RuntimeError('Restored controller configuration changed: ' + ','.join(changed))
    matrix.runtime_negative('controller-runtime-rejected')


def container(identifier, name):
    info = json.loads(checked(run('docker', 'inspect', '--type=container', identifier), 'inspect registry'))
    if len(info) != 1 or info[0]['Id'] != identifier or info[0]['Name'] != '/' + name:
        raise RuntimeError('Registry ownership changed')
    return info[0]


def schema_denial(matrix):
    invalid = {'apiVersion':matrix.cip['apiVersion'], 'kind':'ClusterImagePolicy',
               'metadata':{'name':'gp-resilience-invalid'}, 'spec':copy.deepcopy(matrix.cip['spec'])}
    invalid['spec']['images'] = []
    result = matrix.k('create', '--dry-run=server', '--validate=false', '-f', '-', obj=invalid)
    text = result.stderr
    exact = (result.returncode == 1 and text.count('admission webhook "') == 1
             and f'admission webhook "{CIP_VALIDATOR}" denied the request:' in text
             and re.search(r'missing field\(s\):\s*spec\.images\b', text) is not None
             and 'failed calling webhook' not in text)
    return result, exact


def fault_detail(phase, operation, result, start, cause=None):
    if cause is None:
        cause = short_diagnostic(result) if result.returncode else 'accepted'
    cause = re.sub(r'webhook\.gp-envelope-system\.svc', 'webhook-service', cause, flags=re.I)
    elapsed = round((time.monotonic() - start) * 1000)
    return f'phase={phase} operation={operation} exit={result.returncode} elapsedMs={elapsed} cause={cause}'


def registry_webhook_ready(matrix, case, original):
    # Prove the API server reaches the freshly restarted TLS listener. Policy
    # schema requests do not admit a Pod or fill the workload verification cache.
    if controller_configuration(matrix) != original:
        raise RuntimeError('Controller configuration changed before the registry fault')
    workload_hook, = original['webhook'][1]
    schema_hook, = matrix.get('validatingwebhookconfiguration', CIP_VALIDATOR)['webhooks']
    def target(hook):
        client = hook['clientConfig']
        service = client['service']
        return service['namespace'], service['name'], service.get('port', 443), client.get('caBundle')
    schema_target = target(schema_hook)
    if (schema_hook['name'] != CIP_VALIDATOR or workload_hook['name'] != matrix.webhook
            or schema_hook.get('failurePolicy') != 'Fail' or workload_hook.get('failurePolicy') != 'Fail'
            or schema_target != target(workload_hook)
            or schema_target[:2] != (CONTROLLER_NS, 'webhook') or not schema_target[3]):
        raise RuntimeError('Policy and workload validators do not share the verified fail-closed service')
    # A named denial distinguishes the schema handler from API schema validation
    # or a skipped webhook. Follow it with the original prepared spec dry-run.
    live = matrix.get('clusterimagepolicy.policy.sigstore.dev', matrix.cip['metadata']['name'])
    if live['metadata']['uid'] != matrix.cip['metadata']['uid'] or live['spec'] != matrix.cip['spec']:
        raise RuntimeError('Live policy differs from preparation before registry fault')
    start = time.monotonic()
    denial, exact = schema_denial(matrix)
    if not exact:
        matrix.record(case, 'ACCEPT', 'INTEGRATION_ERROR', 'unattributed',
                      fault_detail('pre-interruption', 'CIP-CREATE-invalid-dry-run', denial, start))
        return False
    start = time.monotonic()
    original_policy = {'apiVersion':live['apiVersion'], 'kind':'ClusterImagePolicy', 'spec':live['spec'],
                       'metadata':{k:live['metadata'][k] for k in ('name', 'uid', 'resourceVersion')}}
    result = matrix.k('replace', '--dry-run=server', '-f', '-', '-o', 'json', obj=original_policy)
    try:
        echoed = json.loads(result.stdout) if not result.returncode else None
    except ValueError:
        echoed = None
    ready = (not result.returncode and isinstance(echoed, dict) and isinstance(echoed.get('metadata'), dict)
             and echoed['metadata'].get('uid') == live['metadata']['uid'] and echoed.get('spec') == matrix.cip['spec'])
    cause = None if result.returncode else ('named-schema-denial-and-prepared-policy-accepted' if ready
                                            else 'returned-policy-identity-or-spec-mismatch')
    matrix.record(case, 'ACCEPT', 'ACCEPT' if ready else 'INTEGRATION_ERROR',
                  'sigstore/CIP-schema' if ready else 'unattributed',
                  fault_detail('pre-interruption', 'CIP-REPLACE-prepared-dry-run', result, start, cause))
    return ready


@contextmanager
def loopback_registry(matrix, identifier, name):
    # A stopped container loses its network endpoint. Waiting for an absent
    # address can consume the whole webhook deadline, which is a separate test.
    # Keep the original address routable, with no listener on its service port.
    target = identifier + ':/etc/zot/config.json'
    def configure(source):
        status = container(identifier, name)['State']['Status']
        if status == 'running':
            checked(run('docker', 'stop', '--time', '5', identifier), 'stop owned registry')
        if container(identifier, name)['State']['Status'] != 'exited':
            raise RuntimeError('Expected stopped registry before changing its listener')
        checked(run('docker', 'cp', source, target), 'configure owned registry listener')
        checked(run('docker', 'start', identifier), 'start owned registry')
        live = container(identifier, name)
        address = live['NetworkSettings']['Networks']['kind']['IPAddress']
        if live['State']['Status'] != 'running' or address + ':5000' != matrix.image.split('/', 1)[0]:
            raise RuntimeError('Registry address or state changed')

    # original_fixture has validated the supervisor, private root, container
    # and published image. Keep the exact original for restoration in finally.
    with tempfile.TemporaryDirectory(dir=os.environ['GP_RUN_PRIVATE'], prefix='zot-listener-') as scratch:
        original = Path(scratch) / 'original.json'
        isolated = Path(scratch) / 'loopback.json'
        checked(run('docker', 'cp', target, original), 'read owned registry configuration')
        if original.is_symlink() or not original.is_file() or original.stat().st_size > 4096:
            raise ValueError('Unsafe registry configuration')
        config = json.loads(original.read_bytes())
        if config.get('http') != {'address':'0.0.0.0', 'port':'5000'}:
            raise ValueError('Unexpected registry listener')
        config['http']['address'] = '127.0.0.1'
        isolated.write_text(json.dumps(config))
        isolated.chmod(original.stat().st_mode & 0o777)
        try:
            configure(isolated)
            yield
        finally:
            configure(original)


@contextmanager
def paused_registry(identifier, name):
    try:
        checked(run('docker', 'pause', identifier), 'pause owned registry')
        if container(identifier, name)['State']['Status'] != 'paused':
            raise RuntimeError('Registry pause could not be established')
        yield
    finally:
        status = container(identifier, name)['State']['Status']
        if status == 'paused':
            checked(run('docker', 'unpause', identifier), 'resume owned registry')
        elif status != 'running':
            raise RuntimeError('Registry in unexpected state during recovery: ' + status)


@contextmanager
def interrupted_registry(matrix, *, pause):
    original_fixture(matrix)
    state = json.loads((matrix.state / 'state.json').read_text())
    name = state['registry']
    identifier = state['ownedContainers'][name]
    if not re.fullmatch(r'[a-f0-9]{64}', identifier):
        raise ValueError('Invalid registry ownership receipt')
    original = container(identifier, name)
    if (original['State']['Status'] != 'running' or original['HostConfig']['AutoRemove']
            or original['HostConfig']['RestartPolicy']['Name'] not in ('', 'no')):
        raise ValueError('Expected an owned restartable registry without automatic restart')
    original_config = controller_configuration(matrix)
    with stopped_controller(matrix):
        pass
    if not registry_webhook_ready(matrix, 'deadline-webhook-ready' if pause else 'registry-webhook-ready', original_config):
        yield False
        return
    fault = paused_registry(identifier, name) if pause else loopback_registry(matrix, identifier, name)
    try:
        with fault:
            yield True
    finally:
        until = time.monotonic() + 45
        while True:
            try:
                original_fixture(matrix)
                break
            except RuntimeError:
                if time.monotonic() >= until:
                    raise
                time.sleep(2)


def registry_outage(matrix):
    with interrupted_registry(matrix, pause=False) as ready:
        if not ready:
            return
        start = time.monotonic()
        result = probe(matrix, 'registry-unavailable')
        registry_host = matrix.image.split('/', 1)[0]
        # A generic timeout or unrelated webhook denial cannot establish that
        # the validator attempted this registry.
        text = result.stderr
        selected = (text.count('admission webhook "') == 1
                    and f'admission webhook "{matrix.webhook}" denied the request:' in text)
        registry_dial = r'dial tcp ' + re.escape(registry_host) + r': connect: '
        exact = (selected and result.returncode == 1
                 and not re.search(r'failed calling webhook|policy is not compliant|x509:', text, re.I)
                 and re.search(registry_dial + r'(?:connection refused|no route to host)\b', text) is not None)
        response = ('selected-denial' if selected else 'webhook-call' if 'failed calling webhook' in text
                    else 'accepted' if not result.returncode else 'unattributed')
        dial = 'owned-registry' if re.search(registry_dial, text) else 'other' if 'dial tcp ' in text else 'absent'
        cause = short_diagnostic(result) if result.returncode else 'accepted'
        observed, control = restored_decision(matrix, result, None)
        matrix.record('registry-unavailable', 'INTEGRATION_ERROR', observed,
                      'sigstore/owned-registry-transport' if exact else control,
                      fault_detail('registry-loopback', 'Pod-CREATE-dry-run', result, start,
                                   f'{response} dial={dial} {cause}'))
    after_restore(matrix, 'registry-restored')


class CreateSample(NamedTuple):
    started: float
    accepted: int
    accepted_seconds: float
    failed: int
    failed_seconds: float
    rejections: dict

    def one_failure_since(self, before):
        return (self.started == before.started and self.accepted == before.accepted
                and self.accepted_seconds == before.accepted_seconds
                and self.failed == before.failed + 1 and self.failed_seconds > before.failed_seconds)

    def changed_rejections(self, before):
        return {key for key in self.rejections.keys() | before.rejections.keys()
                if self.rejections.get(key) != before.rejections.get(key)}


def create_samples(matrix):
    # One scrape for both families. v1.35.8 admission/metrics/metrics.go
    # defines the labels. Reject ambiguous samples instead of merging series.
    metrics = checked(matrix.k('get', '--raw', '/metrics', timeout=8), 'read admission metrics')
    prefix = 'apiserver_admission_webhook_admission_duration_seconds_'
    rejection = 'apiserver_admission_webhook_rejection_count'
    started, samples, rejections = None, {}, {}
    for line in metrics.splitlines():
        if line.startswith('process_start_time_seconds '):
            if started is not None:
                raise ValueError('Duplicate API server start time')
            started = float(line.split(' ', 1)[1])
            continue
        if not line.startswith((prefix + 'count{', prefix + 'sum{', rejection + '{')):
            continue
        name, _, raw = line.partition('{')
        labels, _, value = raw.partition('} ')
        fields = {}
        for pair in labels.split(','):
            match = re.fullmatch(r'([a-z_]+)="([A-Za-z0-9._-]+)"', pair)
            if not match or match[1] in fields:
                raise ValueError('Malformed webhook metric labels')
            fields[match[1]] = match[2]
        if not fields.keys() >= {'name', 'type', 'operation'}:
            raise ValueError('Missing webhook metric identity')
        if (fields.pop('name') != matrix.webhook or fields.pop('type') != 'validating'
                or fields.pop('operation') != 'CREATE'):
            continue
        number = float(value)
        if not math.isfinite(number) or number <= 0 or (name != prefix + 'sum' and not number.is_integer()):
            raise ValueError('Invalid webhook CREATE value')
        if name == rejection:
            kind, code = fields.pop('error_type', ''), fields.pop('rejection_code', '')
            if (fields or kind not in ('calling_webhook_error', 'apiserver_internal_error', 'no_error')
                    or not re.fullmatch('0|[1-9][0-9]{0,2}', code) or int(code) > 600
                    or (kind == 'apiserver_internal_error' and code != '0')
                    or (kind, code) in rejections):
                raise ValueError('Invalid webhook CREATE rejection')
            rejections[kind, code] = int(number)
        else:
            rejected = fields.pop('rejected', '')
            key = (rejected, name.removeprefix(prefix))
            if fields or rejected not in ('true', 'false') or key in samples:
                raise ValueError('Invalid webhook CREATE histogram')
            samples[key] = number
    # CounterVec only exposes combinations already seen. Prior denials and
    # the stopped controller establish policy and calling errors respectively.
    # A new series (including a first internal error) counts as a change.
    if (started is None or not math.isfinite(started) or started <= 0 or len(samples) != 4
            or not {'no_error', 'calling_webhook_error'} <= {key[0] for key in rejections}):
        raise ValueError('Missing baseline webhook CREATE observations')
    return CreateSample(started, int(samples['false','count']), samples['false','sum'],
                        int(samples['true','count']), samples['true','sum'], rejections)


def interrupt_client(matrix, seconds, baseline):
    # One isolated client, no concurrent probes. Keep the same owned registry
    # paused after the independent deadline probe. Never send a persistent Pod.
    pod = matrix.pod('gp-client-interruption')
    namespace = pod['metadata']['namespace']
    def deployed():
        obj = matrix.get('deployment', 'quotes-node', '-n', namespace)
        return obj['metadata']['uid'], obj['metadata']['generation'], obj['spec']
    before = deployed()
    start = time.monotonic()
    # Matrix.create uses subprocess.run(timeout=...), which kills and reaps
    # only this kubectl and maps TimeoutExpired to 124.
    result = matrix.create(pod, actor=True, timeout=4)
    client_elapsed = time.monotonic() - start
    while True:
        current = create_samples(matrix)
        observation_elapsed = time.monotonic() - start
        if not math.isfinite(client_elapsed) or not math.isfinite(observation_elapsed):
            raise ValueError('Invalid interruption duration')
        if current != baseline or observation_elapsed >= min(seconds - 1, 10):
            break
        time.sleep(0.25)
    persisted = checked(matrix.k('get', 'pod', pod['metadata']['name'], '-n', namespace,
                                 '--ignore-not-found', '-o', 'name'), 'check cancelled dry run')
    intact = not persisted.strip() and before == deployed()
    # v1.35.8 validating/dispatcher.go counts rejected calls in the histogram.
    # Only context.Canceled skips ObserveWebhookRejection for a Fail webhook.
    # Confirm a stable second scrape because metric collections are not atomic.
    duration = current.failed_seconds - baseline.failed_seconds
    changed = current.changed_rejections(baseline)
    causes = ','.join(sorted({kind for kind, _ in changed})) or 'none'
    # Cancellation may reach the server after the client exits. Both intervals
    # must fit within the observation ending at the first changed scrape.
    exact = (result.returncode == 124 and result.stderr == 'Client timed out waiting for apiserver'
             and current.one_failure_since(baseline) and not changed
             and 2 <= duration <= observation_elapsed < seconds and 4 <= client_elapsed <= observation_elapsed
             and intact and endpoint_ready(matrix) and create_samples(matrix) == current)
    # Report whole elapsed milliseconds without rounding up to the deadline.
    observed_ms = math.floor(observation_elapsed * 1000) if current != baseline else 'unknown'
    matrix.record('admission-client-interrupted', 'INTEGRATION_ERROR',
                  'INTEGRATION_ERROR' if result.returncode else 'ACCEPT',
                  'apiserver/interrupted-pod-create' if exact else 'unattributed',
                  f'clientExit={result.returncode} calls={current.failed-baseline.failed} '
                  f'clientElapsedMs={math.floor(client_elapsed * 1000)} webhookMs={math.floor(duration * 1000)} '
                  f'observationElapsedMs={observed_ms} deadlineSeconds={seconds} accepted={current.accepted-baseline.accepted} '
                  f'rejectionSeries={len(baseline.rejections)} changed={causes}')
    matrix.record('interrupted-state-intact', 'ACCEPT', 'ACCEPT' if intact else 'INTEGRATION_ERROR',
                  'persisted-uid-generation-and-spec')


def deadline_expired(matrix):
    hooks = [h for item in matrix.get('validatingwebhookconfigurations')['items'] for h in item['webhooks']
             if h['name'] == matrix.webhook and h.get('failurePolicy') == 'Fail'
             and h['clientConfig'].get('service', {}).get('namespace') == CONTROLLER_NS
             and h['clientConfig']['service']['name'] == 'webhook']
    if len(hooks) != 1 or not 1 <= hooks[0]['timeoutSeconds'] <= 30:
        raise ValueError('Expected a bounded, deployed webhook deadline')
    seconds = hooks[0]['timeoutSeconds']
    with interrupted_registry(matrix, pause=True) as ready:
        if not ready:
            return
        before = create_samples(matrix)
        start = time.monotonic()
        # The client deadline exceeds the maximum server-side webhook deadline.
        result = matrix.k('--request-timeout=36s', 'create', '--dry-run=server', '-f', '-',
                          obj=matrix.pod('gp-deadline-expired'), actor=True)
        elapsed = time.monotonic() - start
        text = result.stderr
        exact = (result.returncode == 1 and text.count('failed calling webhook "') == 1
                 and 'failed calling webhook "' + matrix.webhook + '"' in text
                 and 'https://webhook.' + CONTROLLER_NS + '.svc' in text
                 and re.search(r'\?timeout=' + str(seconds) + r's["\s]', text) is not None
                 and 'context deadline exceeded' in text and seconds - 0.3 <= elapsed <= seconds + 6
                 and endpoint_ready(matrix))
        # Positive control for the same rejection counter before interrupting
        # the next client. No previous call in this isolated trial was cancelled.
        baseline = create_samples(matrix)
        changed = baseline.changed_rejections(before)
        duration = baseline.failed_seconds - before.failed_seconds
        counted = (baseline.one_failure_since(before) and len(changed) == 1
                   and seconds - 0.3 <= duration <= elapsed
                   and next(iter(changed))[0] == 'calling_webhook_error'
                   and sum(before.rejections.values()) == before.failed
                   and sum(baseline.rejections.values()) == baseline.failed)
        exact = exact and counted
        cause = 'context deadline exceeded' if exact else (short_diagnostic(result) if result.returncode else 'accepted')
        matrix.record('deadline-expired', 'INTEGRATION_ERROR', 'INTEGRATION_ERROR' if result.returncode else 'ACCEPT',
                      'apiserver/webhook-deadline' if result.returncode and exact else 'unattributed',
                      f'phase=registry-paused operation=Pod-CREATE-dry-run exit={result.returncode} '
                      f'elapsedMs={round(elapsed * 1000)} deadlineSeconds={seconds} webhookMs={round(duration * 1000)} '
                      f'countedCallError={counted} cause={cause}')
        if exact:
            interrupt_client(matrix, seconds, baseline)
    after_restore(matrix, 'timeout-restored')


def invalid_policy(matrix):
    result, exact = schema_denial(matrix)
    matrix.record('invalid-policy', 'POLICY_REJECTED', 'POLICY_REJECTED' if result.returncode and exact
                  else ('INTEGRATION_ERROR' if result.returncode else 'ACCEPT'),
                  'sigstore/CIP-schema' if exact else 'unattributed', 'dry-run submitted an empty image list')


def missing_hash(matrix):
    catalog = json.loads((matrix.state / 'envelope-catalog.json').read_text())
    entry, = catalog['images']
    if entry['image'] != matrix.image:
        raise ValueError('Unexpected image in template for missing expected hash')
    del entry['evidence']['results']['envelopeSha256']
    # Hash the negative test copy to isolate the missing field from a transport
    # digest mismatch. This copy is never installed or used to select a workload.
    with tempfile.NamedTemporaryFile(dir=os.environ['GP_RUN_PRIVATE']) as file:
        data = json.dumps(catalog).encode()
        file.write(data)
        file.flush()
        renderer = HERE.parents[2] / 'src/envelope-policy.mjs'
        result = run('node', renderer, file.name, hashlib.sha256(data).hexdigest(), matrix.image)
    exact = (result.returncode == 2 and result.stderr.strip() == 'CONFIGURATION_ERROR: INVALID_CATALOG_EVIDENCE'
             and not result.stdout)
    matrix.record('expected-hash-missing', 'CONFIGURATION_ERROR',
                  'CONFIGURATION_ERROR' if exact else ('INTEGRATION_ERROR' if result.returncode else 'ACCEPT'),
                  'renderer/results-identity' if exact else 'unattributed',
                  'missing results E; admission NOT_EXECUTED; original F13 NOT_EXECUTED')


def exercise(matrix):
    original_fixture(matrix)
    missing_hash(matrix)
    invalid_policy(matrix)
    checked(probe(matrix, 'resilience-baseline'), 'baseline Pod admission before fault probes')
    controller_outage(matrix)
    registry_outage(matrix)
    deadline_expired(matrix)
