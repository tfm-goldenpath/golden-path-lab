// Synthetic GP26 freshness exercise. No scanner, admission or right to reuse.
import test from 'node:test';
import assert from 'node:assert/strict';
import {clocks} from './support/redeployment-clocks.mjs';
import {assess} from './support/reassessment.mjs';
import {trial, seal} from './support/reassessment-fixture.mjs';

test('same used DB, publication <= start <= finish implies DB age >= scan age', () => {
  // For a shared instant t, (t - publication) - (t - finish) = finish - publication.
  const {db24h, scan24h, tied24h} = clocks();
  const both = ['STALE_DB','STALE_SCAN'];
  assert.deepEqual(db24h, {at:'2026-01-02T08:00:00Z', next:'2026-01-02T08:00:01Z',
    staleAt:[], staleNext:['STALE_DB']});
  assert.deepEqual(scan24h, {at:'2026-01-02T09:00:00Z', next:'2026-01-02T09:00:01Z',
    staleAt:['STALE_DB'], staleNext:both});
  assert.deepEqual(tied24h, {...db24h, staleNext:both});
});

test('reject invalid ordering instead of deriving an earlier scan expiry', () => {
  for (const change of [{startedAt:'2026-01-01T07:59:59Z'}, {finishedAt:'2026-01-01T08:58:59Z'}]) {
    const x = trial();
    Object.assign(x.evidence.attempts[0],change);
    seal(x);
    assert.deepEqual(assess(x).causes, ['TIME']);
  }
});

test('a shorter scan window can expire first only in the illustrative comparison', () => {
  const {illustrativeScan12h} = clocks();
  assert.deepEqual(illustrativeScan12h, {at:'2026-01-01T21:00:00Z', next:'2026-01-01T21:00:01Z',
    staleAt:[], staleNext:['STALE_SCAN']});
  const x = trial();
  x.anchor.verifiedAt = illustrativeScan12h.next;
  assert.deepEqual(assess(x).causes, []);
});

test('an early advisory invalidates reuse and a fresh required DB cannot refresh a past scan', () => {
  const {advisory,replacement} = clocks();
  assert.deepEqual(advisory, {at:'2026-01-02T06:55:00Z', causes:['ADVISORY'], redeploy:'REFRESH_AND_RESCAN'});
  assert.deepEqual(replacement, {usedDbSeconds:86401, requiredDbSeconds:3601, causes:['BASIS_CHANGED','STALE_DB']});
});
