// Fixed synthetic GP28 cases. The policy evaluator and schema validator are real.
import test from 'node:test';
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {assess} from './support/reassessment.mjs';
import {append, finding, nextBasis, seal, trial} from './support/reassessment-fixture.mjs';
import {fingerprint, sha} from './support/reassessment-inputs.mjs';

const demo = new URL('../integration/deployed-image-reassessment.mjs', import.meta.url);

test('the offline command reports a changed risk on the same deployment without authorizing', () => {
  const run = spawnSync(process.execPath, [fileURLToPath(demo)], {
    encoding:'utf8', env:{PATH:process.env.PATH}, timeout:20000, maxBuffer:4096
  });
  assert.equal(run.status, 0, run.stderr);
  assert.equal(run.stderr, '');
  assert.match(run.stdout, /^SYNTHETIC/);
  const summary = JSON.parse(run.stdout.trimEnd().split('\n').at(-1));
  assert.equal(summary.trust, 'SYNTHETIC_ONLY');
  assert.equal(summary.before, 'NO_BLOCKER_OBSERVED');
  assert.equal(summary.after, 'SEVERE');
  assert.equal(summary.operations, 'TRIAGE');
  assert.equal(summary.redeploy, 'HOLD_RISK');
  assert.equal(summary.newlyObserved, 1);
  assert.match(run.stdout, /2026-01-02T08:00:01Z.*2026-01-02T09:00:01Z/);
  assert.doesNotMatch(run.stdout, /PASS|ALLOW|::|https?:|\/workspace/);
});

test('real pinned Conftest distinguishes severity, deduplicated messages and scope', async () => {
  const {oracle} = await import('../integration/deployed-image-reassessment.mjs');
  const evaluate = oracle();
  const x = trial(evaluate);
  // Same synthetic ID across packages, a distinct target, and duplicate rows.
  const medium = finding('MEDIUM');
  const mixed = [medium,finding('UNKNOWN','other'),medium];
  const clean = append(x, {findings:mixed, evaluate, alter:r => {
    r.Results[0].Vulnerabilities = [finding('LOW','base')];
  }});
  assert.equal(clean.exitCode, 0);
  const review = assess(x);
  assert.equal(review.attempts.at(-1).unknown, 1);
  assert.equal(review.unresolved, 0);
  assert.equal(review.attempts.at(-1).delta.added, 3);

  const high = finding('HIGH');
  const critical = {...finding('CRITICAL','other'),FixedVersion:'2.0.0'};
  const rejected = append(x, {findings:[critical,high,high], evaluate, alter:r => r.Results.reverse()});
  assert.equal(rejected.exitCode, 1);
  assert.equal(JSON.parse(rejected.policy)[0].failures.length, 2);
  const after = assess(x);
  assert.equal(after.unresolved, 2);
  assert.equal(after.attempts.at(-1).delta.escalated, 1);
  assert.equal(after.attempts.at(-1).delta.unseen, 1);
  append(x, {findings:[high,critical], evaluate});
  assert.equal(assess(x).attempts.at(-1).delta.repeated, 2);

  const y = trial(evaluate, ['lang-pkgs','node-pkg','nested/Node.js']);
  const distinct = append(y, {evaluate, findings:[high], alter:r => {
    r.Results[2].Vulnerabilities = [high];
  }});
  assert.equal(JSON.parse(distinct.policy)[0].failures.length, 1);
  assert.equal(assess(y).unresolved, 2);
});

test('reject conflicting findings, covered target loss and ambiguous association', () => {
  for (const alter of [
    r => { r.Results = []; },
    r => { r.Results.pop(); },
    r => { r.Results[1].Type = 'npm'; },
    r => { r.Results[1].Target = 'different'; },
    r => { r.Results.push(r.Results[1]); },
    r => { r.Results[1].Vulnerabilities.push(finding('LOW')); },
    r => { r.Results[1].Vulnerabilities.push({...finding('HIGH'),FixedVersion:'2'}); },
    r => { delete r.Results[1].Vulnerabilities[0].InstalledVersion; },
    r => { r.Results[1].Vulnerabilities[0].InstalledVersion = '9'; },
    r => { r.Results[1].Vulnerabilities[0].Severity = 'UNRATED'; },
    r => { r.Metadata.Reference = r.Metadata.Reference.replace('lab','other'); },
    r => { r.Metadata.RepoDigests.push(r.Metadata.Reference); },
    r => { r.Metadata.ImageID = r.Metadata.Reference.split('@')[1]; },
    r => { r.Metadata.OS.Name = 'different'; },
    r => { r.Trivy.Version = '0.76.2'; },
    r => { r.SchemaVersion = 1; },
    r => { r.ArtifactType = 'container_image'; },
    r => { r.ArtifactName = '/private/sbom.cdx.json'; },
  ]) {
    const x = trial();
    append(x, {findings:[finding('HIGH')], alter});
    const result = assess(x);
    assert.equal(result.redeploy, 'HOLD_ERROR', String(alter));
    assert.equal(result.unresolved, 0);
    assert.ok(!result.attempts.at(-1).delta);
  }
});

test('scanner, policy and integrity errors never count as a policy rejection', () => {
  for (const change of [
    s => { s.exitCode = 0; },
    s => { s.exitCode = 2; },
    s => { s.scannerExit = 1; },
    s => { s.stderr = '::error::PRIVATE'; },
    s => { s.policy = '[{"namespace":"other"}]'; },
    s => { s.policy = s.policy.replace('"successes":3','"successes":4'); },
    s => { s.policy = s.policy.replace('SYNTHETIC-001','SYNTHETIC-002'); },
    s => { s.report = s.report.replace('{"SchemaVersion":2','{"SchemaVersion":1,"SchemaVersion":2'); },
    s => { s.database.schema = 2; },
    s => { s.database.metadata.Version = 1; },
    s => { s.database.java = {metadata:{Version:1,UpdatedAt:s.basis.updatedAt}}; },
    s => { s.database.sha256['trivy.db'] = 'b'.repeat(64); },
    s => { delete s.database.sha256['metadata.json']; },
    s => { s.database.metadata.DownloadedAt = '2030-01-01T00:00:00Z';
      s.database.sha256['metadata.json'] = fingerprint(s.database.metadata); },
    s => { delete s.database; },
  ]) {
    const x = trial();
    const scan = append(x, {findings:[finding('HIGH')]});
    change(scan);
    seal(x);
    const result = assess(x);
    assert.equal(result.redeploy, 'HOLD_ERROR', String(change));
    assert.equal(result.unresolved, 0);
    assert.doesNotMatch(JSON.stringify(result), /PRIVATE|::|registry|sha256|vulnerability/i);
  }
});

test('runtime image, platform, config and protected context must all match', () => {
  for (const change of [
    (r, s) => { r.imageID = s.configDigest; },
    r => { r.imageID = r.image.replace('lab','other'); },
    r => { r.image = r.image.split('@')[0] + ':latest'; },
    r => { r.imageID = r.image.split('@')[1]; },
    r => { r.platform = 'linux/arm64'; },
    r => { delete r.imageID; },
    r => { r.contextSha256 = 'f'.repeat(64); },
    r => { r.indexDigest = r.image.split('@')[1]; },
  ]) {
    const x = trial();
    change(x.evidence.runtime, x.anchor.decision.subject);
    assert.deepEqual(assess(x).causes, ['RUNTIME']);
  }
  for (const image of ['repo:latest','registry.invalid/lab:latest@sha256:' + 'a'.repeat(64),
    'sha256:' + 'a'.repeat(64),'registry.invalid/lab@sha256:abc']) {
    const x = trial();
    x.anchor.decision.subject.image = image;
    assert.deepEqual(assess(x).causes, ['SUBJECT']);
  }
});

test('reject an index even at its actual digest and validate the manifest to config edge', () => {
  const x = trial();
  const subject = x.anchor.decision.subject;
  const manifest = JSON.parse(x.evidence.manifest);
  const index = {schemaVersion:2,mediaType:'application/vnd.oci.image.index.v1+json',
    manifests:[{digest:subject.image.split('@')[1],platform:{os:'linux',architecture:'amd64'}}]};
  function replace(value) {
    x.evidence.manifest = JSON.stringify(value);
    subject.image = 'registry.invalid/lab/quotes-node@sha256:' + sha(x.evidence.manifest);
    x.evidence.runtime.image = x.evidence.runtime.imageID = subject.image;
  }
  replace(index);
  assert.deepEqual(assess(x).causes, ['UNSUPPORTED_INDEX']);
  manifest.config.digest = 'sha256:' + 'a'.repeat(64);
  replace(manifest);
  assert.deepEqual(assess(x).causes, ['CONFIG']);
  const y = trial();
  y.evidence.config = y.evidence.config.replace('amd64','arm64');
  assert.deepEqual(assess(y).causes, ['CONFIG']);
});

test('bind inventory, report and evaluation bytes independently of a self-consistent substitute', () => {
  for (const key of ['sbom','manifest','config']) {
    const x = trial();
    x.evidence[key] += ' ';
    assert.equal(assess(x).redeploy, 'HOLD_ERROR');
  }
  for (const key of ['report','policy']) {
    const x = trial();
    const scan = append(x);
    scan[key] += ' ';
    scan[key + 'Sha256'] = sha(scan[key]);
    assert.deepEqual(assess(x).causes, ['ASSOCIATION']);
  }
  for (const change of [
    b => { b.metadata.component.properties.pop(); },
    b => { b.metadata.component.properties.push(b.metadata.component.properties[0]); },
    b => { b.metadata.component.name = 'other'; },
    b => { b.components[2]['bom-ref'] = b.components[1]['bom-ref']; },
    b => { b.metadata.tools.components[0].version = 'unknown'; },
  ]) {
    const x = trial();
    const bom = JSON.parse(x.evidence.sbom);
    change(bom);
    x.evidence.sbom = JSON.stringify(bom);
    x.anchor.decision.subject.sbomSha256 = sha(x.evidence.sbom);
    assert.deepEqual(assess(x).causes, ['SBOM']);
  }
});

test('redownload, later issuance and a new scan cannot rejuvenate a stale database', () => {
  const x = trial();
  x.anchor.verifiedAt = '2026-01-02T10:00:00Z';
  x.anchor.decision.decidedAt = '2026-01-02T09:00:00Z';
  append(x, {start:'2026-01-02T09:01:00Z'});
  const review = assess(x);
  assert.deepEqual(review.causes, ['STALE_DB']);
  assert.equal(review.attempts.at(-1).dbAgeSeconds, 93600);
  assert.equal(review.attempts.at(-1).scanAgeSeconds, 3480);
  assert.equal(review.redeploy, 'REFRESH_AND_RESCAN');
});

test('pure, isolated and unusable as a results predicate or analysis receipt', async () => {
  const {validateResults} = await import('../../../src/contracts.mjs');
  const x = trial();
  const fresh = structuredClone(x);
  const original = assess(x);
  nextBasis(x);
  append(x, {findings:[finding('CRITICAL')]});
  const copy = structuredClone(x);
  const review = assess(x);
  assert.deepEqual(assess(x), review);
  assert.deepEqual(x, copy);
  assert.deepEqual(assess(trial()), original);
  assert.deepEqual(trial(), fresh);
  for (const output of [original, review]) {
    assert.throws(() => validateResults(output, 'https://example.invalid/lab', 'a'.repeat(40)), /RESULTS/);
    for (const key of ['status','analysisSha256','image','checks','result']) assert.ok(!(key in output));
  }
});
