"""Synthetic package revisions for isolated dependency tests."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import re

SNAPSHOT_FORMAT = '%Y%m%dT%H%M%SZ'


def next_ubuntu_snapshot(pins, days=1):
    latest = max(datetime.strptime(pin['snapshot'], SNAPSHOT_FORMAT).replace(tzinfo=timezone.utc)
                 for pin in pins.values() if pin['ecosystem'] == 'deb')
    return (latest + timedelta(days=days)).strftime(SNAPSHOT_FORMAT)


def advance(old, snapshot=None, steps=1):
    version = re.sub(r'[0-9]+$', lambda m: str(int(m[0]) + steps), old['version'])
    result = dict(old, version=version)
    if old['ecosystem'] == 'deb':
        if snapshot is None:
            raise ValueError('Synthetic Ubuntu updates require a snapshot')
        # Equivalent snapshots expose the same bytes for the same package and version.
        result.update(snapshot=snapshot,
                      hashes={p: sha256((p + version).encode()).hexdigest() for p in old['packages']})
    return result
