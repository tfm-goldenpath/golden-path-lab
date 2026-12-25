"""Synthetic signed-index responses. These tests do not contact a registry."""
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts' / 'dependencies'))
import packages


NODE = 'node:24.22.1-alpine3.23@sha256:' + 'a' * 64
JRE = 'eclipse-temurin:25.0.5_8-jre-noble@sha256:' + 'b' * 64
BUSYBOX = ['busybox', 'busybox-binsh', 'ssl_client']
SHADOW = ['login', 'passwd']
OLD = '1:4.13+dfsg1-4ubuntu3.4'
NEW = '1:4.13+dfsg1-4ubuntu3.5'
DATE = '20261217T100000Z'
LATER = '20261218T100000Z'
HASH = '3' * 64


def inventory():
    return dict(images=dict(node=NODE, runtime=JRE), families={
        'busybox': dict(ecosystem='apk', version='1.37.0-r33', packages=BUSYBOX),
        'shadow': dict(ecosystem='deb', version=OLD, packages=SHADOW, snapshot=DATE,
                       hashes={name: HASH for name in SHADOW})})


def apk_rows(rev='1.37.0-r34'):
    return [dict(name=name, origin='busybox', version=rev,
                 arch='noarch' if name == 'busybox-binsh' else 'x86_64',
                 **{'download-url': 'https://dl-cdn.alpinelinux.org/alpine/v3.23/main/'
                                    f'x86_64/{name}-{rev}.apk'}) for name in BUSYBOX]


def deb_rows(version=OLD, digest=HASH):
    return ''.join(f'Package: {name}\nSource: shadow\nArchitecture: amd64\n'
                   f'Version: {version}\nSHA256: {digest}\n\n' for name in SHADOW)


class Packages(unittest.TestCase):
    def test_only_upgrade_cannot_silently_skip_missing_base_packages(self):
        guard = """[ "$(dpkg-query -W -f='${Status}' "$name")" = 'install ok installed' ] || exit 84"""
        self.assertIn(guard, packages._APT)
        self.assertLess(packages._APT.index(guard), packages._APT.index('--only-upgrade install'))
        self.assertEqual(packages._failure(84, ''), 'missing-base-package')
        # Exercise the actual shell guard, independently of package repositories.
        for status, expected in [('install ok installed', 0), ('deinstall ok config-files', 84), ('', 84)]:
            script = 'dpkg-query() { echo "$fixture"; }\n' + guard
            result = subprocess.run(['bash', '-ec', script], env={'fixture': status, 'name': 'passwd'})
            self.assertEqual(result.returncode, expected)

    def test_signed_native_binsh_and_portable_binsh_only(self):
        for arch in ['x86_64', 'noarch', 'aarch64']:
            rows = apk_rows()
            rows[1]['arch'] = arch
            with self.subTest(arch=arch), patch.object(packages, '_run', side_effect=[json.dumps(rows), '']):
                if arch == 'aarch64':
                    with self.assertRaisesRegex(ValueError, 'architecture'):
                        packages.discover(inventory(), 'apk')
                else:
                    self.assertIn('busybox', packages.discover(inventory(), 'apk'))

    def test_signed_metadata_accepts_dotted_library_names_and_all_architecture_data(self):
        inv = inventory()
        apt = ['apt', 'libapt-pkg6.0t64']
        glibc = ['libc6', 'libc-bin', 'locales']
        inv['families'] = {source: dict(ecosystem='deb', version='1.0', packages=members,
                                        snapshot=DATE, hashes={name: HASH for name in members})
                           for source, members in [('apt', apt), ('glibc', glibc)]}

        def metadata(source, members):
            return ''.join(f'Package: {name}\nSource: {source}\nVersion: 1.0\nSHA256: {HASH}\n'
                           f'Architecture: {"all" if name == "locales" else "amd64"}\n\n' for name in members)
        with patch.object(packages, '_run', side_effect=[metadata('apt', apt), metadata('glibc', glibc)]):
            result = packages.discover(inv, 'deb')
        self.assertEqual(list(result), ['apt', 'glibc'])
        self.assertTrue(all(v['available'] for v in result.values()))

    def test_glibc_pins_bind_each_member_to_its_index_record(self):
        # Exercise the metadata comparison, not APT authentication or the .deb bytes.
        inv = inventory()
        names = ['libc-bin', 'libc6', 'locales']
        hashes = {name: str(i) * 64 for i, name in enumerate(names, 1)}
        version = '2.39-0ubuntu8.14'
        inv['families'] = {'glibc': dict(ecosystem='deb', version=version, packages=names,
                                         snapshot=DATE, hashes=hashes)}
        rows = [f'Package: {name}\nSource: glibc\nVersion: {version}\nSHA256: {hashes[name]}\n'
                f'Architecture: {"all" if name == "locales" else "amd64"}\n\n' for name in names]
        with patch.object(packages, '_run', return_value=''.join(rows)):
            self.assertTrue(packages.discover(inv, 'deb')['glibc']['available'])
        binary, library, data = rows
        for reason, metadata, error in [
            ('partial', binary + library, 'deb: incomplete source family'),
            ('mixed', binary + library + data.replace(version, '2.39-0ubuntu8.13'), 'deb: incomplete source family'),
            ('missing version', binary + library.replace(f'Version: {version}\n', '') + data, 'invalid package metadata'),
            ('stale', binary + library.replace(hashes['libc6'], 'a' * 64) + data, 'deb: checksum mismatch'),
            ('swapped', binary.replace(hashes['libc-bin'], hashes['libc6']) +
             library.replace(hashes['libc6'], hashes['libc-bin']) + data, 'deb: checksum mismatch'),
            ('wrong arch', binary + library + data.replace('all', 'amd64'), 'deb: architecture'),
            ('missing arch', binary.replace('Architecture: amd64\n', '') + library + data, 'invalid package metadata'),
        ]:
            with self.subTest(reason=reason), patch.object(packages, '_run', return_value=metadata):
                with self.assertRaisesRegex(ValueError, error):
                    packages.discover(inv, 'deb')

    def test_retirement_requires_fresh_signed_evidence_and_resolvable_replacement(self):
        with patch.object(packages, '_run', side_effect=[json.dumps(apk_rows()), '']) as run:
            result = packages.discover(inventory(), 'apk')['busybox']
        self.assertFalse(result['available'])
        self.assertEqual(result['version'], '1.37.0-r34')
        self.assertEqual(result['packages'], BUSYBOX)
        query, solver = [' '.join(map(str, call.args)) for call in run.call_args_list]
        self.assertIn('--from repositories', query)
        self.assertIn('--simulate', solver)
        self.assertIn('ssl_client=1.37.0-r34', solver)
        for command in (query, solver):
            self.assertIn(NODE, command)
            self.assertIn('--no-cache', command)
            self.assertNotIn('--allow-untrusted', command)

    def test_apk_rejects_mixed_origins_unexpected_architecture_and_incomplete_groups(self):
        rows = apk_rows()
        for change in (dict(origin='wrong'), dict(arch='aarch64'), dict(version='1.37.0-r32'),
                       {'download-url': 'https://example.invalid/anything.apk'}):
            with self.subTest(change=change), patch.object(packages, '_run', return_value=json.dumps(
                    [dict(rows[0], **change), *rows[1:]])), self.assertRaises(ValueError):
                packages.discover(inventory(), 'apk')
        for bad in (rows[1:], rows + [rows[0]], [], [{}]):
            with self.subTest(rows=bad), patch.object(packages, '_run', return_value=json.dumps(bad)), \
                    self.assertRaises(ValueError):
                packages.discover(inventory(), 'apk')

    def test_available_old_pin_and_newer_candidate_are_both_solved(self):
        indexes = apk_rows('1.37.0-r33') + apk_rows()
        with patch.object(packages, '_run', side_effect=[json.dumps(indexes), '', '']) as run:
            result = packages.discover(inventory(), 'apk')['busybox']
        self.assertTrue(result['available'])
        self.assertEqual(result['version'], '1.37.0-r34')
        self.assertEqual(run.call_count, 3)
        self.assertIn('busybox=1.37.0-r33', run.call_args_list[1].args)
        self.assertIn('busybox=1.37.0-r34', run.call_args_list[2].args)

    def test_fresh_snapshot_cannot_change_bytes_at_the_same_version(self):
        with patch.object(packages, '_run', side_effect=[deb_rows(), deb_rows(digest='b'*64)]), \
                self.assertRaisesRegex(ValueError, 'checksum mismatch'):
            packages.discover(inventory(), 'deb', snapshot=LATER)

    def test_present_pins_use_dated_ubuntu_hashes_then_new_signed_snapshot(self):
        with patch.object(packages, '_run', side_effect=[deb_rows(), deb_rows(NEW, '4'*64)]) as run:
            result = packages.discover(inventory(), 'deb', snapshot=LATER)['shadow']
        self.assertTrue(result['available'])
        self.assertEqual(result['snapshot'], LATER)
        self.assertEqual(result['hashes'], {name: '4'*64 for name in SHADOW})
        self.assertEqual(result['version'], NEW)
        for call, date in zip(run.call_args_list, [DATE, LATER], strict=True):
            cmd = ' '.join(map(str, call.args))
            for expected in [date, JRE, 'noble-security', 'signed-by=', '--error-on=any',
                             'https://snapshot.ubuntu.com/ubuntu/']:
                self.assertIn(expected, cmd)
            self.assertNotIn('--allow-unauthenticated', cmd)

    @patch.object(packages.time, 'sleep')
    def test_only_transient_apt_errors_get_a_single_fresh_container(self, delay):
        error = packages._Transient('package check: transport')
        with patch.object(packages, '_run', side_effect=[error, deb_rows()]) as run:
            packages.discover(inventory(), 'deb')
        self.assertEqual(run.call_count, 2)
        delay.assert_called_once_with(3)
        self.assertIn('Acquire::Retries "0"', run.call_args.args[1])
        for fault, count in [(ValueError('package check: index-integrity'), 1), (error, 2)]:
            with patch.object(packages, '_run', side_effect=fault) as run, \
                    self.assertRaisesRegex(ValueError, str(fault)):
                packages.discover(inventory(), 'deb')
            self.assertEqual(run.call_count, count)

    def test_unavailable_version_and_invalid_metadata_are_distinct(self):
        with patch.object(packages, '_run', return_value=deb_rows(NEW)):
            self.assertFalse(packages.discover(inventory(), 'deb')['shadow']['available'])
        for bad in (deb_rows(digest='0'*64), deb_rows().replace('amd64', 'arm64'),
                    deb_rows().replace('shadow', 'other'), deb_rows().replace('login', 'passwd'),
                    deb_rows().replace(OLD, NEW, 1), deb_rows() + deb_rows()):
            with self.subTest(bad=bad[:40]), patch.object(packages, '_run', return_value=bad), \
                    self.assertRaises(ValueError):
                packages.discover(inventory(), 'deb')

    def test_reject_unpinned_images_and_untrusted_arguments_before_launch(self):
        for image in ('node:latest', '--privileged@sha256:'+'1'*64, 'evil.example/'+NODE):
            inv = inventory()
            inv['images']['node'] = image
            with patch.object(subprocess, 'run') as command, self.assertRaises(ValueError):
                packages.discover(inv, 'apk')
            command.assert_not_called()
        for date in ('20261231', '20261301T000000Z', '20261231T000000Z; echo secret'):
            with patch.object(subprocess, 'run') as command, self.assertRaises(ValueError):
                packages.discover(inventory(), 'deb', snapshot=date)
            command.assert_not_called()

    def test_bounded_errors_never_claim_retirement_for_network_or_trust_faults(self):
        for msg, error in [('WARNING: fetching main: UNTRUSTED signature', 'integrity'),
                           ('HTTP 503\nrepository is not signed', 'transport'),
                           ('503 Service Unavailable', 'transport'),
                           ('Error: unable to select packages', 'dependency-conflict'),
                           ('Certificate verification failed', 'repository')]:
            def fake(command, **kwargs):
                if 'run' in command:
                    return subprocess.CompletedProcess(command, 4, '', msg + '\n::notice::PRIVATE')
                return subprocess.CompletedProcess(command, 0, '', '')
            with self.subTest(msg=msg), patch.object(subprocess, 'run', side_effect=fake), \
                    self.assertRaisesRegex(ValueError, error) as caught:
                packages.discover(inventory(), 'apk')
            self.assertNotIn('PRIVATE', str(caught.exception))
            self.assertIs(type(caught.exception), ValueError)

    def test_partial_indexes_and_cleanup_failure_override_exit_zero(self):
        success = subprocess.CompletedProcess([], 0, json.dumps(apk_rows()), '')
        partial = subprocess.CompletedProcess([], 0, json.dumps(apk_rows()), 'WARNING: fetching main: bad signature')
        empty = subprocess.CompletedProcess([], 0, '', '')
        with patch.object(subprocess, 'run', side_effect=[partial, empty]), self.assertRaisesRegex(ValueError, 'integrity'):
            packages.discover(inventory(), 'apk')
        with patch.object(subprocess, 'run', side_effect=[success, OSError()]), self.assertRaisesRegex(ValueError, 'cleanup'):
            packages.discover(inventory(), 'apk')

    def test_timeout_removes_only_the_owned_container_and_checks_retirement(self):
        cid = 'a' * 64
        responses = [subprocess.TimeoutExpired('docker', 5), subprocess.CompletedProcess([], 0, cid, ''),
                     subprocess.CompletedProcess([], 0, cid, ''), subprocess.CompletedProcess([], 0, '', '')]
        with patch.object(subprocess, 'run', side_effect=responses) as run, self.assertRaisesRegex(ValueError, 'timeout'):
            packages.discover(inventory(), 'apk')
        launch, listing, remove, verify = [call.args[0] for call in run.call_args_list]
        for arg in ('--rm', '--read-only', '--cap-drop=ALL', 'linux/amd64', '--security-opt=no-new-privileges'):
            self.assertIn(arg, launch)
        self.assertNotIn('--privileged', launch)
        self.assertIn('label=' + launch[launch.index('--label')+1], listing)
        self.assertEqual(remove, ['docker', 'rm', '--force', cid])
        self.assertEqual(listing, verify)


if __name__ == '__main__':
    unittest.main()
