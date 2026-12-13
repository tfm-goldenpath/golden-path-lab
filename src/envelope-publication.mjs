// Publish only into a live development delivery's private Zot registry. Its
// coordinator is the sole writer until this stage completes, before admission.
import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {bytesOf, location} from './download-bundle-inventory.mjs';
import {EVIDENCE_TYPES, prepareDelivery, validateCatalog} from './envelope-authorization.mjs';

const manifestType = 'application/vnd.oci.image.manifest.v1+json';
const configType = 'application/vnd.oci.image.config.v1+json';
const envelopeType = 'application/vnd.dsse.envelope.v1+json';
const maxManifest = 4 * 1024 * 1024;
const sha = bytes => 'sha256:' + createHash('sha256').update(bytes).digest('hex');
const readJSON = file => JSON.parse(fs.readFileSync(file, 'utf8'));

// M1 records the process start time and boot ID. Check both as well as ancestry
// so copied environment variables cannot resume publications after retirement.
export function activeSupervisor(owner) {
  if (process.env.GP_RUN_RECOVERY !== '0' || !Number.isSafeInteger(owner.pid) || owner.pid <= 1
      || fs.readFileSync('/proc/sys/kernel/random/boot_id','utf8').trim() !== owner.bootId) return false;
  for (let pid = process.ppid; pid > 1;) {
    const stat = fs.readFileSync('/proc/' + pid + '/stat','utf8');
    const fields = stat.slice(stat.lastIndexOf(')') + 2).split(' ');
    if (pid === owner.pid) return fields[0] !== 'Z' && fields[19] === owner.startTicks;
    pid = Number(fields[1]);
  }
  return false;
}

export function ownedRegistry(state, receipt, container) {
  const id = receipt.runId;
  const registry = 'tfm-zot-' + id;
  const cluster = 'tfm-' + id;
  const image = state.imageRepository + '@' + state.digest;
  const target = location('local', image);
  const network = state.registryNetwork;
  const ip = container.NetworkSettings?.Networks?.[network]?.IPAddress;
  if (!/^delivery-[a-f0-9]{32}$/.test(id) || receipt.mode !== 'development' || state.mode !== 'local'
      || state.registry !== registry || state.cluster !== cluster || state.private !== receipt.privateDirectory
      || !/^[a-f0-9]{64}$/.test(container.Id) || state.ownedContainers?.[registry] !== container.Id
      || container.Name !== '/' + registry || container.Config?.Labels?.['tfm.lab'] !== cluster
      || container.State?.Running !== true || network !== 'kind' || target.origin !== 'http://' + ip + ':5000'
      || target.repository !== 'quotes-node-' + id) {
    throw new Error('CONFIGURATION_ERROR: registry is outside this live development delivery');
  }
  return target;
}

// Zot implements the OCI distribution blob upload sequence. Fetch may never
// follow a redirect with the functional evidence or change registry/repository.
export async function publishPrepared(target, evidence, envelopes, request = fetch) {
  const base = target.origin + '/v2/' + target.repository;
  const get = (url, options = {}) => request(url, {...options, redirect:'error', signal:AbortSignal.timeout(30000)});
  async function requireStatus(response, expected, operation) {
    if (response.status !== expected) {
      await response.body?.cancel();
      throw new Error('INTEGRATION_ERROR: ' + operation + ' returned HTTP ' + response.status);
    }
    return response;
  }
  const imageResponse = await get(base + '/manifests/' + target.digest, {headers:{
    Accept:[manifestType,'application/vnd.oci.image.index.v1+json','application/vnd.docker.distribution.manifest.v2+json','application/vnd.docker.distribution.manifest.list.v2+json'].join(','),
  }});
  await requireStatus(imageResponse, 200, 'read image');
  if (sha(await bytesOf(imageResponse, maxManifest)) !== target.digest) throw new Error('INTEGRATION_ERROR: registry image digest mismatch');

  const tag = base + '/manifests/' + target.digest.replace(':','-') + '.att';
  const descriptor = (raw, mediaType) => ({mediaType, digest:sha(raw), size:raw.length});
  const config = Buffer.from('{}');
  const blobs = [[descriptor(config, configType),config]];
  for (const kind of Object.keys(EVIDENCE_TYPES)) {
    const raw = envelopes[kind];
    const layer = descriptor(raw, envelopeType);
    if (layer.digest !== 'sha256:' + evidence[kind].envelopeSha256) throw new Error('CONFIGURATION_ERROR: prepared envelope changed');
    layer.annotations = {'dev.cosignproject.cosign/signature':''};
    blobs.push([layer, raw]);
  }
  const manifest = Buffer.from(JSON.stringify({schemaVersion:2, mediaType:manifestType,
    config:blobs[0][0], layers:blobs.slice(1).map(([layer]) => layer)}));

  async function existingTag() {
    const response = await get(tag,{headers:{Accept:manifestType}});
    if (response.status === 404) {
      const problem = JSON.parse(await bytesOf(response, 64*1024));
      if (problem.errors?.length === 1 && problem.errors[0].code === 'MANIFEST_UNKNOWN') return false;
      throw new Error('INTEGRATION_ERROR: missing-tag diagnosis was inconclusive');
    }
    await requireStatus(response,200,'read existing attestation tag');
    if (!(await bytesOf(response,maxManifest)).equals(manifest)) throw new Error('CONFIGURATION_ERROR: existing attestation tag differs; refusing replacement');
    return true;
  }
  async function verifyBlob(desc, raw) {
    const response = await get(base + '/blobs/' + desc.digest);
    await requireStatus(response, 200, 'read published blob');
    if (!(await bytesOf(response, raw.length)).equals(raw)) throw new Error('INTEGRATION_ERROR: published blob differs from preparation');
  }
  // An existing identical manifest is a safe retry. Preserve every different
  // inventory, including inventories containing an additional valid candidate.
  if (!await existingTag()) {
    for (const [desc, raw] of blobs) {
      const start = await get(base + '/blobs/uploads/',{method:'POST',body:Buffer.alloc(0)});
      await requireStatus(start,202,'start blob upload');
      const value = start.headers.get('location');
      await start.body?.cancel();
      if (!value) throw new Error('INTEGRATION_ERROR: missing blob upload location');
      const upload = new URL(value, base+'/');
      const prefix = '/v2/' + target.repository + '/blobs/uploads/';
      if (upload.origin !== target.origin || upload.username || upload.password || upload.hash
          || !upload.pathname.startsWith(prefix) || !/^[a-zA-Z0-9_-]+$/.test(upload.pathname.slice(prefix.length))) {
        throw new Error('INTEGRATION_ERROR: untrusted blob upload location');
      }
      upload.searchParams.set('digest', desc.digest);
      const put = await get(upload.href,{method:'PUT',headers:{'Content-Type':'application/octet-stream'},body:raw});
      await requireStatus(put,201,'finish blob upload');
      await put.body?.cancel();
    }
    if (!await existingTag()) {
      const put = await get(tag,{method:'PUT',headers:{'Content-Type':manifestType,'If-None-Match':'*'},body:manifest});
      await requireStatus(put,201,'create classic attestation manifest');
      await put.body?.cancel();
    }
  }
  if (!await existingTag()) throw new Error('INTEGRATION_ERROR: published manifest absent');
  for (const [desc, raw] of blobs) await verifyBlob(desc, raw);
  return sha(manifest);
}

async function main([statePath, namespace, context, option]) {
  const replacement = option === '--replacement';
  if (!statePath || !namespace || !context || process.argv.length !== (replacement ? 6 : 5)) throw new Error('Usage: envelope-publication.mjs STATE NAMESPACE CONTEXT');
  const stateDir = fs.realpathSync(statePath);
  const receipt = JSON.parse(execFileSync('python3',[path.join(import.meta.dirname,'evidence-lifecycle.py'),'inspect',stateDir],{encoding:'utf8'}));
  if (process.env.GP_RUN_STATE !== stateDir || process.env.GP_RUN_ROOT !== receipt.rootDirectory
      || process.env.GP_RUN_PRIVATE !== receipt.privateDirectory || process.env.GP_RUN_MODE !== 'development'
      || String(receipt.owner.pid) !== process.env.GP_RUN_SUPERVISOR_PID || !activeSupervisor(receipt.owner)) {
    throw new Error('CONFIGURATION_ERROR: expected a supervised development run');
  }
  const state = readJSON(path.join(stateDir,'state.json'));
  const containerId = state.ownedContainers?.[state.registry];
  if (!/^[a-f0-9]{64}$/.test(containerId)) throw new Error('CONFIGURATION_ERROR: missing registry ownership receipt');
  const [container] = JSON.parse(execFileSync('docker',['inspect','--type=container',containerId],{encoding:'utf8'}));
  const states = [state];
  if (replacement) states.push(readJSON(path.join(stateDir,'replacement','state.json')));
  const targets = states.map(item => ownedRegistry(item,receipt,container));
  const catalog = path.join(stateDir,'envelope-catalog.json');
  const preparation = prepareDelivery(stateDir,path.join(receipt.privateDirectory,'envelopes'),catalog,namespace,context,{replacement});
  const {images} = validateCatalog(fs.readFileSync(catalog),preparation.catalogSha256);
  if (images.length !== states.length || images.some((entry,i) => entry.image !== states[i].imageRepository+'@'+states[i].digest)) {
    throw new Error('CONFIGURATION_ERROR: prepared image changed');
  }
  // No installation receipt is emitted until every immutable tag reads back.
  // A partial publication stays in this run's private registry until M1 retires it.
  const published = [];
  for (const [index,entry] of images.entries()) {
    const files = index ? preparation.replacementEnvelopes : preparation.envelopes;
    const envelopes = Object.fromEntries(Object.entries(files).map(([kind,file])=>[kind,fs.readFileSync(file)]));
    const classicManifestDigest = await publishPrepared(targets[index],entry.evidence,envelopes);
    published.push({image:entry.image, classicManifestDigest});
  }
  console.log(JSON.stringify({...published[0],catalog,catalogSha256:preparation.catalogSha256,
    ...(replacement ? {replacement:published[1]} : {})}));
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main(process.argv.slice(2)).catch(error => {console.error(error.message);process.exitCode=1;});
}
