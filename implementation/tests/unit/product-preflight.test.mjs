// Read-only CLI boundaries. No delivery, npm installation or daemon.
import test from 'node:test';
import assert from 'node:assert/strict';
import {execFileSync, spawnSync} from 'node:child_process';
import fs from 'node:fs';
import {tmpdir} from 'node:os';
import {captureDeliverySource, deliverySources} from '../../../src/delivery-source.mjs';
import {dirname, join, resolve} from 'node:path';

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

test('fixed selection ignores only generated directories and still requires committed sources', t => {
  const root = fs.mkdtempSync(join(tmpdir(), 'fixed inputs '));
  t.after(() => fs.rmSync(root, {recursive:true, force:true}));
  const git = (...args) => execFileSync('git', ['-C',root,'-c','user.name=Fixture',
    '-c','user.email=test@example.invalid',...args]);
  const service = join(root, 'implementation/services/quotes-node');
  const write = (name, data = '') => {
    fs.mkdirSync(dirname(name), {recursive:true});
    fs.writeFileSync(name, data);
  };
  for (const name of deliverySources) {
    const path = resolve(root, 'implementation', name);
    write(/\.(json|env|sh)$/.test(path) ? path : join(path, 'input'));
  }
  write(join(root, '.github/workflows/ci.yml'));
  write(join(root, 'outside.txt'));
  write(join(root, 'src/check-environment.sh'), 'echo REACHED_TOOLS\n');
  for (const name of ['bin/deliver','src/run-delivery.sh','src/preflight.mjs','src/consumer.mjs',
    'src/consumer-profiles.mjs','src/delivery-source.mjs','src/validate-sbom-schema.mjs'])
    fs.copyFileSync(join(repo,name), join(root,name));
  git('init','-q','--template=','--object-format=sha1');
  git('add','-f','--','.');
  git('commit','-qm','Fixed fixture');
  function probe(ok) {
    const result = spawnSync('bash',[join(root,'bin/deliver'),'preflight','--tools-only'],
      {cwd:tmpdir(),encoding:'utf8'});
    assert.equal(result.status, ok ? 0 : 1, result.stderr);
    assert.equal(result.stdout.includes('REACHED_TOOLS'),ok);
  }
  const expected = captureDeliverySource(join(root, 'implementation'));
  write(join(service, 'node_modules/.package-lock.json'), '{}');
  write(join(service, '.tools/bin/tool'));
  write(join(service, '__pycache__/generated.pyc'));
  assert.deepEqual(captureDeliverySource(join(root,'implementation')), expected);
  probe(true);
  // Fixed delivery additionally requires no tracked diff across the repository.
  write(join(root, 'outside.txt'), 'edited');
  assert.equal(spawnSync('git',['-C',root,'diff','--quiet','HEAD','--','.']).status,1);
  probe(true);
  for (const name of ['node_modules','.tools','__pycache__']) {
    const dir = join(service,name);
    fs.renameSync(dir,join(root,'generated'));
    fs.symlinkSync(join(root,'generated'),dir);
    probe(false);
    fs.unlinkSync(dir);
    fs.renameSync(join(root,'generated'),dir);
  }
  const input = join(service,'input');
  fs.unlinkSync(input);
  probe(false);
  write(input, 'edited');
  probe(false);
  write(input);
  fs.chmodSync(input,0o755);
  probe(false);
  fs.chmodSync(input,0o644);
  write(join(service, 'untracked'));
  probe(false);
  fs.unlinkSync(join(service, 'untracked'));
  git('add','-f','--','implementation/services/quotes-node/node_modules/.package-lock.json');
  git('commit','-qm','Unexpected tracked file under generated directory');
  probe(false);
});
