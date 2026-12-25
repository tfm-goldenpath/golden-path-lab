"""Validate complete successful experimental runs. Failures are rendered separately."""
from datetime import datetime
from pathlib import Path
import re
import json

REVISION = r'[0-9a-f]{40}'
DIGEST = r'sha256:[0-9a-f]{64}'
RUN_ID = r'delivery-[0-9a-f]{32}'

# Only the explicitly upgraded Alpine packages in the two Node build contexts.
NODE_APK = {'busybox': '1.37.0-r34', 'busybox-binsh': '1.37.0-r34', 'ssl_client': '1.37.0-r34',
            'libcrypto3': '3.5.10-r0', 'libssl3': '3.5.10-r0'}

JAVA_DEB = {'apt': '2.8.4ubuntu0.1', 'libapt-pkg6.0t64': '2.8.4ubuntu0.1',
            'libc-bin': '2.39-0ubuntu8.14', 'libc6': '2.39-0ubuntu8.14', 'locales': '2.39-0ubuntu8.14',
            'login': '1:4.13+dfsg1-4ubuntu3.4', 'passwd': '1:4.13+dfsg1-4ubuntu3.4'}
JAVA_RUNTIME = dict(installedDeb=JAVA_DEB, uid=10001, memoryLimit='192Mi', maxHeap='64m', advisories={'CVE-2026-150246':'ABSENT'},
                    javaVersion=json.loads((Path(__file__).resolve().parents[3] / 'src/java-toolchain.json').read_bytes())['java'])

TYPES = {'signature':'https://sigstore.dev/cosign/sign/v1', 'sbom':'https://cyclonedx.org/bom',
         'provenance':'https://slsa.dev/provenance/v1', 'results':'https://tfm-goldenpath.dev/attestations/verification-results/v1'}

DELIVERY_STEPS = ['source', 'environment', 'unitTests', 'workflowPolicy', 'versions', 'environmentCreate',
                  'buildSource', 'build', 'storageAfterBuild', 'namespaces', 'manifest', 'manifestPolicy',
                  'vulnerabilityPolicy', 'sourceRecheck', 'evidence', 'authorization', 'admission',
                  'deploy', 'rollout', 'deployedDigest', 'http']

ACCEPT = 'ACCEPT'
REJECT = 'POLICY_REJECTED'
ERROR = 'INTEGRATION_ERROR'
PENDING = 'NOT_EXECUTED'
EVIDENCE_CASES = ('duplicate', 'reverse', 'omit-signature', 'omit-sbom', 'omit-provenance', 'omit-results',
                  'original-inventory-restored')
AUTH_CASES = ('corrupt-results', 'foreign-results', 'unselected-fail', 'unselected-fail-first', 'verified-originals-restored')
# Distinct oracles that cannot be inferred from the delivery's selected originals.
UNEXERCISED = {'F13-pre-issuance': 'The separate f13 profile tests CI before issuance. Admission needs a complete four-E catalog.',
               'L01-second-image': 'The fixed profile has one digest. See the separate pair profile for two Node revisions.',
               'selected-fail-with-unselected-pass': 'A failing real delivery stops before issuing results. The synthetic oracle is recorded separately.',
               'hosted-wrong-issuer': 'This delivery uses its own local development key.',
               'interrupted-delivery': 'Cancelling one admission client does not interrupt the entire delivery supervisor.',
               'incomplete-cleanup': 'Requires separate retirement-failure injection.'}


# The producer also takes the required case names and fixture modes from here.
# Control attribution is part of an expectation, including for induced failures.
WEBHOOK = 'policy.sigstore.dev'
RECOVERED = (ACCEPT, 'restricted-actor/admission')
BASE = {
    'deployment-create': (ACCEPT, 'delivery/deploy'),
    'rollout': (ACCEPT, 'delivery/rollout'),
    'generated-pods': (ACCEPT, 'deployment-replicaset-pod-ownership'),
    'deployed-digest': (ACCEPT, 'delivery/deployedDigest'),
    'http': (ACCEPT, 'delivery/http'),
    'pod-create': (ACCEPT, 'server-dry-run'),
    'authorized-deployment-update': (ACCEPT, 'server-dry-run'),
    'actor-cannot-change-policy': (REJECT, 'RBAC'),
    'actor-cannot-change-expectations': (REJECT, 'RBAC'),
    'actor-cannot-change-namespace': (REJECT, 'RBAC'),
    'actor-outside-namespace': (REJECT, 'RBAC'),
    'workload-cannot-change-policy': (REJECT, 'RBAC'),
    'workload-cannot-change-expectations': (REJECT, 'RBAC'),
}
JAVA = {
    'java-runtime-rejected': (REJECT, 'gp-envelope-pods'),
    'java-runtime-restored': RECOVERED,
}
FIXED = {
    'mutable-reference': (REJECT, 'gp-envelope-pods'),
    'unprepared-digest': (REJECT, 'gp-envelope-pods'),
    'restricted-container': (REJECT, 'gp-envelope-pods'),
    'host-path': (REJECT, 'gp-envelope-pods'),
    'ephemeral-rbac': (REJECT, 'RBAC'),
    'ephemeral-runtime': (REJECT, 'gp-envelope-pods-ephemeralcontainers'),
    'rejected-update': (REJECT, 'gp-envelope-deployments'),
    'live-update-intact': (ACCEPT, 'persisted-uid-generation-and-spec'),
    'concurrent-authorized': (ACCEPT, 'two-concurrent-server-dry-runs'),
    'repeated-authorized': (ACCEPT, 'repeated-server-dry-run'),
    'duplicate': (ACCEPT, WEBHOOK),
    'reverse': (ACCEPT, WEBHOOK),
    'omit-signature': (REJECT, WEBHOOK),
    'omit-sbom': (REJECT, WEBHOOK),
    'omit-provenance': (REJECT, WEBHOOK),
    'omit-results': (REJECT, WEBHOOK),
    'original-inventory-restored': (ACCEPT, 'restored-classic-manifest'),
    'corrupt-results': (REJECT, WEBHOOK),
    'foreign-results': (REJECT, WEBHOOK),
    'unselected-fail': (ACCEPT, WEBHOOK),
    'unselected-fail-first': (ACCEPT, WEBHOOK),
    'verified-originals-restored': (ACCEPT, 'restored-classic-manifest'),
    'rotation-e1-warm': (ACCEPT, WEBHOOK),
    'rotation-e1-after-repack': (REJECT, WEBHOOK),
    'rotation-e1-fresh-controller': (REJECT, WEBHOOK),
    'rotation-e2-first': (ACCEPT, WEBHOOK),
    'rotation-e2-repeat': (ACCEPT, WEBHOOK),
    'rotation-original-restored': (ACCEPT, WEBHOOK),
    'wrong-source-context': (REJECT, WEBHOOK),
    'source-context-restored': (ACCEPT, WEBHOOK),
    'controller-outage': ('OBSERVATION_ONLY', 'apiserver/draining-controller'),
    'controller-all-pods-stopped': (ERROR, 'apiserver/webhook-endpoints'),
    'controller-restored': RECOVERED,
    'controller-configuration-restored': (ACCEPT, 'trusted-preparation/registry-and-controller'),
    'controller-runtime-rejected': (REJECT, 'gp-envelope-pods'),
    'registry-webhook-ready': (ACCEPT, 'sigstore/CIP-schema'),
    'registry-unavailable': (ERROR, 'sigstore/owned-registry-transport'),
    'registry-restored': RECOVERED,
    'deadline-webhook-ready': (ACCEPT, 'sigstore/CIP-schema'),
    'deadline-expired': (ERROR, 'apiserver/webhook-deadline'),
    'admission-client-interrupted': (ERROR, 'apiserver/interrupted-pod-create'),
    'interrupted-state-intact': (ACCEPT, 'persisted-uid-generation-and-spec'),
    'timeout-restored': RECOVERED,
    'invalid-policy': (REJECT, 'sigstore/CIP-schema'),
    'expected-hash-missing': ('CONFIGURATION_ERROR', 'renderer/results-identity'),
}


def expectations(profile):
    if profile not in ('node', 'java', 'fixed'):
        raise ValueError('Unexpected admission profile')
    return BASE | {'node': {}, 'java': JAVA, 'fixed': FIXED}[profile]


def require(record, label, **fields):
    # JSON false is not an exit code, and 1 is not a matched boolean.
    if not isinstance(record, dict):
        raise ValueError('Missing ' + label)
    for name, value in fields.items():
        if name not in record or type(record[name]) is not type(value) or record[name] != value:
            raise ValueError('Invalid ' + label + ' ' + name)


def token(pattern, value, label):
    if not isinstance(value, str) or not re.fullmatch(pattern, value):
        raise ValueError('Invalid ' + label)
    return value


def validate_lifecycle(receipt, *, operation='run', status=0, interrupted=False):
    require(receipt, 'lifecycle', schema='evidence-lifecycle-summary/v1', mode='development',
            operation=operation, exitStatus=status, functionalExitStatus=status,
            cleanupStatus=int(interrupted), retentionStatus=int(interrupted), retained=interrupted)
    try:
        finished = receipt['finishedAt']
        if not isinstance(finished, str) or not finished.endswith('Z'):
            raise ValueError
        datetime.fromisoformat(finished[:-1] + '+00:00')
    except (KeyError, ValueError):
        raise ValueError('Invalid lifecycle finishedAt') from None
    if not interrupted and ('recoveryDirectory' in receipt or 'error' in receipt):
        raise ValueError('Unexpected lifecycle recovery or error')
    return token(RUN_ID, receipt.get('runId'), 'lifecycle runId')


def validate_delivery(checks, revision, run_id):
    require(checks, 'development checks', status='PASS', stopped=[], completed=DELIVERY_STEPS,
            engine=token(REVISION, revision, 'engine revision'), runId=token(RUN_ID, run_id, 'runId'))
    token(REVISION, checks.get('source'), 'delivery source')
    token(r'[0-9a-f]{64}', checks.get('config'), 'delivery configuration')
    return token(DIGEST, checks.get('imageDigest'), 'image digest')


def validate_interruption(details):
    # Historical elapsedMs included scraping and cannot prove client duration.
    raw = details['admission-client-interrupted']
    detail = re.fullmatch(
        r'clientExit=124 calls=1 clientElapsedMs=([0-9]+) webhookMs=([0-9]+) '
        r'observationElapsedMs=([0-9]+) deadlineSeconds=([0-9]+) '
        r'accepted=0 rejectionSeries=([0-9]+) changed=none', raw if isinstance(raw, str) else '')
    if not detail:
        raise ValueError('Missing interruption counter observations')
    client, webhook, observation, deadline, series = map(int, detail.groups())
    if not (2000 <= webhook <= observation and 4000 <= client <= observation < deadline * 1000
            and deadline <= 30 and series >= 2):
        raise ValueError('Inconsistent interruption counter observations')
    server = details['deadline-expired']
    positive = re.fullmatch(
        r'phase=registry-paused operation=Pod-CREATE-dry-run exit=1 elapsedMs=([0-9]+) '
        rf'deadlineSeconds={deadline} webhookMs=([0-9]+) countedCallError=True cause=context deadline exceeded',
        server if isinstance(server, str) else '')
    if not positive or not deadline * 1000 - 300 <= int(positive[2]) <= int(positive[1]) <= deadline * 1000 + 6000:
        raise ValueError('Missing interruption counter positive control')


def validate_matrix(profile, rows, summary, revision, run_id, digest):
    required = expectations(profile)
    pending = UNEXERCISED if profile == 'fixed' else {}
    identity = dict(profile=profile, runId=token(RUN_ID, run_id, 'runId'),
                    digest=token(DIGEST, digest, 'image digest'))
    require(summary, 'matrix summary', schema='experimental-envelope-admission-summary/v1', **identity,
            candidate=token(REVISION, revision, 'engine revision'), notExecuted=pending,
            integrationStatus='PARTIAL' if pending else 'OBSERVED')
    if profile in ('fixed', 'node'):
        require(summary, 'matrix summary', installedApk=NODE_APK)
        token('[a-f0-9]{64}', summary.get('nodeDatabaseSha256'), 'Trivy database')
    if profile == 'java':
        require(summary, 'matrix summary', javaRuntime=JAVA_RUNTIME)
    observed = {}
    if not isinstance(rows, list):
        raise ValueError('Missing admission cases')
    for row in rows:
        require(row, 'admission case', schema='experimental-envelope-admission-case/v1',
                **identity, revision=revision)
        name = row.get('case')
        if not isinstance(name, str) or name not in required:
            raise ValueError('Unexpected admission case')
        if name in observed:
            raise ValueError('Duplicate admission case ' + name)
        expected, control = required[name]
        if expected == 'OBSERVATION_ONLY':
            # Draining is informational. A separate probe after all Pods have
            # stopped must still show the attributed endpoint failure.
            require(row, name, expected=expected, matched=None)
            if (row.get('observed'), row.get('control')) not in (
                    (ACCEPT, control), (ERROR, control), (ERROR, 'unattributed')):
                raise ValueError('Invalid ' + name + ' observation')
        else:
            require(row, name, expected=expected, observed=expected, matched=True, control=control)
        observed[name] = row['observed']
    for name in required:
        if name not in observed:
            raise ValueError('Missing admission case ' + name)
    if profile == 'fixed':
        validate_interruption({row['case']: row.get('detail') for row in rows})
    require(summary, 'matrix summary', observed=observed)


def validate_retirement(drill, revision, original, recovered):
    # Recovery cannot rewrite the original functional outcome.
    run_id = validate_lifecycle(original, status=143, interrupted=True)
    if validate_lifecycle(recovered, operation='recovery', status=143) != run_id:
        raise ValueError('Recovery belongs to a different run')
    require(drill, 'retirement drill', schema='experimental-envelope-retirement/v1',
            status='OBSERVED', revision=token(REVISION, revision, 'engine revision'), runId=run_id,
            functionalExitStatus=143, firstCleanupStatus=1, firstRetentionStatus=1,
            recoveredCleanupStatus=0, recoveredRetentionStatus=0, retained=False, containersRetired=3)
    if type(drill.get('volumesRetired')) is not int or drill['volumesRetired'] < 0:
        raise ValueError('Invalid retired volume count')
    return run_id


PAIR = {'l01-initial-rollout': (ACCEPT, 'restricted-actor-and-deployed-digest'),
        'l01-update': (ACCEPT, 'deployment-generation-replicaset-pods-digest'),
        'l01-http-both': (ACCEPT, 'consumer-commit-and-response')}
for stage in ('initial', 'replacement'):
    PAIR.update({
        f'l01-{stage}-i3-update': (REJECT, 'gp-envelope-deployments'),
        f'l01-{stage}-i3-pod-dry-run': (REJECT, 'gp-envelope-pods'),
        f'l01-{stage}-intact': (ACCEPT, 'live-revision-after-update-and-pod'),
    })

F13 = {
    'f13-ci': dict(observed='MISSING_RESULTS', control='ci-verification-gate', beforeResultsExit=0,
                   authorizedExit=42, inventoryComplete=True, stableInventory=True, resultsPresent=False,
                   classic='MANIFEST_UNKNOWN'),
    'f13-admission': dict(observed=PENDING, control='trusted-preparation', requestSent=False,
                          preparation='CONFIGURATION_ERROR', reason='DELIVERY_STAGE_NOT_ESTABLISHED'),
    'f13-recovery': dict(observed=ACCEPT, control='restricted-actor/admission', authorizedExit=0,
                         create='PASS', rollout='PASS', http='PASS', partialCatalog='INVALID_CATALOG_IMAGE',
                         preissuanceAdmission='NO_GO'),
}


def required_cases(profile):
    if profile == 'pair':
        return PAIR
    if profile == 'f13':
        return F13
    return {} if profile in ('retirement', 'kyverno') else expectations(profile)


def validate_cases(rows, required):
    indexed = {}
    for row in rows:
        case = row.get('case')
        if not isinstance(case, str) or case not in required:
            raise ValueError('Unexpected observation')
        if case in indexed:
            raise ValueError('Duplicate observation ' + case)
        indexed[case] = row
    for case in required:
        if case not in indexed:
            raise ValueError('Missing observation ' + case)
    return indexed


def validate_pair(pair, rows, revision, run_id, digest):
    identity = dict(profile='pair', revision=revision, runId=run_id)
    require(pair, 'prepared pair', initial=digest, **identity)
    second = token(DIGEST, pair.get('replacement'), 'replacement digest')
    if digest == second or 'sha256:' + '3'*64 in (digest, second):
        raise ValueError('Expected distinct I1, I2 and unprepared I3')
    for case, row in validate_cases(rows, PAIR).items():
        expected, control = PAIR[case]
        require(row, case, **identity, digest=digest if case.startswith('l01-initial-') else second,
                expected=expected, observed=expected, matched=True, control=control)
        if case.endswith('-intact'):
            require(row, case, detail='checkpoints=update,pod-dry-run')


def validate_f13(rows, revision, run_id, digest):
    for case, row in validate_cases(rows, F13).items():
        validate_f13_case(case, row, revision, run_id, digest)


def validate_f13_case(case, row, revision, run_id, digest):
    require(row, case, profile='node', revision=revision, digest=digest, runId=run_id, **F13[case])
    if case == 'f13-admission':
        return
    if case == 'f13-ci':
        if row.get('discovery') not in ('referrers-api', 'referrers-tag'):
            raise ValueError('Invalid F13 discovery')
        expected = [v for k, v in TYPES.items() if k != 'results']
    else:
        require(row, case, deployedDigest=digest)
        expected = list(TYPES.values())
    predicates = row.get('authenticatedPredicates')
    if (not isinstance(predicates, list) or not all(isinstance(s, str) for s in predicates)
            or sorted(predicates) != sorted(expected)):
        raise ValueError('Invalid authenticated predicates in ' + case)


LIFECYCLE = 'evidence-lifecycle-summary/v1'
CASE = 'experimental-envelope-admission-case/v1'
SUMMARY = 'experimental-envelope-admission-summary/v1'
PREPARED = 'experimental-envelope-pair/v1'
BEFORE = 'experimental-envelope-f13/v1'
DRILL = 'experimental-envelope-retirement/v1'
PROFILE = 'experimental-envelope-profile/v1'
LIFECYCLE_FIELDS = ('runId', 'exitStatus', 'functionalExitStatus', 'cleanupStatus', 'retentionStatus', 'retained')


def unique_fields(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError('Duplicate JSON member')
    return result


class Observations:
    """Bounded, in-memory input to both validators. Never stop draining the producer on bad data."""
    def __init__(self, profile):
        self.profile = profile
        self.records = {}
        self.problem = None
        self.count = 0

    def add(self, line):
        checks = line.startswith('Development checks ')
        if not checks and not re.match(r'^\s*\{.*"schema"\s*:\s*"(experimental-envelope-|evidence-lifecycle-summary)', line):
            return
        self.count += 1
        if self.count > 128 or len(line) > 65536:
            self.problem = 'Observation budget exceeded'
            return
        try:
            row = json.loads(line.removeprefix('Development checks '), object_pairs_hook=unique_fields)
            if not isinstance(row, dict):
                raise ValueError
            key = 'checks' if checks else row['schema']
            if key != 'experimental-envelope-recovery-attempt/v1':
                self.records.setdefault(key, []).append(row)
        except (KeyError, ValueError, RecursionError, TypeError):
            self.problem = 'Malformed or truncated observation'

    def one(self, key):
        rows = self.records.get(key, [])
        if len(rows) != 1:
            raise ValueError('Expected exactly one ' + key)
        return rows[0]

    def missing(self):
        seen = [row.get('case') for row in self.records.get(BEFORE if self.profile == 'f13' else CASE, [])]
        return [case for case in required_cases(self.profile) if case not in seen]

    def validate(self, revision, *, supervisor=False):
        if self.problem:
            raise ValueError(self.problem)
        profile = self.profile
        allowed = {LIFECYCLE, 'checks'}
        if profile == 'retirement':
            if set(self.records) != {LIFECYCLE, DRILL} or len(self.records[LIFECYCLE]) != 2:
                raise ValueError('Expected interrupted and recovered M1 receipts')
            return validate_retirement(self.one(DRILL), revision, *self.records[LIFECYCLE])
        receipt = self.one(LIFECYCLE)
        run_id = validate_lifecycle(receipt)
        checks = self.one('checks')
        digest = validate_delivery(checks, revision, run_id)
        fixed = profile in ('fixed', 'kyverno')
        consumer = 'java' if profile == 'java' else 'node'
        require(checks, 'delivery profile', consumer='fixed' if fixed else consumer + '-http-consumer/v1',
                backend='kyverno' if profile == 'kyverno' else 'experimental-envelope')
        if fixed:
            require(checks, 'fixed source', source=revision)
        if profile == 'f13':
            allowed.add(BEFORE)
            validate_f13(self.records.get(BEFORE, []), revision, run_id, digest)
        elif profile == 'pair':
            allowed.update((CASE, PREPARED))
            validate_pair(self.one(PREPARED), self.records.get(CASE, []), revision, run_id, digest)
        elif profile != 'kyverno':
            allowed.update((CASE, SUMMARY))
            validate_matrix(profile, self.records.get(CASE, []), self.one(SUMMARY), revision, run_id, digest)
        if supervisor and profile != 'kyverno':
            allowed.add(PROFILE)
            report = self.one(PROFILE)
            require(report, 'supervisor', profile=profile, fixture=profile, engineSha=revision, exitStatus=0,
                    producerExit=0, matrixStarted=True, matrixComplete=True)
            if 'integrity' in report or 'integrityReason' in report or 'admissionMatrix' in report or report.get('missingObservations'):
                raise ValueError('Contradictory supervisor outcome')
            require(report.get('lifecycle'), 'supervisor lifecycle', **{k:receipt[k] for k in LIFECYCLE_FIELDS})
        if self.records.keys() - allowed:
            raise ValueError('Unexpected records for ' + profile)
        return run_id
