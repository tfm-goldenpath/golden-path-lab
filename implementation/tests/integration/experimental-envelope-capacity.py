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
    # Allow for simultaneous growth on each physical filesystem. The pair
    # shares the scanner snapshot but adds a second build, layers and receipts.
    budgets = {}
    locations = [(os.getcwd(), 5), (tempfile.gettempdir(), 1), (docker, 10 if profile == 'pair' else 8)]
    for location, growth in locations:
        device = os.stat(location).st_dev
        budgets[device] = budgets.get(device, 0) + growth
        if device not in points:
            fs = os.statvfs(location)
            points[device] = {'paths': [], 'freeBytes': fs.f_bavail * fs.f_frsize, 'freeInodes': fs.f_favail}
        points[device]['paths'].append(location)
    if checkpoint == 'before':
        for device, fs in points.items():
            if fs['freeBytes'] < (3 + budgets[device]) * 1024**3 or fs['freeInodes'] < 50000:
                raise RuntimeError('Insufficient space or inodes for isolated development trial')
    cgroups = {}
    for name in ('cpu.max', 'memory.max', 'memory.current'):
        limit = Path('/sys/fs/cgroup') / name
        if limit.is_file():
            cgroups[name] = limit.read_text().strip()
    mem = Path('/proc/meminfo').read_text().splitlines()
    available = int(next(line.split()[1] for line in mem if line.startswith('MemAvailable:')))
    return {'cpus': len(os.sched_getaffinity(0)), 'availableKiB': available, 'profile': profile, 'checkpoint': checkpoint, 'filesystems': list(points.values()), 'cgroup': cgroups}


if __name__ == '__main__':
    profile, checkpoint = sys.argv[1:]
    print(json.dumps(measure(profile, checkpoint), separators=(',', ':')))
