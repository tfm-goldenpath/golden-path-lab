"""Offline three-way comparison of one committed consumer and two engine templates."""
import argparse
import json
from pathlib import Path
import subprocess

from inventory import consumer_profile
from upgrade_git import Invalid, Repository, SHA

SCHEMA = 'consumer-upgrade/v1'
PIN = 'golden-path.json'
WORKFLOW = '.github/workflows/ci.yml'
FIXED = ('service/Dockerfile', 'service/.dockerignore')


def classify(base, local, target):
    if None in (base, local, target):
        return 'missing'
    if local == target:
        return 'unchanged' if target == base else 'aligned'
    if local == base:
        return 'update'
    return 'local' if base == target else 'conflict'


def compare(pin, target, fixed, before, consumer, after):
    files = {PIN: 'unchanged' if pin == target else 'update'}
    for path in fixed:
        files[path] = classify(before.get(path), consumer.get(path), after.get(path))
    workflow = dict(path=WORKFLOW, action='review-only',
                    comparison=classify(before.get(WORKFLOW), consumer.get(WORKFLOW), after.get(WORKFLOW)),
                    differsFromTarget=consumer.get(WORKFLOW) != after.get(WORKFLOW))
    states = set(files.values())
    if 'missing' in states:
        status = 'incomplete'
    elif states & {'local', 'conflict'}:
        status = 'review'
    elif 'update' in states:
        status = 'plan'
    else:
        status = 'current'
    return dict(files=files, workflow=workflow, status=status)


def configuration(file):
    def unique(pairs):
        if len(dict(pairs)) != len(pairs):
            raise Invalid('invalid-config', PIN)
        return dict(pairs)

    if file is None:
        raise Invalid('missing', PIN)
    try:
        config = json.loads(file.data.decode(), object_pairs_hook=unique)
        if isinstance(config, dict):
            return config, consumer_profile(config)
    except (ValueError, RecursionError):
        pass
    raise Invalid('invalid-config', PIN)


def capture(root, path, expected, report):
    engine, repo = Repository(root), Repository(path)
    if engine.root in (repo.root, *repo.root.parents) or repo.root in engine.root.parents:
        raise Invalid('separate-repositories')
    if expected is not None and (not SHA.fullmatch(expected) or expected != engine.head):
        raise Invalid('target-mismatch')
    current = repo.files(repo.head, [PIN])
    config, profile = configuration(current.get(PIN))
    if engine.origin != config['engine']['repository']:
        raise Invalid('engine-origin')
    if repo.origin is not None and repo.origin != config['repository']:
        raise Invalid('consumer-origin')
    pin = config['engine']['commit']
    report.update(profile=config['schema'], base=pin, target=engine.head, consumer=repo.head,
                  origin='matches-local-url' if repo.origin else 'unverified')
    engine.history(pin)
    fixed = (*FIXED, 'service/pom.xml') if profile == 'java' else FIXED
    names = (*fixed, WORKFLOW)
    prefix = f'templates/{profile}-http/'
    before = engine.files(pin, names, prefix)
    after = engine.files(engine.head, names, prefix)
    current.update(repo.files(repo.head, names))
    engine.verify(after, names, prefix)
    repo.verify(current, (PIN, *names))
    report.update(compare(pin, engine.head, fixed, before, current, after))
    if report['status'] == 'incomplete':
        report['reason'] = 'missing-file'
    return current, after


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid('arguments')


def command(root, args):
    parser = Parser(prog='maintenance.py plan-consumer', allow_abbrev=False, description=__doc__)
    parser.add_argument('--consumer', required=True, type=Path)
    parser.add_argument('--target', help='Require this full commit at engine HEAD')
    parser.add_argument('--json', action='store_true')
    report = dict(schema=SCHEMA, status='incomplete', files={})
    try:
        options = parser.parse_args(args)
        capture(root, options.consumer, options.target, report)
    except Invalid as exc:
        report.update(status='incomplete', reason=exc.reason)
        if exc.path:
            report['files'][exc.path] = exc.reason
    except (OSError, ValueError, RuntimeError, KeyError, subprocess.SubprocessError):
        report.update(status='incomplete', reason='inaccessible-input')
    if report.get('reason') in ('base-history', 'base-commit', 'indirect-history'):
        report['next'] = 'Review the prior pin and obtain complete ancestor history outside this tool.'
    print(json.dumps(report, sort_keys=True))
    return {'current':0, 'plan':1, 'review':1, 'incomplete':2}[report['status']]
