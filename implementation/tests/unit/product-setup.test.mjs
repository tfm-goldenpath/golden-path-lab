// Isolated Git fixtures. The npm double inspects the exact context and fails
// deliberately. A successful real installation is a separate integration test.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {execFileSync, spawnSync} from 'node:child_process';
import {tmpdir} from 'node:os';
import {dirname, join, resolve} from 'node:path';

const repo = resolve(import.meta.dirname, '../../..');
const files = [
  'bin/deliver', 'src/run-delivery.sh', 'src/setup.mjs', 'src/preflight.mjs',
  'src/consumer.mjs', 'src/consumer-profiles.mjs', 'src/delivery-source.mjs',
  'src/validate-sbom-schema.mjs', 'implementation/versions.env',
  'implementation/tooling/package.json', 'implementation/tooling/package-lock.json',
];

function fixture(t, interrupt = false) {
  const root = fs.mkdtempSync(join(tmpdir(), 'product setup '));
  t.after(() => fs.rmSync(root, {recursive:true, force:true}));
  const engine = join(root, 'engine'), tools = join(root, 'tools');
  const home = join(root, 'home'), scratch = join(root, 'tmp');
  const tooling = join(engine, 'implementation/tooling'), marker = join(root, 'calls');
  for (const dir of [tools, home, scratch]) fs.mkdirSync(dir);
  for (const path of files) {
    fs.cpSync(join(repo, path), join(engine, path));
    if (path.startsWith('implementation/')) fs.chmodSync(join(engine, path), 0o644);
  }
  const env = {HOME:home, TMPDIR:scratch, PATH:[tools, dirname(process.execPath), '/usr/bin', '/bin'].join(':'),
    GIT_CONFIG_GLOBAL:'/dev/null', GIT_CONFIG_NOSYSTEM:'1'};
  const git = (...args) => execFileSync('git', ['-c', 'user.name=Setup fixture',
    '-c', 'user.email=setup@example.invalid', ...args], {cwd:engine, env});
  git('init', '-q', '--template=', '--object-format=sha1');
  git('add', '--', ...files);
  git('commit', '-qm', 'Isolated setup inputs');
  const npmVersion = fs.readFileSync(join(engine, 'implementation/versions.env'), 'utf8')
    .match(/^NPM_VERSION=([\d.]+)$/m)[1];
  const manifest = JSON.parse(fs.readFileSync(join(tooling, 'package.json')));
  const lock = JSON.parse(fs.readFileSync(join(tooling, 'package-lock.json')));
  delete manifest.dependencies['@devcontainers/cli'];
  delete lock.packages[''].dependencies['@devcontainers/cli'];
  delete lock.packages['node_modules/@devcontainers/cli'];

  // Pass only synthetic canaries, never ambient credentials, into the CLI.
  const canary = 'SETUP_DECOY_237';
  fs.writeFileSync(join(tools, 'npm'), `#!/usr/bin/env node
const fs = require('node:fs'), assert = require('node:assert/strict');
const args = process.argv.slice(2);
if (args[0] === '--version') {
  assert.deepEqual(args, ['--version', '--prefix', process.cwd()]);
  console.log(${JSON.stringify(npmVersion)});
  process.exit(0);
}
const log = ${JSON.stringify(marker)};
fs.appendFileSync(log, process.cwd() + '\\n');
assert.deepEqual(args, ['ci', '--ignore-scripts', '--no-audit', '--no-fund', '--prefix', process.cwd()]);
assert.deepEqual(fs.readdirSync('.').sort(), ['package-lock.json', 'package.json']);
assert.notEqual(process.env.HOME, ${JSON.stringify(home)});
assert.equal(process.env.HOME, require('node:path').dirname(process.cwd()));
assert.equal(process.env.TMPDIR, process.env.HOME);
assert.equal(process.env.npm_config_cache, process.env.HOME + '/cache');
assert(!JSON.stringify(process.env).includes(${JSON.stringify(canary)}));
for (const name of ['package.json', 'package-lock.json']) {
  const stat = fs.lstatSync(name);
  assert(stat.isFile() && stat.nlink === 1);
}
assert.deepEqual(JSON.parse(fs.readFileSync('package.json')), ${JSON.stringify(manifest)});
assert.deepEqual(JSON.parse(fs.readFileSync('package-lock.json')), ${JSON.stringify(lock)});
fs.mkdirSync('node_modules');
fs.writeFileSync('node_modules/partial', 'incomplete');
fs.appendFileSync(log, 'inspected\\n');
if (${interrupt}) {
  process.on('SIGTERM', () => {
    fs.appendFileSync(log, 'child stopped\\n');
    process.exit(0);
  });
  setTimeout(() => process.exit(87), 1500);
  process.kill(process.ppid, 'SIGTERM');
} else process.exit(87);
`, {mode:0o700});

  function run(args = [], checkout = engine) {
    const r = spawnSync('bash', [join(checkout, 'bin/deliver'), 'setup', ...args], {
      cwd:root, encoding:'utf8', timeout:8000,
      env:{...env, NPM_TOKEN:canary, GH_TOKEN:canary, OPENAI_API_KEY:canary,
        NODE_PATH:canary, npm_config_registry:canary, NPM_CONFIG_USERCONFIG:canary},
    });
    assert.ifError(r.error);
    assert.equal(r.signal, null);
    assert.notEqual(r.status, 0, 'setup reported success');
    assert.doesNotMatch(r.stdout + r.stderr, /SETUP_DECOY_237/);
    assert.deepEqual(fs.readdirSync(scratch), []);
    return r;
  }
  function reject(args, checkout) {
    const r = run(args, checkout);
    assert.equal(fs.existsSync(marker), false, 'invalid input reached npm ci');
    return r;
  }
  return {root, engine, tooling, home, marker, canary, git, run, reject};
}

test('only the two projected manifests reach npm, and failed setup retires partial installation', t => {
  const {root, engine, tooling, home, marker, canary, run} = fixture(t);
  const decoys = [join(engine, 'package.json'), join(engine, '.env'), join(tooling, '.npmrc'), join(home, '.npmrc')];
  for (const path of decoys) {
    fs.writeFileSync(path, canary);
    fs.utimesSync(path, 1, 2);
  }
  fs.symlinkSync(join(root, 'absent'), join(tooling, 'unrelated'));
  const before = fs.readdirSync(tooling).sort();
  const result = run();
  assert.ok(fs.existsSync(marker), result.stderr);
  const [stage, ...checks] = fs.readFileSync(marker, 'utf8').trimEnd().split('\n');
  assert.deepEqual(checks, ['inspected'], result.stderr);
  assert.equal(fs.existsSync(stage), false);
  assert.deepEqual(fs.readdirSync(tooling).sort(), before);
  for (const path of decoys) assert.equal(fs.statSync(path).atimeMs, 1000);
});

test('setup rejects arguments, noncanonical roots, aliases and uncommitted inputs before npm ci', t => {
  const {root, engine, tooling, reject} = fixture(t);
  for (const args of [['--consumer', engine], ['--tools-only'], ['unexpected']])
    assert.equal(reject(args).status, 2);
  const alias = join(root, 'alias');
  fs.symlinkSync(engine, alias);
  reject([], alias);
  const lock = join(tooling, 'package-lock.json'), saved = join(root, 'saved');
  fs.linkSync(lock, saved);
  reject();
  fs.unlinkSync(saved);
  fs.renameSync(lock, saved);
  reject();
  fs.symlinkSync(saved, lock);
  reject();
  fs.unlinkSync(lock);
  fs.renameSync(saved, lock);
  fs.renameSync(tooling, saved);
  fs.symlinkSync(saved, tooling);
  reject();
  fs.unlinkSync(tooling);
  fs.renameSync(saved, tooling);
  fs.chmodSync(lock, 0o755);
  reject();
  fs.chmodSync(lock, 0o644);
  fs.appendFileSync(lock, '\n');
  reject();
});

test('setup protects existing dependencies and rejects an inconsistent committed lock', t => {
  const {tooling, git, reject} = fixture(t);
  const modules = join(tooling, 'node_modules'), sentinel = join(modules, 'mine');
  fs.mkdirSync(modules);
  fs.writeFileSync(sentinel, 'existing');
  reject();
  assert.equal(fs.readFileSync(sentinel, 'utf8'), 'existing');
  fs.unlinkSync(sentinel);
  fs.rmdirSync(modules);
  const file = join(tooling, 'package-lock.json');
  const lock = JSON.parse(fs.readFileSync(file));
  lock.packages['node_modules/ajv'].version = '0.0.0';
  fs.writeFileSync(file, JSON.stringify(lock));
  git('commit', '-qam', 'Synthetic inconsistent Ajv lock');
  reject();
});

test('setup waits for the interrupted installer and removes partial staging', t => {
  const {tooling, marker, run} = fixture(t, true);
  const before = fs.readdirSync(tooling);
  const result = run();
  assert.match(result.stderr, /SIGTERM/);
  const [stage, ...checks] = fs.readFileSync(marker, 'utf8').trimEnd().split('\n');
  assert.deepEqual(checks, ['inspected', 'child stopped']);
  assert.equal(fs.existsSync(stage), false);
  assert.deepEqual(fs.readdirSync(tooling), before);
});

test('setup rejects alternate shell assignments in committed version pins', t => {
  const {engine, git, reject} = fixture(t);
  fs.appendFileSync(join(engine, 'implementation/versions.env'), '\n export NPM_VERSION=0.0.0\n');
  git('commit', '-qam', 'Ambiguous pin');
  reject();
});
