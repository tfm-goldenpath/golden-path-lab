// Synthetic notices only. No job log, delivery or authenticated material.
const revision = 'a'.repeat(40);
const digest = digit => 'sha256:' + digit.repeat(64);
const lifecycle = 'evidence-lifecycle-summary';
const supervisor = 'experimental-envelope-profile';

function outcome(profile, digit) {
  const receipt = {schema:lifecycle+'/v1', mode:'development', operation:'run',
    runId:'delivery-'+digit.repeat(32), finishedAt:'2026-01-02T09:59:00Z',
    exitStatus:0, functionalExitStatus:0, cleanupStatus:0, retentionStatus:0, retained:false};
  const result = {profile, section:'outcome', producerExit:0, integrity:'PASS',
    engineSha:revision, missingObservations:[], [lifecycle]:receipt};
  if (profile === 'retirement') {
    receipt.exitStatus = receipt.functionalExitStatus = 143;
    result.recoveredLifecycle = {...receipt, operation:'recovery', finishedAt:'2026-01-02T09:59:10Z'};
    Object.assign(receipt, {cleanupStatus:1, retentionStatus:1, retained:true});
    result['experimental-envelope-retirement'] = {
      schema:'experimental-envelope-retirement/v1', revision, runId:receipt.runId, status:'OBSERVED',
      functionalExitStatus:143, firstCleanupStatus:1, firstRetentionStatus:1, recoveredCleanupStatus:0,
      recoveredRetentionStatus:0, retained:false, containersRetired:3, volumesRetired:2};
    return result;
  }
  Object.assign(result, {checkStatus:'PASS', imageDigest:digest(digit), stopped:[], lastCompleted:['http']});
  if (profile === 'kyverno') return result;
  result.producerCheckpoint = 'end CI-authorized';
  result[supervisor] = {profile, fixture:profile, engineSha:revision, producerExit:0, exitStatus:0,
    matrixStarted:true, matrixComplete:true};
  if (['fixed','node','java'].includes(profile)) {
    result.candidate = revision;
    result.matrixStatus = profile === 'fixed' ? 'PARTIAL' : 'OBSERVED';
  }
  return result;
}

export function fixtures() {
  const f13 = outcome('f13','f'), pair = outcome('pair','1');
  const identity = {profile:'node', revision, runId:f13[lifecycle].runId, digest:f13.imageDigest};
  const predicates = ['https://sigstore.dev/cosign/sign/v1', 'https://cyclonedx.org/bom',
    'https://slsa.dev/provenance/v1', 'https://tfm-goldenpath.dev/attestations/verification-results/v1'];
  const observations = {
    'f13-ci':{...identity, case:'f13-ci', observed:'MISSING_RESULTS', control:'ci-verification-gate',
      authenticatedPredicates:predicates.slice(0,3), beforeResultsExit:0, authorizedExit:42,
      inventoryComplete:true, stableInventory:true, resultsPresent:false,
      discovery:'referrers-api', classic:'MANIFEST_UNKNOWN'},
    'f13-admission':{...identity, case:'f13-admission', observed:'NOT_EXECUTED', control:'trusted-preparation',
      preparation:'CONFIGURATION_ERROR', reason:'DELIVERY_STAGE_NOT_ESTABLISHED', requestSent:false},
    'f13-recovery':{...identity, case:'f13-recovery', observed:'ACCEPT', control:'restricted-actor/admission',
      authenticatedPredicates:predicates, authorizedExit:0, preissuanceAdmission:'NO_GO',
      partialCatalog:'INVALID_CATALOG_IMAGE', create:'PASS', rollout:'PASS', deployedDigest:f13.imageDigest, http:'PASS'}
  };
  pair.preparedImages = [pair.imageDigest, digest('2')];
  const cases = {
    'l01-initial-rollout':['ACCEPT','restricted-actor-and-deployed-digest'],
    'l01-update':['ACCEPT','deployment-generation-replicaset-pods-digest'],
    'l01-http-both':['ACCEPT','consumer-commit-and-response']
  };
  for (const stage of ['initial','replacement']) {
    cases['l01-'+stage+'-i3-update'] = ['POLICY_REJECTED','gp-envelope-deployments'];
    cases['l01-'+stage+'-i3-pod-dry-run'] = ['POLICY_REJECTED','gp-envelope-pods'];
    cases['l01-'+stage+'-intact'] = ['ACCEPT','live-revision-after-update-and-pod'];
  }
  return [outcome('fixed','b'), {profile:'f13', section:'f13', observations}, f13,
    pair, {profile:'pair', section:'cases', cases}, outcome('node','c'), outcome('java','d'),
    outcome('retirement','e'), outcome('kyverno','9')];
}

export function log(notices = fixtures()) {
  const lines = ["Current runner version: '0.0.0-synthetic'", 'Complete job name: admission',
    ...notices.map(notice => '##[notice]'+JSON.stringify(notice)), 'Cleaning up orphan processes'];
  return Buffer.from(lines.map(line => '2026-01-02T10:00:00.0000000Z '+line+'\n').join(''));
}
