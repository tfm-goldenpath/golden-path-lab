// Read the public projection of experimental-envelope-observations.py. This
// checks consistency of notices only. No raw proofs or live objects are here.
import {isDeepStrictEqual as same} from 'node:util';

const profiles = ['fixed','f13','pair','node','java','retirement','kyverno'];
const sections = ['unreached','capacity','blockingAnalysis','f13','installation','javaTests','apt',
  'javaSecurity','attempts','downloads','availability','outcome','recovery','diagnostics','cases'];
const predicates = ['https://sigstore.dev/cosign/sign/v1','https://cyclonedx.org/bom',
  'https://slsa.dev/provenance/v1','https://tfm-goldenpath.dev/attestations/verification-results/v1'];
const lifecycle = 'evidence-lifecycle-summary';
const supervisor = 'experimental-envelope-profile';
const record = x => x !== null && typeof x === 'object' && !Array.isArray(x);
const token = (pattern,x) => typeof x === 'string' && pattern.test(x);
export const revision = x => token(/^[0-9a-f]{40}$/,x);
const image = x => token(/^sha256:[0-9a-f]{64}$/,x);
const delivery = x => token(/^delivery-[0-9a-f]{32}$/,x);

function check(condition) {
  if (!condition) throw new Error('Ambiguous or inconsistent admission observations');
}

function bind(actual, expected) {
  if (actual !== undefined && expected !== undefined) check(actual === expected);
}

function positionOf({profile,section}) {
  return profiles.indexOf(profile)*sections.length + sections.indexOf(section);
}

function index(notices, expected, annotations) {
  const groups = new Map(profiles.map(key => [key,new Map()]));
  const runs = new Set(), fixedCases = new Set();
  let engine, order = -1;
  for (const notice of notices) {
    check(record(notice));
    const {profile,section} = notice;
    const group = groups.get(profile);
    const position = positionOf(notice);
    check(group && sections.includes(section) && position >= order);
    order = position;
    if (section === 'f13') {
      check(profile === 'f13');
      check(Object.keys(notice).every(k=>['profile','section','observations','diagnostic'].includes(k)));
    }
    if (section === 'cases' && profile === 'pair')
      check(Object.keys(notice).every(k=>['profile','section','cases','diagnostic'].includes(k)));
    if (section === 'cases') check(['fixed','pair','node','java'].includes(profile));
    // Never let an out-of-profile contradiction hide behind a good pair.
    for (const values of [notice.cases,notice.observations]) {
      if (!record(values)) continue;
      for (const key of Object.keys(values)) {
        if (/^l01-/i.test(key)) check(profile === 'pair' && section === 'cases');
        if (/^f13-/i.test(key)) check(profile === 'f13' && section === 'f13');
      }
    }
    // The full fixed matrix is legitimately emitted in multiple notice batches.
    if (section === 'cases' && profile === 'fixed') {
      // Repeated check pages can overlap even when their block ranks agree.
      if (annotations) {
        check(record(notice.cases) && Object.keys(notice.cases).length);
        for (const id of Object.keys(notice.cases)) {
          check(!fixedCases.has(id));
          fixedCases.add(id);
        }
      }
      continue;
    }
    check(!group.has(section));
    group.set(section,notice);
    if (section !== 'outcome') continue;
    const inner = notice[supervisor];
    bind(inner?.profile,profile);
    bind(inner?.fixture,profile);
    const id = notice[lifecycle]?.runId;
    if (id !== undefined) {
      check(delivery(id) && !runs.has(id));
      runs.add(id);
    }
    for (const ref of [notice.engineSha,inner?.engineSha,notice.candidate]) {
      if (ref === undefined) continue;
      check(revision(ref));
      bind(ref,expected);
      bind(ref,engine);
      engine = ref;
    }
  }
  check(groups.get('f13').size || groups.get('pair').size);
  return {groups,engine};
}

// Output only known codes. A non-matching observation remains visible but
// cannot inherit the explanation for a matched, attributable rejection.
function step(id, observed, control, expected, matched) {
  const known = ['MISSING_RESULTS','NOT_EXECUTED','ACCEPT','POLICY_REJECTED','INTEGRATION_ERROR','CONFIGURATION_ERROR'];
  return {id, observed:known.includes(observed) ? observed : 'UNKNOWN', expected,
    control:matched ? control : null, matched:!!matched};
}

function before(notice, runId, digest, engine) {
  const values = notice?.observations ?? {};
  check(record(values));
  const fields = {
    'f13-ci':{observed:'MISSING_RESULTS',control:'ci-verification-gate',beforeResultsExit:0,
      authorizedExit:42,inventoryComplete:true,stableInventory:true,resultsPresent:false,
      classic:'MANIFEST_UNKNOWN',authenticatedPredicates:predicates.slice(0,3).sort()},
    'f13-admission':{observed:'NOT_EXECUTED',control:'trusted-preparation',requestSent:false,
      preparation:'CONFIGURATION_ERROR',reason:'DELIVERY_STAGE_NOT_ESTABLISHED'},
    'f13-recovery':{observed:'ACCEPT',control:'restricted-actor/admission',authorizedExit:0,
      create:'PASS',rollout:'PASS',http:'PASS',deployedDigest:digest,partialCatalog:'INVALID_CATALOG_IMAGE',
      preissuanceAdmission:'NO_GO',authenticatedPredicates:[...predicates].sort()}
  };
  check(Object.keys(values).every(key => Object.hasOwn(fields,key)));
  return Object.entries(fields).map(([id,rule]) => {
    const row = values[id];
    if (row === undefined) return step(id,null,null,rule.observed,false);
    check(record(row));
    const identity = {case:id,profile:'node',runId,digest,revision:engine};
    for (const [k,v] of Object.entries(identity)) bind(row[k],v);
    bind(row.deployedDigest,digest);
    const actual = {...row};
    if (Array.isArray(actual.authenticatedPredicates))
      actual.authenticatedPredicates = [...actual.authenticatedPredicates].sort();
    if (id === 'f13-ci')
      rule.discovery = actual.discovery === 'referrers-tag' ? 'referrers-tag' : 'referrers-api';
    const matched = delivery(runId) && image(digest) && revision(engine) &&
      same(actual,{...identity,...rule});
    return step(id,row.observed,rule.control,rule.observed,matched);
  });
}

function replacement(notice) {
  // pair/cases carries only [decision, control]. Its association with the
  // prepared images depends on the ordered pair block and producer integrity.
  const values = notice?.cases ?? {};
  check(record(values));
  const fields = new Map();
  for (const stage of ['initial','replacement']) {
    const key = 'l01-'+stage+'-';
    if (stage === 'initial') fields.set(key+'rollout',['ACCEPT','restricted-actor-and-deployed-digest']);
    else fields.set('l01-update',['ACCEPT','deployment-generation-replicaset-pods-digest']);
    fields.set(key+'i3-update',['POLICY_REJECTED','gp-envelope-deployments']);
    fields.set(key+'i3-pod-dry-run',['POLICY_REJECTED','gp-envelope-pods']);
    fields.set(key+'intact',['ACCEPT','live-revision-after-update-and-pod']);
  }
  fields.set('l01-http-both',['ACCEPT','consumer-commit-and-response']);
  check(Object.keys(values).every(id => fields.has(id)));
  return [...fields].map(([id,rule]) =>
    step(id,values[id]?.[0],rule[1],rule[0],same(values[id],rule)));
}

function receiptFor(receipt,operation,status) {
  if (receipt?.schema !== lifecycle+'/v1' || receipt.mode !== 'development' ||
      receipt.operation !== operation || !delivery(receipt.runId) || receipt.functionalExitStatus !== status ||
      !token(/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z$/,receipt.finishedAt)) return false;
  const time = new Date(receipt.finishedAt);
  return Number.isFinite(+time) && time.toISOString().slice(0,19) === receipt.finishedAt.slice(0,19);
}

function removed(receipt) {
  return receipt.cleanupStatus === 0 && receipt.retentionStatus === 0 && receipt.retained === false;
}

// Only flag contradictions in the surrounding outcomes. This reader cannot
// establish the rest of the matrix or replace the producer's validator.
function surrounding(key, outcome, engine) {
  const receipt = outcome[lifecycle];
  if (key === 'retirement') {
    const recovery = outcome.recoveredLifecycle, drill = outcome['experimental-envelope-retirement'];
    return receiptFor(receipt,'run',143) && receipt.exitStatus === 143 && receipt.cleanupStatus === 1 &&
      receipt.retentionStatus === 1 && receipt.retained === true &&
      receiptFor(recovery,'recovery',143) && recovery.exitStatus === 143 && recovery.runId === receipt.runId &&
      removed(recovery) && drill?.schema === 'experimental-envelope-retirement/v1' &&
      drill.status === 'OBSERVED' && drill.revision === engine && drill.runId === receipt.runId &&
      drill.functionalExitStatus === 143 && drill.firstCleanupStatus === 1 && drill.firstRetentionStatus === 1 &&
      drill.recoveredCleanupStatus === 0 && drill.recoveredRetentionStatus === 0 && drill.retained === false;
  }
  const matrix = key === 'fixed' ? 'PARTIAL' : 'OBSERVED';
  return receiptFor(receipt,'run',0) && receipt.exitStatus === 0 && removed(receipt) &&
    outcome.checkStatus === 'PASS' && (key === 'kyverno' || outcome.matrixStatus === matrix);
}

function journey(name, group, engine) {
  const result = group.get('outcome') ?? {};
  const receipt = result[lifecycle] ?? {}, inner = result[supervisor] ?? {};
  const runId = receipt.runId, digest = result.imageDigest;
  if (digest !== undefined) check(image(digest));
  let second;
  if (name === 'pair' && result.preparedImages !== undefined) {
    const images = result.preparedImages;
    check(Array.isArray(images) && images.length === 2 && images.every(image));
    bind(images[0],digest);
    check(images[0] !== images[1] && !images.includes('sha256:'+'3'.repeat(64)));
    second = images[1];
  }
  const scope = ['profile','section','capacity','producerCheckpoint','imageDigest','checkStatus',
    'stopped','lastCompleted',lifecycle,supervisor,'producerExit','integrity','engineSha','missingObservations'];
  if (name === 'pair') scope.push('preparedImages');
  const steps = name === 'pair' ? replacement(group.get('cases')) :
    before(group.get('f13'),runId,digest,engine);
  const cleanup = receipt.cleanupStatus === 0 ? 'COMPLETE' :
    receipt.cleanupStatus === 1 ? 'FAILED' : 'UNKNOWN';
  const retention = receipt.retained === true ? 'RETAINED' :
    receipt.retentionStatus === 0 && receipt.retained === false ? 'REMOVED' :
      receipt.retentionStatus === 1 ? 'FAILED' : 'UNKNOWN';
  const integrity = ['PASS','ERROR','INCOMPLETE'].includes(result.integrity) ? result.integrity : 'UNKNOWN';
  const functional = receipt.functionalExitStatus === 0 ? 'PASS' :
    Number.isInteger(receipt.functionalExitStatus) ? 'FAILED' : 'UNKNOWN';
  const producer = result.producerExit === 0 && result.checkStatus === 'PASS' ? 'PASS' :
    result.producerExit === undefined && result.checkStatus === undefined ? 'UNKNOWN' : 'ERROR';
  const associated = Object.keys(result).every(k=>scope.includes(k)) &&
    Object.keys(receipt).every(k=>['schema','mode','operation','runId','finishedAt','exitStatus',
      'functionalExitStatus','cleanupStatus','retentionStatus','retained'].includes(k)) &&
    integrity === 'PASS' && revision(engine) && result.engineSha === engine &&
    image(digest) && (name === 'f13' || image(second)) && delivery(runId) &&
    same(inner,{profile:name,fixture:name,engineSha:engine,producerExit:0,exitStatus:0,
      matrixStarted:true,matrixComplete:true}) &&
    result.producerExit === 0 && result.checkStatus === 'PASS' && same(result.stopped,[]) &&
    result.producerCheckpoint === 'end CI-authorized' && same(result.lastCompleted,['http']) &&
    same(result.missingObservations,[]) && !group.has('unreached') && !group.has('blockingAnalysis') &&
    !Object.hasOwn(result,'reason') && ![...group.values()].some(x=>Object.hasOwn(x,'diagnostic')) &&
    receiptFor(receipt,'run',0) && (receipt.exitStatus === 0 ||
      (Number.isInteger(receipt.exitStatus) && receipt.exitStatus > 0 &&
       (cleanup === 'FAILED' || retention === 'FAILED' || retention === 'RETAINED')));
  if (!associated) {
    for (const step of steps) {
      step.matched = false;
      step.control = null;
    }
  }
  const complete = associated && removed(receipt) && steps.every(x=>x.matched);
  return {runId:runId ?? null,digest:digest ?? null,replacement:second ?? null,
    producer,integrity,functional,cleanup,retention,steps,complete};
}

// Pure projection of parsed notices in log order. Framing is established only
// by the streaming reader. A caller with annotations alone cannot assert EOF.
export function summarize(notices,{expected,ended=false,errors=false,annotations=false,warnings=false}={}) {
  check(Array.isArray(notices) && notices.length <= 128);
  if (expected !== undefined) check(revision(expected));
  // GitHub can present the whole check newest first. Reverse once or keep
  // the input unchanged. The index must then validate every adjacent block.
  if (annotations && notices.length > 1) {
    const first = positionOf(notices[0]), last = positionOf(notices.at(-1));
    check(first !== last);
    if (first > last) notices = notices.toReversed();
  }
  const {groups,engine} = index(notices,expected,annotations);
  const f13 = journey('f13',groups.get('f13'),engine);
  const pair = journey('pair',groups.get('pair'),engine);
  const fixed = groups.get('fixed').get('outcome')?.matrixStatus === 'PARTIAL' ? 'PARTIAL' : 'UNKNOWN';
  const gaps = [];
  if (annotations) gaps.push('ANNOTATIONS_ONLY');
  if (!ended || annotations) gaps.push('NO_JOB_END');
  if (warnings) gaps.push('CHECK_WARNING');
  if (errors) gaps.push('RUNNER_ERROR');
  if (fixed !== 'PARTIAL') gaps.push('FIXED_UNKNOWN');
  for (const key of profiles) {
    if (key === 'f13' || key === 'pair') continue;
    const outcome = groups.get(key).get('outcome');
    if (!outcome || outcome.integrity !== 'PASS' || outcome.producerExit !== 0 ||
        !revision(outcome.engineSha) || !surrounding(key,outcome,engine))
      gaps.push(key.toUpperCase()+'_OUTCOME_INCOMPLETE');
  }
  if (!f13.complete) gaps.push('F13_INCOMPLETE');
  if (!pair.complete) gaps.push('L01_INCOMPLETE');
  const summary = {state:gaps.length ? 'PARTIAL' : 'READ',engine:engine ?? null,fixed,gaps,f13,pair};
  return annotations ? {...summary,annotations:true} : summary;
}
