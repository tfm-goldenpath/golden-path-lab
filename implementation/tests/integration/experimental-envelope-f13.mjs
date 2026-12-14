// Laboratory observations only. Invoke inside a fresh, supervised Node consumer delivery.
import {createHash} from 'node:crypto';
import {execFileSync, spawnSync} from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {isDeepStrictEqual} from 'node:util';
import {bytesOf, downloadBundleInventory} from '../../../src/download-bundle-inventory.mjs';
import {activeSupervisor, ownedRegistry} from '../../../src/envelope-publication.mjs';
import {EVIDENCE_TYPES, EnvelopeAuthorizationError, prepareDelivery, readDeliveryState, safeRead, validateCatalog} from '../../../src/envelope-authorization.mjs';
import {checkInventoryConsistency} from '../../scripts/check-inventory-consistency.mjs';

const fullTypes = Object.values(EVIDENCE_TYPES);
const beforeTypes = fullTypes.filter(type => type !== EVIDENCE_TYPES.results);
const hash = bytes => createHash('sha256').update(bytes).digest('hex');

const engine = path.resolve(import.meta.dirname, '../../../src');
function requireObservation(ok, message) { if (!ok) throw new Error(message); }

export function checkGate(result, image, phase, missing, code) {
  const expected = phase === 'authorized' && !missing ? fullTypes : beforeTypes;
  requireObservation(code === (missing ? 42 : 0) && result.image === image && result.digest === image.split('@')[1]
    && result.phase === phase && result.status === (missing ? 'MISSING_RESULTS' : 'VERIFIED')
    && result.predicate === (missing ? EVIDENCE_TYPES.results : undefined) && result.inventoryComplete === true
    && Array.isArray(result.authenticatedPredicates)
    && isDeepStrictEqual([...result.authenticatedPredicates].sort(), [...expected].sort()), 'F13 CI receipt did not establish the specified decision');
}

export function checkStableInventory(before, after, image) {
  requireObservation(['referrers-api', 'referrers-tag'].includes(before.source) && before.source === after.source,
    'F13 discovery mechanism changed');
  checkInventoryConsistency(before, after, image);
}

export async function checkClassicAbsent(target, request = fetch) {
  const url = target.origin + '/v2/' + target.repository + '/manifests/' + target.digest.replace(':','-') + '.att';
  const response = await request(url, {headers:{Accept:'application/vnd.oci.image.manifest.v1+json'}, redirect:'error',
    signal:AbortSignal.timeout(15000)});
  if (response.status !== 404) {
    await response.body?.cancel();
    throw new Error('F13 classic manifest absence not established (HTTP ' + response.status + ')');
  }
  const problem = JSON.parse(await bytesOf(response, 64 * 1024));
  requireObservation(problem.errors?.length === 1 && problem.errors[0]?.code === 'MANIFEST_UNKNOWN',
    'F13 classic manifest absence not established by registry');
}

function checkStage(steps, name, state, image) {
  const step = steps[name];
  requireObservation(step?.status === 'PASS' && step.image === image && step.sourceCommit === state.sourceCommit
    && step.sourceSnapshot === state.sourceSnapshot, 'Missing same-delivery stage: ' + name);
}

function rejectedPreparation(run, reason) {
  try { run(); }
  catch (error) {
    if (error instanceof EnvelopeAuthorizationError && error.category === 'CONFIGURATION_ERROR' && error.reason === reason) return;
    throw error;
  }
  throw new Error('F13 preparation unexpectedly accepted incomplete evidence');
}

async function observe(phase, directory, image) {
  const file = name => path.join(directory, name);
  const budget = {used:0};
  const read = input => JSON.parse(safeRead(input,budget));
  requireObservation(directory === process.env.GP_RUN_STATE && directory === fs.realpathSync(directory),
    'F13 requires the canonical delivery directory');
  const receipt = JSON.parse(execFileSync('python3',[path.join(engine,'evidence-lifecycle.py'),'inspect',directory],{encoding:'utf8'}));
  const state = readDeliveryState(directory,budget);
  requireObservation(directory === process.env.GP_RUN_STATE && directory === receipt.stateDirectory
    && process.env.GP_RUN_PRIVATE === receipt.privateDirectory && process.env.GP_RUN_ROOT === receipt.rootDirectory
    && process.env.GP_RUN_MODE === 'development' && receipt.mode === 'development'
    && String(receipt.owner.pid) === process.env.GP_RUN_SUPERVISOR_PID && activeSupervisor(receipt.owner)
    && state.profile === 'consumer-v1' && state.consumerBinding?.profile === 'node-http-consumer/v1'
    && state.identity === 'local-development-key' && image === state.imageRepository + '@' + state.digest
    && /^[a-f0-9]{40}$/.test(state.consumerBinding.engineCommit), 'F13 requires a fresh supervised Node delivery');
  const steps = read(file('delivery-steps.json'));
  const revision = state.consumerBinding.engineCommit;
  const emit = (name, observed, control, extra) => console.log(JSON.stringify({schema:'experimental-envelope-f13/v1',
    case:name, observed, control, profile:'node', runId:receipt.runId, digest:state.digest, revision, ...extra}));
  checkStage(steps, 'evidence', state, image);
  checkStage(steps, 'sourceRecheck', state, image);
  if (phase === 'preissuance') {
    requireObservation(['authorization','admission','deploy'].every(s => steps[s]?.status === 'NOT_REACHED')
      && ['results.bundle.json','results-predicate.json','envelope-catalog.json','envelope-publication.json']
        .every(name => !fs.existsSync(file(name))), 'F13 requires a candidate before first authorization');
    const registryId = state.ownedContainers?.[state.registry];
    requireObservation(/^[a-f0-9]{64}$/.test(registryId), 'Missing live registry identity');
    const [container] = JSON.parse(execFileSync('docker',['inspect','--type=container',registryId],{encoding:'utf8',timeout:20000}));
    const target = ownedRegistry(state, receipt, container);
    checkGate(read(file('CI-delivery.result.json')), image, 'before-results', false, 0);
    const before = read(file('CI-delivery.inventory.json')).inventory;
    await checkClassicAbsent(target);
    const prefix = 'CI-F13-before-issue';
    const result = spawnSync(process.execPath,[path.join(engine,'ci-verification-gate.mjs'),directory,prefix,'authorized'],
      {stdio:['ignore','ignore','inherit'],timeout:600000});
    if (result.error || result.signal || result.status !== 42) throw new Error('F13 authorized verifier did not exit 42');
    checkGate(read(file(prefix + '.result.json')), image, 'authorized', true, result.status);
    checkStableInventory(before, read(file(prefix + '.inventory.json')).inventory, image);
    checkStableInventory(before, (await downloadBundleInventory({mode:'local', image})).inventory, image);
    await checkClassicAbsent(target);
    emit('f13-ci', 'MISSING_RESULTS', 'ci-verification-gate',
      {beforeResultsExit:0,authorizedExit:42,inventoryComplete:true,authenticatedPredicates:beforeTypes,
       resultsPresent:false,stableInventory:true,discovery:before.source,classic:'MANIFEST_UNKNOWN'});
    // Probe the real coordinator's read-only prerequisite before any OCI publication or API-server request.
    const work = path.join(receipt.privateDirectory,'f13-incomplete-envelopes');
    const catalog = file('f13-incomplete-catalog.json');
    rejectedPreparation(() => prepareDelivery(directory, work, catalog, 'tfm-golden', state.cluster,{budget}),
      'DELIVERY_STAGE_NOT_ESTABLISHED');
    requireObservation(!fs.existsSync(work) && !fs.existsSync(catalog), 'Incomplete preparation produced outputs');
    emit('f13-admission', 'NOT_EXECUTED', 'trusted-preparation',
      {preparation:'CONFIGURATION_ERROR',reason:'DELIVERY_STAGE_NOT_ESTABLISHED',requestSent:false});
    return;
  }
  requireObservation(phase === 'recovery', 'Unknown F13 observation');
  for (const name of ['authorization','admission','deploy','rollout','deployedDigest','http']) checkStage(steps,name,state,image);
  checkGate(read(file('CI-authorized.result.json')), image, 'authorized', false, 0);
  const publication = read(file('envelope-publication.json'));
  requireObservation(publication.catalog === file('envelope-catalog.json') && publication.image === image, 'Recovery preparation changed image or catalog');
  const catalog = validateCatalog(safeRead(publication.catalog,budget), publication.catalogSha256);
  const entry = catalog.images.find(item => item.image === image);
  requireObservation(entry && catalog.admission.namespace === 'tfm-golden' && catalog.admission.context === state.cluster,
    'Recovery preparation changed admission scope');
  // Counterfactual of the genuine positive in memory only. Isolate the missing fourth E with all other fields intact.
  delete entry.evidence.results;
  const incomplete = Buffer.from(JSON.stringify(catalog));
  rejectedPreparation(() => validateCatalog(incomplete, hash(incomplete)), 'INVALID_CATALOG_IMAGE');
  const deployment = read(file('deployment.json'));
  const rollout = read(file('deployed-image.json'));
  requireObservation(deployment.metadata.generation === 1 && rollout.status === 'PASS' && rollout.toImage === image
    && /(^|\n)deployment\.apps\/quotes-node created(\n|$)/.test(fs.readFileSync(file('admission.log'),'utf8')),
    'Restricted initial creation and same-digest rollout not established');
  emit('f13-recovery', 'ACCEPT', 'restricted-actor/admission',
    {authorizedExit:0,authenticatedPredicates:fullTypes,preissuanceAdmission:'NO_GO',partialCatalog:'INVALID_CATALOG_IMAGE',
     create:'PASS',rollout:'PASS',deployedDigest:state.digest,http:'PASS'});
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  observe(...process.argv.slice(2)).catch(error => {
    const phase = process.argv[2] === 'recovery' ? 'recovery' : 'preissuance';
    // Never pass paths, command stderr, registry bodies or URLs to native notices.
    const reason = error instanceof EnvelopeAuthorizationError ? error.category + '/' + error.reason
      : /^(F13 |Missing same-delivery stage: |Missing live registry identity|Recovery preparation |Restricted initial creation |Incomplete preparation )/.test(error.message)
        ? error.message : /inventory|descriptor|snapshot/i.test(error.message) ? 'inventory check failed'
        : /fetch failed|timeout/i.test(error.message) ? 'transport failure'
        : ['ENOENT','EACCES','ETIMEDOUT'].includes(error.code) ? error.code : 'unclassified observation error';
    console.error('F13 integration error: ' + phase + ' ' + reason);
    process.exitCode = 1;
  });
}
