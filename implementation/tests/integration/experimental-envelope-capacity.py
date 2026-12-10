"""Measure free space once per filesystem at a development trial boundary."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def measure(profile, checkpoint):
    docker = subprocess.check_output(['docker', 'info', '--format', '{{.DockerRootDir}}'], text=True).strip()
    points = {}
    for location in (os.getcwd(), tempfile.gettempdir(), docker):
        device = os.stat(location).st_dev
        if device not in points:
            fs = os.statvfs(location)
            points[device] = {'paths': [], 'freeBytes': fs.f_bavail * fs.f_frsize, 'freeInodes': fs.f_favail}
        points[device]['paths'].append(location)
    cgroups = {}
    for name in ('cpu.max', 'memory.max'):
        limit = Path('/sys/fs/cgroup') / name
        if limit.is_file():
            cgroups[name] = limit.read_text().strip()
    return {'profile': profile, 'checkpoint': checkpoint, 'filesystems': list(points.values()), 'cgroup': cgroups}


if __name__ == '__main__':
    profile, checkpoint = sys.argv[1:]
    print(json.dumps(measure(profile, checkpoint), separators=(',', ':')))
