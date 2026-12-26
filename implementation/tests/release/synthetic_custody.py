"""Two tiny D3 fixtures in memory. No product identities, files or external inputs."""
from collections import Counter
import hashlib
import json
from typing import NamedTuple

MARK = 'SYNTHETIC-only:'
SUBJECTS = (MARK + 'A', MARK + 'B')
ROLES = ('trace', 'policy', 'artifact', 'signature', 'sbom', 'provenance', 'results',
         'public', 'tools', 'recovery')
CASES = {'allow': ('PASS', 'matched'),
         'deny': ('POLICY_REJECTED', 'rule-7'),
         'fault': ('ERROR', 'reader offline, no decision'),
         'later': ('NOT_EXECUTED', 'blocked by fault, no inference')}
LAYOUT = tuple(('subject', role, '-') for role in ROLES) + tuple(
    (case, role, outcome) for case, (outcome, _) in CASES.items() for role in ('stimulus', 'original'))
MAX_BODY = 1024
MAX_ROW = 256
# Per role, reserve 2 KiB per reference slot per subject, including metadata.
QUOTA = Counter()
for _, role, _ in LAYOUT:
    QUOTA[role] += 4096
STORE_LIMIT = QUOTA.total()
WORK_LIMIT = 2 * STORE_LIMIT


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def payload(label, size):
    require(type(size) is int and 0 < size <= MAX_BODY and len(label) <= size, 'body limit')
    raw = (MARK + label).encode('ascii')
    require(len(raw) <= size, 'oversize label')
    return raw.ljust(size, b'.')


class Ref(NamedTuple):
    scope: str
    subject: str
    case: str
    role: str
    outcome: str
    size: int
    digest: str

    def encode(self):
        return json.dumps(self, separators=(',', ':')).encode('ascii') + b'\n'

    def key(self):
        return (self.scope + '/' + self.digest).encode('ascii')


def fixture(name, shared=True, *, isolated=False):
    """Fixed cardinality. A one-byte change of input can change identity despite equal sizes."""
    require(name in ('A', 'B') and type(shared) is bool and type(isolated) is bool, 'fixture')
    scope = MARK + ('other' if isolated else 'local')
    subject = MARK + name
    common = 'X' if shared else name
    config = sha(payload('config-' + name, 64))
    artifact = sha(payload('artifact-' + name, 64))
    bodies = {
        'trace': payload(f'source-{name} engine-1 configuration={config}', 128),
        'policy': payload(f'policy-{common} contract-1 rule-7 threshold=5', 512),
        'artifact': payload(f'linux/amd64 digest={artifact}', 128),
        'public': payload(f'public verification material-{common}', 512),
        'tools': payload(f'tool-1 scanner-2 database-{common}', 256),
        'recovery': payload(f'restore-{name} independently, check every case, no authority', 128),
    }
    for role in ('signature', 'sbom', 'provenance', 'results'):
        bodies[role] = payload(f'{role} original for {artifact} config={config}', 256)
    batch = []
    for case, role, outcome in LAYOUT:
        if role == 'stimulus':
            data = payload('test-input-' + ('X' if shared else name + case), 512)
        elif role == 'original':
            data = payload(f'{name} {case} {outcome} {CASES[case][1]} config={config}', 256)
        else:
            data = bodies[role]
        batch.append((Ref(scope, subject, case, role, outcome, len(data), sha(data)), data))
    return tuple(batch)


def checked(row, slot, subject):
    require(type(row) is Ref and row.subject == subject and subject in SUBJECTS
            and row.scope in (MARK + 'local', MARK + 'other')
            and row[2:5] == slot and type(row.size) is int and 0 < row.size <= MAX_BODY
            and type(row.digest) is str and len(row.digest) == 64, 'unexpected reference')
    return row


def verify_body(row, data):
    require(type(data) is bytes and len(data) == row.size and data.startswith(MARK.encode())
            and sha(data) == row.digest, 'wrong original bytes')


def source_cost(batch):
    require(type(batch) is tuple and len(batch) == len(LAYOUT), 'source count')
    cost = Counter()
    for slot, (row, data) in zip(LAYOUT, batch):
        checked(row, slot, batch[0][0].subject)
        require(row.scope == batch[0][0].scope, 'mixed scope')
        verify_body(row, data)
        cost[row.role] += row.size + len(row.encode())
    return cost


class Image(NamedTuple):
    records: dict
    objects: dict


class Sizes(NamedTuple):
    logical: Counter
    manifests: Counter
    unique: Counter
    index: Counter

    @property
    def baseline(self):
        return self.logical + self.manifests

    @property
    def stored(self):
        return self.unique + self.manifests + self.index


def rows(subject, lines):
    require(type(lines) is tuple and len(lines) == len(LAYOUT), 'inventory count')
    for slot, line in zip(LAYOUT, lines):
        require(type(line) is bytes and 0 < len(line) <= MAX_ROW, 'metadata limit')
        fields = json.loads(line)
        require(type(fields) is list and len(fields) == len(Ref._fields), 'reference shape')
        row = checked(Ref(*fields), slot, subject)
        require(row.encode() == line, 'noncanonical reference')
        yield row


def measure(image):
    """Count every logical association. Charge a shared key only at its first reference."""
    require(len(image.records) <= len(SUBJECTS) and len(image.objects) <= len(SUBJECTS) * len(LAYOUT),
            'inventory limit')
    sizes = Sizes(Counter(), Counter(), Counter(), Counter())
    seen = set()
    for subject, lines in image.records.items():
        scope = None
        for row in rows(subject, lines):
            scope = scope or row.scope
            require(scope == row.scope, 'mixed scope')
            key = row.key()
            verify_body(row, image.objects.get(key))
            sizes.logical[row.role] += row.size
            sizes.manifests[row.role] += len(row.encode())
            if key not in seen:
                sizes.unique[row.role] += row.size
                sizes.index[row.role] += len(key)
                seen.add(key)
    require(seen == image.objects.keys(), 'unexpected object')
    return sizes


def fingerprint(lines):
    return sha(b''.join(lines))


def verify(image, expected):
    sizes = measure(image)
    require({k: fingerprint(v) for k, v in image.records.items()} == expected, 'wrong inventory')
    return sizes


# Frozen test expectations outside both sides of the transfer. Each pins all
# 18 ordered rows (including hashes of the originals). No claim of authenticity.
SHARED = ('ceda4ce1e576ef3b7d289201a12865ac3812080f53ff82b617ffb26aeb5a77d1',
          '1e9dfd1c1b7e6849ef25f69727f7829e3ba652ba0efa64217abf96def638b891')
DISTINCT = ('f705f5017679d98c350d46e828b9806493e9cb64d17d88ad81dd515c616dde21',
            'd84728cfcddd3b4e7d0f7c91430c1cc13a99220b6d73023dbea810523556eb4a')
ISOLATED = (SHARED[0], '616a826fe52e10543c9160916acc00ae1fc28ec09ee8bccf6dee134024170f47')


class Desk:
    """The source, receiver and independent index have separate lifetimes."""
    def __init__(self, pins=SHARED):
        require(pins in (SHARED, DISTINCT, ISOLATED), 'unknown synthetic pattern')
        self.pins = pins
        self.image = Image({}, {})
        self.expected = {}
        self.sent = Counter()
        self.peak = Counter()

    def send(self, batch):
        source = source_cost(batch)
        before = verify(self.image, self.expected)
        subject = batch[0][0].subject
        lines = tuple(row.encode() for row, _ in batch)
        identity = self.pins[SUBJECTS.index(subject)]
        require(fingerprint(lines) == identity, 'unexpected finalization identity')
        extra = {}
        growth = Counter()
        repeat = subject in self.expected
        if repeat:
            require(identity == self.expected[subject], 'finalization identity conflict')
        else:
            for row, data in batch:
                key = row.key()
                growth[row.role] += len(row.encode())
                if key not in self.image.objects and key not in extra:
                    extra[key] = (row.role, data)
                    growth[row.role] += len(key) + row.size
        target = before.stored + growth
        require(target <= QUOTA and target.total() <= STORE_LIMIT, 'destination budget')
        working = source + target
        require(working.total() <= WORK_LIMIT, 'workspace budget')
        if working.total() > self.peak.total():
            self.peak = working
        if repeat:
            return Counter()

        # Copy each distinct body and key once. Copy all association rows.
        sent = Counter()

        def move(role, data):
            copied = memoryview(data).tobytes()
            self.sent[role] += len(copied)
            sent[role] += len(copied)
            return copied

        objects = self.image.objects.copy()
        for key, (role, data) in extra.items():
            received = move(role, key)
            objects[received] = move(role, data)
        received = tuple(move(row.role, line) for (row, _), line in zip(batch, lines))
        staged = Image({**self.image.records, subject: received}, objects)
        expected = {**self.expected, subject: identity}
        require(verify(staged, expected).stored == target and sent == growth, 'transfer mismatch')
        self.image, self.expected = staged, expected
        return sent


def project(pairs_per_month, pair_bytes):
    """Twelve months, independent cohorts, no assumed reuse between pairs."""
    require(type(pairs_per_month) is int and 0 <= pairs_per_month <= 100
            and type(pair_bytes) is int and 0 <= pair_bytes <= STORE_LIMIT, 'projection bounds')
    return 12 * pairs_per_month * pair_bytes


def demonstrate(shared):
    desk = Desk(SHARED if shared else DISTINCT)
    initial = desk.send(fixture('A', shared))
    increment = desk.send(fixture('B', shared))
    repeat = desk.send(fixture('B', shared))
    sizes = verify(desk.image, desk.expected)
    return dict(logical=sizes.logical, manifests=sizes.manifests, baseline=sizes.baseline,
                unique=sizes.unique, index=sizes.index, stored=sizes.stored, first=initial,
                incremental=increment, repeat=repeat, peak=desk.peak, remaining=QUOTA - sizes.stored)
