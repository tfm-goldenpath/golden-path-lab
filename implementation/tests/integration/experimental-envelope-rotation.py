"""Reprepare the real results envelope and observe the webhook across revisions."""
import copy
import json
from pathlib import Path
import re
import subprocess
import time


CASES = ('rotation-e1-warm', 'rotation-e1-after-repack', 'rotation-e1-fresh-controller',
         'rotation-e2-first', 'rotation-e2-repeat', 'rotation-original-restored',
         'wrong-source-context', 'source-context-restored')
RESOURCE = 'clusterimagepolicy.policy.sigstore.dev'


def fixture(matrix, operation):
    helper = Path(__file__).with_suffix('.mjs')
    run = subprocess.run(['node', str(helper), str(matrix.state), operation],
                         text=True, capture_output=True, timeout=220)
    if run.returncode:
        raise RuntimeError('Results rotation ' + operation + ' exit=' + str(run.returncode) + ': ' + matrix.diagnostic(run))
    return json.loads(run.stdout)


def selection_decision(result, webhook, policy, requirement='ClusterImagePolicy'):
    if not result.returncode:
        return 'ACCEPT'
    text = result.stderr
    names = re.findall(r'failed policy: ([a-z0-9.-]+)', text)
    marker = 'failed evaluating rego policy for type ' + requirement + ': policy is not compliant'
    if (text.count('admission webhook "' + webhook + '" denied the request:') == 1
            and names == [policy] and text.count('failed evaluating ') == 1 and marker in text
            and not re.search(r'failed calling|timeout|connection refused|x509:|ValidatingAdmissionPolicy|no matching attestations', text, re.I)):
        return 'POLICY_REJECTED'
    return 'INTEGRATION_ERROR'


def probe(matrix, case, expected, detail, requirement='ClusterImagePolicy'):
    result = matrix.create(matrix.pod(case))
    observed = selection_decision(result, matrix.webhook, matrix.cip['metadata']['name'], requirement)
    matrix.record(case, expected, observed, matrix.webhook if observed != 'INTEGRATION_ERROR' else 'unattributed', detail)
    return observed


def require_spec(matrix, original, spec):
    obj = matrix.get(RESOURCE, original['metadata']['name'])
    if obj['metadata']['uid'] != original['metadata']['uid'] or obj['spec'] != spec:
        raise RuntimeError('Live admission policy identity or specification changed')
    return obj


def switch_selection(matrix, original, before, after):
    # Preserve API defaults, authority, entire original policy, and workload
    # checks. One atomic patch targets the compared resourceVersion and UID.
    live = require_spec(matrix, original, before)
    meta = live['metadata']
    patches = [{'op':'test', 'path':'/metadata/uid', 'value':meta['uid']},
               {'op':'test', 'path':'/metadata/resourceVersion', 'value':meta['resourceVersion']},
               {'op':'test', 'path':'/spec', 'value':before},
               {'op':'replace', 'path':'/spec', 'value':after}]
    changed = matrix.k('patch', RESOURCE, meta['name'], '--type=json', '-p', json.dumps(patches), '-o', 'json')
    if changed.returncode:
        raise RuntimeError('Atomic admission policy transition failed')
    current = require_spec(matrix, original, after)
    if current['metadata']['generation'] <= meta['generation']:
        raise RuntimeError('Admission policy generation did not advance')
    return wait_reconciled(matrix, original, after)


def wait_reconciled(matrix, original, expected):
    # This versioned ConfigMap is the input reconciled for webhook replicas.
    deadline = time.monotonic() + 60
    name = original['metadata']['name']
    while time.monotonic() < deadline:
        live = require_spec(matrix, original, expected)
        config = matrix.get('configmap', 'config-image-policies', '-n', 'gp-envelope-system')
        entry = json.loads(config.get('data', {}).get(name, '{}'))
        # Upstream flattens each CR attestation policy's Rego into its webhook
        # attestation entry. Compare the selected inner rule as well as the CIP.
        rules = [item['policy']['data'] for auth in expected['authorities'] for item in auth['attestations']
                 if item['name'] == 'results']
        loaded = [item.get('data') for auth in entry.get('authorities', []) for item in auth.get('attestations', [])
                  if item.get('name') == 'results']
        if (entry.get('uid') == live['metadata']['uid'] and entry.get('resourceVersion')
                and len(rules) == 1 and loaded == rules and entry.get('policy', {}).get('data') == expected['policy']['data']):
            return entry['resourceVersion']
        time.sleep(1)
    raise TimeoutError('Policy-controller did not reconcile the selected policy revision')


def restore_policy(matrix, original, comparative):
    current = matrix.get(RESOURCE, original['metadata']['name'])
    if current['metadata']['uid'] != original['metadata']['uid']:
        raise RuntimeError('Refusing to restore a replacement admission policy')
    if current['spec'] != original['spec']:
        if comparative is None or current['spec'] != comparative:
            raise RuntimeError('Refusing to overwrite an unrelated admission policy change')
        switch_selection(matrix, original, comparative, original['spec'])
    wait_reconciled(matrix, original, original['spec'])


def wrong_source_context(matrix, original):
    # Keep the canonical signed bundle, image, trust, and all four selected E
    # unchanged. The coordinator compares only the genuine results source against
    # a different expected commit. This tests the inner results content control.
    before = original['spec']
    after = copy.deepcopy(before)
    auth = [a for a in after['authorities'] if a['name'] == 'trusted']
    entries = [a for a in auth[0]['attestations'] if a['name'] == 'results'] if len(auth) == 1 else []
    image = [entry for entry in matrix.catalog['images'] if entry['image'] == matrix.image]
    if len(entries) != 1 or len(image) != 1 or entries[0]['predicateType'] != image[0]['evidence']['results']['predicateType']:
        raise RuntimeError('Unexpected results requirement or trusted image')
    commit = image[0]['source']['commit']
    alternate = ('1' if commit[0] == '0' else '0') + commit[1:]
    source_rule = 'p.source.commit == ' + json.dumps(commit)
    policy = entries[0]['policy']
    if not re.fullmatch(r'[0-9a-f]{40}', commit) or policy['data'].count(source_rule) != 1:
        raise RuntimeError('Expected the trusted results source commit exactly once')
    policy['data'] = policy['data'].replace(source_rule, 'p.source.commit == ' + json.dumps(alternate))
    try:
        switch_selection(matrix, original, before, after)
        probe(matrix, 'wrong-source-context', 'POLICY_REJECTED', 'same original candidates, only results source expectation changed', 'results')
    finally:
        restore_policy(matrix, original, after)
    probe(matrix, 'source-context-restored', 'ACCEPT', 'original signed candidates and actual results source restored')


def exercise(matrix, stopped_controller=None):
    original = require_spec(matrix, matrix.cip, matrix.cip['spec'])
    before_spec = original['spec']
    old_revision = wait_reconciled(matrix, original, before_spec)
    first = probe(matrix, 'rotation-e1-warm', 'ACCEPT', 'original inventory and reconciled E1, revision ' + old_revision)
    if first != 'ACCEPT':
        return
    after_spec = None
    try:
        prepared = fixture(matrix, 'rotate')
        if (prepared['originalRestored'] or prepared['name'] != original['metadata']['name']
                or prepared['originalSelection'] != before_spec['policy']['data']):
            raise RuntimeError('Reprepared result does not match the live policy')
        after_spec = copy.deepcopy(before_spec)
        after_spec['policy']['data'] = prepared['nextSelection']
        probe(matrix, 'rotation-e1-after-repack', 'POLICY_REJECTED',
              'same controller, same reconciled E1, new-only results manifest ' + prepared['classicManifestDigest'])
        if stopped_controller:
            with stopped_controller(matrix):
                pass
            wait_reconciled(matrix, original, before_spec)
            probe(matrix, 'rotation-e1-fresh-controller', 'POLICY_REJECTED',
                  'first matrix probe after zero ready controller replicas and endpoint restoration; old E1, new-only results')
        new_revision = switch_selection(matrix, original, before_spec, after_spec)
        if new_revision == old_revision:
            raise RuntimeError('Reconciled cache key did not change')
        probe(matrix, 'rotation-e2-first', 'ACCEPT', 'first matrix probe after reconciled E2; revision ' + new_revision)
        probe(matrix, 'rotation-e2-repeat', 'ACCEPT', 'repeated probe against the same E2 revision ' + new_revision)
    finally:
        try:
            restore_policy(matrix, original, after_spec)
        finally:
            restored = fixture(matrix, 'restore')
            if restored.get('originalRestored') is not True:
                raise RuntimeError('Original results manifest was not restored')
        probe(matrix, 'rotation-original-restored', 'ACCEPT', 'original policy UID and spec, original publication manifest, restricted Pod CREATE')
    wrong_source_context(matrix, original)
