#!/usr/bin/env node
// Read-only delivery control. Every invocation retrieves and authenticates fresh
// registry bytes; saved issuance bundles and prior reports are never inputs.
import {readFileSync, writeFileSync, openSync, closeSync} from 'node:fs';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import {isDeepStrictEqual} from 'node:util';
import {pathToFileURL} from 'node:url';
import {spawnSync} from 'node:child_process';
import {downloadBundleInventory} from './download-bundle-inventory.mjs';
import {parseEnvelopes} from './bundle-envelope.mjs';
import {IMAGE_SIGNATURE_TYPE} from './check-bundle-profile.mjs';
import {RESULTS_TYPE} from './contracts.mjs';
import {statementFromVerifiedBundle} from './verified-bundle-statement.mjs';
import {validateGithubVerificationResults, validateSelectedHostedResult} from './github-attestation.mjs';
const SBOM = 'https://cyclonedx.org/bom', PROVENANCE = 'https://slsa.dev/provenance/v1';
const save = (file, value) => writeFileSync(file, JSON.stringify(value, null, 2) + '\n');

function runVerifier(command, args, prefix, type, run) {
  const stdout = openSync(prefix + '.verify.json', 'wx'), stderr = openSync(prefix + '.verify.log', 'wx');
  let result;
  try { result = run(command, args, {stdio:['ignore', stdout, stderr], timeout:120_000}); }
  finally { closeSync(stdout); closeSync(stderr); }
  if (result.error || result.signal || result.status !== 0) {
    const error = new Error('Cryptographic verification failed for ' + type);
    error.verificationFailure = {predicate:type, exitStatus:result.status,
      kind:result.error || result.signal || result.status !== 1 ? 'VERIFIER_ERROR' : 'VERIFIER_REJECTION'};
    throw error;
  }
}

function validateAuthority(options, experimental) {
  const {mode, identity} = options;
  if (!['local', 'github'].includes(mode)) throw new Error('Unknown verification authority.');
  if (['backend', 'authority', 'strategy', 'experimental'].some(key => key in options)) {
    throw new Error('The verifier cannot be selected through delivery options.');
  }
  if (experimental && mode !== 'github') throw new Error('Experimental hosted verification requires GitHub OIDC.');
  if (mode === 'github' && ('producer' in options || 'binding' in options || !identity || identity === 'local-development-key')) {
    throw new Error('GitHub trust requires the hosted laboratory profile.');
  }
}

function verifyCosign({mode, image, directory, identity}, type, file, prefix, run, signedTime = false) {
  const digest = image.split('@')[1];
  const trust = mode === 'github' ? ['--trusted-root', join(directory, 'sigstore-trusted-root.json'),
    '--certificate-identity', identity, '--certificate-oidc-issuer', 'https://token.actions.githubusercontent.com'] :
    ['--key', join(directory, 'development-public-key.pem'), '--trusted-root', join(directory, 'local-trusted-root.json'), '--insecure-ignore-tlog'];
  if (signedTime) trust.push('--use-signed-timestamps');
  runVerifier('cosign', ['verify-blob-attestation', ...trust, '--bundle', file, '--digest', digest.slice(7),
    '--digestAlg', 'sha256', '--type', type], prefix, type, run);
}

function verifyGithub({image, repository, identity, commit, ref}, type, file, prefix, run, experimental = false) {
  runVerifier('gh', ['attestation', 'verify', 'oci://' + image, '--repo', repository.replace('https://github.com/', ''),
    '--cert-identity', identity,
    ...(experimental ? ['--cert-oidc-issuer', 'https://token.actions.githubusercontent.com', '--signer-digest', commit] : []),
    '--source-digest', commit, '--source-ref', ref, '--deny-self-hosted-runners',
    '--bundle', file, '--predicate-type', type, '--format', 'json'], prefix, type, run);
  return JSON.parse(readFileSync(prefix + '.verify.json', 'utf8'));
}

// The established gate uses native GitHub provenance and Cosign for every
// other requirement. An error never selects another verifier.
export function authenticateBundle(options, bundle, type, file, prefix, run = spawnSync) {
  validateAuthority(options, false);
  if ('selectedBundleDigest' in options) throw new Error('Selected bundle verification requires the experimental adapter.');
  const {mode, image, repository, commit, identity, ref, producer, binding} = options;
  const [imageName, digest] = image.split('@');
  if (mode === 'github' && type === PROVENANCE) {
    const output = verifyGithub(options, type, file, prefix, run);
    const contract = validateGithubVerificationResults(output, {image:imageName, digest, repository, commit, identity, ref});
    save(prefix + '.provenance-contract.json', contract);
    return output;
  }
  verifyCosign(options, type, file, prefix, run);
  return statementFromVerifiedBundle(readFileSync(file, 'utf8'), digest, type, repository, commit, prefix + '.schema.json', producer, binding);
}

export function authenticateExperimentalHostedBundle(options, bundle, type, file, prefix, run = spawnSync) {
  validateAuthority(options, true);
  const {image, repository, commit, identity, ref, selectedBundleDigest} = options;
  const [imageName, digest] = image.split('@');
  const selected = readFileSync(file);
  if ('sha256:' + createHash('sha256').update(selected).digest('hex') !== selectedBundleDigest
      || !isDeepStrictEqual(JSON.parse(selected), bundle)) {
    throw new Error('Hosted verifier input differs from selected OCI bundle.');
  }
  // Rekor v2 has no integrated time. Require the bundle's RFC3161 time in
  // that case; public-root SCT and transparency checks remain mandatory.
  const signedTime = bundle.verificationMaterial?.tlogEntries?.every(entry => !Number(entry.integratedTime));
  verifyCosign(options, type, file, prefix + '.sigstore', run, signedTime);
  if (!selected.equals(readFileSync(file))) throw new Error('Selected bundle changed between verifiers.');
  const output = verifyGithub(options, type, file, prefix, run, true);
  const context = {image:imageName, digest, repository, commit, identity, ref};
  const contract = validateSelectedHostedResult(output, readFileSync(file), selectedBundleDigest, type, context, prefix + '.schema.json');
  if (type === PROVENANCE) {
    save(prefix + '.provenance-contract.json', contract);
    return [output[contract.matchedResult]];
  }
  return output[contract.matchedResult].verificationResult.statement;
}

// Inventory rows include unrelated (non-Sigstore) referrers. The authenticated
// bundle list is shorter, so it cannot be joined to those rows by index.
function selectedDescriptor(snapshot, raw, type, digest) {
  const matches = snapshot.inventory.artifacts.filter(a => a.manifestDigest === raw.manifestDigest);
  if (matches.length !== 1 || matches[0].kind !== 'sigstore-bundle-v0.3'
      || matches[0].predicateType !== type || matches[0].subjectDigest !== digest) {
    throw new Error('Missing, ambiguous or contradictory selected OCI manifest');
  }
  return matches[0].bundleDigest;
}

export function verifyDelivery(options, {download, authenticate = authenticateBundle} = {}) {
  return verifyInventory(options, {download, authenticate, experimental:false});
}

// Explicit code-only entry point. The CLI, workflow, state and registry data
// cannot opt into this contract or replace either required verifier.
export function verifyExperimentalHostedDelivery(options, {download, run = spawnSync} = {}) {
  const authenticate = (...args) => authenticateExperimentalHostedBundle(...args, run);
  return verifyInventory(options, {download, authenticate, experimental:true});
}

async function verifyInventory(input, {download = downloadBundleInventory, authenticate, experimental}) {
  // Select trust once, before the first asynchronous registry operation.
  const options = Object.freeze({...input});
  const {mode, image, directory, prefix, phase = 'before-results'} = options;
  const output = join(directory, prefix);
  // A reused name is an error, never a cached success. Keep failed observations.
  writeFileSync(output + '.result.json', JSON.stringify({status:'INTEGRATION_FAILURE', image, reason:'verification incomplete'}) + '\n', {flag:'wx'});
  try {
    validateAuthority(options, experimental);
    if ('selectedBundleDigest' in options) throw new Error('Only the registry inventory may select a bundle.');
    if (!['before-results', 'authorized'].includes(phase)
        || !/^[A-Za-z0-9-]+$/.test(prefix)) throw new Error('Invalid CI verification context');
    const snapshot = await download({mode, image, actor:process.env.GITHUB_ACTOR, token:process.env.GH_TOKEN});
    save(output + '.inventory.json', snapshot);
    if (snapshot.inventory.image !== image) throw new Error('Inventory target mismatch');
    const digest = image.split('@')[1];
    const statements = parseEnvelopes(JSON.stringify(snapshot.bundles), {bundlesOnly:true});
    if (statements.some(s => s.subject.some(subject => subject.digest.sha256 !== digest.slice(7)))) throw new Error('Inventory subject mismatch');
    const authenticated = new Map();
    let provenanceFailure, resultsFailure;
    const seen = new Set();
    for (let i = 0; i < statements.length; i++) {
      const type = statements[i].predicateType;
      if (![IMAGE_SIGNATURE_TYPE, SBOM, PROVENANCE, RESULTS_TYPE].includes(type)) throw new Error('Unexpected evidence predicate');
      if (seen.has(type)) throw new Error('Duplicate evidence predicate');
      seen.add(type);
      const bundlePrefix = output + '-' + i;
      const file = bundlePrefix + '.bundle.json';
      const received = snapshot.rawArtifacts?.[i]?.bundle;
      if (!received) throw new Error('Missing raw retrieved bundle');
      const bytes = Buffer.from(received, 'base64');
      if (bytes.toString('base64') !== received || JSON.stringify(JSON.parse(bytes)) !== JSON.stringify(snapshot.bundles[i])) throw new Error('Retrieved bundle representation mismatch');
      writeFileSync(file, bytes, {flag:'wx'});
      let content;
      const verificationOptions = experimental
        ? {...options, selectedBundleDigest:selectedDescriptor(snapshot, snapshot.rawArtifacts[i], type, digest)}
        : options;
      try { content = await authenticate(verificationOptions, snapshot.bundles[i], type, file, bundlePrefix); }
      catch (error) {
        // Content errors are emitted only after exact bundle authentication.
        // Check every unrelated artifact before attributing a policy mismatch.
        if (type === RESULTS_TYPE && phase === 'authorized' && JSON.stringify(error.resultsFailure?.violations) === JSON.stringify(['RESULTS_POLICY_VERSION'])) {
          resultsFailure = error.resultsFailure;
        } else if (mode === 'local' && type === PROVENANCE && JSON.stringify(error.provenanceFailure?.violations) === JSON.stringify(['PROVENANCE_REPOSITORY'])) {
          provenanceFailure = error.provenanceFailure;
        } else throw error;
        continue;
      }
      save(bundlePrefix + '.statement.json', content);
      authenticated.set(type, content);
    }
    if (phase === 'before-results' && authenticated.has(RESULTS_TYPE)) throw new Error('Results already exist before authorization');
    const missingTypes = [IMAGE_SIGNATURE_TYPE, SBOM, PROVENANCE, ...(phase === 'authorized' ? [RESULTS_TYPE] : [])]
      .filter(type => !authenticated.has(type) && !(type === PROVENANCE && provenanceFailure) && !(type === RESULTS_TYPE && resultsFailure));
    if (missingTypes.length + Number(!!provenanceFailure) + Number(!!resultsFailure) > 1) throw new Error('Multiple mandatory predicates missing or invalid');
    const statuses = new Map([[IMAGE_SIGNATURE_TYPE,'MISSING_IMAGE_SIGNATURE'],[SBOM,'MISSING_SBOM'],[PROVENANCE,'MISSING_PROVENANCE'],[RESULTS_TYPE,'MISSING_RESULTS']]);
    const result = {image, digest, phase, status:resultsFailure ? 'RESULTS_POLICY_VERSION_MISMATCH' : provenanceFailure ? 'PROVENANCE_REPOSITORY_UNAUTHORIZED' : missingTypes.length ? statuses.get(missingTypes[0]) : 'VERIFIED',
      predicate:resultsFailure ? RESULTS_TYPE : provenanceFailure ? PROVENANCE : missingTypes[0], inventoryComplete:true, authenticatedPredicates:[...authenticated.keys()],
      ...(provenanceFailure ? {provenanceFailure, provenanceAuthenticated:true} : {}),
      ...(resultsFailure ? {resultsFailure, resultsAuthenticated:true} : {})};
    save(output + '.result.json', result);
    if (result.status === 'VERIFIED') {
      for (const [type, name] of [[IMAGE_SIGNATURE_TYPE, 'signature'], [SBOM, 'sbom'], [PROVENANCE, 'provenance']]) {
        save(join(directory, 'verified-' + name + '.json'), authenticated.get(type));
      }
    }
    return result;
  } catch (error) {
    if (error.subjectMismatch) save(output + '.subject-mismatch.json', error.subjectMismatch);
    save(output + '.result.json', {image, phase, status:'INTEGRATION_FAILURE', reason:error.message, ...(error.subjectMismatch ? {subjectMismatch:error.subjectMismatch} : {}), ...(error.verificationFailure ? {verificationFailure:error.verificationFailure} : {})});
    throw error;
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try {
    const [, , directory, prefix, phase] = process.argv;
    const state = JSON.parse(readFileSync(join(directory, 'state.json'), 'utf8'));
    const result = await verifyDelivery({directory, prefix, phase, mode:state.mode,
      image:state.imageRepository + '@' + state.digest, repository:state.sourceRepository,
      commit:state.sourceCommit, ...(state.profile==='consumer-v1'?{producer:state.producer,binding:state.consumerBinding}:{}), ...(state.profile==='delivery-v1'?{producer:'implementacion/scripts/deliver.sh'}:{}), identity:state.identity, ref:process.env.GITHUB_REF});
    process.exitCode = result.status === 'VERIFIED' ? 0 : 42;
  } catch (error) { console.error('CI verification failed: ' + error.message); process.exitCode = 1; }
}
