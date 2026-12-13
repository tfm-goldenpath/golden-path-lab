// Test-only changes to the classic tag of one fixed, already-admitted delivery.
// The four authenticated layers remain in the owned registry throughout.
import {execFileSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath, pathToFileURL} from 'node:url';
import {bytesOf} from '../../../src/download-bundle-inventory.mjs';
import {EVIDENCE_TYPES, validateCatalog} from '../../../src/envelope-authorization.mjs';
import {activeSupervisor, ownedRegistry} from '../../../src/envelope-publication.mjs';

const kinds = Object.keys(EVIDENCE_TYPES);
const operations = [...kinds.map(k => 'omit-' + k), 'duplicate', 'reverse', 'restore', 'check'];
const media = 'application/vnd.oci.image.manifest.v1+json';
const envelope = 'application/vnd.dsse.envelope.v1+json';
const limit = 1024 * 1024;
const sha = bytes => 'sha256:' + createHash('sha256').update(bytes).digest('hex');
const requireValue = (ok, message) => { if (!ok) throw new Error(message); };

export function readOwned(file) {
  const fd = fs.openSync(file, fs.constants.O_RDONLY | fs.constants.O_NOFOLLOW | fs.constants.O_NONBLOCK);
  try {
    const stat = fs.fstatSync(fd);
    requireValue(stat.isFile() && stat.uid === process.getuid() && stat.nlink === 1 && stat.size <= limit,
      'Unsafe or oversized evidence receipt');
    return fs.readFileSync(fd);
  } finally { fs.closeSync(fd); }
}

export function fixtureBytes(original, originalDigest, evidence) {
  requireValue(sha(original) === originalDigest, 'Original differs from production publication receipt');
  const manifest = JSON.parse(original);
  requireValue(manifest.schemaVersion === 2 && manifest.mediaType === media && Array.isArray(manifest.layers)
    && manifest.layers.length === kinds.length, 'Expected exactly four original authenticated layers');
  for (const [index, kind] of kinds.entries()) {
    const layer = manifest.layers[index];
    requireValue(layer.mediaType === envelope && layer.digest === 'sha256:' + evidence[kind].envelopeSha256,
      'Original layer order or content differs from selected identities');
  }
  const layers = manifest.layers;
  const withLayers = items => Buffer.from(JSON.stringify({...manifest, layers:items}));
  const variants = new Map([['restore', original], ['duplicate', withLayers([...layers, layers[kinds.indexOf('results')]])],
    ['reverse', withLayers([...layers].reverse())]]);
  for (const [index, kind] of kinds.entries()) {
    variants.set('omit-' + kind, withLayers(layers.filter((_, position) => position !== index)));
  }
  return variants;
}

export async function changeInventory(tag, variants, operation, request = fetch) {
  const fetchRegistry = (opts = {}) => request(tag, {...opts, redirect:'error', signal:AbortSignal.timeout(30000)});
  async function current() {
    const response = await fetchRegistry({headers:{Accept:media}});
    if (response.status !== 200) {
      await response.body?.cancel();
      throw new Error('Cannot observe owned tag: HTTP ' + response.status);
    }
    return bytesOf(response, limit);
  }
  const before = await current();
  requireValue([...variants.values()].some(bytes => bytes.equals(before)),
    'Foreign inventory observed: refusing replacement or restoration');
  const wanted = operation === 'observe' ? before : variants.get(operation === 'check' ? 'restore' : operation);
  requireValue(wanted, 'Unknown inventory operation');
  if (!wanted.equals(before)) {
    requireValue(operation !== 'check', 'Original inventory is not restored');
    requireValue(before.equals(await current()), 'Owned inventory changed before write');
    const response = await fetchRegistry({method:'PUT', headers:{'Content-Type':media, 'If-Match':'"' + sha(before) + '"'}, body:wanted});
    await response.body?.cancel();
    requireValue(response.status === 201, 'Fixture write failed: HTTP ' + response.status);
  }
  requireValue(wanted.equals(await current()), 'Fixture inventory readback differs after operation');
  return {operation, classicManifestDigest:sha(wanted), originalManifestDigest:sha(variants.get('restore')),
    originalRestored:wanted.equals(variants.get('restore'))};
}

export async function withOwnedFixture(stateDir, inspect) {
  const lifecycle = fileURLToPath(new URL('../../../src/evidence-lifecycle.py', import.meta.url));
  const receipt = JSON.parse(execFileSync('python3', [lifecycle, 'inspect', stateDir], {encoding:'utf8'}));
  requireValue(stateDir === process.env.GP_RUN_STATE && receipt.stateDirectory === stateDir
    && receipt.privateDirectory === process.env.GP_RUN_PRIVATE && receipt.rootDirectory === process.env.GP_RUN_ROOT
    && receipt.mode === 'development' && process.env.GP_RUN_MODE === 'development'
    && process.env.GP_RUN_SUPERVISOR_PID === String(receipt.owner.pid) && activeSupervisor(receipt.owner),
    'An active owned M1 development run is required');
  const state = JSON.parse(readOwned(path.join(stateDir, 'state.json')));
  const publication = JSON.parse(readOwned(path.join(stateDir, 'envelope-publication.json')));
  const steps = JSON.parse(readOwned(path.join(stateDir, 'delivery-steps.json')));
  const catalogFile = path.join(stateDir, 'envelope-catalog.json');
  requireValue(state.profile === 'delivery-v1' && state.identity === 'local-development-key'
    && publication.catalog === catalogFile && publication.image === state.imageRepository + '@' + state.digest
    && /^sha256:[0-9a-f]{64}$/.test(publication.classicManifestDigest)
    && ['authorization','admission'].every(step => steps[step]?.status === 'PASS'
      && steps[step].image === publication.image && steps[step].sourceSnapshot === state.sourceSnapshot
      && steps[step].sourceCommit === state.sourceCommit), 'A fixed, authenticated delivery and active admission are required');
  const catalog = validateCatalog(readOwned(catalogFile), publication.catalogSha256);
  const [entry] = catalog.images;
  requireValue(catalog.images.length === 1 && entry.image === publication.image
    && catalog.admission.namespace === 'tfm-golden' && catalog.admission.context === state.cluster,
    'Mismatched prepared admission scope');
  const nodeName = state.cluster + '-control-plane';
  const ids = [state.ownedContainers?.[state.registry], state.ownedContainers?.[nodeName]];
  requireValue(ids.every(id => typeof id === 'string' && /^[0-9a-f]{64}$/.test(id)), 'Missing owned container identities');
  const [registry, node] = JSON.parse(execFileSync('docker', ['inspect', '--type=container', ...ids], {encoding:'utf8'}));
  requireValue(node?.Id === ids[1] && node.Name === '/' + nodeName && node.State?.Running === true
    && node.Config?.Labels?.['io.x-k8s.kind.cluster'] === state.cluster, 'Cluster identity changed');
  const target = ownedRegistry(state, receipt, registry);
  const base = target.origin + '/v2/' + target.repository + '/manifests/';
  const tag = base + target.digest.replace(':','-') + '.att';
  const lock = path.join(receipt.privateDirectory, 'envelope-fixture.lock');
  fs.mkdirSync(lock, {mode:0o700});
  try {
    const file = path.join(receipt.privateDirectory, 'envelope-fixture-original.json');
    let original;
    try { original = readOwned(file); }
    catch (error) {
      if (error.code !== 'ENOENT') throw error;
      const response = await fetch(base + publication.classicManifestDigest,
        {headers:{Accept:media}, redirect:'error', signal:AbortSignal.timeout(30000)});
      if (response.status !== 200) {
        await response.body?.cancel();
        throw new Error('Cannot capture the immutable published manifest: HTTP ' + response.status);
      }
      original = await bytesOf(response, limit);
      fixtureBytes(original, publication.classicManifestDigest, entry.evidence);
      fs.writeFileSync(file, original, {flag:'wx', mode:0o600});
    }
    const variants = fixtureBytes(original, publication.classicManifestDigest, entry.evidence);
    return await inspect({receipt, state, publication, catalog, entry, target, tag, original, variants});
  } finally { fs.rmdirSync(lock); }
}

async function main(stateDir, operation) {
  requireValue(process.argv.length === 4 && operations.includes(operation),
    'Usage: experimental-envelope-evidence.mjs STATE ' + operations.join('|'));
  const result = await withOwnedFixture(stateDir, ({tag, variants}) => changeInventory(tag, variants, operation));
  console.log(JSON.stringify(result));
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main(...process.argv.slice(2)).catch(error => { console.error(error.message); process.exitCode = 1; });
}
