"""Synthetic remote metadata. No registry or vendor access during unit tests."""
import hashlib
from http.client import HTTPException
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/dependencies'))
import sources
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_dependency_fixtures import response
sys.path.pop(0)


def noble_page(total, offset=0):
    return dict(total_results=total, offset=offset, limit=20, notices=[
        dict(id=f'USN-{i}-1', release_packages={'noble': [
            dict(name='apt', version=f'2.8.4ubuntu0.{i}', is_source=True)]})
        for i in range(total-offset, max(0, total-offset-20), -1)])


def feed(kind, families, *pages):
    revisit = kind == 'deb' and len(pages) > 1
    reads = [*pages, pages[0]] if revisit else pages
    with patch.object(sources, 'get', side_effect=[json.dumps(p).encode() for p in reads]) as get:
        results = sources.advisories(kind, families)
    if kind == 'deb':
        expected = [f'https://ubuntu.com/security/notices.json?release=noble&limit=20&offset={i*19}&order=newest'
                    for i in range(len(pages))]
        if revisit:
            expected.append('https://ubuntu.com/security/notices.json?release=noble&limit=20&offset=0')
        if [call.args[0] for call in get.call_args_list] != expected:
            raise AssertionError('unexpected pagination')
    return results


class TestSources(unittest.TestCase):
    def test_bounded_metadata_reads_require_complete_framing(self):
        limit = 16 * 1024**2
        for label, reply, expected in (
                ('length', response(b'[]', 'Content-Length: 2'), b'[]'),
                ('padded', response(b'[]', 'Content-Length: 002 '), b'[]'),
                ('close', response(b'[]'), b'[]'),
                ('chunked', response(b'2\r\n[]\r\n0\r\n\r\n', 'Transfer-Encoding: chunked'), b'[]'),
                ('short', response(b'[]', 'Content-Length: 192'), None),
                ('unfinished', response(b'2\r\n[]\r\n', 'Transfer-Encoding: chunked'), None),
                ('partial', response(b'[]', status=206), None),
                ('compressed', response(b'[]', 'Content-Encoding: gzip'), None),
                ('ambiguous coding', response(b'[]', 'Content-Encoding: identity', 'Content-Encoding: identity'), None),
                ('range', response(b'[]', 'Content-Range: bytes 0-1/192'), None),
                ('duplicate', response(b'[]', 'Content-Length: 2', 'Content-Length: 192'), None),
                ('combined', response(b'[]', 'Content-Length: 2, 192'), None),
                ('negative', response(b'[]', 'Content-Length: -1'), None),
                ('signed', response(b'[]', 'Content-Length: +2'), None),
                ('empty', response(b'[]', 'Content-Length:'), None),
                ('malformed', response(b'[]', 'Content-Length : 192'), None),
                ('unsupported', response(b'[]', 'Transfer-Encoding: gzip'), None),
                ('repeated', response(b'2\r\n[]\r\n0\r\n\r\n', 'Transfer-Encoding: chunked',
                                      'Transfer-Encoding: chunked'), None),
                ('huge', response(b'[]', 'Content-Length: ' + '9' * 5000), None),
                ('ambiguous', response(b'2\r\n[]\r\n0\r\n\r\n', 'Transfer-Encoding: chunked',
                                       'Content-Length: 2'), None)):
            with self.subTest(case=label), patch.object(sources, 'build_opener') as opener:
                opener.return_value.open.return_value = reply
                if expected is None:
                    with self.assertRaisesRegex(ValueError, '^metadata transport error$'):
                        sources.get('https://example.invalid/?token=PRIVATE')
                else:
                    self.assertEqual(sources.get('https://example.invalid/'), expected)
                self.assertTrue(reply.closed)

        for size in (limit, limit + 1):
            body = b'x' * size
            reply = response(body)
            with self.subTest(size=size), patch.object(sources, 'build_opener') as opener, \
                    patch.object(reply, 'read', wraps=reply.read) as read:
                opener.return_value.open.return_value = reply
                if size == limit:
                    self.assertEqual(sources.get('https://example.invalid/'), body)
                else:
                    with self.assertRaisesRegex(ValueError, '^metadata too large$'):
                        sources.get('https://example.invalid/')
                read.assert_called_once_with(limit + 1)

    def test_transport_errors_and_http_statuses_do_not_expose_private_fields(self):
        url = 'https://example.invalid/?token=PRIVATE'
        for error, reason in ((HTTPException('PRIVATE'), 'metadata transport error'),
                              (sources.HTTPError(url, 403, 'PRIVATE', {}, None), 'metadata HTTP 403'),
                              (sources.HTTPError(url, 429, 'PRIVATE', {}, None), 'metadata HTTP 429'),
                              (sources.HTTPError(url, 503, 'PRIVATE', {}, None), 'metadata HTTP 503')):
            with self.subTest(reason=reason), patch.object(sources, 'build_opener') as opener, \
                    self.assertRaisesRegex(ValueError, f'^{reason}$'):
                opener.return_value.open.side_effect = error
                sources.get(url)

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
        data = noble_page(2)
        data['notices'][0].update(id='USN-9867-1', release_packages={'noble': [item]})
        data['notices'][1]['release_packages']['jammy'] = [item]
        data['notices'][1]['release_packages']['noble'].append(dict(item, is_source=False))
        notices = feed('deb', ['shadow'], data)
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
            data = noble_page(1)
            data['notices'][0]['release_packages']['noble'] = [pkg]
            with self.assertRaises(ValueError):
                feed('deb', ['shadow'], data)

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

    def test_noble_recovers_an_applicable_notice_at_position_101(self):
        from urllib.parse import parse_qs, urlsplit

        def vendor(url, **kwargs):
            offset = int(parse_qs(urlsplit(url).query)['offset'][0])
            page = noble_page(101, offset)
            for notice in page['notices']:
                if notice['id'] == 'USN-1-1':
                    notice['release_packages']['noble'] = [
                        dict(name='glibc', is_source=True, version='2.39-0ubuntu8.14')]
            return json.dumps(page).encode()

        with patch.object(sources, 'get', side_effect=vendor):
            matches = sources.advisories('deb', ['glibc'])
        self.assertIn(('glibc', '2.39-0ubuntu8.14'), matches)
        self.assertEqual([row['id'] for row in matches['glibc', '2.39-0ubuntu8.14']], ['USN-1-1'])

    def test_noble_coverage_checks_the_entire_total_with_overlapping_pages(self):
        for total in (1, 20, 21, 33, 39, 40, 99, 100, 101, 210):
            with self.subTest(total=total):
                pages = [noble_page(total, offset) for offset in range(0, max(total - 1, 1), 19)]
                notices = feed('deb', ['apt'], *pages)
                self.assertEqual([row['id'] for group in notices.values() for row in group],
                                 [f'USN-{i}-1' for i in range(total, 0, -1)])

    def test_noble_pages_cannot_skip_a_notice_without_duplicates(self):
        first, shifted = noble_page(101), noble_page(100, 19)
        self.assertEqual(first['notices'][-1]['id'], 'USN-82-1')
        self.assertEqual(shifted['notices'][0]['id'], 'USN-81-1')
        with self.assertRaisesRegex(ValueError, 'pagination'):
            feed('deb', ['apt'], first, shifted)

    def test_constant_total_cannot_hide_a_changed_boundary_duplicate_or_changed_head(self):
        first = noble_page(22)
        for reason in ('id', 'fix', 'duplicate', 'head'):
            second, check = noble_page(22, 19), noble_page(22)
            if reason == 'id':
                second['notices'][0]['id'] = 'USN-499-1'
            elif reason == 'fix':
                second['notices'][0]['release_packages']['noble'][0]['version'] = '2.8.4ubuntu0.98'
            elif reason == 'duplicate':
                second['notices'][1] = first['notices'][0]
            else:
                check['notices'][0]['id'] = 'USN-498-1'
            reads = [json.dumps(p).encode() for p in (first, second, check)]
            with self.subTest(reason=reason), patch.object(sources, 'get', side_effect=reads):
                with self.assertRaisesRegex(ValueError, 'boundary|duplicate|changed'):
                    sources.advisories('deb', ['apt'])

    def test_unverified_history_is_not_an_empty_security_result(self):
        with self.assertRaisesRegex(ValueError, 'pagination'):
            feed('deb', ['apt'], noble_page(0))
        with self.assertRaisesRegex(ValueError, 'origin coverage'):
            feed('deb', ['apt', 'glibc'], noble_page(2))
        for change in (dict(is_source=False), dict(name='unrelated'), dict(package_type='python')):
            page = noble_page(1)
            pkg = page['notices'][0]['release_packages']['noble'][0]
            page['notices'][0]['release_packages']['jammy'] = [pkg.copy()]
            pkg.update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                feed('deb', ['apt'], page)
        page = noble_page(1)
        page['notices'][0]['release_packages']['noble'].append(dict(name='apt', version='3', is_source=True))
        with self.assertRaisesRegex(ValueError, 'ambiguous'):
            feed('deb', ['apt'], page)

    def test_noble_limits_fail_before_returning_a_partial_result(self):
        first, second = noble_page(21), noble_page(21, 19)
        with patch.object(sources, 'NOBLE_MAX_PAGES', 2):
            self.assertEqual(len(feed('deb', ['apt'], noble_page(39), noble_page(39, 19))), 39)
        with patch.object(sources, 'NOBLE_MAX_PAGES', 1), self.assertRaisesRegex(ValueError, 'page limit'):
            feed('deb', ['apt'], first)
        with patch.object(sources, 'NOBLE_MAX_FIXES', 20), self.assertRaisesRegex(ValueError, 'fix limit'):
            feed('deb', ['apt'], first, second)
        data = json.dumps(first).encode()
        with patch.object(sources, 'NOBLE_MAX_BYTES', len(data)), self.assertRaisesRegex(ValueError, 'byte limit'):
            feed('deb', ['apt'], first)
        with patch.object(sources, 'NOBLE_MAX_BYTES', len(data) + 1), patch.object(sources, 'build_opener') as opener:
            opener.return_value.open.side_effect = [response(data), response(json.dumps(second).encode())]
            with self.assertRaisesRegex(ValueError, 'too large'):
                sources.advisories('deb', ['apt'])
        with patch.object(sources.time, 'monotonic', side_effect=[0, sources.NOBLE_SECONDS]):
            with self.assertRaisesRegex(ValueError, 'time limit'):
                feed('deb', ['apt'], noble_page(1))

    def test_history_deadline_interrupts_a_stalled_read_and_restores_the_handler(self):
        import signal
        previous = signal.getsignal(signal.SIGALRM)
        with patch.object(sources, 'get', side_effect=lambda *a, **k: signal.raise_signal(signal.SIGALRM)):
            with self.assertRaisesRegex(ValueError, 'time limit'):
                sources.advisories('deb', ['apt'])
        self.assertEqual(signal.getsignal(signal.SIGALRM), previous)
        self.assertEqual(signal.getitimer(signal.ITIMER_REAL), (0, 0))

    def test_history_bounds_address_space_without_raising_a_tighter_limit(self):
        import resource

        before = resource.getrlimit(resource.RLIMIT_AS)
        def exhausted(*args, **kwargs):
            soft, hard = resource.getrlimit(resource.RLIMIT_AS)
            self.assertTrue(0 < soft <= 512 * 1024**2)
            self.assertEqual(hard, before[1])
            raise MemoryError

        with patch.object(sources, 'get', side_effect=exhausted):
            with self.assertRaisesRegex(ValueError, 'memory limit'):
                sources.advisories('deb', ['apt'])
        self.assertEqual(resource.getrlimit(resource.RLIMIT_AS), before)
        with patch.object(resource, 'getrlimit', return_value=(128 * 1024**2, resource.RLIM_INFINITY)), \
                patch.object(resource, 'setrlimit') as adjust:
            feed('deb', ['apt'], noble_page(1))
            adjust.assert_not_called()

    def test_ambiguous_json_or_unrecognized_applicable_notice_is_incomplete(self):
        valid = json.dumps(noble_page(1)).encode()
        for raw in (valid.replace(b'"is_source": true', b'"is_source": false, "is_source": true'),
                    b'{"notices":', b'[]', valid.decode().encode('utf-16'),
                    *(b'{"unused":' + n + b',' + valid[1:] for n in (b'NaN', b'Infinity', b'-Infinity'))):
            with patch.object(sources, 'get', return_value=raw), self.assertRaises(ValueError):
                sources.advisories('deb', ['apt'])
        page = noble_page(2)
        for prefix in ('LSN', 'SSN'):
            page['notices'][0]['id'] = prefix + '-1234-1'
            pkg = page['notices'][0]['release_packages']['noble'][0]
            pkg['name'] = 'linux'
            self.assertEqual(len(feed('deb', ['apt'], page)), 1)
            pkg['name'] = 'apt'
            with self.assertRaises(ValueError):
                feed('deb', ['apt'], page)

    def test_noble_rejects_bad_counts_offsets_types_and_missing_fields(self):
        page = noble_page(1)
        for key in page:
            with self.subTest(missing=key), self.assertRaises(ValueError):
                feed('deb', ['apt'], {k: v for k, v in page.items() if k != key})
        for fields in (dict(offset=1), dict(offset=False), dict(limit=19), dict(limit=20.0),
                       dict(total_results=-1), dict(total_results=True), dict(total_results='1'),
                       dict(total_results=1.0), dict(total_results=101), dict(total_results=0),
                       dict(notices=[]), dict(notices={}), dict(notices=None)):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                feed('deb', ['apt'], dict(page, **fields))

    def test_noble_rejects_incomplete_or_repeated_later_pages(self):
        for fields in (dict(offset=0), dict(limit=1), dict(notices=[]),
                       dict(notices=noble_page(22, 19)['notices'][:1]),
                       dict(notices=noble_page(22)['notices'][:3])):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                feed('deb', ['apt'], noble_page(22), dict(noble_page(22, 19), **fields))

    def test_malformed_noble_notice_is_not_skipped(self):
        valid = noble_page(1)['notices'][0]
        bad = [None, {}, dict(valid, id='invalid'), dict(valid, id=1), dict(valid, release_packages={})]
        bad.extend(dict(valid, release_packages={'noble': items}) for items in (
            None, {}, [], [None], [{}], [dict(name='', is_source=True, version='1')],
            [dict(name='apt ', is_source=True, version='1')], [dict(name='apt', is_source=True)],
            [dict(name='apt', is_source=True, version=None)],
            [dict(name='apt', is_source=True, version='bad version')],
            [dict(name='apt', is_source=True, version='1' * 128 + ':1')]))
        for row in bad:
            page = noble_page(2)
            page['notices'][-1] = row
            with self.subTest(row=row), self.assertRaises(ValueError):
                feed('deb', ['apt'], page)

    def test_broken_package_identity_cannot_hide_a_fix(self):
        for bad in ('a pt', 'a\npt', 'apt\x00', 'a\u200bpt'):
            page = noble_page(1)
            page['notices'][0]['release_packages']['noble'][0]['name'] = bad
            with self.subTest(name=bad), self.assertRaises(ValueError):
                feed('deb', ['apt'], page)
            rows = [dict(pkg=dict(name=name, secfixes={})) for name in ('busybox', bad)]
            with self.subTest(alpine=bad), self.assertRaises(ValueError):
                feed('apk', ['busybox'], dict(distroversion='v3.23', reponame='main', packages=rows))

    def test_alpine_coverage_requires_exactly_the_requested_known_origins(self):
        old = dict(ecosystem='apk', packages=['busybox'], version='1.37.0-r30')
        new = dict(old, version='1.37.0-r34', available=True)
        fixes = {f'1.37.0-r{i}': [f'CVE-2026-10{i}'] for i in range(31, 34)}
        busy = dict(pkg=dict(name='busybox', secfixes=fixes))
        ssl = dict(pkg=dict(name='openssl', secfixes={'0': [], '1.1.1l-r0': []}))
        both = ['openssl', 'busybox']
        data = dict(distroversion='v3.23', reponame='main', packages=[busy, ssl])
        result = sources.assess('busybox', old, new, feed('apk', both, data))
        self.assertEqual((result['classification'], len(result['advisories'])), ('security', 3))
        for row in (busy, ssl):
            only = dict(data, packages=[row])
            self.assertTrue(feed('apk', [row['pkg']['name']], only))
            for invalid in (only, dict(data, packages=[busy, ssl, row])):
                with self.subTest(row=row), self.assertRaises(ValueError):
                    feed('apk', both, invalid)
        busy['pkg']['secfixes'] = {}
        self.assertEqual(sources.assess('busybox', old, new, feed('apk', both, data))['classification'],
                         'functional')
        busy['pkg']['secfixes'] = {'1.37.0-r32': ['vendor issue only']}
        self.assertEqual(sources.assess('busybox', old, new, feed('apk', both, data))['classification'],
                         'unclassified')
        with self.assertRaises(ValueError):
            feed('apk', ['future-origin'], data)

    def test_invalid_alpine_package_shape_and_fixes_fail_closed(self):
        for pkg in (None, {}, dict(name=[]), dict(name='busybox'), dict(name='busybox', secfixes=[]),
                    dict(name='busybox', secfixes={'': []}), dict(name='busybox', secfixes={'1.37.0-r34': [42]})):
            with self.subTest(pkg=pkg), self.assertRaises(ValueError):
                feed('apk', ['busybox'], dict(distroversion='v3.23', reponame='main', packages=[dict(pkg=pkg)]))


if __name__ == '__main__':
    unittest.main()
