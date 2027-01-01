// Read-only product prerequisites. The delivery coordinator owns capacity and admission.
import {execFileSync} from 'node:child_process';
import {join, posix, resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {canonical, captureConsumer, head, snapshot} from './consumer.mjs';
import {deliveryGenerated, deliverySources} from './delivery-source.mjs';
import {checkLocalSchema} from './validate-sbom-schema.mjs';

export function preflight(engine, consumer, toolsOnly) {
  engine = canonical(engine);
  const commit = head(engine);
  let profile = 'quotes-node';
  if (consumer) {
    const captured = captureConsumer(engine, consumer);
    profile = captured.schema;
    console.log('Consumer commit ' + captured.commit + '. Local Git configuration only. Remote identity NOT_CHECKED.');
  } else {
    // Use the fixed selection with the same two-way HEAD check as the consumer.
    // A one-way walk of the checkout cannot detect a missing committed child.
    const paths = deliverySources.map(name => posix.join('implementation', name));
    const fixed = snapshot(engine, paths, true, commit, undefined, deliveryGenerated);
    if (!fixed.files.some(f => /^\.github\/workflows\/[^/]+\.ya?ml$/.test(f.path)))
      throw new Error('Fixed workflow policy inputs are missing.');
    console.log('Selected inputs only. Repository-wide tracked changes NOT_CHECKED.');
  }
  console.log('PASS committed inputs for ' + profile + ' at engine ' + commit);
  execFileSync('bash', [join(engine, 'src/check-environment.sh'), toolsOnly ? '--product-tools' : '--product'],
    {stdio: 'inherit'});
  if (toolsOnly) {
    console.log('Local validators, capacity, build, admission and delivery NOT_CHECKED.');
    return;
  }
  try {
    const validator = checkLocalSchema();
    console.log('PASS local Ajv ' + validator.version + ' and locked CycloneDX schemas including LICENSE.');
  } catch (error) {
    throw new Error(error.message + '. Check the committed schemas and run bash bin/deliver setup on a fresh engine.');
  }
  console.log('PASS product preflight for ' + profile + '. No delivery or authorization.');
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try {
    // Do not let caller-side Git overrides select another tree or lazy-fetch objects.
    for (const key of Object.keys(process.env)) if (key.startsWith('GIT_')) delete process.env[key];
    Object.assign(process.env, {GIT_CONFIG_NOSYSTEM:'1', GIT_CONFIG_GLOBAL:'/dev/null',
      GIT_NO_LAZY_FETCH:'1', GIT_ALLOW_PROTOCOL:'', GIT_OPTIONAL_LOCKS:'0'});

    const engine = resolve(import.meta.dirname, '..');
    const [mode, consumer] = process.argv.slice(2);
    if (mode === 'setup' && process.argv.length === 3) {
      const {setup} = await import('./setup.mjs');
      await setup(engine);
    } else {
      if (!['0', '1'].includes(mode) || process.argv.length !== 4) throw new Error('Use bash bin/deliver preflight');
      preflight(engine, consumer, mode === '1');
    }
  } catch (error) {
    console.error((process.argv[2] === 'setup' ? 'Setup' : 'Preflight') + ' failed: ' + error.message);
    process.exitCode = 1;
  }
}
