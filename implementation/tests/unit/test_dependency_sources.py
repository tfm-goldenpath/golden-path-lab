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
        blob = 'https://registry-1.docker.io/v2/library/maven/blobs/sha256:' + 'b'*64
        denied = sources.HTTPError(blob, 307, '', {
            'Location': 'https://example.docker.com/private?token=SECRET'}, None)
        with patch.object(sources, 'build_opener') as opener, self.assertRaisesRegex(
                ValueError, r'^registry unexpected redirect HTTP 307 example\.docker\.com$'):
            opener.return_value.open.side_effect = denied
            sources.get(blob)

    def test_only_docker_blob_redirects_to_known_https_origins_without_bearer(self):
        cdn = 'docker-images-prod.6aa30f8b08e16409b46e0173d6de2f56.r2.cloudflarestorage.com'
        registry = 'https://registry-1.docker.io/v2/library/node/'
        blob = sources.Request(registry + 'blobs/sha256:' + 'b'*64)
        blob.add_unredirected_header('Authorization', 'Bearer test')
        handler = sources.SecureRedirect()
        for host in (cdn, 'production.cloudfront.docker.com', 'production.cloudflare.docker.com'):
            target = 'https://' + host + '/blob'
            redirected = handler.redirect_request(blob, None, 307, '', {}, target)
            self.assertEqual(redirected.full_url, target)
            self.assertFalse(redirected.has_header('Authorization'))
            for other in (registry + 'manifests/tag', 'https://ubuntu.com/security/notices.json', target):
                self.assertIsNone(handler.redirect_request(sources.Request(other), None, 307, '', {}, target))
            for value in ('http://' + host, 'https://' + host + '.example', 'https://user@' + host,
                          'https://' + host + ':8080'):
                self.assertIsNone(handler.redirect_request(blob, None, 307, '', {}, value))

    def test_digest_checks_bytes_and_target(self):
        image = {'platform': {'architecture': 'amd64', 'os': 'linux'}, 'digest': 'sha256:' + 'b'*64}
        for indexes, success in (([image], True), ([], False), ([image, image], False),
                                 ([dict(image, platform={'os': 'linux', 'architecture': 'arm64'})], False)):
            raw = json.dumps({'schemaVersion': 2, 'manifests': indexes}).encode()
            pin = 'node:24.22.1-alpine3.23@sha256:' + hashlib.sha256(raw).hexdigest()
            with patch.object(sources, 'get', side_effect=[b'{"token":"test"}', raw]):
                if success:
                    self.assertEqual(sources.manifest(pin), image['digest'])
                else:
                    with self.assertRaises(ValueError):
                        sources.manifest(pin)
            with patch.object(sources, 'get', side_effect=[b'{"token":"test"}', raw + b' ']):
                with self.assertRaisesRegex(ValueError, 'digest'):
                    sources.manifest(pin)

    def test_single_platform_pins_check_the_config_bytes_and_architecture(self):
        for arch in ('amd64', 'arm64'):
            config = json.dumps(dict(architecture=arch, os='linux')).encode()
            descriptor = {'digest': 'sha256:' + hashlib.sha256(config).hexdigest()}
            raw = json.dumps(dict(schemaVersion=2, layers=[], config=descriptor)).encode()
            digest = 'sha256:' + hashlib.sha256(raw).hexdigest()
            pin = 'node:24.22.1-alpine3.23@' + digest
            with patch.object(sources, 'get', side_effect=[b'{"token":"test"}', raw, config]):
                if arch == 'amd64':
                    self.assertEqual(sources.manifest(pin), digest)
                else:
                    with self.assertRaisesRegex(ValueError, 'AMD64'):
                        sources.manifest(pin)
            with patch.object(sources, 'get', side_effect=[b'{"token":"test"}', raw, config + b' ']):
                with self.assertRaisesRegex(ValueError, 'config digest'):
                    sources.manifest(pin)

    def test_reject_unexpected_image_before_network(self):
        with patch.object(sources, 'get') as get:
            for image in ('node:latest', 'other.example/node:24@sha256:'+'1'*64, 'node:latest@sha256:'+'1'*64):
                with self.assertRaises(ValueError):
                    sources.manifest(image)
            get.assert_not_called()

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
