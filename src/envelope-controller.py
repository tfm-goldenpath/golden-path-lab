#!/usr/bin/env python3
"""Install or retire the experimental webhook in a single M1 development delivery."""
import argparse
import hashlib
import importlib.util
import ipaddress
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile
import time

module = importlib.util.spec_from_file_location('evidence_lifecycle', Path(__file__).with_name('evidence-lifecycle.py'))
lifecycle = importlib.util.module_from_spec(module)
module.loader.exec_module(lifecycle)

RELEASE = 'gp-envelope'
SYSTEM = 'gp-envelope-system'
WORKLOAD = 'tfm-golden'
OWNER = 'tfm-goldenpath.dev/envelope-owner'
HOOK = 'policy.sigstore.dev'
ROLE = RELEASE + '-webhook'
RBAC_GROUP = 'rbac.authorization.k8s.io'
ACCOUNTS = {'controller': (SYSTEM, ROLE), 'deployer': (WORKLOAD, 'deployer'), 'workload': (WORKLOAD, 'default')}
TAG = 'v0.15.1'
# The signed linux/amd64 release embeds this Go module version (vcs.modified=true).
# Upstream GetVersionInfo reports the module stamp in preference to the tag ldflag.
BINARY_VERSION = 'v0.15.1+dirty'
COMMIT = 'cc75baab1d34d3bae47bde7bd934bf79e5ca3afc'
REPO = 'ghcr.io/sigstore/policy-controller/policy-controller'
INDEX = 'sha256:0492bb264fb1d9bdc8e3f343ef542cc85b7dd7c7fd8d9524b453c2bd31a1d128'
PLATFORM = 'sha256:0a5806a61e0482e56153ae2ce6f6707846ffe0f9e3cd4be58655fbf88b874a3c'
CONFIG = 'sha256:02acf5bd5680f00862febe3489c563fbe75bdca68cbe83535e3e134ee2c18bdb'
IMAGE = REPO + '@' + INDEX
SIGNER = 'https://github.com/sigstore/policy-controller/.github/workflows/release.yaml@refs/tags/' + TAG
CHART_URL = 'https://github.com/sigstore/helm-charts/releases/download/policy-controller-0.10.8/policy-controller-0.10.8.tgz'
CHART_SHA = '71ecc9f1168dd7ad04b2f7456c2d492b5ca3e09a31883bb71f6369213ceeb814'
# The production Sigstore TUF target (targets metadata v14), used for the
# release image only. Workload keys come from M1's trusted preparation.
ROOT_URL = 'https://raw.githubusercontent.com/sigstore/root-signing/78a99e7b1ac0cd1ad2020c692b140f2c6f6cdd49/targets/trusted_root.json'
ROOT_SHA = '6494e21ea73fa7ee769f85f57d5a3e6a08725eae1e38c755fc3517c9e6bc0b66'
RBAC = {
    'clusterrole': ('200-clusterrole.yaml', 'ec37404a33785a914c5226379de70d5530ba8b278c6dc9ed382a7b86d0b4d76d'),
    'role': ('200-role.yaml', 'c9e95e5d8a8330b0c5cf0f582d640cb4048791ba61c903fbb2831aef08fe6bd1'),
}
CRDS = {
    'clusterimagepolicies.policy.sigstore.dev': ('300-clusterimagepolicy.yaml', 'e23467593124763d9937b1180d48cefe89dc72cf04e9bcf84cbf29822d51b20c'),
    'trustroots.policy.sigstore.dev': ('300-trustroot.yaml', 'aeda3d8b1399fc41f23d2fd00a5aa34fabe9b9f56bb273129035d7ce51672155'),
}
POLICY_CONFIG = {'no-match-policy': 'deny', 'fail-on-empty-authorities': 'true', 'enable-oci11': 'false'}
CIP_HOOKS = [('validatingwebhookconfiguration', 'validating.clusterimagepolicy.sigstore.dev'),
             ('mutatingwebhookconfiguration', 'defaulting.clusterimagepolicy.sigstore.dev')]
HOOKS = [('validatingwebhookconfiguration', HOOK), ('mutatingwebhookconfiguration', HOOK), *CIP_HOOKS]
HELM_CLUSTER_OBJECTS = [*HOOKS, ('clusterrole', ROLE), ('clusterrolebinding', ROLE)]


def require(condition, message):
    if not condition:
        raise ValueError(message)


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


def public_diagnostic(stderr):
    raw = stderr[:8192]
    # Emit only literals from the vocabulary, never object fields or fragments
    # of untrusted addresses. Preserve order and include the nested root cause.
    phrases = list(dict.fromkeys(match.group() for match in PUBLIC_CAUSES.finditer(raw)))
    if not phrases:
        digest = hashlib.sha256(raw.encode('utf-8', 'replace')).hexdigest()[:16]
        return 'unattributed (stderr fingerprint ' + digest + ')' if raw else 'unattributed (empty stderr)'
    return ' / '.join(phrases[:4] + (phrases[-4:] if len(phrases) >= 8 else phrases[4:]))[:280]


def readiness_report(stage, code, stderr, expected_policy=''):
    # The probe label is selected by the coordinator. Do not copy raw argv,
    # registry inputs, policy objects, or response text into the public record.
    require(re.fullmatch(r'[a-z0-9-]{1,80}', stage), 'invalid admission operation label')
    require(isinstance(code, int) and 0 <= code <= 255, 'invalid command exit status')
    native = ("ValidatingAdmissionPolicy 'gp-envelope-deployments' with binding 'gp-envelope-deployments' "
              "denied request: RUNTIME: restricted namespaces and RuntimeDefault seccomp required")
    exact_native = (stderr.count('ValidatingAdmissionPolicy ') == 1 and native in stderr and
                    not re.search(r'admission webhook|failed calling webhook|internal error', stderr, re.I))
    exact_selected = (re.fullmatch(r'gp-envelope-[0-9a-f]{40}', expected_policy)
                      and stderr.count('admission webhook "' + HOOK + '" denied the request:') == 1
                      and re.findall(r'failed policy: ([a-z0-9.-]+)', stderr) == [expected_policy]
                      and 'policy is not compliant' in stderr
                      and not re.search(r'failed calling|timeout|connection refused|x509:', stderr, re.I))
    category, enforcing = 'INTEGRATION_ERROR', 'unattributed'
    if code == 0:
        category, enforcing = 'ACCEPT', 'restricted-actor/admission'
    elif exact_native:
        category, enforcing = 'POLICY_REJECTED', 'gp-envelope-deployments'
    elif exact_selected:
        category, enforcing = 'POLICY_REJECTED', HOOK
    elif ('denied the request' not in stderr and 'denied request' not in stderr
          and stderr.count('failed calling webhook "' + HOOK + '"') == 1):
        enforcing = 'apiserver/webhook-call'
    elif re.fullmatch(r'CONFIGURATION_ERROR: [A-Z_]{1,70}\s*', stderr):
        category = 'CONFIGURATION_ERROR'
    return {'operation': stage, 'exit':code, 'observed':category, 'control':enforcing,
            'diagnostic':public_diagnostic(stderr) if code else 'completed'}


def emit_diagnostic():
    parser = argparse.ArgumentParser(description='Emit a bounded local admission diagnostic')
    parser.add_argument('stage')
    parser.add_argument('code', type=int)
    parser.add_argument('expected_policy', nargs='?', default='')
    args = parser.parse_args(sys.argv[2:])
    # Do not attribute a denial using incomplete input.
    require(re.fullmatch(r'[a-z0-9-]{1,80}', args.stage) and 0 <= args.code <= 255, 'invalid diagnostic operation or exit status')
    raw = sys.stdin.buffer.read(8193)
    if len(raw) > 8192:
        report = {'operation':args.stage, 'exit':args.code, 'observed':'INTEGRATION_ERROR',
                  'control':'unattributed', 'diagnostic':'response exceeds diagnostic limit'}
    else:
        report = readiness_report(args.stage, args.code, raw.decode(errors='replace'), args.expected_policy)
    print('Experimental admission ' + json.dumps(report, separators=(',',':')), file=sys.stderr, flush=True)
    return 1 if args.stage == 'native-readiness-negative' and report['control'] != 'gp-envelope-deployments' else 0


def run(*args, data=None, timeout=70):
    # Helm connection and driver environment must never override the owned kubeconfig.
    env = {k: v for k, v in os.environ.items() if not k.startswith('HELM_') and k != 'COSIGN_REPOSITORY'}
    env['KIND_EXPERIMENTAL_PROVIDER'] = 'docker'
    # Include the operation but never echo kubeconfig paths, patches, or auth arguments.
    verbs = ('install', 'uninstall', 'template', 'create', 'get', 'patch', 'wait', 'rollout', 'scale',
             'delete', 'inspect', 'config', 'logs', 'list', 'verify', 'version')
    operation = Path(args[0]).name + '-' + next((arg for arg in args[1:] if arg in verbs), 'request')
    try:
        result = subprocess.run(args, input=data, capture_output=True, timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f'{operation} exit=124 timed out after {timeout}s') from None
    if result.returncode:
        detail = public_diagnostic(result.stderr[:8192].decode(errors='replace'))
        raise RuntimeError(f'{operation} exit={result.returncode} {detail}')
    return result.stdout


def checked_node(receipt, state, node):
    run_id = receipt['runId']
    cluster = 'tfm-' + run_id
    expected = cluster + '-control-plane'
    require(re.fullmatch(r'delivery-[0-9a-f]{32}', run_id) and receipt['mode'] == 'development'
            and state['mode'] == 'local' and state['profile'] in ('delivery-v1', 'consumer-v1')
            and state['private'] == receipt['privateDirectory'] and state['cluster'] == cluster
            and state['registry'] == 'tfm-zot-' + run_id, 'expected a local M1 development delivery')
    require(re.fullmatch(r'[0-9a-f]{64}', node['Id']) and node['Id'] == state['ownedContainers'].get(expected)
            and node['Name'] == '/' + expected and node['State']['Running'] is True
            and node['Config']['Labels'].get('io.x-k8s.kind.cluster') == cluster
            and node['Config']['Labels'].get('io.x-k8s.kind.role') == 'control-plane', 'kind node ownership mismatch')


def check_registry(state, run_id, container):
    name = 'tfm-zot-' + run_id
    require(container['Name'] == '/' + name and re.fullmatch(r'[0-9a-f]{64}', container['Id'])
            and container['Id'] == state['ownedContainers'].get(name) and container['State']['Running'] is True
            and container['Config']['Labels'].get('tfm.lab') == state['cluster'] and state['registryNetwork'] == 'kind',
            'delivery registry ownership mismatch')
    ip = ipaddress.IPv4Address(container['NetworkSettings']['Networks']['kind']['IPAddress'])
    require(any(ip in ipaddress.ip_network(n) for n in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16'))
            and state['imageRepository'] == f'{ip}:5000/quotes-node-{run_id}', 'expected the private M1 registry')


def selector(mutate):
    # Both are restricted to the protected workload namespace. The mutually
    # exclusive name expression keeps tag-to-digest mutation out of that namespace.
    terms = [{'key': 'webhooks.knative.dev/exclude', 'operator': 'DoesNotExist'},
             {'key': 'policy.sigstore.dev/include', 'operator': 'In', 'values': ['true']},
             {'key': 'kubernetes.io/metadata.name', 'operator': 'In', 'values': [WORKLOAD]}]
    if mutate:
        terms.append({'key': 'kubernetes.io/metadata.name', 'operator': 'NotIn', 'values': [WORKLOAD]})
    return {'matchExpressions': terms}


def check_hook(resource, kind, name):
    hooks = resource['webhooks']
    require(len(hooks) == 1 and hooks[0]['name'] == name, f'unexpected webhook entries in {name}')
    hook = hooks[0]
    service = hook['clientConfig']['service']
    require(hook.get('failurePolicy') == 'Fail' and hook['clientConfig'].get('caBundle') and
            service['name'] == 'webhook' and service['namespace'] == SYSTEM and service.get('path') and
            'v1' in hook['admissionReviewVersions'] and hook.get('rules'), f'webhook {name} has not reconciled')
    if name == HOOK:
        mutate = kind == 'mutatingwebhookconfiguration'
        require(hook.get('namespaceSelector') == selector(mutate), f'{kind} namespace selector mismatch')
        for group, version, resource_name in [('', 'v1', 'pods'), ('apps', 'v1', 'deployments')]:
            require(any(group in rule['apiGroups'] and version in rule['apiVersions'] and
                        resource_name in rule['resources'] and {'CREATE', 'UPDATE'} <= set(rule['operations'])
                        for rule in hook['rules']), f'{kind} does not cover {group}/{resource_name}')


def cip_socket_refused(stderr, routes):
    # Match the entire API server error, including the live hook route and Service
    # address. Multiple diagnostics, another listener, TLS and denials are final.
    prefix = r'Error from server \(InternalError\): (?:error when creating "STDIN": )?Internal error occurred: '
    for name, (_, path, port, addresses) in routes.items():
        url = re.escape(f'https://webhook.{SYSTEM}.svc:{port}{path}')
        address = '|'.join(re.escape(ip) for ip in addresses)
        pattern = (prefix + rf'failed calling webhook "{re.escape(name)}": (?:failed to call webhook: )?'
                   + rf'Post "{url}(?:\?timeout=(?:[1-9]|[12][0-9]|30)s)?": '
                   + rf'dial tcp (?:{address}):{port}: connect: connection refused')
        if re.fullmatch(pattern, stderr.rstrip('\n')):
            return True
    return False


def check_role(role, expected):
    rules = role['rules']
    require(rules and rules == expected and 'aggregationRule' not in role and
            all('*' not in value for rule in rules for values in rule.values() for value in values),
            'unexpected controller permissions or wildcard grant')


def check_writer(role):
    verbs = {'get', 'list', 'watch', 'create', 'update', 'patch'}
    rules = role['rules']
    remaining = {('', 'pods'), ('apps', 'deployments')}
    for rule in rules:
        require(set(rule) == {'apiGroups', 'resources', 'verbs'} and set(rule['verbs']) == verbs and
                len(rule['apiGroups']) == len(rule['resources']) == 1, 'unexpected deployment writer permissions')
        resource = (rule['apiGroups'][0], rule['resources'][0])
        require(resource in remaining, 'unexpected deployment writer resource')
        remaining.remove(resource)
    require(not remaining, 'incomplete deployment writer role')


def check_bootstrap(role):
    # Kubernetes v1.35.8 plugin/pkg/auth/authorizer/rbac/bootstrappolicy/policy.go.
    # Limit inherited grants to the API discovery URLs and self reviews.
    discovery = {'/livez', '/readyz', '/healthz', '/version', '/version/', '/api', '/api/*', '/apis', '/apis/*',
                 '/openapi', '/openapi/*', '/.well-known/openid-configuration', '/.well-known/openid-configuration/',
                 '/openid/v1/jwks', '/openid/v1/jwks/'}
    self_reviews = {'authentication.k8s.io': {'selfsubjectreviews'},
                    'authorization.k8s.io': {'selfsubjectaccessreviews', 'selfsubjectrulesreviews'}}
    require('aggregationRule' not in role, 'unexpected aggregated bootstrap role')
    for rule in role['rules']:
        if 'nonResourceURLs' in rule:
            require(set(rule) == {'verbs','nonResourceURLs'} and rule['verbs'] == ['get']
                    and set(rule['nonResourceURLs']) <= discovery, 'unexpected inherited URL access')
        else:
            require(rule['verbs'] == ['create'] and len(rule['apiGroups']) == 1
                    and set(rule['resources']) <= self_reviews.get(rule['apiGroups'][0], set()),
                    'unexpected inherited resource grant')


def account_identity(namespace, name):
    return {'user': f'system:serviceaccount:{namespace}:{name}',
            'groups': ['system:authenticated', 'system:serviceaccounts', 'system:serviceaccounts:' + namespace]}


def check_bindings(cluster, local):
    # A binding in another namespace may still grant rights to one of these SAs.
    accounts = [account_identity(*pair) for pair in ACCOUNTS.values()]
    users = {a['user'] for a in accounts}
    groups = {g for a in accounts for g in a['groups']}
    expected = {('', ROLE): ACCOUNTS['controller'], (SYSTEM, ROLE): ACCOUNTS['controller'],
                (WORKLOAD, 'deployment-writer'): ACCOUNTS['deployer']}
    # Kubernetes 1.35 bootstrap grants for authenticated users and service accounts.
    bootstrap = {'system:discovery', 'system:basic-user', 'system:public-info-viewer',
                 'system:service-account-issuer-discovery'}
    inherited = set()
    require(all(not b['metadata'].get('namespace') for b in cluster) and
            all(b['metadata'].get('namespace') for b in local), 'unexpected binding scope')
    for binding in cluster + local:
        meta, ref = binding['metadata'], binding['roleRef']
        ns, name = meta.get('namespace', ''), meta['name']
        subjects = binding.get('subjects') or []
        target = {'apiGroup': RBAC_GROUP, 'kind': 'Role' if ns else 'ClusterRole', 'name': name}
        if (ns, name) in expected:
            account_ns, account = expected.pop((ns, name))
            require(ref == target and subjects == [{'kind':'ServiceAccount', 'name':account, 'namespace':account_ns}],
                    'unexpected RBAC binding target')
            continue
        require(ns not in (SYSTEM, WORKLOAD) and ref['name'] != ROLE, 'unexpected additional RBAC binding')
        for subject in subjects:
            kind, principal = subject['kind'], subject['name']
            if kind == 'ServiceAccount':
                require((subject.get('namespace') or ns, principal) not in ACCOUNTS.values(), 'extra account binding')
            elif kind == 'User':
                require(principal not in users, 'extra account user binding')
            elif kind == 'Group' and principal in groups:
                group = 'system:serviceaccounts' if name == 'system:service-account-issuer-discovery' else 'system:authenticated'
                require(not ns and name in bootstrap and ref == target and principal == group, 'extra account group binding')
                inherited.add(name)
    require(not expected, 'missing RBAC binding')
    return inherited


def check_pod(pod, log):
    require(pod['spec'].get('serviceAccountName') == ROLE, 'unexpected controller service account')
    containers = pod['spec']['containers']
    statuses = pod['status']['containerStatuses']
    require(len(containers) == len(statuses) == 1 and containers[0]['image'] == IMAGE and statuses[0]['ready']
            and statuses[0]['name'] == containers[0]['name'], 'running pod or declared controller image mismatch')
    image_id = statuses[0]['imageID']
    digest = image_id.removeprefix('docker-pullable://').removeprefix('docker://').removeprefix('containerd://')
    require(digest in (INDEX, PLATFORM, CONFIG) or digest in [REPO + '@' + d for d in (INDEX, PLATFORM, CONFIG)],
            'running controller imageID does not match the official linux/amd64 image')
    pattern = r'\{\s*"gitVersion"\s*:[^{}]*\}'
    observed = [tuple(item.get(k) for k in ('gitVersion', 'gitCommit', 'platform'))
                for item in (json.loads(m) for m in re.findall(pattern, log))]
    diagnostic = [tuple(str(value)[:80] if re.fullmatch(r'[A-Za-z0-9+./_-]{1,80}', str(value))
                        else 'unknown' for value in entry) for entry in observed[:2]]
    require(observed == [(BINARY_VERSION, COMMIT, 'linux/amd64')],
            f'controller startup version/commit mismatch: observed {diagnostic!r}')
    return image_id


def fetch_verified(url, digest, path):
    # All callers pass fixed release components in this delivery's private scratch.
    # Three GETs of at most 40 seconds, with 1s/2s backoff. Each uses a fresh
    # file. The installer only sees a complete HTTP 200 response with the pin.
    component = path.name
    require(component in {'policy-controller-0.10.8.tgz','sigstore-trusted-root.json',
                          *(filename for filename, _ in CRDS.values()),
                          *(filename for filename, _ in RBAC.values())}, 'unknown release component')
    for attempt in range(1, 4):
        with tempfile.NamedTemporaryFile(dir=path.parent) as body:
            cmd = ['curl', '--disable', '--fail', '--silent', '--show-error', '--location', '--max-redirs', '5',
                   '--proto', '=https', '--proto-redir', '=https', '--connect-timeout', '8', '--max-time', '40',
                   '--max-filesize', '4194304', '--write-out', '%{http_code}', '--output', body.name, url]
            try:
                reply = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=45)
                code = reply.returncode if reply.returncode >= 0 else 128 - reply.returncode
                http = int(reply.stdout) if re.fullmatch(rb'[0-5][0-9]{2}', reply.stdout) else None
            except subprocess.TimeoutExpired:
                code, http = 124, None
            verified = code == 0 and http == 200
            if verified:
                data = body.read()
                result = 'verified' if hashlib.sha256(data).hexdigest() == digest else 'checksum-mismatch'
            else:
                # A transfer timeout/refusal or truncated body can precede a
                # final HTTP response. A 403/404 or certificate error is final.
                http_transient = code == 22 and http is not None and (http in (408, 429) or 500 <= http < 600)
                transport_transient = code in (7, 18, 28, 52, 56, 124) and (http in (None, 0) or 200 <= http < 400)
                result = 'retry' if attempt < 3 and (http_transient or transport_transient) else 'failed'
        report = {'component':component, 'attempt':attempt, 'exit':code, 'http':http, 'result':result}
        print('Experimental download ' + json.dumps(report, separators=(',',':')), file=sys.stderr, flush=True)
        if result == 'verified':
            with path.open('xb') as destination:
                destination.write(data)
            return data
        if result != 'retry':
            raise RuntimeError(f'{component} GET attempt={attempt} exit={code} HTTP={http} {result}')
        time.sleep(attempt)


def chart_without_legacy_crds(original, destination):
    # The published 0.10.8 archive renders both templates unconditionally,
    # even with installCRDs=false. Keep every other member byte-for-byte.
    legacy = {'policy-controller/templates/crds/clusterimagepolicy.yaml',
              'policy-controller/templates/crds/trustroots.yaml'}
    removed = set()
    with tarfile.open(original, 'r:gz') as source, tarfile.open(destination, 'x:gz') as result:
        for member in source:
            if member.name in legacy:
                require(member.isfile() and member.name not in removed, 'ambiguous chart CRD template')
                removed.add(member.name)
            else:
                result.addfile(member, source.extractfile(member) if member.isfile() else None)
    require(removed == legacy, 'published chart CRD templates differ from the expected pair')


class Cluster:
    def __init__(self, receipt, state, scratch):
        self.run_id = receipt['runId']
        self.scratch = scratch
        self.state = state
        require(re.fullmatch(r'delivery-[0-9a-f]{32}', self.run_id), 'invalid development run identifier')
        cluster = 'tfm-' + self.run_id
        node = cluster + '-control-plane'
        node_data = json.loads(run('docker', 'inspect', '--type', 'container', node))[0]
        checked_node(receipt, state, node_data)
        context = 'kind-' + cluster
        self.config = scratch / 'kubeconfig'
        self.config.write_bytes(run('kind', 'get', 'kubeconfig', '--name', cluster))
        self.config.chmod(0o600)
        def view(path):
            return json.loads(run('kubectl', '--kubeconfig', path, 'config', 'view', '--raw', '--minify', '-o', 'json'))
        expected = view(self.config)
        original = Path(receipt['privateDirectory']) / 'kubeconfig'
        require(original.resolve(strict=True) == original and expected['current-context'] == context
                and view(original) == expected, 'kubeconfig does not match the live owned kind node')
        self.kubectl = ['kubectl', '--kubeconfig', self.config, '--context', context, '--request-timeout=60s']
        self.helm = ['helm', '--kubeconfig', self.config, '--kube-context', context, '--namespace', SYSTEM]
        nodes = self.list_items('nodes')
        require(len(nodes) == 1 and nodes[0]['metadata']['name'] == node and
                nodes[0]['status']['nodeInfo']['kubeletVersion'] == 'v1.35.8' and
                nodes[0]['status']['nodeInfo']['architecture'] == 'amd64' and
                json.loads(self.k('version', '-o', 'json'))['serverVersion']['gitVersion'] == 'v1.35.8',
                'expected the single maintained Kubernetes v1.35.8 linux/amd64 node')

    def k(self, *args, **kwargs):
        return run(*self.kubectl, *args, **kwargs)

    def get(self, *args, **kwargs):
        raw = self.k('get', *args, '--ignore-not-found', '-o', 'json', **kwargs)
        return json.loads(raw) if raw.strip() else None

    def list_items(self, *args):
        # kubectl suppresses even an empty List with --ignore-not-found. A
        # successful, explicit API list is required to prove there are no CRs.
        result = json.loads(self.k('get', *args, '-o', 'json'))
        require(isinstance(result.get('items'), list), 'expected a Kubernetes object list')
        return result['items']

    def verify_bindings(self):
        inherited = check_bindings(self.list_items('clusterrolebindings'), self.list_items('rolebindings', '--all-namespaces'))
        for name in sorted(inherited):
            check_bootstrap(self.get('clusterrole', name))

    def review_access(self, actor, verb, qualified, namespace='', *, allowed=False):
        # Only the authorization endpoint receives the hypothetical request.
        # An empty/malformed reply or transport error never establishes a denial.
        resource, _, group = qualified.partition('.')
        attributes = {'verb':verb, 'resource':resource}
        if group:
            attributes['group'] = group
        if namespace:
            attributes['namespace'] = namespace
        spec = {'resourceAttributes':attributes}
        if actor in ('installer', 'preparer'):
            kind = 'SelfSubjectAccessReview'  # same owned kind admin, distinct operations
        else:
            kind = 'SubjectAccessReview'
            spec.update(account_identity(*ACCOUNTS[actor]))
        request = {'apiVersion':'authorization.k8s.io/v1', 'kind':kind, 'spec':spec}
        url = '/apis/authorization.k8s.io/v1/' + kind.lower() + 's'
        reply = json.loads(self.k('create', '--raw', url, '-f', '-', data=json.dumps(request).encode(), timeout=10))
        require(isinstance(reply, dict) and isinstance(reply.get('status'), dict), 'malformed access review')
        status = reply['status']
        require(all(reply.get(key) == value for key, value in request.items()) and not status.get('evaluationError')
                and status.get('allowed') is allowed and isinstance(status.get('denied', False), bool)
                and not (allowed and status.get('denied')),
                f'unexpected access review for {actor} {verb} {qualified} {namespace}')

    def review_permissions(self):
        counts = {}
        def probe(actor, *args, **kwargs):
            self.review_access(actor, *args, **kwargs)
            counts[actor] = counts.get(actor, 0) + 1
        for resource in ('customresourcedefinitions.apiextensions.k8s.io', 'clusterrolebindings.' + RBAC_GROUP):
            probe('installer', 'create', resource, allowed=True)
        for resource in ('clusterimagepolicies.policy.sigstore.dev', 'validatingadmissionpolicies.admissionregistration.k8s.io',
                         'validatingadmissionpolicybindings.admissionregistration.k8s.io'):
            probe('preparer', 'create', resource, allowed=True)
        for actor in ACCOUNTS:
            controller = actor == 'controller'
            for verb, resource in [('bind','clusterroles.' + RBAC_GROUP), ('escalate','clusterroles.' + RBAC_GROUP),
                                   ('impersonate','users'), ('create','clusterrolebindings.' + RBAC_GROUP),
                                   ('patch','namespaces'), ('patch','validatingadmissionpolicies.admissionregistration.k8s.io'),
                                   ('patch','validatingadmissionpolicybindings.admissionregistration.k8s.io')]:
                probe(actor, verb, resource)
            # Pinned upstream privileges, including excess rights. Matching
            # these grants proves lab compatibility, never least privilege.
            for resource in ('clusterimagepolicies.policy.sigstore.dev', 'trustroots.policy.sigstore.dev'):
                probe(actor, 'patch', resource, allowed=controller)
            probe(actor, 'get', 'secrets', WORKLOAD, allowed=controller)
            probe(actor, 'list', 'secrets', WORKLOAD)
            probe(actor, 'list', 'secrets', SYSTEM, allowed=controller)
            probe(actor, 'create', 'pods', SYSTEM)
            probe(actor, 'create', 'pods', WORKLOAD, allowed=actor == 'deployer')
            probe(actor, 'patch', 'deployments.apps', WORKLOAD, allowed=actor == 'deployer')
        return counts

    def install(self):
        registry = json.loads(run('docker', 'inspect', '--type', 'container', self.state['registry']))[0]
        check_registry(self.state, self.run_id, registry)
        protected = self.get('namespace', WORKLOAD)
        require(protected and protected['metadata']['labels'].get('policy.sigstore.dev/include') != 'true'
                and 'webhooks.knative.dev/exclude' not in protected['metadata']['labels'],
                'expected a prepared workload namespace before webhook opt-in')
        require(not self.get('namespace', SYSTEM) and all(not self.get(*obj) for obj in HELM_CLUSTER_OBJECTS)
                and all(not self.get('crd', name) for name in CRDS), 'existing policy-controller resources prevent a fresh install')
        chart = self.scratch / 'policy-controller-0.10.8.tgz'
        fetch_verified(CHART_URL, CHART_SHA, chart)
        workload_chart = self.scratch / 'policy-controller-runtime.tgz'
        chart_without_legacy_crds(chart, workload_chart)
        crds = []
        for filename, digest in CRDS.values():
            url = f'https://raw.githubusercontent.com/sigstore/policy-controller/{COMMIT}/config/{filename}'
            manifest = fetch_verified(url, digest, self.scratch / filename)
            crds.append(manifest.replace(b'namespace: cosign-system', b'namespace: ' + SYSTEM.encode()).replace(
                b'kind: CustomResourceDefinition\nmetadata:\n',
                f'kind: CustomResourceDefinition\nmetadata:\n  labels:\n    {OWNER}: {self.run_id}\n'.encode()))
        permissions = {}
        for kind, (filename, digest) in RBAC.items():
            url = f'https://raw.githubusercontent.com/sigstore/policy-controller/{COMMIT}/config/{filename}'
            role = fetch_verified(url, digest, self.scratch / filename).replace(b'cosign-system', SYSTEM.encode())
            permissions[kind] = json.loads(self.k('create', '--dry-run=client', '--validate=false',
                                                  '-o', 'json', '-f', '-', data=role))['rules']
        public_root = self.scratch / 'sigstore-trusted-root.json'
        fetch_verified(ROOT_URL, ROOT_SHA, public_root)
        # Upstream signs GIT_HASH and GIT_VERSION in its release workflow. The
        # release copy carries this same signed index and legacy Rekor bundle.
        run('cosign', 'verify', '--trusted-root', public_root, '--certificate-identity', SIGNER, '--certificate-oidc-issuer',
            'https://token.actions.githubusercontent.com', '-a', 'GIT_HASH=' + COMMIT, '-a', 'GIT_VERSION=' + TAG, IMAGE, timeout=190)
        values = {'fullnameOverride': RELEASE, 'installCRDs': False, 'webhook': {'image': {'repository': REPO, 'version': INDEX},
                  'replicaCount': 0, 'failurePolicy': 'Fail', 'namespaceSelector': selector(False), 'configData': POLICY_CONFIG,
                  'podDisruptionBudget': {'enabled': False}}, 'cosign': {'webhookTimeoutSeconds': {'validating': 25, 'mutating': 25}}}
        rendered = run(*self.helm, 'template', RELEASE, workload_chart, '--no-hooks', '--values', '-', data=json.dumps(values).encode())
        require(not re.search(rb'^kind:\s*CustomResourceDefinition\s*$', rendered, re.M), 'unexpected CRD in rendered Helm release')
        namespace = {'apiVersion': 'v1', 'kind': 'Namespace', 'metadata': {'name': SYSTEM, 'labels': {OWNER: self.run_id}}}
        self.k('create', '-f', '-', data=json.dumps(namespace).encode())
        for manifest in crds:
            self.k('create', '-f', '-', data=manifest)
        self.k('wait', '--for=condition=Established', '--timeout=50s', *['crd/' + name for name in CRDS])
        run(*self.helm, 'install', RELEASE, workload_chart, '--no-hooks', '--values', '-', '--wait', '--timeout', '5m',
            data=json.dumps(values).encode(), timeout=330)
        for kind, rules in permissions.items():
            scoped = ['-n', SYSTEM] if kind == 'role' else []
            self.k('patch', kind, ROLE, *scoped, '--type=merge', '-p', json.dumps({'rules': rules}))
            check_role(self.get(kind, ROLE, *scoped), rules)
        check_writer(self.get('role', 'deployment-writer', '-n', WORKLOAD))
        self.verify_bindings()
        deployment = self.get('deployment', ROLE, '-n', SYSTEM)
        require(deployment['spec']['template']['spec'].get('serviceAccountName') == ROLE,
                'unexpected controller service account')
        reviews = self.review_permissions()
        patch = [{'op': 'test', 'path': '/webhooks/0/name', 'value': HOOK},
                 {'op': 'replace', 'path': '/webhooks/0/namespaceSelector', 'value': selector(True)}]
        self.k('patch', 'mutatingwebhookconfiguration', HOOK, '--type=json', '-p', json.dumps(patch))
        self.k('scale', '-n', SYSTEM, 'deployment/' + ROLE, '--current-replicas=0', '--replicas=1')
        self.k('rollout', 'status', '-n', SYSTEM, 'deployment/' + ROLE, '--timeout=5m', timeout=320)
        self.verify(reviews)

    def verify(self, reviews):
        end = time.monotonic() + 55
        while True:
            try:
                for kind, name in HOOKS:
                    check_hook(self.get(kind, name), kind, name)
                break
            except (ValueError, KeyError, TypeError) as error:
                if time.monotonic() >= end:
                    raise ValueError('webhooks did not converge: ' + str(error)) from error
                time.sleep(2)
        cip = self.get('crd', 'clusterimagepolicies.policy.sigstore.dev')['spec']
        require(any(v['name'] == 'v1beta1' and v['served'] for v in cip['versions']) and
                cip['conversion']['webhook']['clientConfig']['service']['namespace'] == SYSTEM and
                cip['conversion']['webhook']['clientConfig'].get('caBundle'), 'ClusterImagePolicy CRD conversion not ready')
        require(self.get('configmap', 'config-policy-controller', '-n', SYSTEM)['data'] == POLICY_CONFIG,
                'unexpected policy-controller configuration')
        self.verify_bindings()
        pods = self.list_items('pods', '-n', SYSTEM, '-l', 'app.kubernetes.io/instance=' + RELEASE)
        require(len(pods) == 1, 'expected one verified controller replica')
        pod = pods[0]
        log = self.k('logs', '-n', SYSTEM, pod['metadata']['name'], '--limit-bytes=350000').decode(errors='replace')
        image_id = check_pod(pod, log)
        print(json.dumps({'controller': TAG, 'binaryVersion': BINARY_VERSION, 'commit': COMMIT, 'image': IMAGE, 'imageID': image_id,
                          'podUID': pod['metadata']['uid'], 'chartSha256': CHART_SHA, 'kubernetes': 'v1.35.8',
                          'policyConfig': POLICY_CONFIG, 'resultCache': 'upstream NoCache', 'namespace': SYSTEM,
                          'workload': WORKLOAD, 'tagMutation': False, 'accessReviews': reviews,
                          'sharedKindAdmin': True, 'controllerCrossNamespaceSecretGet': True}))

    def cip_routes(self, deadline):
        def read(*resource):
            remaining = deadline - time.monotonic()
            require(remaining > 0, 'selected-policy readiness budget expired during identity check')
            return self.get(*resource, timeout=remaining)
        def owned_metadata(obj, name):
            meta = (obj or {}).get('metadata', {})
            marks = meta.get('annotations', {})
            require(meta.get('name') == name and meta.get('uid') and marks.get('meta.helm.sh/release-name') == RELEASE
                    and marks.get('meta.helm.sh/release-namespace') == SYSTEM, 'unexpected CIP webhook resource owner')
            return meta
        service = read('service', 'webhook', '-n', SYSTEM)
        meta = owned_metadata(service, 'webhook')
        require(meta.get('namespace') == SYSTEM, 'unexpected CIP webhook service namespace')
        spec = service['spec']
        # Match only allocated Service addresses, never an address copied from stderr.
        ips = [ipaddress.ip_address(ip) for ip in spec.get('clusterIPs') or [spec['clusterIP']]]
        addresses = tuple(str(ip) if ip.version == 4 else f'[{ip}]' for ip in ips)
        ports = {entry['port'] for entry in spec['ports'] if entry.get('protocol', 'TCP') == 'TCP'}
        routes = {}
        for kind, name in CIP_HOOKS:
            config = read(kind, name)
            hook_uid = owned_metadata(config, name)['uid']
            check_hook(config, kind, name)
            hook, = config['webhooks']
            target = hook['clientConfig']['service']
            port = target.get('port', 443)
            require(port == 443 and port in ports, 'unexpected CIP webhook service port')
            require(any(all(expected in rule.get(key, []) or '*' in rule.get(key, [])
                            for key, expected in [('apiGroups','policy.sigstore.dev'), ('apiVersions','v1beta1'),
                                                 ('operations','CREATE'), ('resources','clusterimagepolicies')])
                        for rule in hook['rules']), 'expected CIP CREATE webhook rule')
            routes[name] = ((meta['uid'],hook_uid), target['path'], port, addresses)
        return routes

    def selected_create(self, data, *, dry_run, timeout):
        command = [*self.kubectl, 'create']
        if dry_run:
            command.append('--dry-run=server')
        try:
            result = subprocess.run([*command, '-f', '-', '-o', 'name'], input=data, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.PIPE, timeout=timeout)
            text = result.stderr.decode(errors='replace') if len(result.stderr) <= 8192 else None
            return (result.returncode if result.returncode >= 0 else 128 - result.returncode), text
        except subprocess.TimeoutExpired:
            return 124, 'timed out'

    def install_selected_policy(self, policy, replacement=None):
        expected_image = self.state['imageRepository'] + '@' + self.state['digest']
        if replacement is not None:
            require(replacement['imageRepository'] == self.state['imageRepository']
                    and replacement['digest'] != self.state['digest']
                    and re.fullmatch(r'sha256:[a-f0-9]{64}', replacement['digest'])
                    and all(replacement[key] == self.state[key] for key in
                            ('ownedContainers', 'cluster', 'private', 'registry', 'registryNetwork', 'identity', 'mode')),
                    'invalid replacement receipt')
            expected_image = replacement['imageRepository'] + '@' + replacement['digest']
            require(policy['spec']['images'] == [{'glob': expected_image}], 'unexpected replacement policy scope')
        expected_name = 'gp-envelope-' + hashlib.sha256(expected_image.encode()).hexdigest()[:40]
        require(policy.get('apiVersion') == 'policy.sigstore.dev/v1beta1' and policy.get('kind') == 'ClusterImagePolicy'
                and policy.get('metadata', {}).get('name') == expected_name, 'unexpected prepared CIP identity')
        data = json.dumps(policy).encode()
        # The same immutable input and owned kubectl context serve every dry-run
        # and the single material create. All earlier installation errors still stop.
        start = time.monotonic()
        deadline = start + 12
        original = None
        for attempt in range(1, 5):
            routes = self.cip_routes(deadline)
            if original is None:
                original = routes
            require(routes == original, 'CIP webhook resource identity or route changed')
            before = time.monotonic()
            require(before < deadline, 'selected-policy readiness budget expired')
            code, text = self.selected_create(data, dry_run=True, timeout=deadline - before)
            now = time.monotonic()
            accepted = code == 0 and now <= deadline
            refused = code == 1 and text is not None and cip_socket_refused(text, routes)
            diagnostic = public_diagnostic(text) if text is not None else 'response exceeds diagnostic limit'
            report = {'operation':f'selected-policy-dry-run-{attempt}', 'attempt':attempt, 'exit':code,
                      'durationMs':round((now - before) * 1000), 'totalMs':round((now - start) * 1000),
                      'observed':'ACCEPT' if accepted else 'INTEGRATION_ERROR',
                      'control':'admin/CIP-dry-run' if accepted else 'apiserver/CIP-webhook-socket' if refused else 'unattributed',
                      'diagnostic':'completed' if accepted else 'timed out' if not code else diagnostic}
            print('Experimental admission ' + json.dumps(report, separators=(',',':')), file=sys.stderr, flush=True)
            if accepted:
                break
            delay = 2 ** (attempt - 1)
            if not (refused and attempt < 4 and now + delay < deadline):
                raise RuntimeError('selected-policy server dry-run failed')
            time.sleep(delay)
        code, text = self.selected_create(data, dry_run=False, timeout=70)
        if code:
            report = readiness_report('install-selected-policy', code, text or '')
            if text is None:
                report['diagnostic'] = 'response exceeds diagnostic limit'
            print('Experimental admission ' + json.dumps(report, separators=(',',':')), file=sys.stderr, flush=True)
            raise SystemExit(code)

    def drain_controller(self):
        deployment = self.get('deployment', ROLE, '-n', SYSTEM)
        if deployment:
            marks = deployment['metadata'].get('annotations', {})
            require(marks.get('meta.helm.sh/release-name') == RELEASE and marks.get('meta.helm.sh/release-namespace') == SYSTEM,
                    'refusing to scale a foreign deployment')
            self.k('scale', '-n', SYSTEM, 'deployment/' + ROLE, '--replicas=0')
        # The chart gives the webhook 300s to stop. Wait while its RBAC and
        # serving configuration are still intact, before uninstalling Helm.
        deadline = time.monotonic() + 325
        while self.list_items('pods', '-n', SYSTEM, '-l', 'app.kubernetes.io/instance=' + RELEASE):
            require(time.monotonic() < deadline, 'controller Pods did not drain within their grace period')
            time.sleep(2)

    def retirement_diagnostic(self, uid):
        ns = self.get('namespace', SYSTEM)
        require(ns and ns['metadata']['uid'] == uid and ns['metadata']['labels'].get(OWNER) == self.run_id,
                'owned namespace unavailable for retirement diagnosis')
        conditions = [{k: c.get(k) for k in ('type', 'status', 'reason')} for c in ns.get('status', {}).get('conditions', [])[:8]]
        # Request only names, UIDs and finalizers for the chart's resource types.
        # In particular, never persist Secret or ConfigMap contents in a diagnostic.
        kinds = 'pods,replicasets,deployments,leases,services,endpointslices,serviceaccounts,roles,rolebindings,configmaps,secrets'
        rows = self.k('get', kinds, '-n', SYSTEM, '--ignore-not-found', '--no-headers', '-o',
                      'custom-columns=KIND:.kind,NAME:.metadata.name,UID:.metadata.uid,FINALIZERS:.metadata.finalizers',
                      '--request-timeout=8s', timeout=12).decode(errors='replace').splitlines()
        return {'namespaceUID': uid, 'finalizers': ns.get('spec', {}).get('finalizers', []),
                'conditions': conditions, 'remaining': [row[:240] for row in rows[:12]], 'listed': len(rows)}

    def remove(self):
        ns = self.get('namespace', SYSTEM)
        if ns:
            require(ns['metadata']['labels'].get(OWNER) == self.run_id, 'refusing foreign controller namespace')
        owned_crds = []
        for crd in CRDS:
            value = self.get('crd', crd)
            if value:
                require(value['metadata']['labels'].get(OWNER) == self.run_id, 'refusing foreign CRD')
                require(not self.list_items(crd), 'remove the run-owned policy/trust instances before retiring the CRD')
                owned_crds.append(crd)
        releases = json.loads(run(*self.helm, 'list', '--filter', '^' + RELEASE + '$', '-o', 'json')) if ns else []
        for kind, name in HELM_CLUSTER_OBJECTS:
            obj = self.get(kind, name)
            if obj:
                annotations = obj['metadata'].get('annotations', {})
                require(releases and annotations.get('meta.helm.sh/release-name') == RELEASE and
                        annotations.get('meta.helm.sh/release-namespace') == SYSTEM, 'refusing foreign or untracked ' + name)
        try:
            if releases:
                require(len(releases) == 1 and releases[0]['name'] == RELEASE and releases[0]['chart'] == 'policy-controller-0.10.8',
                        'unexpected Helm release identity')
                self.drain_controller()
                run(*self.helm, 'uninstall', RELEASE, '--no-hooks', '--cascade=foreground', '--wait', '--timeout', '2m', timeout=150)
            for crd in owned_crds:
                self.k('delete', 'crd', crd, '--timeout=60s')
            if ns:
                self.k('delete', 'namespace', SYSTEM, '--timeout=120s', '--request-timeout=120s', timeout=135)
        except (ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
            if ns:
                try:
                    detail = self.retirement_diagnostic(ns['metadata']['uid'])
                except (KeyError, ValueError, OSError, RuntimeError, subprocess.TimeoutExpired):
                    detail = {'status': 'owned namespace could not be inspected'}
                raise RuntimeError(f'{error}; retirement status {json.dumps(detail, separators=(",", ":"))}') from error
            raise
        require(not self.get('namespace', SYSTEM) and all(not self.get(*obj) for obj in HELM_CLUSTER_OBJECTS)
                and all(not self.get('crd', name) for name in CRDS), 'controller resources remain in the owned cluster')
        print(json.dumps({'release': RELEASE, 'namespace': SYSTEM, 'remainingControllerResources': 0}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('install', 'remove', 'install-selected-policy'))
    parser.add_argument('state', type=Path)
    parser.add_argument('--replacement', action='store_true')
    args = parser.parse_args()
    receipt = lifecycle.inspect(args.state)
    require(receipt['mode'] == 'development' and args.state.name.startswith('delivery-'), 'development delivery required')
    state = lifecycle.regular_json(args.state / 'state.json')
    with tempfile.TemporaryDirectory(prefix='envelope-controller-', dir=receipt['privateDirectory']) as scratch:
        controller = Cluster(receipt, state, Path(scratch))
        if args.action == 'install':
            controller.install()
        elif args.action == 'install-selected-policy':
            directory = args.state / 'replacement' if args.replacement else args.state
            require(directory.resolve(strict=True) == directory, 'ambiguous policy directory')
            replacement = lifecycle.regular_json(directory / 'state.json') if args.replacement else None
            controller.install_selected_policy(lifecycle.regular_json(directory / 'envelope-cip.json'), replacement)
        else:
            controller.remove()


if __name__ == '__main__':
    try:
        if sys.argv[1:2] == ['diagnose']:
            sys.exit(emit_diagnostic())
        main()
    except (ValueError, KeyError, OSError, RuntimeError, subprocess.TimeoutExpired) as error:
        sys.exit(f'INTEGRATION_ERROR: {error}')
