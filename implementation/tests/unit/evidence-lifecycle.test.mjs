import test from 'node:test';
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';

test('owned lifecycle retirement, recovery guards and bounds',()=>{
 const r=spawnSync('python3',['-I','-S',fileURLToPath(new URL('./test_evidence_lifecycle.py',import.meta.url))],{encoding:'utf8'});
 assert.equal(r.status,0,r.stdout+r.stderr);
});
