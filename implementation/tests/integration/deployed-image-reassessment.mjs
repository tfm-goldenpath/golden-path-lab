// Synthetic GP28 rehearsal. Only the checked-in contracts and Conftest are real.
import {spawnSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
import {fileURLToPath, pathToFileURL} from 'node:url';
import {manifest, validateSbom} from '../../../src/contracts.mjs';
import {verifyDeployedImage} from '../../../src/check-image-rollout.mjs';
import {assess} from '../unit/support/reassessment.mjs';
import {append, finding, nextBasis, trial} from '../unit/support/reassessment-fixture.mjs';
import {check, sha, tools} from '../unit/support/reassessment-inputs.mjs';

const root = new URL('../../', import.meta.url);

function conftest(args, input) {
  const result = spawnSync('conftest', args, {cwd:fileURLToPath(root), input, encoding:'utf8',
    env:{PATH:process.env.PATH, HOME:'/nonexistent', GOMAXPROCS:'2'}, timeout:8000, maxBuffer:65536});
  check(!result.error && result.stderr === '' && [0,1].includes(result.status), 'POLICY_ERROR');
  return result;
}

export function oracle() {
  const lock = JSON.parse(readFileSync(new URL('tools.lock.json', root))).tools;
  const version = conftest(['--version']);
  check(version.status === 0 && version.stdout.split('\n')[0] === 'Conftest: ' + tools.conftest
    && tools.conftest === lock.conftest.version && tools.trivy === lock.trivy.version
    && sha(readFileSync(new URL('policies/conftest/trivy.rego', root))) === tools.regoSha256, 'TOOLS');
  return report => {
    const result = conftest(['test','--policy','policies/conftest','--namespace','trivy',
      '--parser','json','--output','json','-'], report);
    // Project the stdin result to the compact test encoding, never a delivery receipt.
    return {exitCode:result.status, policy:JSON.stringify(JSON.parse(result.stdout)), stderr:result.stderr};
  };
}

function checkFixture({runtime, sbom}) {
  validateSbom(JSON.parse(sbom));
  const deployment = manifest(runtime.image);
  deployment.metadata.generation = 1;
  deployment.status = {observedGeneration:1, replicas:1, updatedReplicas:1, readyReplicas:1, availableReplicas:1};
  const pod = {metadata:{name:'demo', uid:'synthetic', namespace:'tfm-golden', labels:{app:'quotes-node'}},
    spec:deployment.spec.template.spec,
    status:{phase:'Running', conditions:[{type:'Ready',status:'True'}],
      containerStatuses:[{name:'quotes-node',ready:true,state:{running:{}},imageID:runtime.imageID}]}};
  verifyDeployedImage(runtime.image, deployment, {items:[pod]});
}

function firstStale(at) {
  return new Date(Date.parse(at) + 86401000).toISOString().replace('.000Z','Z');
}

function demonstrate() {
  const evaluate = oracle();
  const x = trial(evaluate);
  const {anchor,evidence} = x;
  checkFixture(evidence);
  const initial = evidence.attempts[0];
  const before = assess(x);
  nextBasis(x);
  anchor.advisoryAt = '2026-01-02T06:55:00Z';
  const refresh = assess(x);
  const change = finding('HIGH');
  const current = append(x, {findings:[change], evaluate});
  const after = assess(x);
  const last = after.attempts.at(-1);
  check(before.redeploy === 'REVERIFY' && refresh.redeploy === 'REFRESH_AND_RESCAN'
    && after.redeploy === 'HOLD_RISK' && last.observation === 'SEVERE' && last.delta.added === 1);
  console.log('SYNTHETIC GP28 | offline Node/Alpine | no live scan or deployment permission');
  console.log('Unchanged image', evidence.runtime.image, '| same original SBOM');
  console.log('Before', initial.finishedAt, '| simulated prior grant |', before.attempts[0].observation);
  console.log('First stale under proposed 24 h rule | DB', firstStale(initial.basis.updatedAt),
    '| scan', firstStale(initial.finishedAt));
  console.log('Earlier trigger', anchor.advisoryAt, '|', refresh.causes.join(' + '), '|', refresh.redeploy);
  console.log('After', current.finishedAt, '| new DB', current.basis.updatedAt,
    '| newly observed', change.VulnerabilityID, change.PkgName + '@' + change.InstalledVersion,
    change.Severity, '| no fix listed | publication time unknown');
  console.log('Review exposure, prepare a corrected image and require a new authenticated decision.');
  console.log(JSON.stringify({trust:after.trust, before:before.attempts[0].observation, after:last.observation,
    newlyObserved:last.delta.added, operations:after.operations, redeploy:after.redeploy}));
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try {
    check(process.argv.length === 2);
    demonstrate();
  } catch {
    console.error('Synthetic exercise incomplete. Check the pinned offline tools, contracts and input bindings.');
    process.exitCode = 1;
  }
}
