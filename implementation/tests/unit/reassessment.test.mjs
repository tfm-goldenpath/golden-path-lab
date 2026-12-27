// Synthetic GP28 observations. No admission, scan or delivery is performed.
import test from 'node:test';
import assert from 'node:assert/strict';
import {assess} from './support/reassessment.mjs';
import {trial, append, nextBasis, finding, seal} from './support/reassessment-fixture.mjs';

test('a later severe finding on the same inventory survives failed and clean attempts', () => {
  const x = trial();
  const before = structuredClone(x.evidence);
  assert.equal(assess(x).redeploy, 'REVERIFY');
  nextBasis(x);
  assert.equal(assess(x).redeploy, 'REFRESH_AND_RESCAN');
  append(x, {findings:[finding('HIGH')]});
  append(x, {failure:'SCANNER_ERROR'});
  const failed = assess(x);
  assert.equal(failed.attempts.at(-1).observation, 'SCANNER_ERROR');
  assert.equal(failed.operations, 'TRIAGE');
  append(x);
  const after = assess(x);
  assert.ok(!('delta' in after.attempts.at(-1)));  // No comparison across a failed scan.
  assert.equal(after.unresolved, 1);
  assert.equal(after.redeploy, 'HOLD_RISK');
  assert.equal(after.trust, 'SYNTHETIC_ONLY');
  assert.deepEqual(x.evidence.attempts[0], before.attempts[0]);
});

test('the D2 hypothesis accepts exactly 24h and separates expiration from integrity', () => {
  const x = trial();
  x.anchor.verifiedAt = '2026-01-02T08:00:00Z';
  assert.equal(assess(x).redeploy, 'REVERIFY');
  x.anchor.verifiedAt = '2026-01-02T08:00:01Z';
  assert.deepEqual(assess(x).causes, ['STALE_DB']);
  x.anchor.verifiedAt = '2026-01-02T09:00:01Z';
  assert.deepEqual(assess(x).causes, ['STALE_DB','STALE_SCAN']);
  x.evidence.attempts[0].report += ' ';
  assert.equal(assess(x).redeploy, 'HOLD_ERROR');
});

test('a failed attempt cannot reset the original decision basis', () => {
  const x = trial();
  nextBasis(x);
  append(x, {failure:'SCANNER_ERROR'});
  assert.equal(assess(x).needsNewAuthority, true);
  append(x);
  const review = assess(x);
  assert.deepEqual(review.attempts.map(t => t.observation),
    ['NO_BLOCKER_OBSERVED','SCANNER_ERROR','NO_BLOCKER_OBSERVED']);
  assert.equal(review.redeploy, 'NEW_AUTHORITY');
  assert.equal(review.needsNewAuthority, true);
});

test('reject a republished prior database even across intervening attempts', () => {
  const x = trial();
  const first = x.anchor.required.dbSha256;
  nextBasis(x);
  append(x);
  const later = '2026-01-02T07:15:00Z';
  Object.assign(x.anchor.required, {dbSha256:first,updatedAt:later,effectiveAt:later});
  assert.deepEqual(assess(x).causes, ['REGRESSION']);
  append(x);
  assert.deepEqual(assess(x).causes, ['REGRESSION']);
});

test('an invalid clock or advisory supplies neither an attempt nor a usable decision', () => {
  assert.equal(assess(null).redeploy, 'HOLD_ERROR');
  for (const when of [undefined,0,1767261600,1767261600000,'2026-01-01T10:00:00',
    '2026-01-01T10:00:00.000Z','2026-01-01T11:00:00+01:00','2026-02-29T00:00:00Z',
    '2026-01-01T24:00:00Z','2026-01-01T10:00:01Z']) {
    const x = trial();
    x.anchor.advisoryAt = when;
    const review = assess(x);
    assert.deepEqual(review.causes, ['TIME']);
    assert.equal(review.attempts.length, 1);
    assert.equal(review.redeploy, 'HOLD_ERROR');
  }
});

test('a stale or substituted follow-up cannot erase an outstanding incident', () => {
  const x = trial();
  append(x, {findings:[finding('CRITICAL')]});
  x.anchor.verifiedAt = '2026-01-03T11:00:00Z';
  assert.deepEqual(assess(x).causes, ['UNRESOLVED_SEVERE','STALE_DB','STALE_SCAN']);
  const bad = append(x);
  bad.subject.image = 'registry.invalid/lab/other@' + bad.subject.image.split('@')[1];
  seal(x);
  const review = assess(x);
  assert.deepEqual(review.causes, ['UNRESOLVED_SEVERE','ASSOCIATION','STALE_DB']);
  assert.equal(review.redeploy, 'HOLD_RISK');
  assert.equal(review.attempts.at(-1).observation, 'ERROR');
});

test('both clocks are inclusive, remain independent and never use the decision date', () => {
  for (const [cutoff, field] of [['08','dbAgeSeconds'],['09','scanAgeSeconds']]) {
    for (const delta of [-1,0,1]) {
      const x = trial();
      const instant = Date.parse('2026-01-02T' + cutoff + ':00:00Z') + delta * 1000;
      x.anchor.verifiedAt = new Date(instant).toISOString().replace('.000Z','Z');
      const review = assess(x);
      assert.equal(review.attempts[0][field], 86400 + delta);
      assert.equal(review.causes.includes(cutoff === '08' ? 'STALE_DB' : 'STALE_SCAN'), delta > 0);
    }
  }
  const x = trial();
  nextBasis(x);
  x.anchor.verifiedAt = '2026-01-02T09:00:01Z';
  const review = assess(x);
  assert.equal(review.requiredDbAgeSeconds, 7201);
  assert.deepEqual(review.causes, ['BASIS_CHANGED','STALE_DB','STALE_SCAN']);
});

test('a change during analysis requires another scan and a fresh authority', () => {
  for (const revision of ['policyRevision','securityRevision']) {
    const x = trial();
    append(x, {start:'2026-01-01T09:30:00Z'});
    x.anchor.required[revision]++;
    x.anchor.required.effectiveAt = '2026-01-01T09:30:30Z';
    assert.deepEqual(assess(x).causes, ['BASIS_CHANGED']);
    append(x);
    assert.equal(assess(x).redeploy, 'NEW_AUTHORITY');
  }
  const x = trial();
  x.anchor.advisoryAt = '2026-01-01T09:15:00Z';
  assert.deepEqual(assess(x).causes, ['ADVISORY']);
  append(x, {start:'2026-01-01T09:30:00Z'});
  assert.equal(assess(x).redeploy, 'REFRESH_AND_RESCAN');
  nextBasis(x);
  append(x);
  assert.equal(assess(x).redeploy, 'NEW_AUTHORITY');
});

test('missing execution and scanner errors are separate from a valid policy denial', () => {
  for (const failure of ['NOT_EXECUTED','SCANNER_ERROR']) {
    const x = trial();
    append(x, {failure});
    const result = assess(x);
    assert.deepEqual(result.causes, [failure]);
    assert.equal(result.redeploy, 'HOLD_ERROR');
    assert.equal(result.unresolved, 0);
    assert.ok(!('scanAgeSeconds' in result.attempts[1]));
  }
});

test('replaying, omitting or injecting observations cannot substitute a clean history', () => {
  for (const change of [
    x => { x.evidence.attempts.pop(); },
    x => { x.evidence.attempts.push(x.evidence.attempts[0]); },
    x => { x.evidence.attempts.reverse(); },
    x => { x.evidence.attempts = {...x.evidence.attempts,length:2}; },
    x => { x.evidence.attempts[1].attempt = 1; seal(x); },
    x => { x.evidence.attempts[1].finishedAt = '2026-02-01T00:00:00Z'; seal(x); },
    x => { x.evidence.attempts[1].startedAt = '2026-01-01T08:30:00Z'; seal(x); },
    x => { x.evidence.attempts[1].tools.trivy = '0.76.2'; seal(x); },
    x => { x.evidence.attempts[1].tools.regoSha256 = 'a'.repeat(64); seal(x); },
    x => { x.evidence.attempts[1].subject.contextSha256 = 'b'.repeat(64); seal(x); },
  ]) {
    const x = trial();
    append(x);
    change(x);
    assert.equal(assess(x).redeploy, 'HOLD_ERROR');
  }
});

test('a corrupt middle receipt keeps the gap and still surfaces an independent CRITICAL', () => {
  for (const later of ['CRITICAL','clean','foreign','unsealed','early','incomplete']) {
    const x = trial();
    const damaged = append(x);
    const scan = append(x, {findings:later === 'clean' ? [] : [finding('CRITICAL')]});
    damaged.report += ' ';
    if (later === 'foreign') scan.subject.image = scan.subject.image.replace('lab','other');
    if (later === 'early') scan.startedAt = '2026-01-01T08:59:00Z';
    if (later === 'incomplete') {
      const report = JSON.parse(scan.report);
      report.Results.shift();
      scan.report = JSON.stringify(report);
    }
    seal(x);
    if (later === 'unsealed') scan.report += ' ';
    const review = assess(x);
    const critical = later === 'CRITICAL';
    assert.equal(review.unresolved, critical ? 1 : 0, later);
    assert.equal(review.operations, critical ? 'TRIAGE' : 'INVESTIGATE');
    assert.equal(review.redeploy, critical ? 'HOLD_RISK' : 'HOLD_ERROR');
    assert.equal(review.history, 'DISCONTINUOUS');
    assert.equal(review.attempts[1].cause, 'ASSOCIATION');
    assert.equal(review.attempts[2].observation,
      critical ? 'SEVERE' : later === 'clean' ? 'NO_BLOCKER_OBSERVED' : 'ERROR');
    assert.ok(!('delta' in review.attempts[2]));
  }
});

test('unverified attempts cannot poison later validation or clear earlier incidents', () => {
  const x = trial();
  append(x, {findings:[finding('HIGH')]});
  nextBasis(x);
  const damaged = append(x);
  damaged.basis.updatedAt = '2026-01-02T06:00:00Z';
  seal(x);
  append(x, {findings:[finding('CRITICAL','other')]});
  append(x);
  const review = assess(x);
  assert.equal(review.unresolved, 2);
  assert.equal(review.attempts[2].cause, 'DATABASE');
  assert.equal(review.attempts[3].blocking, 1);
  assert.equal(review.redeploy, 'HOLD_RISK');
  assert.ok(review.attempts.slice(2).every(row => !('delta' in row)));
});

test('classify every severity transition without assigning UNKNOWN a rank', () => {
  const x = trial();
  for (const level of ['UNKNOWN','HIGH','LOW','MEDIUM','UNKNOWN','UNKNOWN']) {
    append(x, {findings:[finding(level)]});
  }
  const review = assess(x);
  const transitions = review.attempts.slice(1).map(row => Object.keys(row.delta).filter(k => row.delta[k]));
  assert.deepEqual(transitions, [['added'],['reclassified'],['decreased'],['escalated'],['reclassified'],['repeated']]);
  assert.equal(review.unresolved, 1);
  assert.equal(review.redeploy, 'HOLD_RISK');
});

test('unexecuted scans and scanner errors cannot carry evaluation output', () => {
  for (const failure of ['NOT_EXECUTED','SCANNER_ERROR']) {
    for (const conflicting of [{exitCode:0,policySha256:'a'.repeat(64)}, {reportSha256:'a'.repeat(64)},
      {stderr:''}, {policy:'[]'}, {report:'{}'}, {scannerExit:0}, {status:'PASS'}]) {
      const x = trial();
      Object.assign(append(x, {failure}), conflicting);
      seal(x);
      assert.deepEqual(assess(x).causes, ['CONFLICT']);
    }
  }
});

test('omitted and null vulnerability lists remain valid on covered targets', () => {
  const x = trial();
  append(x, {alter:r => {
    delete r.Results[0].Vulnerabilities;
    r.Results[1].Vulnerabilities = null;
  }});
  assert.equal(assess(x).attempts[1].observation, 'NO_BLOCKER_OBSERVED');
});

test('deletion, substitution or insertion cannot hide a shifted sealed incident or repair order', () => {
  for (const edit of [
    rows => rows.splice(1,1),
    rows => rows.splice(1,0,{}),
    rows => rows.splice(1,0,{...rows[2], report:'forged'}),
    rows => rows.reverse(),
    rows => rows.push(rows[2]),
  ]) {
    const x = trial();
    append(x);
    append(x, {findings:[finding('CRITICAL')]});
    edit(x.evidence.attempts);
    const review = assess(x);
    assert.equal(review.history, 'DISCONTINUOUS');
    assert.equal(review.redeploy, 'HOLD_RISK');
    assert.equal(review.unresolved, 1);
    assert.equal(review.attempts[2].observation, 'SEVERE');
    assert.ok(!review.attempts[2].delta);
  }
});
