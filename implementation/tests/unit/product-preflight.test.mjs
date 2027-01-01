// Read-only CLI boundaries. No delivery, npm installation or daemon.
import test from 'node:test';
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import fs from 'node:fs';
import {tmpdir} from 'node:os';
import {join, resolve} from 'node:path';

const repo = resolve(import.meta.dirname, '../../..');
const run = (args, cwd = tmpdir()) => spawnSync('bash', [join(repo, 'bin/deliver'), ...args],
  {cwd, encoding: 'utf8'});

test('preflight is explicit and invalid arguments never select fixed delivery', t => {
  const d = fs.mkdtempSync(join(tmpdir(), 'product arguments '));
  t.after(() => fs.rmSync(d, {recursive: true, force: true}));
  fs.symlinkSync(repo, join(d, 'alias'));
  assert.match(run(['--help']).stdout, /preflight \[--tools-only\] \[--consumer PATH\]/);
  for (const args of [['--consumer'], ['--consumer', ''], ['--consumer', '--tools-only'],
    ['--consumer', d, '--consumer', d], ['--tools-only', '--tools-only'], ['--consumer', 'alias'],
    ['--evidence-mode', 'development'], ['--admission-backend', 'kyverno'], ['anything']]) {
    const result = run(['preflight', ...args], d);
    assert.equal(result.status, 2, result.stderr);
    assert.doesNotMatch(result.stdout, /PASS/);
  }
  assert.equal(run(['check']).status, 2);
  assert.equal(run(['check', '--tools-only']).status, 2);
  assert.equal(run(['preflight', '--consumer', d], d).status, 1);
  assert.deepEqual(fs.readdirSync(d), ['alias']);
});
