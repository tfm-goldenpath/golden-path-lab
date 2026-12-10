"""Bounded fault probes on the fixed M1 delivery after its successful rollout."""
import copy
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time


CASES = ('controller-outage', 'controller-all-pods-stopped', 'controller-restored', 'controller-configuration-restored',
         'controller-runtime-rejected', 'registry-unavailable',
         'registry-restored', 'deadline-expired', 'timeout-restored', 'invalid-policy', 'expected-hash-missing')
CONTROLLER_NS = 'gp-envelope-system'
HELM_RELEASE = 'gp-envelope'
HERE = Path(__file__).resolve().parent


# Project stderr onto known public status phrases. A free-form webhook message
# can carry a whole admission object, an Authorization header or a signed URL.
# A bounded fingerprint permits correlating unknown errors without exposing it.
PUBLIC_CAUSES = re.compile(
    r'failed calling webhook|conversion webhook|admission webhook|ValidatingAdmissionPolicy|'
    r'policy\.sigstore\.dev|webhook\.gp-envelope-system\.svc|'
    r'certificate signed by unknown authority|certificate has expired|not yet valid|'
    r'certificate is valid for|tls handshake timeout|tls: bad certificate|x509|'
    r'no endpoints available for service|connection refused|connection reset by peer|'
    r'no route to host|i/o timeout|context deadline exceeded|timed out|unexpected EOF|'
    r'EOF|service unavailable|serviceunavailable|internalerror|internal error|'
    r'request canceled|unauthorized|forbidden|notfound|not found|'
    r'connection to the server|failed to fetch|failed to get|failed to resolve|'
    r'failed policy|policy is not compliant|no matching (?:clusterimagepolic(?:y|ies)|policies|attestations|signatures)|'
    r'no policies matched|empty authorities|no signatures found|policy cache|cache (?:sync|not synced)|'
    r'denied (?:the )?request|failed evaluating rego policy|validation failed|'
    r'IMAGE_REPOSITORY|RUNTIME|HOST_PATH|EPHEMERAL|HTTP [45][0-9]{2}|'
    r'status code[: ]+[45][0-9]{2}', re.I)


def short_diagnostic(result):
    raw = result.stderr[:8192]
    # Emit only literals from the vocabulary, never object fields or fragments
    # of untrusted addresses. Preserve order and include the nested root cause.
    phrases = list(dict.fromkeys(match.group() for match in PUBLIC_CAUSES.finditer(raw)))
    if not phrases:
        digest = hashlib.sha256(raw.encode('utf-8', 'replace')).hexdigest()[:16]
        return 'unattributed (stderr fingerprint ' + digest + ')' if raw else 'unattributed (empty stderr)'
    return ' / '.join(phrases[:4] + (phrases[-4:] if len(phrases) >= 8 else phrases[4:]))[:280]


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


def probe(matrix, name):
    return matrix.create(matrix.pod('gp-' + name))


def after_restore(matrix, case, service=None):
    started = time.monotonic()
    result = probe(matrix, case)
    elapsed = round((time.monotonic() - started) * 1000)
    observed, control = 'ACCEPT', 'restricted-actor/admission'
    if result.returncode:
        observed, control = 'INTEGRATION_ERROR', 'unattributed'
        text = result.stderr
        # A denial can include a registry transport error. Only attribute a
        # semantic denial to the exact selected policy and its compliance oracle.
        policy = matrix.cip['metadata']['name']
        if (text.count('admission webhook "' + matrix.webhook + '" denied the request:') == 1
                and re.findall(r'failed policy: ([a-z0-9.-]+)', text) == [policy]
                and re.search(r'failed evaluating rego policy for type [\w-]+: policy is not compliant', text)
                and not re.search(r'failed calling|timeout|connection refused|x509:', text, re.I)):
            observed, control = 'POLICY_REJECTED', matrix.webhook
        elif ('denied the request' not in text and 'denied request' not in text and service
              and endpoint_failure(text, matrix.webhook, service)):
            control = 'apiserver/webhook-endpoints'
    detail = (f'phase=recovery operation=Pod CREATE server-dry-run attempt=1 exit={result.returncode} '
              f'elapsedMs={elapsed} ' + (matrix.diagnostic(result) if result.returncode else 'accepted'))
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
    expected = 'paused' if pause else 'exited'
    try:
        interrupt = ['pause'] if pause else ['stop', '--time', '5']
        checked(run('docker', *interrupt, identifier), 'interrupt owned registry')
        if container(identifier, name)['State']['Status'] != expected:
            raise RuntimeError('Registry fault could not be established')
        # Drain the previous verifier and wait for its replacement while Zot
        # cannot serve requests. Its process cache cannot answer the next probe.
        with stopped_controller(matrix):
            pass
        yield
    finally:
        status = container(identifier, name)['State']['Status']
        if status == expected:
            checked(run('docker', 'unpause' if pause else 'start', identifier), 'resume owned registry')
        elif status != 'running':
            raise RuntimeError('Registry in unexpected state during recovery: ' + status)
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
    with interrupted_registry(matrix, pause=False):
        result = probe(matrix, 'registry-unavailable')
        registry_host = matrix.image.split('/', 1)[0]
        # A generic timeout or unrelated webhook denial cannot establish that
        # the validator attempted this registry.
        exact = (result.stderr.count('admission webhook "') == 1 and
                 'admission webhook "' + matrix.webhook + '" denied the request' in result.stderr and
                 re.search(r'dial tcp ' + re.escape(registry_host) + r': connect: (connection refused|no route to host)',
                           result.stderr) is not None)
        matrix.record('registry-unavailable', 'INTEGRATION_ERROR', 'INTEGRATION_ERROR' if result.returncode else 'ACCEPT',
                      'sigstore/owned-registry-transport' if result.returncode and exact else 'unattributed',
                      'registry stopped; verifier restarted; named transport failure=' + str(exact))
    after_restore(matrix, 'registry-restored')


def deadline_expired(matrix):
    hooks = [h for item in matrix.get('validatingwebhookconfigurations')['items'] for h in item['webhooks']
             if h['name'] == matrix.webhook and h.get('failurePolicy') == 'Fail'
             and h['clientConfig'].get('service', {}).get('namespace') == CONTROLLER_NS
             and h['clientConfig']['service']['name'] == 'webhook']
    if len(hooks) != 1 or not 1 <= hooks[0]['timeoutSeconds'] <= 30:
        raise ValueError('Expected a bounded, deployed webhook deadline')
    seconds = hooks[0]['timeoutSeconds']
    with interrupted_registry(matrix, pause=True):
        start = time.monotonic()
        # The client deadline exceeds the maximum server-side webhook deadline.
        result = matrix.k('--request-timeout=36s', 'create', '--dry-run=server', '-f', '-',
                          obj=matrix.pod('gp-deadline-expired'), actor=True)
        elapsed = time.monotonic() - start
        text = result.stderr
        exact = (result.returncode != 124 and text.count('failed calling webhook "') == 1
                 and 'failed calling webhook "' + matrix.webhook + '"' in text
                 and 'https://webhook.' + CONTROLLER_NS + '.svc' in text
                 and re.search(r'\?timeout=' + str(seconds) + r's["\s]', text) is not None
                 and 'context deadline exceeded' in text and seconds - 0.3 <= elapsed <= seconds + 6
                 and endpoint_ready(matrix))
        matrix.record('deadline-expired', 'INTEGRATION_ERROR', 'INTEGRATION_ERROR' if result.returncode else 'ACCEPT',
                      'apiserver/webhook-deadline' if result.returncode and exact else 'unattributed',
                      f'configured={seconds}s observed={elapsed:.2f}s named-webhook-deadline={exact}')
    after_restore(matrix, 'timeout-restored')


def invalid_policy(matrix):
    invalid = {'apiVersion':matrix.cip['apiVersion'], 'kind':'ClusterImagePolicy',
               'metadata':{'name':'gp-resilience-invalid'}, 'spec':copy.deepcopy(matrix.cip['spec'])}
    invalid['spec']['images'] = []
    result = matrix.k('create', '--dry-run=server', '--validate=false', '-f', '-', obj=invalid)
    text = result.stderr
    exact = (text.count('admission webhook "') == 1 and
             'admission webhook "validating.clusterimagepolicy.sigstore.dev" denied the request' in text
             and re.search(r'missing field\(s\):\s*spec\.images\b', text) is not None)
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
