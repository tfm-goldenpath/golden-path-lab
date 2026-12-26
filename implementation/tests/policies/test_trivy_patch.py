"""Synthetic publisher data only. No download or execution of release bytes."""
import hashlib
import io
import json
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'integration'))
import trivy_patch as trial


class PublisherTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.pin = trial.pins()[1]
        self.name = self.pin['url'].split('/')[-1]
        self.line = self.pin['sha256'] + '  ' + self.name

    def test_exact_published_checksum(self):
        trial.checksum(self.line + '\n', self.pin)
        for text in (self.line + '\n' + self.line, self.line + '.sigstore.json',
                     self.line.replace('  ', '  ./'), '0' * 64 + self.line[64:],
                     self.line + '\nmalformed  ' + self.name):
            with self.subTest(text=text), self.assertRaises(ValueError):
                trial.checksum(text, self.pin)

    def test_control_comes_from_lock_and_only_patch_is_evaluated(self):
        before = trial.LOCK.read_bytes()
        current, candidate = trial.pins()
        self.assertEqual(current, json.loads(before)['tools']['trivy'])
        self.assertEqual(candidate['version'], '0.76.2')
        self.assertTrue(candidate['verification']['identity'].endswith('@refs/tags/v0.76.2'))
        self.assertEqual(before, trial.LOCK.read_bytes())
        changed = json.loads(before)
        changed['tools']['trivy']['verification']['identity'] += '.*'
        with patch.object(Path, 'read_bytes', return_value=json.dumps(changed)), self.assertRaises(ValueError):
            trial.pins()

    def test_release_metadata_cannot_override_the_digest_or_omit_transparency(self):
        names = [self.name, self.name+'.sigstore.json', self.name.split('_Linux')[0]+'_checksums.txt']
        data = {names[0]: b'tar', names[1]: b'{"verificationMaterial":{"tlogEntries":[]}}'}
        urls = [self.pin['url'], self.pin['verification']['bundle'], self.pin['checksumSource']]
        digest = hashlib.sha256(data[names[0]]).hexdigest()
        data[names[2]] = (digest+'  '+names[0]+'\n').encode()
        assets = [dict(name=n, browser_download_url=u, size=len(data[n]), state='uploaded',
                       digest='sha256:'+hashlib.sha256(data[n]).hexdigest()) for n, u in zip(names, urls)]
        data['release.json'] = json.dumps(dict(draft=False, prerelease=False, tag_name='v0.76.2',
                                               html_url=self.pin['release'], assets=assets)).encode()
        with patch.object(trial, 'fetch', side_effect=lambda u, p, m: p.write_bytes(data[p.name])), \
                patch.object(trial, 'command') as invoke:
            with self.assertRaisesRegex(ValueError, 'digest mismatch'):
                trial.acquire(self.pin, self.directory)
            with self.assertRaisesRegex(ValueError, 'transparency'):
                trial.verify(self.pin | {'sha256': digest}, self.directory, 'cosign', 'root')
            invoke.assert_not_called()

    def test_version_or_destination_mismatch_cannot_start_scan(self):
        with patch.object(trial, 'acquire', return_value=('archive', 'bundle')), \
                patch.object(trial, 'command', return_value='Version: 0.77.0') as invoke:
            with patch.object(trial, 'extract', side_effect=lambda _, p: p.symlink_to(trial.LOCK)):
                with self.assertRaisesRegex(ValueError, 'path'):
                    trial.verify(self.pin, self.directory, 'cosign', 'root')
                self.assertEqual(invoke.call_count, 1)
            (self.directory/'trivy').unlink()
            with patch.object(trial, 'extract', side_effect=lambda _, p: p.touch()):
                with self.assertRaisesRegex(ValueError, 'version'):
                    trial.verify(self.pin, self.directory, 'cosign', 'root')

    def test_exact_release_and_assets(self):
        urls = [self.pin['url'], self.pin['verification']['bundle'], self.pin['checksumSource']]
        assets = [dict(name=u.split('/')[-1], browser_download_url=u, size=1, state='uploaded',
                       digest='sha256:' + self.pin['sha256']) for u in urls]
        release = dict(draft=False, prerelease=False, tag_name='v0.76.2',
                       html_url=self.pin['release'], assets=assets)
        trial.assets(release, self.pin)
        for change in (dict(prerelease=True), dict(draft=True), dict(tag_name='v0.77.0'),
                       dict(assets=assets[1:]), dict(assets=assets + assets),
                       dict(assets=[dict(assets[0], size=True)] + assets[1:]),
                       dict(assets=[dict(assets[0], browser_download_url='https://invalid')] + assets[1:])):
            with self.subTest(change=list(change)), self.assertRaises(ValueError):
                trial.assets(release | change, self.pin)

    @patch.object(trial, 'capacity')
    def test_only_one_regular_amd64_member_reaches_the_private_destination(self, capacity):
        archive = self.directory/'archive'
        data = b'\x7fELF\x02\x01' + bytes(12) + b'\x3e\x00'
        with tarfile.open(archive, 'w:gz') as stream:
            item = tarfile.TarInfo('trivy')
            item.size = len(data)
            stream.addfile(item, io.BytesIO(data))
        target = self.directory/'trivy'
        trial.extract(archive, target)
        capacity.assert_called_once_with(self.directory)
        self.assertEqual(target.read_bytes(), data)
        self.assertEqual(target.stat().st_mode & 0o777, 0o500)
        with self.assertRaises(FileExistsError):
            trial.extract(archive, target)

    @patch.object(trial, 'capacity')
    def test_unsafe_archive_never_creates_executable(self, _capacity):
        for entries in (['trivy', 'trivy'], ['../trivy'], ['/trivy'], ['./trivy'], ['link'], ['trivy','../x'], ['empty']):
            with self.subTest(entries=entries):
                archive = self.directory/'archive'
                with tarfile.open(archive, 'w:gz') as stream:
                    for name in entries:
                        item = tarfile.TarInfo('trivy' if name in ('link','empty') else name)
                        item.size = 0 if name in ('link','empty') else 1
                        if name == 'link':
                            item.type, item.linkname = tarfile.SYMTYPE, 'elsewhere'
                        stream.addfile(item, io.BytesIO(b'x'))
                with self.assertRaisesRegex(ValueError, 'unsafe archive|missing executable'):
                    trial.extract(archive, self.directory/'trivy')
                self.assertFalse((self.directory/'trivy').exists())

    def test_acquisition_or_signature_failure_stops_before_extraction(self):
        with patch.object(trial, 'extract') as extract, patch.object(trial, 'fetch', side_effect=ValueError):
            with self.assertRaises(ValueError):
                trial.verify(self.pin, self.directory, 'cosign', 'root')
            extract.assert_not_called()
        with patch.object(trial, 'extract') as extract, patch.object(trial, 'acquire', return_value=('archive', 'bundle')), \
                patch.object(trial, 'command', side_effect=ValueError) as verify:
            with self.assertRaises(ValueError):
                trial.verify(self.pin, self.directory, 'cosign', 'root')
            args = verify.call_args.args[0]
            self.assertIn(self.pin['verification']['identity'], args)
            self.assertIn('https://token.actions.githubusercontent.com', args)
            self.assertNotIn('--insecure-ignore-tlog', args)
            extract.assert_not_called()

    def test_exact_blob_verification_precedes_extraction_and_version_probe(self):
        verifier, root = self.directory/'cosign', self.directory/'trusted_root.json'
        for pin in trial.pins():
            version = pin['version']
            arm = self.directory/version
            arm.mkdir()
            binary = arm/'trivy'
            archive = arm/f'trivy_{version}_Linux-64bit.tar.gz'
            archive.write_bytes(b'synthetic archive')
            bundle = arm/(archive.name+'.sigstore.json')
            events = []

            def invoke(args, directory, stage):
                self.assertEqual(directory, arm)
                events.append(args)
                return 'Version: '+version

            def extract(source, target):
                events.append(('extract', source, target))
                target.write_bytes(b'synthetic non-executable')

            with patch('builtins.print'), patch.object(trial, 'acquire', return_value=(archive, bundle)), \
                    patch.object(trial, 'command', side_effect=invoke), \
                    patch.object(trial, 'extract', side_effect=extract):
                self.assertEqual(trial.verify(pin, arm, verifier, root), binary)
            self.assertEqual(events, [
                [verifier, 'verify-blob', '--trusted-root', root, '--bundle', bundle,
                 '--certificate-identity', 'https://github.com/aquasecurity/trivy/.github/workflows/'
                 f'reusable-release.yaml@refs/tags/v{version}',
                 '--certificate-oidc-issuer', 'https://token.actions.githubusercontent.com', archive],
                ('extract', archive, binary),
                [binary, '--version']])

    def test_wrong_bytes_or_incomplete_transfer(self):
        file = self.directory/'payload'
        file.write_bytes(b'bytes')
        digest = hashlib.sha256(b'bytes').hexdigest()
        trial.check_file(file, digest, 5)
        for sha, size in ((digest, 6), ('0'*64, 5)):
            with self.assertRaises(ValueError):
                trial.check_file(file, sha, size)

    def test_scratch_is_private_and_retired_even_on_error(self):
        with self.assertRaises(InterruptedError):
            with trial.scratch() as directory:
                self.assertEqual(directory.stat().st_mode & 0o777, 0o700)
                (directory/'link').symlink_to(self.directory, target_is_directory=True)
                raise InterruptedError
        self.assertFalse(directory.exists())
        self.assertTrue(self.directory.is_dir())


if __name__ == "__main__":
    unittest.main()
