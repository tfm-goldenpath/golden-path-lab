"""Loopback-only Maven transport probes. No build or code from a consumer."""
import collections
import functools
import hashlib
import http.server
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import signal
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from email.utils import formatdate

RUNNER = runpy.run_path(str(Path(__file__).resolve().parents[3] / 'src/java-tests.py'))
METER = runpy.run_path(str(Path(__file__).with_name('maven-telemetry.py')))
CAPS = {'-Daether.connector.basic.downstreamThreads=2', '-Daether.dependencyCollector.bf.threads=2'}
PARENT = '/lab/parent/1/parent-1.pom'
MODEL = '<project><modelVersion>4.0.0</modelVersion>'
COORDINATES = '<groupId>lab</groupId><artifactId>{}</artifactId><version>{}</version>'
CHILD = (MODEL + '<parent>' + COORDINATES.format('parent', '1') +
         '<relativePath/></parent><artifactId>child</artifactId><packaging>pom</packaging></project>')
FILES = {PARENT: (MODEL + COORDINATES.format('parent', '1') + '<packaging>pom</packaging></project>').encode()}


def require(condition, reason):
    if not condition:
        raise SystemExit('Maven loopback probe failed: ' + reason)


def graph():
    """An empty extension and eight version ranges exercise metadata, POM and JAR dispatch."""
    project = (MODEL + COORDINATES.format('child', '1') + '<packaging>pom</packaging>'
               '<build><extensions><extension>' + COORDINATES.format('probe', '1') +
               '</extension></extensions></build></project>')
    files, dependencies = {}, ''
    for name in [f'item{i}' for i in range(8)] + ['probe']:
        prefix = f'/lab/{name}/1/{name}-1'
        files[prefix + '.jar'] = b'PK\x05\x06' + bytes(18)  # Empty JAR, no executable entries.
        pom = MODEL + COORDINATES.format(name, '1')
        if name == 'probe':
            pom += f'<dependencies>{dependencies}</dependencies>'
        else:
            dependencies += '<dependency>' + COORDINATES.format(name, '[1,2)') + '</dependency>'
            files[f'/lab/{name}/maven-metadata.xml'] = (
                f'<metadata><groupId>lab</groupId><artifactId>{name}</artifactId>'
                '<versioning><versions><version>1</version></versions></versioning></metadata>').encode()
        files[prefix + '.pom'] = (pom + '</project>').encode()
    return project, files


# Only these closed dimensions leave the fixture. The raw path is local to the
# existing transfer-set and retry assertions. Count accepted writes, not headers.
KINDS = {'pom': 'pom', 'jar': 'jar', 'xml': 'metadata', 'sha1': 'checksum', 'md5': 'checksum'}
STATUSES = {200, 401, 403, 404, 429, 502, 503, 504}
SIGNALS = {signal.SIGTERM, signal.SIGINT}
SUITE = ('immediate', 'recover', 'persistent', 'seconds', 'date', 'excessive', 'invalid',
         '502', '503', '504', '401', '403', '404', 'missing', 'mismatch', 'timeout', 'refused',
         'tls', 'graph-original', 'graph-final')


def respond(handler, request, status, data):
    site = handler.server
    observed = None
    sent = 0
    complete = False
    try:
        if status is None:  # Deliberate inactivity, no HTTP response.
            return
        handler.send_response(status)
        if status >= 400 and site.after:
            header = formatdate(time.time() + 6, usegmt=True) if site.after == 'date' else site.after
            handler.send_header('Retry-After', header)
        handler.send_header('Content-Length', str(len(data)))
        handler.end_headers()
        observed = status
        # The default header writer is unbuffered. sendall would lose the
        # successful prefix if a later write failed.
        while sent < len(data):
            count = handler.connection.send(memoryview(data)[sent:])
            if not 0 < count <= len(data) - sent:
                raise OSError('incomplete write')
            sent += count
        complete = True
    except OSError:
        site.failed = True
    finally:
        ended = time.monotonic() if complete else None
        original = site.files.get(handler.path)
        if handler.path.endswith('.sha1') and handler.path[:-5] in site.files:
            original = hashlib.sha1(site.files[handler.path[:-5]]).hexdigest().encode()
        matches = complete and observed == 200 and data == original
        with site.lock:
            site.observations[request] = (observed, sent, matches, ended)


def traffic(site):
    """First GET through last complete server write, including any intervening waits."""
    require(set(site.observations) == set(range(1, len(site.requests) + 1)), 'incomplete measurements')
    status = collections.Counter()
    groups = {}
    last = None
    partial = unanswered = 0
    for i, (path, _) in enumerate(site.requests, 1):
        kind = KINDS.get(path.rsplit('.', 1)[-1])
        require(kind is not None, 'unexpected request type')
        group = groups.setdefault(kind, dict(requests=0, bodyBytes=0, matchedBytes=0))
        code, sent, matches, ended = site.observations[i]
        group['requests'] += 1
        group['bodyBytes'] += sent
        if matches:
            group['matchedBytes'] += sent
        if code is None:
            unanswered += 1
        else:
            require(type(code) is int and code in STATUSES, 'unexpected status')
            status[code] += 1
        if ended is None:
            partial += sent
        else:
            last = max(last or ended, ended)
    window = None
    if last is not None and not unanswered and not site.failed:
        window = round(1000 * (last - site.requests[0][1]))
    return dict(status=status, unanswered=unanswered, windowMs=window, partialBytes=partial,
                bodyBytes=sum(g['bodyBytes'] for g in groups.values()),
                matchedBytes=sum(g['matchedBytes'] for g in groups.values()), byKind=groups)


def is_count(value):
    return type(value) is int and value >= 0


def check_counts(case):
    """Validate each dimension before aggregation can hide compensating errors."""
    m = case['traffic']
    require(all(is_count(case.get(k)) for k in ('requests', 'repeated', 'statusRetries'))
            and case['statusRetries'] <= case['repeated'] <= case['requests'], 'request counters')
    require(all(is_count(m.get(k)) for k in ('bodyBytes', 'matchedBytes', 'partialBytes', 'unanswered'))
            and (m['windowMs'] is None or is_count(m['windowMs'])), 'traffic counters')
    codes, groups = m['status'], m['byKind']
    require(all(type(code) is int and code in STATUSES and is_count(n) for code, n in codes.items()),
            'status counters')
    for kind, group in groups.items():
        require(kind in KINDS.values() and set(group) == {'requests', 'bodyBytes', 'matchedBytes'}
                and all(is_count(v) for v in group.values()) and group['requests'] > 0
                and group['matchedBytes'] <= group['bodyBytes'], 'category counters')
    require(sum(codes.values()) + m['unanswered'] == case['requests']
            == sum(g['requests'] for g in groups.values())
            and case['repeated'] <= case['requests'] - len(groups)
            and case['statusRetries'] <= sum(codes.get(c, 0) for c in (429, 502, 503, 504)), 'request totals')
    require(all(sum(g[k] for g in groups.values()) == m[k] for k in ('bodyBytes', 'matchedBytes'))
            and m['matchedBytes'] + m['partialBytes'] <= m['bodyBytes']
            and sum(g['bodyBytes'] > 0 for g in groups.values()) <= sum(codes.values())
            and sum(g['matchedBytes'] > 0 for g in groups.values()) <= codes.get(200, 0), 'body totals')
    require(m['windowMs'] is None or (case['requests'] and not m['unanswered'] and not m['partialBytes']),
            'incomplete window')


def job_totals(cases):
    """Descriptive counts within one complete loopback suite, never upstream traffic."""
    cases = tuple(cases)
    require(tuple(case['case'] for case in cases) == SUITE, 'incomplete or mixed suite')
    result = collections.Counter()
    status = collections.Counter()
    by_kind = collections.Counter()
    for case in cases:
        check_counts(case)
        metrics = case['traffic']
        status.update(metrics['status'])
        by_kind.update({k: g['bodyBytes'] for k, g in metrics['byKind'].items()})
        for key in ('requests', 'repeated', 'statusRetries'):
            result[key] += case[key]
        for key in ('bodyBytes', 'matchedBytes', 'partialBytes', 'unanswered'):
            result[key] += case['traffic'][key]
    return dict(result, status=status, bytesByKind=by_kind)


class Handler(http.server.BaseHTTPRequestHandler):
    timeout = 5

    def log_message(self, *_):
        pass

    def parse_request(self):
        parsed = super().parse_request()
        if parsed and self.command != 'GET':
            self.server.other_method = True
        return parsed

    def do_GET(self):
        site = self.server
        kind = self.path.rsplit('.', 1)[-1]
        with site.lock:
            if len(site.requests) >= 64:
                site.failed = True
                return
            site.requests.append((self.path, time.monotonic()))
            site.active += 1
            site.peak = max(site.peak, site.active)
            site.current[kind] += 1
            site.peaks[kind] = max(site.peaks[kind], site.current[kind])
            request = len(site.requests)
            gate = site.gates.get(kind) if self.path.startswith('/lab/item') else None
            if gate and site.current[kind] >= site.batch:
                gate.set()
        try:
            if site.name == 'timeout':
                time.sleep(1)  # Socket inactivity, not a slow external server.
                return respond(self, request, None, b'')
            if site.name.startswith('graph-'):
                # The extension descriptor itself is serial. Hold only the first
                # independent batch of each kind, then simulate identical latency.
                if gate and not gate.wait(timeout=2):
                    site.inconclusive = True
                    gate.set()
                time.sleep(.06)
            data = site.files.get(self.path)
            if self.path.endswith('.sha1') and self.path[:-5] in site.files:
                data = hashlib.sha1(site.files[self.path[:-5]]).hexdigest().encode()
                if site.name == 'mismatch':
                    data = b'0' * 40
                if site.name == 'missing':
                    data = None
            status = 200 if data is not None else 404
            if self.path == PARENT and request <= len(site.errors):
                status, data = site.errors[request - 1], None
        finally:
            # Stop counting before the response can trigger the next request.
            with site.lock:
                site.active -= 1
                site.current[kind] -= 1
        respond(self, request, status, data or b'')


class Site(http.server.ThreadingHTTPServer):
    daemon_threads = False  # server_close waits for handlers, including the deliberate timeout.

    def __init__(self, name, files, errors, after):
        super().__init__(('127.0.0.1', 0), Handler, bind_and_activate=False)
        self.name, self.files, self.errors, self.after = name, files, errors, after
        self.requests, self.lock = [], threading.Lock()
        self.active = self.peak = 0
        self.current, self.peaks = collections.Counter(), collections.Counter()
        self.other_method = False
        self.gates = {kind: threading.Event() for kind in ('pom', 'xml', 'jar')} if name.startswith('graph-') else {}
        self.batch = 3 if name == 'graph-original' else 2
        self.inconclusive = False
        self.sleeps = []
        self.worker = None
        self.failed = False
        self.observations = {}

    def handle_error(self, request, client_address):
        # A handler failure is fatal even if Maven later succeeds. Never print peer data.
        self.failed = True

    def __exit__(self, *exc):
        mask = signal.pthread_sigmask(signal.SIG_BLOCK, SIGNALS)
        try:
            if self.worker:
                self.shutdown()
                self.worker.join()
            self.server_close()  # wait for all request handlers before reading counts
            if self.failed and self.worker:
                # A failed Maven invocation can unwind before probe() returns.
                # Preserve known lower bounds without claiming a complete sample.
                prefix = sum(sent for _, sent, _, end in self.observations.values() if end is None)
                print(json.dumps(dict(incomplete=True, partialBytes=prefix,
                                      observedBytes=sum(row[1] for row in self.observations.values())),
                                 separators=(',', ':')), file=sys.stderr)
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK, mask)

    def get_request(self):
        connection, address = super().get_request()
        if self.name == 'tls':
            connection.settimeout(5)
            connection = self.context.wrap_socket(connection, server_side=True)
        return connection, address

    def start(self, root):
        self.server_bind()
        if self.name == 'refused':
            return None  # Hold the port without listening, so it cannot be reused.
        if self.name == 'tls':
            subprocess.run(['openssl', 'req', '-newkey', 'rsa:2048', '-nodes', '-x509', '-days', '1',
                            '-subj', '/CN=127.0.0.1', '-addext', 'subjectAltName=IP:127.0.0.1',
                            '-keyout', 'key.pem', '-out', 'cert.pem'], cwd=root, check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
            self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            self.context.load_cert_chain(root / 'cert.pem', root / 'key.pem')
        self.server_activate()
        thread = threading.Thread(target=self.serve_forever, args=(.02,))
        mask = signal.pthread_sigmask(signal.SIG_BLOCK, SIGNALS)
        try:
            thread.start()
            self.worker = thread
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK, mask)
        return thread


def validate(root, site, deadline):
    scheme = 'https' if site.name == 'tls' else 'http'
    (root / 'empty.xml').write_text('<settings/>')
    (root / 'settings.xml').write_text(
        '<settings><mirrors><mirror><id>fixture</id><mirrorOf>*</mirrorOf>'
        f'<url>{scheme}://127.0.0.1:{site.server_port}</url></mirror></mirrors></settings>')
    env = {'PATH': os.environ['PATH'], 'HOME': str(root), 'MAVEN_SKIP_RC': 'true', 'MAVEN_BASEDIR': str(root),
           'TMPDIR': str(root),
           'MAVEN_OPTS': '-Xmx256m -XX:ActiveProcessorCount=2 -XX:TieredStopAtLevel=1 -Duser.home=. -Djava.io.tmpdir=.'}
    if 'JAVA_HOME' in os.environ:
        env['JAVA_HOME'] = os.environ['JAVA_HOME']
    if site.errors:
        # HttpClient 4.5.14 logs only positive delays immediately before sleeping.
        env['MAVEN_OPTS'] += ' -Dorg.slf4j.simpleLogger.log.org.apache.http.impl.execchain.ServiceUnavailableRetryExec=trace'
    args = ['mvn', '-gs', 'empty.xml', '-s', 'settings.xml']
    if getattr(site, 'classes', None):
        args.append('-Dmaven.ext.class.path=' + site.classes)
    for arg in RUNNER['MAVEN_ARGS']:
        if site.name == 'graph-original' and arg in CAPS:
            continue
        if site.name == 'timeout' and arg == '-Daether.transport.http.requestTimeout=60000':
            arg = '-Daether.transport.http.requestTimeout=300'  # Test-only shortened inactivity window.
        args.append(arg.replace('/work/repository', str(root / 'repository')))
    if site.name == 'immediate':
        args.append('-X')
    with (root / 'probe.log').open('w+b') as log:
        start = time.monotonic()
        result = subprocess.run([*args, 'validate'], cwd=root, env=env, stdout=log, stderr=subprocess.STDOUT,
                                timeout=min(35, deadline - start))
        elapsed = round(1000 * (time.monotonic() - start))
        if site.errors:
            log.seek(0)
            site.sleeps = [int(n) for n in re.findall(rb'(?m)^\[TRACE\] Wait for ([0-9]{1,6})$', log.read(262144))]
        if site.name == 'immediate':
            log.seek(0)
            output = log.read(262144).decode(errors='replace')
            require('Apache Maven ' + RUNNER['PIN']['maven'] + ' ' in output, 'Maven version')
            require('Using transporter ApacheTransporter ' in output, 'transport')
            home = next(line[12:] for line in output.splitlines() if line.startswith('Maven home: '))
            require((Path(home) / 'lib/maven-resolver-transport-apache-2.0.24.jar').is_file(), 'Resolver version')
        if result.returncode:
            diagnosis = RUNNER['reports'].process_diagnostic([], 0, log.fileno())
            require(result.returncode == 1 and diagnosis['phase'] == 'download' and
                    diagnosis['category'] == 'dependency-resolution', site.name + ' classification')
            return diagnosis['diagnostic'], elapsed
    return {}, elapsed


def check_waits(name, delays, waits, sleeps):
    require(len(delays) == len(waits), name + ' retry count')
    if name == 'date':
        # HTTP dates truncate fractional seconds. Keep this range separate
        # from both default backoffs and the explicit three-second case.
        require(len(sleeps) == 1 and waits[0] - 1100 <= sleeps[0] <= waits[0], 'HTTP date schedule')
        waits = sleeps
    require(sleeps == [ms for ms in waits if ms], name + ' programmed waits')
    for actual, expected in zip(delays, waits):
        require(actual >= expected - 100, name + ' early retry')
        if not expected and actual >= 1900:
            raise SystemExit('Maven loopback INCONCLUSIVE: ' + name + ' zero delay indistinguishable from backoff')


def check_meter(name, sample, metrics, expected_count):
    """Independent server writes include sidecars. Resolver progress does not."""
    require(sample is not None, name + ' missing meter')
    require(sample['initiated'] == expected_count and sample['windowNs'] is not None, name + ' coverage')
    for kind in METER['KINDS']:
        observed = metrics['byKind'].get(kind, {}).get('bodyBytes', 0)
        require(sample['byKind'][kind]['progressBytes'] == observed, name + ' progress by type')
    checksums = metrics['byKind'].get('checksum', {}).get('bodyBytes', 0)
    require(sample['progressBytes'] + checksums == metrics['bodyBytes'], name + ' progress')
    require(sample['restarts'] == sample['corruptions'] == int(name == 'mismatch'), name + ' rereads')
    require(sample['terminalHttp'] == {'429': int(name in ('persistent', 'excessive')),
                                       '5xx': 0, 'other': int(name in ('401', '403'))}, name + ' terminal HTTP')


def measure(root, site, deadline, classes):
    if classes is None:
        return (*validate(root, site, deadline), None)
    with METER['Channel'](root) as channel:
        site.classes = classes
        result = validate(root, site, deadline)
        return (*result, channel.read())


def probe(deadline, name, errors=(), *, after=None, waits=(), expected=None, classes=None):
    project, files = graph() if name.startswith('graph-') else (CHILD, FILES)
    with tempfile.TemporaryDirectory(prefix='maven-probe-') as folder:
        root = Path(folder)
        (root / 'pom.xml').write_text(project)
        with Site(name, files, errors, after) as site:
            site.start(root)
            diagnostic, elapsed, sample = measure(root, site, deadline, classes)
    require(not root.exists() and not site.active, name + ' cleanup')
    metrics = traffic(site)
    require(not site.failed and metrics['unanswered'] == int(name == 'timeout'), name + ' incomplete response')
    if site.inconclusive:
        raise SystemExit('Maven loopback INCONCLUSIVE: ' + name + ' first batch timed out')
    require(not site.other_method, name + ' unexpected method')
    require(bool(diagnostic) == bool(expected) and diagnostic.get('failureKind') == expected,
            name + ' failure kind')
    if expected:
        require(diagnostic.get('resolutionScope') == 'parent-pom', name + ' scope')
        if expected.startswith('http-'):
            require(diagnostic.get('httpStatus') == errors[-1], name + ' status')
    paths = collections.Counter(path for path, _ in site.requests)
    times = [stamp for path, stamp in site.requests if path == PARENT]
    delays = [round((b - a) * 1000) for a, b in zip(times, times[1:])]
    if not expected:
        require(metrics['bodyBytes'] == metrics['matchedBytes'] ==
                sum(map(len, files.values())) + 40 * len(files), name + ' incomplete originals')
        require(set(paths) == files.keys() | {path + '.sha1' for path in files}, name + ' transfer set')
        require(len(site.requests) == 2 * len(files) + len(errors), name + ' request count')
    elif name == 'missing':
        require(set(paths) == {PARENT, PARENT + '.sha1', PARENT + '.md5'} and len(site.requests) == 3, name)
    elif name == 'mismatch':
        require(paths == {PARENT: 2, PARENT + '.sha1': 2}, name + ' checksum re-read')
    elif name in ('refused', 'tls'):
        require(not paths, name + ' unexpected HTTP')
    else:
        require(paths == {PARENT: len(errors) or 1}, name + ' failure request count')
    if errors:
        check_waits(name, delays, waits, site.sleeps)
    counts = collections.Counter(path.rsplit('.', 1)[-1] for path, _ in site.requests)
    if classes is not None:
        check_meter(name, sample, metrics, len(files))
        starts = len(files) if not expected else {'missing': 1, 'mismatch': 2}.get(name, 0)
        require(sample['starts'] == starts, name + ' body starts')
        if name.startswith('graph-'):
            require(sample['peak'] >= site.peak, name + ' transfer overlap')
        require(sample['failed'] == int(bool(expected)), name + ' failed transfers')
        require(sample['failedBytes'] == (sample['progressBytes'] if expected else 0), name + ' failed bytes')
    return dict(case=name, result=expected or 'success', requests=len(site.requests), peak=site.peak,
                repeated=len(site.requests)-len(paths), statusRetries=len(delays) if errors else 0,
                waitsMs=delays if errors else [], durationMs=elapsed, types=counts, peakByType=site.peaks,
                traffic=metrics, **({'resolverTransfers': sample} if sample is not None else {}))


def main(libraries=None):
    if libraries is None:
        return suite(None)
    with tempfile.TemporaryDirectory(prefix='maven-meter-') as classes:
        source = Path(__file__).resolve().with_name('ResolverMeter.java')
        subprocess.run(['sh', '-c', METER['COMPILE'], 'compile',
                        classes, str(libraries), str(source)], check=True, timeout=30,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return suite(classes)


def suite(classes):
    require(CAPS.issubset(RUNNER['MAVEN_ARGS']), 'concurrency configuration')
    require('-Dmaven.repo.local=/work/repository' in RUNNER['MAVEN_ARGS'], 'private repository')
    deadline = time.monotonic() + 210
    run = functools.partial(probe, deadline, classes=classes)
    cases = [
        run('immediate'),
        run('recover', (429,), waits=(2000,)),
        run('persistent', (429, 429, 429), waits=(2000, 4000), expected='http-rate-limit'),
        run('seconds', (429,), after='3', waits=(3000,)),
        run('date', (429,), after='date', waits=(6000,)),
        run('excessive', (429,), after='11', expected='http-rate-limit'),
        run('invalid', (429,), after='invalid', waits=(2000,)),
        *(run(str(code), (code,), after='0', waits=(0,)) for code in (502, 503, 504)),
        *(run(str(code), (code,), expected='http-access-denied') for code in (401, 403)),
        run('404', (404,), expected='unresolved-artifact'),
        run('missing', expected='missing-checksum'),
        run('mismatch', expected='checksum-mismatch'),
        run('timeout', expected='read-timeout'),
        run('refused', expected='connection-refused'),
        run('tls', expected='tls-validation'),
    ]
    baseline = run('graph-original')
    final = run('graph-final')
    require(final['peak'] == 2, 'effective parallelism')
    for kind in ('pom', 'xml', 'jar'):
        require(baseline['peakByType'][kind] > 2 and final['peakByType'][kind] == 2, kind + ' parallelism')
    summary = dict(passed=len(cases), transport='ApacheTransporter', resolver='2.0.24',
                   waitsMs={case['case']: case['waitsMs'] for case in cases if case['waitsMs']},
                   original=baseline, final=final, loopbackTotals=job_totals([*cases, baseline, final]))
    for case in cases:
        print(json.dumps(case, separators=(',', ':')))
    return summary


def copy_tools(tools):
    """Only the Docker client writes host files. The pinned container never starts."""
    docker, image = RUNNER['docker'], RUNNER['PIN']['builderImage']
    require(not json.loads(docker('image', 'inspect', image))[0]['Config'].get('Volumes'),
            'unexpected builder volumes')
    owner = Path(tempfile.mkdtemp(prefix='maven-owner-')).resolve()
    receipt = owner / 'java-test-container.id'
    cid = None
    try:
        cid = docker('create', '--pull=never', '--network=none', '--platform=linux/amd64',
                     '--cidfile', str(receipt), '--label', 'goldenpath.java-test=' + str(owner),
                     '--entrypoint', '/bin/false', image)
        require(re.fullmatch('[a-f0-9]{64}', cid) and not receipt.is_symlink()
                and receipt.read_text().strip() == cid, 'builder receipt')
        info, = json.loads(docker('inspect', cid))
        require(info['Id'] == cid and info['Config']['Image'] == image
                and info['Config']['Labels'].get('goldenpath.java-test') == str(owner), 'builder identity')
        docker('cp', cid + ':/opt/java/openjdk', str(tools / 'jdk'))
        docker('cp', cid + ':/usr/share/maven', str(tools / 'maven'))
    finally:
        try:
            RUNNER['cleanup'](owner, cid)
            # An interrupted create can finish after a label lookup returned empty.
            if (cid is None and not receipt.exists()
                    and isinstance(sys.exception(), (subprocess.TimeoutExpired, InterruptedError))):
                raise ValueError('Unconfirmed builder creation')
            receipt.unlink(missing_ok=True)
            owner.rmdir()
        except Exception:
            print('Builder recovery required in temporary directory ' + owner.name, file=sys.stderr)
            raise


def from_builder():
    """Reuse the pinned image already pulled for the real service, without another download."""
    with tempfile.TemporaryDirectory(prefix='maven-tools-') as tools:
        RUNNER['capacity'](Path(tools))
        copy_tools(Path(tools))
        require(os.access(tools + '/jdk/bin/java', os.X_OK)
                and os.access(tools + '/maven/bin/mvn', os.X_OK), 'missing builder tools')
        os.environ['JAVA_HOME'] = tools + '/jdk'
        os.environ['PATH'] = tools + '/maven/bin:' + tools + '/jdk/bin:' + os.environ['PATH']
        return main(Path(tools) / 'maven/lib')


def cli():
    try:
        require(sys.argv[1:] in ([], ['--from-builder'], ['--meter']), 'unexpected arguments')
        if sys.argv[1:] == ['--meter']:
            summary = main(Path(shutil.which('mvn')).resolve().parents[1] / 'lib')
        else:
            summary = from_builder() if sys.argv[1:] else main()
    except Exception as error:
        # Preserve both failure classes without exposing Docker output or private paths.
        failures = []
        while error is not None:
            failures.append(type(error).__name__)
            error = error.__context__
        raise SystemExit('Maven loopback environment failure: ' + ' then '.join(reversed(failures))) from None
    prefix = '::notice title=Maven loopback::' if os.getenv('GITHUB_ACTIONS') == 'true' else ''
    print(prefix + json.dumps(dict(summary, cleanup='complete'), separators=(',', ':')))


if __name__ == '__main__':
    def interrupted(signum, frame):
        raise InterruptedError()

    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGINT, interrupted)
    cli()
