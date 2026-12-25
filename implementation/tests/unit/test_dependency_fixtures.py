"""Synthetic package revisions and HTTP responses for isolated dependency tests."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from http.client import HTTPResponse
from io import BytesIO
import re
from unittest.mock import Mock

SNAPSHOT_FORMAT = '%Y%m%dT%H%M%SZ'


def response(body, *headers, status=200):
    """Parse the wire bytes with the same HTTP reader as urllib, without a socket."""
    lines = [f'HTTP/1.1 {status} Test', *headers, '', '']
    socket = Mock()
    socket.makefile.return_value = BytesIO('\r\n'.join(lines).encode('ascii') + body)
    result = HTTPResponse(socket)
    result.begin()
    return result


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
