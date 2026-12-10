#!/usr/bin/env python3
"""Opt-in, ephemeral local-key selection experiment with official tools.

The three attest predicates are explicitly synthetic. Only sign/v1 uses the
actual image-signing producer. Success does not authorize a delivery or claim
full producer, admission, hosted, or support compatibility. No archive is made.
"""
import argparse
import base64
import copy
import errno
import hashlib
import http.client
import importlib.util
import ipaddress
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
import urllib.error


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
historical = load('historical_selection', HERE / 'admission-selection-feasibility.py')
base = historical.base
lifecycle = load('envelope_lifecycle', ROOT / 'src/evidence-lifecycle.py')
SYNTHETIC_CASES = (
    'four-independent-types', 'identical-duplicates', 'selected-pass-forward', 'selected-pass-reverse',
    'selected-fail-forward', 'selected-fail-reverse', 'selected-fail-only', 'selected-envelope-absent',
    'repacked-new-preparation', 'signature-cannot-be-replaced-by-sbom', 'complementary-partials',
    'missing-sbom', 'missing-provenance', 'missing-results', 'wrong-source', 'wrong-configuration',
    'altered-signature', 'altered-payload', 'wrong-authority',
    'second-image-independent', 'second-image-wrong-selection',
    'registry-unavailable',
)


def synthetic_policy(public_key, expected, digest):
    """Keep the explicit subject guard even in the labelled synthetic fixture."""
    if not re.fullmatch(r'sha256:[a-f0-9]{64}', digest):
        raise ValueError('Expected immutable image digest')
    policy = historical.policy(public_key, expected)
    policy['metadata']['name'] = 'synthetic-envelope-authorization'
    for item in policy['spec']['authorities'][0]['attestations']:
        kind = item['name']
        conditions = [f'input.predicateType == {json.dumps(base.TYPES[kind])}',
                      f'input.subject[_].digest.sha256 == {json.dumps(digest[7:])}']
        if kind != 'signature':
            conditions += [f'input.predicate.probe == {json.dumps(kind)}', 'input.predicate.authorized == true',
                           'input.predicate.source == "synthetic-origin"',
                           'input.predicate.configuration == "synthetic-config"']
        item['policy']['data'] = ('package sigstore\ndefault isCompliant = false\nisCompliant {\n  ' +
                                   '\n  '.join(conditions) + '\n}\n')
    return policy


class CryptoProbe(historical.EnvelopeProbe):
    def command(self, label, args, check=True):
        # The inherited runner captures output in this owned lifecycle only.
        # Creating a container must leave intent before the Docker operation.
        if label == 'registry-create':
            lifecycle.write_new(self.output / 'registry-intent.json', {'name': args[args.index('--name') + 1]})
        self.last_operation, self.last_process_exit = label, None
        result = super().command(label, args, check=False)
        self.last_process_exit = result.returncode
        if check and result.returncode:
            raise RuntimeError('Experiment command failed')
        return result

    def cleanup_registry(self):
        intent_path = self.output / 'registry-intent.json'
        if not intent_path.exists():
            return  # Infrastructure was never attempted.
        intent = lifecycle.regular_json(intent_path)
        if not re.fullmatch(r'gp-envelope-[a-f0-9]{32}', intent.get('name', '')):
            raise ValueError('Invalid registry ownership intent')
        receipt_path = self.output / 'registry-receipt.json'
        receipt = lifecycle.regular_json(receipt_path) if receipt_path.exists() else None
        if receipt and (receipt.get('name') != intent['name'] or
                        not re.fullmatch(r'[a-f0-9]{64}', receipt.get('id', ''))):
            raise ValueError('Invalid registry ownership receipt')
        target = receipt['id'] if receipt else intent['name']
        inspected = self.command('registry-owner', ['docker', 'inspect', target], check=False)
        if historical.absence_confirmed(inspected):
            return
        if not receipt:
            raise ValueError('An unreceipted registry may exist; cleanup is blocked')
        if inspected.returncode:
            raise ValueError('Registry ownership inspection failed')
        objects = json.loads(inspected.stdout)
        if len(objects) != 1 or not historical.owned_registry(objects[0], receipt):
            raise ValueError('Registry ownership does not match creation receipt')
        removed = self.command('registry-remove', ['docker', 'rm', '-f', receipt['id']], check=False)
        absent = self.command('registry-absence', ['docker', 'inspect', receipt['id']], check=False)
        if removed.returncode or not historical.absence_confirmed(absent):
            raise ValueError('Registry retirement did not complete')

    def authenticate(self, private, label, kind, subject):
        return self.command('authenticate-' + label, ['cosign', 'verify-blob-attestation',
            '--key', str(private / 'development.pub'), '--insecure-ignore-tlog',
            '--digest', subject['digest'][7:], '--digestAlg', 'sha256', '--type', base.TYPES[kind],
            '--bundle', str(self.output / (label + '.bundle.json'))])

    def signed_image(self, private, label, subject):
        file = self.output / (label + '.bundle.json')
        self.command('sign-' + label, ['cosign', 'sign', '--yes', '--key', str(private / 'development.key'),
            '--signing-config', str(private / 'signing.json'), '--trusted-root', str(private / 'trust.json'),
            '--allow-insecure-registry', '--upload=false', '--bundle', str(file),
            self.host + '/bundles@' + subject['digest']])
        return json.loads(file.read_text())

    def fixture_image(self, label):
        config = self.blob('bundles', base.encoded({'architecture': 'amd64', 'os': 'linux',
            'rootfs': {'type': 'layers', 'diff_ids': []}, 'config': {'Labels': {'synthetic-fixture': label}}}),
            'application/vnd.oci.image.config.v1+json')
        return self.manifest('bundles', {'schemaVersion': 2, 'mediaType': base.OCI,
                                      'config': config, 'layers': []}, label)

    def fixtures(self, private, label, subject):
        bundles = {'signature': self.signed_image(private, label + '-signature', subject)}
        for kind in ('sbom', 'provenance', 'results'):
            bundles[kind] = self.sign(private, label + '-' + kind, kind,
                                      synthetic_predicate(kind), subject)
        for kind in base.TYPES:
            self.authenticate(private, label + '-' + kind, kind, subject)
        return bundles

    def run(self):
        private = Path(os.environ['GP_RUN_PRIVATE'])
        version = self.command('cosign-version', ['cosign', 'version', '--json'])
        if json.loads(version.stdout)['gitVersion'] != 'v' + self.lock['tools']['cosign']['version']:
            raise ValueError('Cosign differs from tools.lock.json')
        if lifecycle.available_capacity(self.output)['bytes'] < 4 * 1024**3:
            raise ValueError('Insufficient capacity for bounded registry experiment')
        base.save(private / 'zot.json', {'distSpecVersion': '1.1.1',
            'storage': {'rootDirectory': '/var/lib/registry'},
            'http': {'address': '0.0.0.0', 'port': '5000'}, 'log': {'level': 'error'}})
        # A run-owned container, with no volumes or shared cluster resources.
        run_id = lifecycle.regular_json(self.output / 'evidence-lifecycle.json')['runId'].split('-', 1)[1]
        name = 'gp-envelope-' + run_id
        self.cid = self.command('registry-create', ['docker', 'create', '--name', name,
            '--label', 'gp.cel-probe=' + name, '--publish', '127.0.0.1::5000',
            '--cpus', '1', '--memory', '512m', '--pids-limit', '128',
            '--tmpfs', '/var/lib/registry:rw,noexec,nosuid,size=268435456',
            self.lock['images']['zot']['reference'], 'serve', '/etc/zot/config.json']).stdout.decode().strip()
        self.command('registry-config', ['docker', 'cp', str(private / 'zot.json'), self.cid + ':/etc/zot/config.json'])
        self.command('registry-start', ['docker', 'start', self.cid])
        ports = json.loads(self.command('registry-port', ['docker', 'inspect', '--format',
                            '{{json .NetworkSettings.Ports}}', self.cid]).stdout)
        mapping = ports['5000/tcp']
        if len(mapping) != 1 or mapping[0]['HostIp'] != '127.0.0.1' or not mapping[0]['HostPort'].isdigit():
            raise ValueError('Registry is not bound to its isolated local endpoint')
        self.host = '127.0.0.1:' + mapping[0]['HostPort']
        for attempt in range(30):
            try:
                self.request('GET', '/v2/')
                break
            except OSError:
                if attempt == 29:
                    raise
                time.sleep(1)
        for label, args in [('signing-config', ['signing-config', 'create', '--out', str(private / 'signing.json')]),
                            ('trusted-root', ['trusted-root', 'create', '--out', str(private / 'trust.json')]),
                            ('key', ['generate-key-pair', '--output-key-prefix', str(private / 'development')])]:
            self.command(label, ['cosign', *args])
        public = (private / 'development.pub').read_text()
        first, second = self.fixture_image('first'), self.fixture_image('second')
        if first['digest'] == second['digest']:
            raise ValueError('The replacement fixture did not change image digest')
        first_bundles = self.fixtures(private, 'first', first)
        second_bundles = self.fixtures(private, 'second', second)
        self.selection_cases(private, first, first_bundles, public)
        second_raw = {kind: base.encoded(bundle['dsseEnvelope']) for kind, bundle in second_bundles.items()}
        second_binding = historical.binding(second_bundles, second_raw)
        second_policy = self.output / 'second-policy.json'
        base.save(second_policy, synthetic_policy(public, second_binding, second['digest']))
        self.evaluate_envelope('second-image-independent', second, list(second_raw.values()), second_policy, 'ACCEPT')
        # Valid second-image evidence cannot satisfy first-image selected identities.
        wrong = self.output / 'second-wrong-selection.json'
        first_raw = {kind: base.encoded(bundle['dsseEnvelope']) for kind, bundle in first_bundles.items()}
        base.save(wrong, synthetic_policy(public, historical.binding(first_bundles, first_raw), second['digest']))
        self.evaluate_envelope('second-image-wrong-selection', second, list(second_raw.values()), wrong,
                               'CONTENT_SELECTION_REJECT')
        self.registry_unavailable(second, second_policy)

    def registry_unavailable(self, subject, policy):
        # Last case: the same successfully evaluated registry becomes unavailable.
        # No external endpoint is affected; immutable ownership is rechecked.
        receipt = lifecycle.regular_json(self.output / 'registry-receipt.json')
        inspected = self.command('fault-registry-owner', ['docker', 'inspect', receipt['id']])
        objects = json.loads(inspected.stdout)
        if len(objects) != 1 or not historical.owned_registry(objects[0], receipt):
            raise ValueError('Registry fault ownership does not match creation receipt')
        self.command('fault-registry-stop', ['docker', 'stop', '--time', '5', receipt['id']])
        try:
            self.request('GET', '/v2/')
        except urllib.error.URLError as error:
            if not isinstance(error.reason, OSError) or error.reason.errno != errno.ECONNREFUSED:
                raise ValueError('Expected local connection refusal was not observed') from error
        else:
            raise ValueError('Stopped registry remained available')
        result = self.command('registry-unavailable', [self.tester, '--policy', str(policy),
            '--image', self.host + '/bundles@' + subject['digest'], '--log-level', 'debug'], check=False)
        observed, stage, _ = historical.classify_envelope(result.returncode, result.stdout.decode(), result.stderr.decode())
        item = {'name': 'registry-unavailable', 'observed': observed, 'expected': 'INTEGRATION_ERROR',
                'stage': stage, 'exitCode': result.returncode,
                'matchesExpectation': result.returncode != 0 and observed == 'INTEGRATION_ERROR'}
        self.observations.append(item)
        print(json.dumps(item), flush=True)
        if not item['matchesExpectation']:
            raise RuntimeError('Unavailable registry was not classified as an integration error')

    def selection_cases(self, private, subject, bundles, public):
        raw = {kind: base.encoded(bundle['dsseEnvelope']) for kind, bundle in bundles.items()}
        selected = historical.binding(bundles, raw)
        policy = self.output / 'synthetic-policy.json'
        base.save(policy, synthetic_policy(public, selected, subject['digest']))
        failed = self.sign(private, 'results-failed', 'results', synthetic_predicate('results', authorized=False), subject)
        self.authenticate(private, 'results-failed', 'results', subject)
        failed_raw = base.encoded(failed['dsseEnvelope'])
        failed_selected = copy.deepcopy(selected)
        failed_selected['results']['envelopeSha256'] = base.sha(failed_raw)
        failed_policy = self.output / 'synthetic-fail-policy.json'
        base.save(failed_policy, synthetic_policy(public, failed_selected, subject['digest']))
        repacked = json.dumps(bundles['results']['dsseEnvelope'], indent=2).encode() + b'\n'
        rebound = copy.deepcopy(selected)
        rebound['results']['envelopeSha256'] = base.sha(repacked)
        rebound_policy = self.output / 'synthetic-rebound-policy.json'
        base.save(rebound_policy, synthetic_policy(public, rebound, subject['digest']))
        others = [raw[kind] for kind in base.TYPES if kind != 'results']
        pair = [*raw.values(), failed_raw]
        cases = [('four-independent-types', list(raw.values()), policy, 'ACCEPT'),
                 ('identical-duplicates', [*raw.values(), raw['results']], policy, 'ACCEPT'),
                 ('selected-pass-forward', pair, policy, 'ACCEPT'),
                 ('selected-pass-reverse', pair[::-1], policy, 'ACCEPT'),
                 ('selected-fail-forward', pair, failed_policy, 'CONTENT_SELECTION_REJECT'),
                 ('selected-fail-reverse', pair[::-1], failed_policy, 'CONTENT_SELECTION_REJECT'),
                 ('selected-fail-only', [*others, failed_raw], failed_policy, 'CONTENT_REJECT'),
                 ('selected-envelope-absent', [*others, repacked], policy, 'CONTENT_SELECTION_REJECT'),
                 ('repacked-new-preparation', [*others, repacked], rebound_policy, 'ACCEPT'),
                 ('signature-cannot-be-replaced-by-sbom', [raw[k] for k in base.TYPES if k != 'signature'] +
                      [raw['sbom']], policy, 'MISSING_VERIFIED_TYPE')]
        for name, envelopes, path, expected in cases:
            self.evaluate_envelope(name, subject, envelopes, path, expected)
        historical.compare_orders(self.observations)
        # Each half is authentic but neither meets both synthetic content fields.
        partial = self.sign(private, 'results-partial', 'results', synthetic_predicate('different'), subject)
        self.authenticate(private, 'results-partial', 'results', subject)
        self.evaluate_envelope('complementary-partials', subject,
            [*others, failed_raw, base.encoded(partial['dsseEnvelope'])], policy, 'CONTENT_REJECT')
        for kind in ('sbom', 'provenance', 'results'):
            self.evaluate_envelope('missing-' + kind, subject, [raw[k] for k in base.TYPES if k != kind],
                                   policy, 'MISSING_VERIFIED_TYPE')
        for field in ('source', 'configuration'):
            label = 'wrong-' + field
            altered = self.sign(private, label, 'results', synthetic_predicate('results', **{field: 'different'}), subject)
            self.authenticate(private, label, 'results', subject)
            encoded = base.encoded(altered['dsseEnvelope'])
            expectation = copy.deepcopy(selected)
            expectation['results']['envelopeSha256'] = base.sha(encoded)
            altered_policy = self.output / (label + '-policy.json')
            base.save(altered_policy, synthetic_policy(public, expectation, subject['digest']))
            self.evaluate_envelope(label, subject, [*others, encoded], altered_policy, 'CONTENT_REJECT')
        for target in ('signature', 'payload'):
            label = 'altered-' + target
            altered = copy.deepcopy(bundles['results'])
            envelope = altered['dsseEnvelope']
            if target == 'signature':
                signature = bytearray(base64.b64decode(envelope['signatures'][0]['sig']))
                signature[-1] ^= 1
                envelope['signatures'][0]['sig'] = base64.b64encode(signature).decode()
            else:
                payload = historical.statement_bytes(altered)
                changed = payload.replace(b'synthetic-origin', b'different-origin')
                if changed == payload:
                    raise ValueError('Controlled payload alteration did not affect signed bytes')
                envelope['payload'] = base64.b64encode(changed).decode()
            bundle_path = self.output / (label + '.bundle.json')
            base.save(bundle_path, altered)
            verification = self.command('authenticate-' + label, ['cosign', 'verify-blob-attestation',
                '--key', str(private / 'development.pub'), '--insecure-ignore-tlog',
                '--digest', subject['digest'][7:], '--digestAlg', 'sha256', '--type', base.TYPES['results'],
                '--bundle', str(bundle_path)], check=False)
            if verification.returncode == 0 or b'accepted signatures do not match threshold' not in verification.stderr:
                raise ValueError('Controlled signature rejection was not established by official verification')
            encoded = base.encoded(envelope)
            expectation = copy.deepcopy(selected)
            expectation['results']['envelopeSha256'] = base.sha(encoded)
            altered_policy = self.output / (label + '-policy.json')
            base.save(altered_policy, synthetic_policy(public, expectation, subject['digest']))
            self.evaluate_envelope(label, subject, [*others, encoded], altered_policy, 'MISSING_VERIFIED_TYPE')
        self.command('untrusted-key', ['cosign', 'generate-key-pair', '--output-key-prefix', str(private / 'untrusted')])
        untrusted = self.sign(private, 'wrong-authority', 'results', synthetic_predicate('results'), subject,
                              key=private / 'untrusted')
        encoded = base.encoded(untrusted['dsseEnvelope'])
        expectation = copy.deepcopy(selected)
        expectation['results']['envelopeSha256'] = base.sha(encoded)
        untrusted_policy = self.output / 'wrong-authority-policy.json'
        base.save(untrusted_policy, synthetic_policy(public, expectation, subject['digest']))
        self.evaluate_envelope('wrong-authority', subject, [*others, encoded], untrusted_policy, 'MISSING_VERIFIED_TYPE')


def synthetic_predicate(kind, **changes):
    return {'probe': kind, 'authorized': True, 'source': 'synthetic-origin',
            'configuration': 'synthetic-config', **changes}


def evaluate_prepared_catalog(probe, catalog_path, expected_sha256, image):
    """Read an already published image without filtering or publishing candidates.

    The trusted coordinator supplies the catalog hash, keeps its own registry
    alive, and owns its retirement. This function owns only its local snapshots.
    """
    if not re.fullmatch(r'[a-f0-9]{64}', expected_sha256):
        raise ValueError('Expected trusted catalog hash')
    with open(catalog_path, 'rb') as stream:
        contents = stream.read(1024**2 + 1)
    if len(contents) > 1024**2 or hashlib.sha256(contents).hexdigest() != expected_sha256:
        raise ValueError('Catalog differs from trusted preparation')
    snapshot = probe.output / 'prepared-catalog.json'
    with open(snapshot, 'xb') as stream:
        stream.write(contents)
    rendered = probe.command('render-prepared-policy', ['node', str(ROOT / 'src/envelope-policy.mjs'),
                            str(snapshot), expected_sha256, image])
    policy = json.loads(rendered.stdout)
    selected = next(entry for entry in json.loads(contents)['images'] if entry['image'] == image)
    original = probe.output / 'prepared-policy.json'
    base.save(original, policy)
    # A comparative local test policy changes only one expectation, not the
    # authenticated source or its trusted catalog. No success is manufactured.
    other = copy.deepcopy(policy)
    digest = 'sha256:' + selected['evidence']['results']['envelopeSha256']
    replacement = 'sha256:' + ('0' if digest != 'sha256:' + '0' * 64 else '1') * 64
    text = other['spec']['policy']['data']
    if text.count(json.dumps(digest)) != 1:
        raise ValueError('Renderer selection is not unambiguous')
    other['spec']['policy']['data'] = text.replace(json.dumps(digest), json.dumps(replacement))
    comparison = probe.output / 'prepared-comparison-policy.json'
    base.save(comparison, other)
    repository, image_digest = image.rsplit('@', 1)
    host, name = repository.split('/', 1)
    # The prepared catalog is restricted to this local experiment. Its run-owned
    # Zot may be bound to loopback or to the delivery's private Docker bridge.
    address, separator, port = host.rpartition(':')
    if not separator or not port.isdecimal() or not 1 <= int(port) <= 65535:
        raise ValueError('Prepared registry must specify a local IPv4 endpoint and port')
    ip = ipaddress.IPv4Address(address)
    if not any(ip in block for block in (ipaddress.ip_network('10.0.0.0/8'),
               ipaddress.ip_network('172.16.0.0/12'), ipaddress.ip_network('192.168.0.0/16'),
               ipaddress.ip_network('127.0.0.0/8'))):
        raise ValueError('Prepared registry must be a local IPv4 endpoint')
    resource = '/v2/' + name + '/manifests/' + image_digest.replace(':', '-') + '.att'
    def inventory():
        # Connect directly to the catalog's numeric local address. Proxies and
        # redirects must not supply the before/after attestation inventory.
        connection = http.client.HTTPConnection(str(ip), int(port), timeout=30)
        try:
            connection.request('GET', resource, headers={'Accept': base.OCI})
            with connection.getresponse() as response:
                if response.status != 200:
                    raise ValueError('Prepared registry inventory returned HTTP ' + str(response.status))
                data = response.read(1024**2 + 1)
        finally:
            connection.close()
        if len(data) > 1024**2:
            raise ValueError('Prepared registry inventory exceeds the bounded manifest size')
        return data
    before = inventory()
    first_input = None
    for name, file, expected in [('prepared-original', original, 'ACCEPT'),
                                 ('prepared-wrong-selection', comparison, 'CONTENT_SELECTION_REJECT')]:
        result = probe.command(name, [probe.tester, '--policy', str(file), '--image', image,
                                      '--log-level', 'debug'], check=False)
        observed, stage, evaluated = historical.classify_envelope(result.returncode, result.stdout.decode(), result.stderr.decode())
        stable = inventory() == before
        evaluated_ids = ({kind: sorted(item['digest'] for item in evaluated['authorityMatches']['trusted']['attestations'][kind])
                          for kind in base.TYPES} if evaluated else None)
        if first_input is None:
            first_input = evaluated_ids
        same_input = evaluated_ids is not None and evaluated_ids == first_input
        item = {'name': name, 'observed': observed, 'expected': expected, 'stage': stage,
                'matchesExpectation': observed == expected and stable and same_input,
                'inventoryStable': stable, 'sameEvaluatedIdentities': same_input, 'exitCode': result.returncode}
        probe.observations.append(item)
        print(json.dumps(item), flush=True)
        if not item['matchesExpectation']:
            raise RuntimeError('Prepared object evaluation did not satisfy its oracle')


def checked_context():
    receipt = lifecycle.inspect(os.environ['GP_RUN_STATE'])
    if (receipt['mode'] != 'development' or os.environ.get('GP_RUN_ROOT') != receipt['rootDirectory'] or
            os.environ.get('GP_RUN_PRIVATE') != receipt['privateDirectory'] or
            int(os.environ.get('GP_RUN_SUPERVISOR_PID', '0')) != os.getppid()):
        raise ValueError('Expected an active development lifecycle supervisor')
    owner = receipt['owner']
    if os.environ.get('GP_RUN_RECOVERY') != '1' and owner != lifecycle.identity(os.getppid()):
        raise ValueError('Lifecycle ownership does not match parent supervisor')
    return receipt


def native_summary(summary):
    print(json.dumps(summary, separators=(',', ':')), flush=True)
    if os.environ.get('GITHUB_ACTIONS') == 'true':
        # Only bounded constants, outcomes, and numeric statuses enter annotations.
        message = json.dumps(summary, separators=(',', ':')).replace('%', '%25').replace('\r', '%0D').replace('\n', '%0A')
        print('::' + ('notice' if summary['exitStatus'] == 0 else 'error') +
              ' title=Experimental envelope crypto::' + message, flush=True)


def minimal_recovery(output, receipt):
    """After clients stop, retain only the records needed to retire this registry."""
    if lifecycle.inspect(output) != receipt:
        raise ValueError('Lifecycle changed before recovery minimization')
    keep = {'evidence-lifecycle.json', 'registry-intent.json', 'registry-receipt.json',
            'state.json', 'finalization.json', '.resources-retired'}
    for path in output.iterdir():
        if path.name not in keep:
            if path.is_dir() and not path.is_symlink():
                raise ValueError('Unexpected recovery directory')
            path.unlink()
    for path in Path(receipt['privateDirectory']).iterdir():
        if path.is_dir() and not path.is_symlink():
            raise ValueError('Unexpected private recovery directory')
        path.unlink()


def child(tester, recover=False, prepared=None):
    receipt = checked_context()
    output = Path(receipt['stateDirectory'])
    probe = CryptoProbe(output, tester)
    code, cleanup, retention, phase, cause = 1, 0, 0, 'setup', None
    failed_operation, failed_process_exit = None, None
    fixture = 'prepared' if prepared else 'synthetic'
    if recover:
        original = lifecycle.regular_json(output / 'state.json') if (output / 'state.json').exists() else {}
        code = original.get('functionalExitStatus', 1)
        fixture = original.get('fixture', fixture)
        if type(code) is not int or not 0 <= code <= 255:
            raise ValueError('Invalid original functional status')
    def interrupted(signum, _frame):
        raise InterruptedError(signum)
    previous = {sig: signal.signal(sig, interrupted) for sig in (signal.SIGINT, signal.SIGTERM)}
    try:
        if not recover:
            phase = 'crypto-selection'
            if prepared:
                evaluate_prepared_catalog(probe, *prepared)
            else:
                probe.run()
            code = 0
    except InterruptedError as error:
        code, phase, cause = 128 + error.args[0], 'interrupted', 'signal-interruption'
    except Exception:
        code = 1
        cause = 'unexpected-case-outcome' if any(not item['matchesExpectation'] for item in probe.observations) else 'probe-command-or-validation-failed'
        failed_operation = getattr(probe, 'last_operation', None)
        failed_process_exit = getattr(probe, 'last_process_exit', None)
    finally:
        for sig in previous:
            signal.signal(sig, signal.SIG_IGN)
        # Preserve the primary outcome before resource retirement can fail.
        if not (output / 'state.json').exists():
            lifecycle.write_new(output / 'state.json', {'functionalExitStatus': code, 'fixture': fixture})
        try:
            probe.cleanup_registry()
            (output / '.resources-retired').touch(exist_ok=True)
        except Exception:
            cleanup = 1
            cause = cause or 'resource-retirement-incomplete'
        final = {'schema': 'experimental-envelope-finalization/v1', 'exitStatus': code or cleanup,
                 'functionalExitStatus': code, 'cleanupStatus': cleanup, 'retentionStatus': 0,
                 'finishedAt': lifecycle.iso(lifecycle.now())}
        base.save(output / 'finalization.json', final)
        if cleanup:
            try:
                minimal_recovery(output, receipt)
            except Exception:
                retention = 1
                final['retentionStatus'] = 1
                base.save(output / 'finalization.json', final)
        source = 'UNKNOWN'
        try:
            git = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True, timeout=10)
            if git.returncode == 0 and re.fullmatch(r'[a-f0-9]{40}', git.stdout.strip()):
                source = git.stdout.strip()
        except (OSError, subprocess.SubprocessError):
            pass
        observed = {item['name']: item['observed'] for item in probe.observations}
        cases = ('prepared-original', 'prepared-wrong-selection') if fixture == 'prepared' else SYNTHETIC_CASES
        native_summary({'schema': 'experimental-envelope-crypto-summary/v1', 'fixture': fixture,
            'phase': phase, 'cause': cause, 'exitStatus': code or cleanup or retention,
            'operation': failed_operation, 'processExitCode': failed_process_exit,
            'cleanup': 'complete' if not cleanup else 'pending', 'sourceSha': source,
            'cases': [{'name': name, 'outcome': observed.get(name, 'NOT_EXECUTED')} for name in cases],
            'testerSha256': historical.TESTER_SHA256,
            'fullLocalContract': ('VERIFIED_PREPARED_INPUT' if fixture == 'prepared' and code == 0 else 'NOT_EXECUTED'),
            'producerFormats': 'supplied-prepared-originals' if fixture == 'prepared' else 'actual-sign-v1-only',
            'admission': 'NOT_EXECUTED', 'hosted': 'NOT_EXECUTED'})
        for sig, handler in previous.items():
            signal.signal(sig, handler)
    return code or cleanup or retention


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tester', type=Path)
    parser.add_argument('--scratch-parent', type=Path)
    parser.add_argument('--fixture', choices=['synthetic', 'prepared'], default='synthetic')
    parser.add_argument('--catalog', type=Path)
    parser.add_argument('--catalog-sha256')
    parser.add_argument('--image')
    parser.add_argument('--recover', type=Path)
    parser.add_argument('--child', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    prepared = None
    if args.fixture == 'prepared':
        if not all((args.catalog, args.catalog_sha256, args.image)):
            parser.error('Prepared mode requires --catalog, --catalog-sha256 and --image')
        prepared = (args.catalog.resolve(strict=True), args.catalog_sha256, args.image)
    elif any((args.catalog, args.catalog_sha256, args.image)):
        parser.error('Prepared arguments require --fixture prepared')
    if args.child:
        return child(args.tester, recover=os.environ.get('GP_RUN_RECOVERY') == '1', prepared=prepared)
    script = str(Path(__file__).resolve())
    if args.recover:
        command = [sys.executable, str(ROOT / 'src/evidence-lifecycle.py'), 'recover', str(args.recover),
                   '--', sys.executable, script, '--child']
    else:
        if args.tester is None or args.scratch_parent is None:
            parser.error('--tester and --scratch-parent are required for a fresh experiment')
        tester = args.tester.resolve(strict=True)
        if hashlib.sha256(tester.read_bytes()).hexdigest() != historical.TESTER_SHA256:
            raise ValueError('Tester does not match the official pinned release')
        parent = lifecycle.canonical(args.scratch_parent)
        command = [sys.executable, str(ROOT / 'src/evidence-lifecycle.py'), 'supervise', '--parent', str(parent),
                   '--kind', 'lab', '--mode', 'development', '--', sys.executable, script,
                   '--child', '--tester', str(tester)]
        if prepared:
            command += ['--fixture', 'prepared', '--catalog', str(prepared[0]),
                        '--catalog-sha256', prepared[1], '--image', prepared[2]]
    return subprocess.call(command)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError):
        sys.exit('Experimental envelope configuration error; no result established')
