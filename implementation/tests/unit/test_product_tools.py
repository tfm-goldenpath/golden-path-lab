"""Synthetic version commands. These tests never contact a Docker daemon."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[3]
CHECK = ROOT / 'src/check-environment.sh'
PINS = ROOT / 'implementation'
STUB = r'''#!/bin/bash
set -eu
name=${0##*/}
case $name in
  uname) if [[ $1 == -m ]]; then echo "${ARCH:-x86_64}"; else echo Linux; fi ;;
  node) echo "v$NODE_VERSION" ;;
  npm) echo "${NPM_OUTPUT:-$NPM_VERSION}" ;;
  kind) echo "kind v$KIND_VERSION" ;;
  kubectl) printf '{"clientVersion":{"gitVersion":"v%s"}}\n' "$KUBERNETES_VERSION" ;;
  dockerd) echo "Docker version $DOCKER_VERSION, build test" ;;
  docker)
    [[ -z "${REQUIRE_PRIVATE:-}" || ( "${DOCKER_CONFIG:-}" != "$REQUIRE_PRIVATE" && ! -e "$DOCKER_CONFIG/config.json" ) ]] || exit 4
    case "$*" in
      --version) echo "Docker version $DOCKER_VERSION, build test" ;;
      'buildx version') name=buildx; echo "github.com/docker/buildx v$BUILDX_VERSION" ;;
      info) name=daemon ;;
      'info --format {{.OSType}}/{{.Architecture}}') name=platform; echo "${PLATFORM:-linux/x86_64}" ;;
      'version --format {{.Server.Version}}') name=server; echo "${SERVER:-$DOCKER_VERSION}" ;;
      *) exit 98 ;;
    esac ;;
  trivy|conftest|cosign|helm|kyverno|act) echo "Version: v${!name}" ;;
  free|nproc|df) echo "$name" >> "$HOME/measurements"; exit 99 ;;
  git|curl) echo "$name test" ;;
  *) exit 99 ;;
esac
[[ $name != "${FAIL:-}" ]] || exit 17
'''


class ExtractionCleanupTests(unittest.TestCase):
    def test_timeout_and_interruption_retire_installer_before_fixture_cleanup(self):
        # Exercise the actual delivery wrapper in a separate Linux process.
        # The synthetic installer ignores TERM and disconnects its pipes.
        script = ROOT / 'implementation/tests/integration/product-preflight.py'
        harness = r"""
import os, runpy, subprocess, sys
from pathlib import Path
deliver = runpy.run_path(sys.argv[1])['deliver']
repo = Path(sys.argv[2])
interruption = sys.argv[3] == 'interrupt'
try:
    deliver(repo, 'setup', timeout=6 if interruption else 1, ACTION=sys.argv[3])
except (InterruptedError if interruption else subprocess.TimeoutExpired):
    pass
else:
    raise AssertionError('missing timeout or interruption')
assert (Path('caller') / 'graceful').exists()
pid = int((Path('caller') / 'child').read_text())
assert not Path('/proc', str(pid)).exists(), 'installer survived'
try:
    os.waitpid(-1, os.WNOHANG)
except ChildProcessError:
    pass
else:
    raise AssertionError('unreaped child')
"""
        for action in ('timeout', 'interrupt'):
            with self.subTest(action=action), tempfile.TemporaryDirectory() as name:
                root = Path(name)
                (root / 'caller').mkdir()
                repo = root / 'engine'
                (repo / 'bin').mkdir(parents=True)
                (repo / 'bin/deliver').write_text(r"""set -eu
trap 'echo stopped >graceful; exit 143' TERM
(trap '' TERM; echo "$BASHPID" >child; exec sleep 8) >/dev/null 2>&1 &
while [[ ! -s child ]]; do sleep .01; done
if [[ $ACTION == interrupt ]]; then kill -TERM "$PPID"; fi
wait
""")
                subprocess.run([sys.executable, '-B', '-I', '-S', '-c', harness, script, repo, action],
                               cwd=root, check=True, timeout=12, env={'PATH':'/usr/bin:/bin'})
            self.assertFalse(root.exists())


class ProductToolsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        for command in ('dirname', 'awk', 'jq', 'head'):
            (self.directory / command).symlink_to(shutil.which(command))
        (self.directory / 'python3').symlink_to(sys.executable)
        self.env = dict(line.split('=', 1) for line in (PINS / 'versions.env').read_text().splitlines()
                        if line and not line.startswith('#'))
        lock = json.loads((PINS / 'tools.lock.json').read_text())
        self.env.update({name: entry['version'] for name, entry in lock['tools'].items()})
        self.env.update(PATH=str(self.directory), HOME=str(self.directory))
        for tool in 'uname node npm docker dockerd kind kubectl git curl make openssl sha256sum tar trivy conftest cosign helm free nproc df'.split():
            self.stub(tool)

    def stub(self, tool):
        path = self.directory / tool
        path.write_text(STUB)
        path.chmod(0o755)

    def probe(self, *args, **changes):
        return subprocess.run(['/bin/bash', CHECK, *args], cwd=self.directory, text=True,
                              env={**self.env, **changes}, capture_output=True, timeout=10)

    def test_product_modes_separate_daemon_from_client(self):
        for daemon_probe in ('daemon', 'server', 'platform'):
            tools = self.probe('--product-tools', FAIL=daemon_probe)
            self.assertEqual(0, tools.returncode, tools.stderr)
            self.assertIn('daemon NOT_CHECKED', tools.stdout)
        full = self.probe('--product')
        self.assertEqual(0, full.returncode, full.stderr)
        self.assertIn('Docker server', full.stdout)
        for result in (tools, full):
            self.assertNotIn('smoke-env', result.stdout)
            self.assertNotIn('PASS act', result.stdout)
            self.assertNotIn('PASS kyverno', result.stdout)

    def test_failed_version_commands_cannot_report_success_even_with_expected_stdout(self):
        for command in ('uname', 'git', 'curl', 'node', 'npm', 'docker', 'dockerd', 'buildx', 'kind', 'kubectl',
                        'cosign', 'trivy', 'helm', 'conftest', 'daemon', 'platform', 'server'):
            with self.subTest(command=command):
                result = self.probe('--product', FAIL=command)
                self.assertNotEqual(0, result.returncode)
                self.assertNotIn('PASS product', result.stdout)

    def test_wrong_host_server_or_locked_tool(self):
        for changes in (dict(ARCH='arm64'), dict(PLATFORM='linux/arm64'),
                        dict(SERVER='0.0.0'), dict(NPM_OUTPUT='0.0.0'), dict(cosign='0.0.0')):
            with self.subTest(changes=changes):
                self.assertNotEqual(0, self.probe('--product', **changes).returncode)
        self.assertEqual(2, self.probe('--product', '--tools-only').returncode)
        self.assertEqual(2, self.probe('--unknown').returncode)

    def test_product_probes_do_not_use_the_callers_docker_plugins_or_context(self):
        (self.directory / 'config.json').write_text('{"currentContext":"elsewhere"}')
        for mode in ('--product', '--product-tools'):
            result = self.probe(mode, DOCKER_CONFIG=str(self.directory), REQUIRE_PRIVATE=str(self.directory))
            self.assertEqual(0, result.returncode, result.stderr)

    def test_tar_is_required_before_provisioning(self):
        (self.directory / 'tar').unlink()
        for mode in ('--product', '--product-tools'):
            result = self.probe(mode)
            self.assertNotEqual(0, result.returncode)
            self.assertIn('Missing tar', result.stderr)

    def test_product_requires_capacity_commands_without_measuring(self):
        for name in ('free', 'nproc', 'df'):
            (self.directory / name).unlink()
            for mode in ('--product', '--product-tools'):
                with self.subTest(name=name, mode=mode):
                    result = self.probe(mode)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn('Missing ' + name, result.stderr)
                    self.assertNotIn('PASS product', result.stdout)
            self.stub(name)
        for mode in ('--product', '--product-tools'):
            self.assertEqual(self.probe(mode).returncode, 0)
        self.assertFalse((self.directory / 'measurements').exists())

    def test_python_floor_and_required_apis_are_product_only(self):
        python = self.directory / 'python3'
        python.unlink()
        python.write_text('#!/bin/bash\n'
                          'if [[ $4 == -c ]]; then\n'
                          '  exec "$REAL_PYTHON" -B -I -S -c "$FIXTURE; $5"\n'
                          'fi\nexec "$REAL_PYTHON" "$@"\n')
        python.chmod(0o700)
        for fixture in ('import sys; sys.version_info=(3,10,14)',
                        'import pathlib; del pathlib.PurePath.is_relative_to',
                        'import shutil; shutil.rmtree=lambda path: None',
                        'import sys; sys.exit(0)'):
            for mode in ('--product', '--product-tools'):
                with self.subTest(fixture=fixture, mode=mode):
                    result = self.probe(mode, REAL_PYTHON=sys.executable, FIXTURE=fixture)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn('Python 3.11', result.stderr)
                    self.assertNotIn('PASS product', result.stdout)
        for name in ('free', 'nproc', 'df'):
            (self.directory / name).unlink()
        self.stub('act')
        self.stub('kyverno')
        for args in ([], ['--tools-only'], ['--delivery']):
            result = self.probe(*args, REAL_PYTHON=sys.executable, FIXTURE='import sys; sys.exit(1)')
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_legacy_modes_retain_tool_sets_and_diagnostics(self):
        delivery = self.probe('--delivery')
        self.assertEqual(0, delivery.returncode, delivery.stderr)
        self.assertIn('PASS diagnostics. Run make smoke-env', delivery.stdout)
        for mode in ([], ['--tools-only']):
            self.assertNotEqual(0, self.probe(*mode).returncode)
        self.stub('kyverno')
        self.stub('act')
        tools = self.probe('--tools-only', FAIL='daemon')
        self.assertEqual(0, tools.returncode, tools.stderr)
        for msg in ('PASS act', 'PASS kyverno', 'PASS tools. Run make smoke-env'):
            self.assertIn(msg, tools.stdout)
        self.assertNotEqual(0, self.probe(FAIL='daemon').returncode)


if __name__ == '__main__':
    unittest.main()
