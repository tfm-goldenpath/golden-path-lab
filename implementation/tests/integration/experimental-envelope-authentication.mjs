// Authentication and conflicting-results experiments on an already-admitted
// fixed delivery. Prepared catalog, CIP, and canonical producer bundles stay fixed.
import {spawnSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {CHECKS, RESULTS_TYPE} from '../../../src/contracts.mjs';
import {changeInventory, readOwned, withOwnedFixture} from './experimental-envelope-evidence.mjs';
import {originalResults, uploadResults} from './experimental-envelope-rotation.mjs';

const hash = bytes => createHash('sha256').update(bytes).digest('hex');
const encode = value => Buffer.from(JSON.stringify(value) + '\n');
const requireValue = (ok, message) => { if (!ok) throw new Error(message); };
const operations = ['corrupt-results','foreign-results','unselected-fail','unselected-fail-first','restore','check'];
const invalidSignature = 'failed to verify signature: could not verify envelope: accepted signatures do not match threshold, Found: 0, Expected 1';

export function syntheticFail(payload) {
  const statement = JSON.parse(payload);
  requireValue(statement.predicateType === RESULTS_TYPE && statement.predicate?.result === 'PASS'
    && CHECKS.every(check => statement.predicate.checks?.[check] === 'PASS'), 'Original lacks the seven authorized checks');
  statement.predicate.result = 'FAIL';
  statement.predicate.checks.unitTests = 'FAIL';
  return encode(statement);
}

export function corruptSignature(envelope) {
  const result = structuredClone(envelope);
  requireValue(result.signatures?.length === 1, 'Expected one original results signature');
  const bytes = Buffer.from(result.signatures[0].sig, 'base64');
  requireValue(bytes.length > 1, 'Original contains no signature');
  bytes[bytes.length - 1] ^= 1;
  result.signatures[0].sig = bytes.toString('base64');
  return result;
}

function cosign(args, expectInvalid = false) {
  const run = spawnSync('cosign', args, {env:{...process.env, COSIGN_PASSWORD:''}, encoding:'utf8',
    timeout:30000, maxBuffer:1024 * 1024, stdio:['ignore','pipe','pipe']});
  const lines = (run.stderr || '').split('\n').filter(line => line.startsWith('Error: '));
  requireValue(!run.error && !run.signal && (expectInvalid
    ? run.status === 1 && lines.length === 1 && lines[0] === 'Error: ' + invalidSignature
    : run.status === 0), 'Cosign did not establish the expected ' + (expectInvalid ? 'signature rejection' : 'success'));
  return run.stdout;
}

// Keep only the test bundles and foreign public key between operations. The
// temporary foreign private key never leaves the owned private directory.
function makeInputs(context, selectedBundle, payload, failPayload, destination) {
  const {receipt} = context;
  const dir = fs.mkdtempSync(path.join(receipt.privateDirectory, 'authentication-'));
  try {
    const signing = path.join(receipt.stateDirectory, 'local-signing-config.json');
    const root = path.join(receipt.stateDirectory, 'local-trusted-root.json');
    const foreign = path.join(dir,'foreign');
    cosign(['generate-key-pair', '--output-key-prefix', foreign]);
    const input = path.join(dir, 'statement.json');
    function sign(bytes, key, bundle) {
      fs.writeFileSync(input, bytes, {flag:'wx', mode:0o600});
      cosign(['attest-blob', '--yes', '--statement', input, '--key', key, '--signing-config', signing,
        '--trusted-root', root, '--bundle', path.join(dir, bundle)]);
      fs.unlinkSync(input);
    }
    // Foreign signer signs the exact existing statement under its own key.
    sign(payload, foreign + '.key', 'foreign.bundle.json');
    fs.unlinkSync(foreign + '.key');
    // The local test authority issues only an explicitly failing conflict.
    sign(failPayload, path.join(receipt.privateDirectory,'cosign.key'), 'synthetic-fail.bundle.json');
    const corrupt = {...selectedBundle, dsseEnvelope:corruptSignature(selectedBundle.dsseEnvelope)};
    fs.writeFileSync(path.join(dir, 'corrupt.bundle.json'), encode(corrupt), {flag:'wx', mode:0o600});
    fs.renameSync(dir, destination);
  } finally {
    if (fs.existsSync(dir)) fs.rmSync(dir, {recursive:true});
  }
}

function inspectInputs(context) {
  const {receipt, entry, state} = context;
  const directory = path.join(receipt.privateDirectory, 'authentication-fixture');
  const selected = originalResults(receipt.privateDirectory, entry.evidence.results.envelopeSha256);
  const bundlePath = path.join(receipt.stateDirectory, 'results.bundle.json');
  const bundleBytes = readOwned(bundlePath);
  requireValue(hash(bundleBytes) === entry.evidence.results.bundleSha256, 'Original results bundle differs from preparation');
  const bundle = JSON.parse(bundleBytes);
  requireValue(encode(bundle.dsseEnvelope).equals(selected), 'Local selection and canonical original disagree');
  const payload = Buffer.from(bundle.dsseEnvelope.payload, 'base64');
  const failPayload = syntheticFail(payload);
  requireValue(JSON.parse(cosign(['version','--json'])).gitVersion === 'v3.1.4', 'Pinned Cosign required');
  if (!fs.existsSync(directory)) makeInputs(context, bundle, payload, failPayload, directory);
  const stat = fs.lstatSync(directory);
  requireValue(fs.realpathSync(directory) === directory && stat.isDirectory() && stat.uid === process.getuid()
    && (stat.mode & 0o077) === 0, 'Unsafe authentication fixture directory');
  const local = path.join(receipt.stateDirectory,'development-public-key.pem');
  const foreign = path.join(directory,'foreign.pub');
  requireValue(hash(readOwned(local)) === context.catalog.authority.publicKeySha256
    && !readOwned(foreign).equals(readOwned(local)), 'Wrong local or foreign test authority');
  const check = (file, key, invalid = false) => cosign(['verify-blob-attestation', '--key', key,
    '--trusted-root', path.join(receipt.stateDirectory,'local-trusted-root.json'), '--insecure-ignore-tlog',
    '--bundle', file, '--digest', state.digest.slice(7), '--digestAlg', 'sha256', '--type', RESULTS_TYPE], invalid);
  check(bundlePath, local);
  const variants = {};
  for (const [name, expected] of [['corrupt',payload],['foreign',payload],['synthetic-fail',failPayload]]) {
    const file = path.join(directory,name + '.bundle.json');
    const dsse = JSON.parse(readOwned(file)).dsseEnvelope;
    requireValue(dsse.payloadType === bundle.dsseEnvelope.payloadType
      && Buffer.from(dsse.payload,'base64').equals(expected), 'Fixture did not preserve the specified signed statement');
    if (name === 'corrupt') requireValue(encode(dsse).equals(encode(corruptSignature(bundle.dsseEnvelope))), 'Signature change drifted');
    if (name === 'foreign') check(file, foreign);
    check(file, local, name !== 'synthetic-fail');
    variants[name] = encode(dsse);
  }
  return variants;
}

export function authenticationManifests(original, selectedDigest, inputs) {
  const manifest = JSON.parse(original);
  const index = manifest.layers.findIndex(layer => layer.digest === 'sha256:' + selectedDigest);
  requireValue(index >= 0, 'Missing original authenticated results');
  const choices = new Map([['restore', original]]);
  for (const operation of operations.slice(0, 4)) {
    const bytes = inputs[operation.startsWith('unselected-') ? 'synthetic-fail' : operation.split('-')[0]];
    const layer = {...manifest.layers[index], digest:'sha256:' + hash(bytes), size:bytes.length};
    requireValue(layer.digest !== manifest.layers[index].digest, 'Fixture did not change results identity');
    const layers = [...manifest.layers];
    if (operation === 'unselected-fail') layers.splice(index + 1, 0, layer);
    else if (operation === 'unselected-fail-first') layers.splice(index, 0, layer);
    else layers[index] = layer;
    choices.set(operation, Buffer.from(JSON.stringify({...manifest, layers})));
  }
  return choices;
}

async function main(state, operation) {
  requireValue(process.argv.length === 4 && operations.includes(operation),
    'Usage: experimental-envelope-authentication.mjs STATE ' + operations.join('|'));
  const result = await withOwnedFixture(state, async context => {
    const {entry, receipt, tag, target, original} = context;
    if (['check','restore'].includes(operation) && !fs.existsSync(path.join(receipt.privateDirectory, 'authentication-fixture'))) {
      return changeInventory(tag, new Map([['restore', original]]), operation);
    }
    const inputs = inspectInputs(context);
    const choices = authenticationManifests(original, entry.evidence.results.envelopeSha256, inputs);
    if (['check','restore'].includes(operation)) return changeInventory(tag, choices, operation);
    await changeInventory(tag, choices, 'observe');
    const conflict = operation.startsWith('unselected-');
    const bytes = inputs[conflict ? 'synthetic-fail' : operation.split('-')[0]];
    await uploadResults(target, bytes);
    const result = await changeInventory(tag, choices, operation);
    return {...result, canonicalResultsIntact:true, selectedResultsPresent:conflict,
      fixture:conflict ? 'authenticated-synthetic-FAIL-with-original-selected-PASS' : 'unchanged-original-payload',
      localSignature:conflict ? 'VERIFIED' : 'INVALID_SIGNATURE', foreignSignature:operation === 'foreign-results' ? 'VERIFIED' : null};
  });
  console.log(JSON.stringify(result));
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main(...process.argv.slice(2)).catch(error => { console.error(error.message); process.exitCode = 1; });
}
