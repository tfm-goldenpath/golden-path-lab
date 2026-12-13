// Test a new OCI serialization of the same authenticated results object.
// Only the already-admitted fixed producer in its live M1 delivery is eligible.
import {createHash} from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import {isDeepStrictEqual} from 'node:util';
import {pathToFileURL} from 'node:url';
import {bytesOf} from '../../../src/download-bundle-inventory.mjs';
import {EVIDENCE_TYPES, prepareEnvelopeAuthorization} from '../../../src/envelope-authorization.mjs';
import {renderEnvelopePolicy} from '../../../src/envelope-policy.mjs';
import {changeInventory, withOwnedFixture} from './experimental-envelope-evidence.mjs';

const hash = bytes => createHash('sha256').update(bytes).digest('hex');
function requireValue(ok, message) { if (!ok) throw new Error(message); }

export function originalResults(directory, expected) {
  const file = path.join(directory, 'envelopes', 'results.envelope.json');
  requireValue(fs.realpathSync(file) === file, 'Unexpected results envelope path');
  const fd = fs.openSync(file, fs.constants.O_RDONLY | fs.constants.O_NOFOLLOW | fs.constants.O_NONBLOCK);
  try {
    const stat = fs.fstatSync(fd);
    requireValue(stat.isFile() && stat.uid === process.getuid() && stat.nlink === 1
      && stat.size > 0 && stat.size <= 16 * 1024 * 1024, 'Unsafe results envelope');
    const raw = fs.readFileSync(fd);
    requireValue(hash(raw) === expected, 'Original results envelope differs from the trusted catalog');
    return raw;
  } finally { fs.closeSync(fd); }
}

function prepareRotation({receipt, catalog, entry}, repacked) {
  const {evidence, ...image} = entry;
  const state = receipt.stateDirectory;
  const settings = {schema:'experimental-envelope-preparation/v1', authority:{
    name:catalog.authority.name, mode:catalog.authority.mode, publicKey:path.join(state, 'development-public-key.pem'),
    trustedRoot:path.join(state, 'local-trusted-root.json')}, policyVersion:catalog.policyVersion,
    admission:catalog.admission, images:[image]};
  const scratch = fs.mkdtempSync(path.join(receipt.privateDirectory, 'rotation-'));
  const file = path.join(scratch, 'results.envelope.json');
  try {
    fs.writeFileSync(file, repacked, {flag:'wx', mode:0o600});
    const associations = Object.fromEntries(Object.keys(EVIDENCE_TYPES).map(kind => [kind, {
      bundle:path.join(state, (kind === 'signature' ? 'image' : kind) + '.bundle.json'),
      envelope:kind === 'results' ? file : path.join(receipt.privateDirectory, 'envelopes', kind + '.envelope.json'),
    }]));
    const next = prepareEnvelopeAuthorization(Buffer.from(JSON.stringify(settings)),
      {images:[{image:image.image, evidence:associations}]}, {workDirectory:scratch});
    const expected = structuredClone(catalog);
    expected.images[0].evidence.results.envelopeSha256 = hash(repacked);
    requireValue(isDeepStrictEqual(expected, next), 'Repreparation changed more than the results envelope identity');
    const render = value => {
      const bytes = Buffer.from(JSON.stringify(value));
      return renderEnvelopePolicy(bytes, hash(bytes), entry.image);
    };
    const first = render(catalog), second = render(next);
    const replacement = structuredClone(first);
    const oldDigest = evidence.results.envelopeSha256;
    requireValue(first.spec.policy.data.split(oldDigest).length === 2, 'Ambiguous results selector');
    replacement.spec.policy.data = replacement.spec.policy.data.replace(oldDigest, hash(repacked));
    requireValue(isDeepStrictEqual(replacement, second), 'Rendered rotation changed a different requirement');
    return {name:first.metadata.name, originalSelection:first.spec.policy.data, nextSelection:second.spec.policy.data};
  } finally {
    if (fs.existsSync(file)) fs.unlinkSync(file);
    fs.rmdirSync(scratch);
  }
}

// Upload precisely one content-addressed blob into the registry selected by
// withOwnedFixture. Ignore ambient redirect or credential configuration.
export async function uploadResults(target, bytes) {
  const digest = 'sha256:' + hash(bytes);
  const prefix = '/v2/' + target.repository + '/blobs/uploads/';
  const request = (url, opts = {}) => fetch(url, {...opts, redirect:'error', signal:AbortSignal.timeout(30000)});
  const start = await request(target.origin + prefix, {method:'POST', body:Buffer.alloc(0)});
  const location = start.headers.get('location');
  await start.body?.cancel();
  requireValue(start.status === 202 && location, 'Registry did not start a results blob upload');
  const upload = new URL(location, target.origin + prefix);
  requireValue(upload.origin === target.origin && !upload.username && !upload.password && !upload.hash
    && upload.pathname.startsWith(prefix) && /^[a-zA-Z0-9_-]+$/.test(upload.pathname.slice(prefix.length)),
  'Unexpected registry upload location');
  upload.searchParams.set('digest', digest);
  const put = await request(upload, {method:'PUT', headers:{'Content-Type':'application/octet-stream'}, body:bytes});
  await put.body?.cancel();
  requireValue(put.status === 201, 'Registry did not store the rotated results blob');
  const stored = await request(target.origin + '/v2/' + target.repository + '/blobs/' + digest);
  requireValue(stored.status === 200 && (await bytesOf(stored, bytes.length)).equals(bytes), 'Results blob readback differs');
  return digest;
}

async function rotate(state, operation) {
  requireValue(['rotate','restore'].includes(operation), 'Expected rotate or restore');
  return withOwnedFixture(state, async context => {
    const {entry, receipt, original, tag, target} = context;
    const oldDigest = entry.evidence.results.envelopeSha256;
    const bytes = Buffer.concat([originalResults(receipt.privateDirectory, oldDigest), Buffer.from('\n')]);
    const newDigest = hash(bytes);
    requireValue(oldDigest !== newDigest, 'Rotation did not change results identity');
    const manifest = JSON.parse(original);
    const layers = manifest.layers.filter(layer => layer.digest === 'sha256:' + oldDigest);
    requireValue(layers.length === 1, 'Expected one authenticated results layer');
    Object.assign(layers[0], {digest:'sha256:' + newDigest, size:bytes.length});
    const choices = new Map([['restore', original], ['rotation', Buffer.from(JSON.stringify(manifest))]]);
    if (operation === 'restore') return changeInventory(tag, choices, 'restore');
    await changeInventory(tag, choices, 'check');
    const policy = prepareRotation(context, bytes);
    await uploadResults(target, bytes);
    const publication = await changeInventory(tag, choices, 'rotation');
    return {...publication, ...policy, firstEnvelope:oldDigest, nextEnvelope:newDigest};
  });
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  rotate(...process.argv.slice(2)).then(result => console.log(JSON.stringify(result)))
    .catch(error => { console.error(error.message); process.exitCode = 1; });
}
