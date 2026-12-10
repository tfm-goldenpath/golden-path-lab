import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import test from 'node:test';
import {changeInventory, fixtureBytes} from '../integration/experimental-envelope-evidence.mjs';

const hash = data => createHash('sha256').update(data).digest('hex');
const kinds = ['signature','sbom','provenance','results'];
const evidence = Object.fromEntries(kinds.map(kind => [kind, {envelopeSha256:hash(kind)}]));
const layers = kinds.map(kind => ({mediaType:'application/vnd.dsse.envelope.v1+json',
  digest:'sha256:' + evidence[kind].envelopeSha256, size:kind.length}));
const original = Buffer.from(JSON.stringify({schemaVersion:2, mediaType:'application/vnd.oci.image.manifest.v1+json',
  config:{digest:'sha256:' + hash('{}')}, layers}, null, 2));
const digest = 'sha256:' + hash(original);
const variants = fixtureBytes(original, digest, evidence);
const tag = 'http://127.0.0.1:1234/v2/local/manifests/fixture.att';

function registry() {
  const state = {bytes:original, writes:0};
  state.request = async (url, opts) => {
    assert.equal(url, tag);
    assert.equal(opts.redirect, 'error');
    if (opts.method === 'PUT') {
      state.writes++;
      assert.equal(opts.headers['If-Match'], '"sha256:' + hash(state.bytes) + '"');
      state.bytes = opts.body;
      return new Response(null, {status:201});
    }
    return new Response(state.bytes);
  };
  return state;
}

test('fixture changes layer descriptors only and restores the exact original bytes', async () => {
  const state = registry();
  for (const [index, kind] of kinds.entries()) {
    const result = await changeInventory(tag, variants, 'omit-' + kind, state.request);
    assert.equal(result.originalRestored, false);
    assert.deepEqual(JSON.parse(state.bytes).layers, layers.filter((_, n) => n !== index));
  }
  await changeInventory(tag, variants, 'duplicate', state.request);
  assert.deepEqual(JSON.parse(state.bytes).layers, [...layers, layers[3]]);
  await changeInventory(tag, variants, 'reverse', state.request);
  assert.deepEqual(JSON.parse(state.bytes).layers, [...layers].reverse());
  await assert.rejects(changeInventory(tag, variants, 'check', state.request), /not restored/);
  const restored = await changeInventory(tag, variants, 'restore', state.request);
  assert.ok(restored.originalRestored);
  assert.equal(restored.classicManifestDigest, digest);
  assert.deepEqual(state.bytes, original);
  const writes = state.writes;
  await changeInventory(tag, variants, 'check', state.request);
  assert.equal(state.writes, writes);
});

test('a different original, altered selection or unknown current tag cannot be overwritten', async () => {
  assert.throws(() => fixtureBytes(original, 'sha256:' + hash('other'), evidence), /publication receipt/);
  assert.throws(() => fixtureBytes(original, digest, {...evidence, results:evidence.sbom}), /selected identities/);
  const state = registry();
  state.bytes = Buffer.from('another candidate');
  for (const operation of ['omit-results', 'restore']) {
    await assert.rejects(changeInventory(tag, variants, operation, state.request), /Foreign inventory/);
  }
  assert.equal(state.writes, 0);
});

test('detects an intervening registry write and a changed readback', async () => {
  for (const interrupt of [2,3]) {
    const state = registry();
    let reads = 0;
    const request = async (url, opts) => {
      if (!opts.method && ++reads === interrupt) state.bytes = Buffer.from('unknown');
      return state.request(url, opts);
    };
    await assert.rejects(changeInventory(tag, variants, 'omit-sbom', request),
      interrupt === 2 ? /changed before write/ : /readback differs/);
    assert.equal(state.writes, interrupt === 2 ? 0 : 1);
  }
});
