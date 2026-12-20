"""Synthetic remote metadata. No registry or vendor access during unit tests."""
import hashlib
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/dependencies'))
import sources


class TestSources(unittest.TestCase):
    def test_denied_redirect_never_discloses_signed_urls(self):
        url = 'https://ubuntu.com/security/notices.json'
        denied = sources.HTTPError(url, 307, '', {'Location': 'https://example.org/private?token=SECRET'}, None)
        with patch.object(sources, 'build_opener') as opener, self.assertRaisesRegex(ValueError, '^metadata HTTP 307$'):
            opener.return_value.open.side_effect = denied
            sources.get(url)
        self.assertIsNone(sources.NoRedirect().redirect_request(None, None, 307, '', {}, url))

    def test_docker_cli_is_anonymous_and_ephemeral_even_on_a_failed_config_fetch(self):
        import subprocess
        pin = 'node:24.22.1-alpine3.23@sha256:' + 'b'*64
        with patch.object(subprocess, 'run', side_effect=subprocess.CalledProcessError(
                1, [], stderr=b'PRIVATE')) as run, self.assertRaisesRegex(ValueError, '^OCI inspection failed$'):
            sources.manifest(pin)
        args, = run.call_args.args
        self.assertEqual(args[:2], ['docker', '--config'])
        self.assertFalse(Path(args[2]).exists())
        self.assertEqual(args[3:], ['buildx', 'imagetools', 'inspect', '--raw', pin])
        self.assertNotIn('DOCKER_AUTH_CONFIG', run.call_args.kwargs['env'])
        self.assertTrue(run.call_args.kwargs['check'])

    def test_digest_checks_bytes_and_target(self):
        image = {'platform': {'architecture': 'amd64', 'os': 'linux'}, 'digest': 'sha256:' + 'b'*64}
        for indexes, success in (([image], True), ([], False), ([image, image], False),
                                 ([dict(image, platform={'os': 'linux', 'architecture': 'arm64'})], False)):
            raw = json.dumps({'schemaVersion': 2, 'manifests': indexes}).encode()
            pin = 'node:24.22.1-alpine3.23@sha256:' + hashlib.sha256(raw).hexdigest()
            with patch.object(sources, '_inspect', side_effect=[raw, ('linux amd64 '+image['digest']).encode()]):
                if success:
                    self.assertEqual(sources.manifest(pin), image['digest'])
                else:
                    with self.assertRaises(ValueError):
                        sources.manifest(pin)
            with patch.object(sources, '_inspect', return_value=raw + b' '):
                with self.assertRaisesRegex(ValueError, 'digest'):
                    sources.manifest(pin)

    def test_single_platform_pins_require_verified_config_and_identical_manifest(self):
        descriptor = {'digest': 'sha256:' + '1'*64}
        raw = json.dumps(dict(schemaVersion=2, layers=[], config=descriptor)).encode()
        digest = 'sha256:' + hashlib.sha256(raw).hexdigest()
        pin = 'node:24.22.1-alpine3.23@' + digest
        with patch.object(sources, '_inspect', side_effect=[raw, ('linux amd64 '+digest).encode()]) as inspect:
            self.assertEqual(sources.manifest(pin), digest)
            self.assertEqual(inspect.call_args.args[0], pin)
            self.assertIn('.Image.Architecture', inspect.call_args.args[-1])
        for bad in ('linux arm64 '+digest, 'windows amd64 '+digest, 'linux amd64 sha256:'+'c'*64, ''):
            with patch.object(sources, '_inspect', side_effect=[raw, bad.encode()]), self.assertRaises(ValueError):
                sources.manifest(pin)
        with patch.object(sources, '_inspect', side_effect=[raw, ValueError('config digest mismatch')]):
            with self.assertRaisesRegex(ValueError, 'config digest'):
                sources.manifest(pin)

    def test_reject_unexpected_image_before_network(self):
        with patch.object(sources, '_inspect') as inspect:
            for image in ('node:latest', 'other.example/node:24@sha256:'+'1'*64, 'node:latest@sha256:'+'1'*64):
                with self.assertRaises(ValueError):
                    sources.manifest(image)
            inspect.assert_not_called()

    def test_vendor_data_and_withdrawal_are_independent(self):
        data = {'distroversion': 'v3.23', 'reponame': 'main', 'packages': [
            {'pkg': {'name': 'busybox', 'secfixes': {'1.37.0-r34': ['CVE-2025-60876', 'CVE-2026-38755']}}}]}
        pkg = dict(version='1.37.0-r34', packages=['busybox','busybox-binsh','ssl_client'])
        with patch.object(sources, 'get', return_value=json.dumps(data).encode()):
            notices = sources.advisories('apk', ['busybox'])
        self.assertEqual(len(notices['busybox', pkg['version']]), 2)
        current = dict(pkg, ecosystem='apk', version='1.37.0-r33')
        for available, expected in [(False, 'withdrawn'), (True, 'security')]:
            update = sources.assess('busybox', current, dict(pkg, available=available), notices)
            self.assertEqual(update['classification'], expected)
            self.assertEqual(len(update['advisories']), 2)
        self.assertEqual(sources.assess('busybox', current, dict(pkg, available=True), {})['classification'],
                         'functional')
        for bad in (dict(pkg, available=None),dict(pkg, packages=['busybox'], available=True)):
            with self.assertRaises(ValueError):
                sources.assess('busybox', current, bad, notices)

    def test_bad_security_data_cannot_turn_a_fix_into_a_functional_update(self):
        release = '1.37.0-r34'
        pkg = dict(name='busybox', secfixes={release: ['CVE-2026-12345']})
        for rows in ([dict(pkg, secfixes={release: 'CVE-2026-12345'})],
                     [pkg, dict(pkg, secfixes={release: []})]):
            data = dict(distroversion='v3.23', reponame='main', packages=[dict(pkg=row) for row in rows])
            with patch.object(sources, 'get', return_value=json.dumps(data).encode()), self.assertRaises(ValueError):
                sources.advisories('apk', ['busybox'])
        current = dict(version='1.37.0-r33', packages=['busybox'], ecosystem='apk')
        observed = dict(version=release, available=True, packages=['busybox'])
        self.assertEqual(sources.assess('busybox', current, observed, {('busybox', release): []})[
            'classification'], 'unclassified')

    def test_noble_notice_must_match_source_and_version(self):
        item = {'name': 'shadow', 'is_source': True, 'version': '1:4.13+dfsg1-4ubuntu3.4'}
        data = {'notices': [{'id':'USN-9867-1','release_packages':{'noble':[item]}},
                            {'id':'USN-8888-1','release_packages':{'jammy':[item]}}]}
        with patch.object(sources, 'get', return_value=json.dumps(data).encode()):
            notices = sources.advisories('deb', ['shadow'])
        self.assertEqual([x['id'] for x in notices['shadow',item['version']]], ['USN-9867-1'])
        self.assertNotIn(('shadow', '1:4.13+dfsg1-4ubuntu3.3'), notices)

    def test_alpine_history_includes_zero_and_legacy_openssl_letters(self):
        old = dict(ecosystem='apk', packages=['libcrypto3'], version='3.5.8-r0')
        cve = dict(id='CVE-2026-12345', url='https://security.alpinelinux.org/vuln/CVE-2026-12345')
        feed = {('openssl', v): [cve] for v in ('0', '1.1.1l-r0', '3.5.9-r1')}
        observed = dict(old, version='3.5.10-r0', available=True)
        result = sources.assess('openssl', old, observed, feed)
        self.assertEqual(result['advisories'], [dict(cve, fixedVersion='3.5.9-r1')])
        for bad in ['bad', '3.5.9foo-r0', '3.5.9-rx']:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                sources.assess('openssl', old, observed, {('openssl', bad): [cve]})

    def test_incomplete_ubuntu_source_identity_cannot_hide_a_later_notice(self):
        for value in ('true', None, 1):
            pkg = dict(name='shadow', is_source=value, version='1:4.13+dfsg1-4ubuntu3.5')
            data = dict(notices=[dict(id='USN-9999-1', release_packages={'noble': [pkg]})])
            with patch.object(sources, 'get', return_value=json.dumps(data).encode()), self.assertRaises(ValueError):
                sources.advisories('deb', ['shadow'])

    def test_intermediate_apk_fixes_survive_a_later_revision_and_withdrawal(self):
        old = dict(ecosystem='apk', packages=['busybox'], version='1.37.0-r9')
        candidate = dict(packages=old['packages'], version='1.37.0-r12', available=True)

        def cve(n):
            key = f'CVE-2026-{n:04d}'
            return dict(id=key, url='https://security.alpinelinux.org/vuln/' + key)
        feed = {('busybox', '1.37.0-r9'): [cve(9)], ('busybox', '1.37.0-r10'): [cve(10), cve(10)],
                ('busybox', '1.37.0-r11'): [cve(11)], ('busybox', '1.37.0-r13'): [cve(13)],
                ('openssl', '1.37.0-r11'): [cve(14)]}
        for available, expected in ((True, 'security'), (False, 'withdrawn')):
            result = sources.assess('busybox', old, dict(candidate, available=available), feed)
            self.assertEqual(result['classification'], expected)
            self.assertEqual(result['advisories'], [dict(cve(n), fixedVersion=f'1.37.0-r{n}') for n in (10, 11)])
            self.assertEqual(result['pendingAdvisories'], [dict(cve(13), fixedVersion='1.37.0-r13')])
            self.assertEqual(result, sources.assess('busybox', old, dict(candidate, available=available),
                                                    dict(reversed(list(feed.items())))))

    def test_noble_security_window_uses_debian_order_and_excludes_later_notices(self):
        old = dict(ecosystem='deb', packages=['passwd'], version='1:4.13+dfsg1-4ubuntu3.9')
        new = dict(packages=old['packages'], version='1:4.13+dfsg1-4ubuntu3.11', available=True,
                   snapshot='20261220T120000Z')
        def notice(n):
            return dict(id=f'USN-{n}-1', url=f'https://ubuntu.com/security/notices/USN-{n}-1')
        feed = {('shadow', version): [notice(i)] for i, version in enumerate([
            '9.99', old['version'], '1:4.13+dfsg1-4ubuntu3.10', '1:4.13+dfsg1-4ubuntu3.11~rc1',
            new['version'], '1:4.13+dfsg1-4ubuntu3.12'], 1)}
        found = sources.assess('shadow', old, new, feed)
        self.assertEqual([x['id'] for x in found['advisories']], [notice(n)['id'] for n in (3, 4, 5)])
        self.assertEqual([x['id'] for x in found['pendingAdvisories']], [notice(6)['id']])
        for bad in ['bad version', '--help', '1:bad:']:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                sources.assess('shadow', old, new, {('shadow', bad): [notice(5)]})

    def test_security_notice_ahead_of_unchanged_snapshot_is_pending(self):
        current = dict(ecosystem='deb', packages=['passwd'], version='1:4.13+dfsg1-4ubuntu3.4',
                       snapshot='20261217T100000Z', hashes={'passwd': 'c'*64})
        fixed = '1:4.13+dfsg1-4ubuntu3.5'
        usn = dict(id='USN-9999-1', url='https://ubuntu.com/security/notices/USN-9999-1')
        result = sources.assess('shadow', current, dict(current, available=True), {('shadow', fixed): [usn]})
        self.assertEqual(result['classification'], 'pending')
        self.assertEqual(result['advisories'], [])
        self.assertEqual(result['pendingAdvisories'], [dict(usn, fixedVersion=fixed)])

    def test_unknown_sources_do_not_mean_no_advisories(self):
        for kind in ('apk', 'deb'):
            with patch.object(sources, 'get', return_value=b'{"packages":[],"notices":[]}'):
                with self.assertRaises(ValueError):
                    sources.advisories(kind, ['busybox'])

    def test_noble_notice_pagination_respects_twenty_record_limit(self):
        def page(url):
            self.assertIn('release=noble&limit=20&offset=', url)
            offset = int(url.split('offset=')[1])
            data = [dict(id=f'USN-{i}-1', release_packages={'noble': [
                dict(name='apt', version=str(i), is_source=True)]}) for i in range(offset, offset+20)]
            return json.dumps(dict(notices=data)).encode()
        with patch.object(sources, 'get', side_effect=page) as get:
            results = sources.advisories('deb', ['apt'])
        self.assertIn(('apt', '99'), results)
        self.assertEqual(len(results), 100)
        self.assertEqual(get.call_count, 5)


if __name__ == '__main__':
    unittest.main()
