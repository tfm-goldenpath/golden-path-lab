import test from 'node:test';
import assert from 'node:assert/strict';
import {cpSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, renameSync, rmSync, symlinkSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {spawnSync} from 'node:child_process';

// Each query is a fresh process, with no package or resolver cache from earlier imports.
test('preflight checks pinned schema dependencies locally before loading JavaScript', t => {
  const root = mkdtempSync(join(tmpdir(), 'schema-preflight-'));
  t.after(() => rmSync(root, {recursive:true, force:true}));
  const engine = join(root, 'engine');
  const tooling = join(engine, 'implementation/tooling');
  const modules = join(tooling, 'node_modules');
  const schemas = join(engine, 'implementation/schemas/cyclonedx-1.7');
  const copy = path => cpSync(new URL('../../../' + path, import.meta.url), join(engine, path), {recursive:true});
  copy('src/validate-sbom-schema.mjs');
  copy('implementation/schemas/cyclonedx-1.7');
  copy('implementation/tooling/package.json');
  copy('implementation/tooling/package-lock.json');
  for (const path of Object.keys(JSON.parse(readFileSync(join(tooling, 'package-lock.json'))).packages)) {
    if (path && path !== 'node_modules/@devcontainers/cli') copy('implementation/tooling/' + path);
  }
  const run = () => spawnSync(process.execPath, ['--input-type=module', '-e',
    "import {checkLocalSchema} from './engine/src/validate-sbom-schema.mjs'; checkLocalSchema()"],
    {cwd:root, encoding:'utf8'});
  const good = run();
  assert.equal(good.status, 0, good.stderr);
  assert.equal(good.stdout, '');
  assert.deepEqual(readdirSync(root), ['engine']);
  function reject(pattern) {
    const r = run();
    assert.equal(r.status, 1, r.stdout + r.stderr);
    assert.match(r.stderr, pattern);
    assert.doesNotMatch(r.stderr, /DECOY_EXECUTED/);
  }
  function substitute(path, transform, pattern) {
    const bytes = readFileSync(path);
    writeFileSync(path, transform(bytes));
    reject(pattern);
    writeFileSync(path, bytes);
  }
  substitute(join(schemas, 'LICENSE'), () => 'edited', /Schema integrity mismatch/);
  substitute(join(schemas, 'lock.json'), bytes => {
    const lock = JSON.parse(bytes);
    delete lock.files.LICENSE;
    return JSON.stringify(lock);
  }, /schema lock/i);
  substitute(join(tooling, 'package-lock.json'), bytes => {
    const lock = JSON.parse(bytes);
    lock.packages['node_modules/ajv'].version = '0.0.0';
    return JSON.stringify(lock);
  }, /ajv/);

  // A local package.json alone is not proof of local resolution.
  writeFileSync(join(root, 'outside.js'), "throw new Error('DECOY_EXECUTED')");
  substitute(join(modules, 'ajv/package.json'), bytes =>
    JSON.stringify({...JSON.parse(bytes), main:join(root, 'outside.js')}), /local schema dependency/i);

  // Even the first direct package must not run when a plugin or transitive is missing.
  writeFileSync(join(modules, 'ajv/dist/ajv.js'), "throw new Error('DECOY_EXECUTED')");
  for (const name of ['ajv', 'ajv-formats', 'ajv-formats-draft2019', 'fast-uri']) {
    const local = join(modules, name);
    substitute(join(local, 'package.json'), bytes =>
      JSON.stringify({...JSON.parse(bytes), version:'0.0.0'}), /Unpinned schema validator/);
    const outer = join(root, 'node_modules', name);
    mkdirSync(join(root, 'node_modules'), {recursive:true});
    renameSync(local, outer);
    reject(/local schema dependency/i);
    symlinkSync(outer, local);
    reject(/local schema dependency/i);
    rmSync(local);
    renameSync(outer, local);
  }
});
