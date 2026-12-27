"""Opt-in, offline upper bound for two reads of one fixed synthetic Maven graph."""
import hashlib
import json
from pathlib import Path
import runpy
import sys
from types import MappingProxyType
from typing import NamedTuple

graph = runpy.run_path(str(Path(__file__).with_name('maven-resolution.py')))['graph']
# Pin the project, ordered identities, lengths and SHA-256 values independently of replies.
FIXTURE = 'e505dfca218225ba8a2fa27e19c9954a94c40e61f7d1742fbc0aa2daad7a479b'
TTL = 60  # synthetic seconds, exclusive
BUDGET = 3072  # logical body bytes, including sidecars
ORIGIN, CONTEXT = 'fixture', 'trusted-release'


class Key(NamedTuple):
    origin: str
    context: str
    path: str  # includes group, artifact, exact version and type for immutable objects
    digest: str


class Pair(NamedTuple):
    status: int
    body: bytes
    checksum_status: int | None
    checksum: bytes

    def valid(self, key):
        return (self.status == self.checksum_status == 200 and
                type(self.body) is bytes and type(self.checksum) is bytes and
                hashlib.sha256(self.body).hexdigest() == key.digest and
                hashlib.sha1(self.body).hexdigest().encode() == self.checksum)

    def size(self):
        return len(self.body) + len(self.checksum)


class Read(NamedTuple):
    key: Key
    pair: Pair
    hit: bool


def fixture():
    project, files = graph()
    identities = [(p, len(b), hashlib.sha256(b).hexdigest()) for p, b in files.items()]
    encoded = json.dumps([project, identities], separators=(',', ':')).encode()
    if hashlib.sha256(encoded).hexdigest() != FIXTURE:
        raise ValueError('unexpected graph')
    return MappingProxyType({
        Key(ORIGIN, CONTEXT, path, digest):
        Pair(200, files[path], 200, hashlib.sha1(files[path]).hexdigest().encode())
        for path, _, digest in identities
    })


SOURCE = fixture()


def eligible(key):
    return key in SOURCE and key.path.endswith(('.pom', '.jar'))


def trusted_fill(first):
    """Equal empty JARs can belong to distinct keys. Require the exact origin object."""
    return (isinstance(first, tuple) and len(first) == len(SOURCE) and
            all(r.key == key and r.hit is False and r.pair is pair and pair.valid(key)
                for r, (key, pair) in zip(first, SOURCE.items())))


def freeze(first, budget):
    """Only the fixed origin can publish a view. Never copy a reader's output."""
    if not trusted_fill(first):
        return MappingProxyType({})
    entries = {}
    for key, pair in SOURCE.items():
        if eligible(key) and pair.size() <= budget:
            entries[key] = pair
            budget -= pair.size()
    return MappingProxyType(entries)


def read(view=None, *, origin=ORIGIN, context=CONTEXT, incident=None):
    """Replay the same ordered demand. Inject failures at the first mutable lookup."""
    rows = []
    for expected, original in SOURCE.items():
        key = expected._replace(origin=origin, context=context)
        cached = view.get(key) if view and eligible(key) else None
        hit = cached is original and cached.valid(key)
        pair = cached if hit else original
        if incident and key.path.endswith('.xml'):
            pair = {
                '429': Pair(429, b'', None, b''),
                'partial': Pair(200, original.body[:7], None, b''),
                'missing': Pair(200, original.body, 404, b''),
                'mismatch': original._replace(checksum=b'0' * 40),
            }[incident]
        rows.append(Read(key, pair, hit))
        if not pair.valid(key):
            break
    return tuple(rows)


def cost(rows):
    return dict(requests=sum(1 + (r.pair.checksum_status is not None) for r in rows if not r.hit),
                bodyBytes=sum(r.pair.size() for r in rows if not r.hit),
                verified=sum(r.pair.valid(r.key) for r in rows), hits=sum(r.hit for r in rows))


def savings(first, control, candidate, view):
    """Withhold the estimate unless both arms cover and verify the full pinned graph."""
    if not control or not trusted_fill(first):
        return None
    scope = control[0].key
    plan = tuple(k._replace(origin=scope.origin, context=scope.context) for k in SOURCE)
    if (tuple(r.key for r in control) != plan or tuple(r.key for r in candidate) != plan or
            any(r.hit or not r.pair.valid(r.key) for r in control)):
        return None
    for cold, warm in zip(control, candidate):
        if warm.pair != cold.pair or not warm.pair.valid(warm.key):
            return None
        if warm.hit and (not eligible(warm.key) or warm.pair is not SOURCE[warm.key]
                         or view.get(warm.key) is not warm.pair):
            return None
    before, after = cost(first + control), cost(first + candidate)
    return {k: before[k] - after[k] for k in ('requests', 'bodyBytes')}


def compare(*, budget=BUDGET, age=1, withdrawn=False, **scenario):
    if any(type(n) is not int or n < 0 for n in (age, budget)) or budget > BUDGET:
        raise ValueError('invalid model bounds')
    first = read()
    view = freeze(first, budget)
    size = sum(pair.size() for pair in view.values())
    if age >= TTL or withdrawn:
        view = None
    control, candidate = read(**scenario), read(view, **scenario)
    return dict(logicalFillBytes=size, cold=cost(first + control), candidate=cost(first + candidate),
                saved=savings(first, control, candidate, view or {}))


def study():
    return dict(model='synthetic-two-reads', budgetBytes=BUDGET, ttlSeconds=TTL,
                repeated=compare(), empty=compare(budget=0), limited=compare(budget=BUDGET // 2),
                expired=compare(age=TTL), withdrawn=compare(withdrawn=True),
                otherTrust=compare(context='other'), otherOrigin=compare(origin='other'),
                incidents={k: compare(incident=k) for k in ('429', 'partial', 'missing', 'mismatch')})


if __name__ == '__main__':
    if len(sys.argv) != 1:
        raise SystemExit('unexpected arguments')
    print(json.dumps(study(), separators=(',', ':')))
