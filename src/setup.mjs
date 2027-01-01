// Bootstrap on a trusted Linux host. The installer receives only a private
// projection of the two npm inputs, never a consumer or a Docker build context.
import {spawn} from 'node:child_process';
import {once} from 'node:events';
import {setImmediate as nextTurn} from 'node:timers/promises';
import {lstatSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, renameSync, rmSync, writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {join} from 'node:path';
import {canonical, head, snapshot} from './consumer.mjs';
import {checkPackages, schemaProjection} from './validate-sbom-schema.mjs';

const tooling = 'implementation/tooling';
const inputs = ['implementation/versions.env', tooling + '/package.json', tooling + '/package-lock.json'];

function readInputs(root, revision) {
  // Reject aliases and special files before the snapshot can open any inputs.
  for (const dir of ['implementation', tooling])
    if (!lstatSync(join(root, dir)).isDirectory()) throw new Error('Expected a real directory: ' + dir);
  for (const name of inputs) {
    const stat = lstatSync(join(root, name));
    if (!stat.isFile() || stat.nlink !== 1 || ![0o600, 0o640, 0o644].includes(stat.mode & 0o7777))
      throw new Error('Expected an unlinked regular 0600/0640/0644 input: ' + name);
  }
  const {files} = snapshot(root, inputs, true, revision);
  return inputs.map(name => {
    const bytes = readFileSync(join(root, name));
    if (files.find(file => file.path === name)?.sha256 !== createHash('sha256').update(bytes).digest('hex'))
      throw new Error('Setup input changed: ' + name);
    return bytes.toString('utf8');
  });
}

function installerEnv(stage) {
  // Neither project npmrc, caller credentials, inherited Node options nor a
  // shared package cache are inputs. Preserve host TLS and proxy settings.
  const env = {PATH:process.env.PATH, HOME:stage, TMPDIR:stage,
    npm_config_userconfig:join(stage,'user.npmrc'), npm_config_globalconfig:join(stage,'global.npmrc'),
    npm_config_cache:join(stage,'cache'), npm_config_update_notifier:'false',
    npm_config_bin_links:'false', npm_config_workspaces:'false'};
  for (const key of ['https_proxy','http_proxy','no_proxy','HTTPS_PROXY','HTTP_PROXY','NO_PROXY',
    'NODE_EXTRA_CA_CERTS','SSL_CERT_FILE']) if (process.env[key]) env[key] = process.env[key];
  return env;
}

// A signal may arrive while synchronous filesystem or Git checks block the
// event loop. Keep handlers throughout staging and drain pending signals
// before deciding whether to publish a verified directory.
async function withStaging(folder, work) {
  let stage, active, interrupted;
  const signals = ['SIGHUP', 'SIGINT', 'SIGTERM'];
  function cancel(signal) {
    interrupted ??= signal;
    active?.kill(signal);
  }
  function checkCancellation() {
    if (interrupted) throw new Error('Setup interrupted by ' + interrupted);
  }
  async function runNpm(args, cwd, env) {
    checkCancellation();
    const probe = args[0] === '--version';
    active = spawn('npm', [...args, '--prefix', cwd], {cwd, env,
      stdio:['ignore', probe ? 'pipe' : 'inherit', 'inherit']});
    let output = '';
    if (probe) active.stdout.on('data', data => { output += data; });
    const [code, signal] = await once(active, 'close');
    active = undefined;
    checkCancellation();
    if (code !== 0) throw new Error('npm ' + args[0] + ' stopped: ' + (signal || code));
    return output.trim();
  }
  for (const signal of signals) process.on(signal, cancel);
  try {
    stage = mkdtempSync(join(folder, '.setup-'));
    await work(stage, runNpm, checkCancellation);
  } finally {
    try {
      if (stage) rmSync(stage, {recursive:true, force:true});
    } finally {
      for (const signal of signals) process.off(signal, cancel);
    }
  }
}

export async function setup(root) {
  const revision = head(canonical(root));
  const folder = join(root, tooling), destination = join(folder, 'node_modules');
  const [versions, manifest, lock] = readInputs(root, revision);
  const projection = schemaProjection(JSON.parse(manifest), JSON.parse(lock));
  // Read only literal assignments. Never source shell code or accept an
  // alternate assignment that would change the host probe's effective pin.
  const pins = new Map();
  for (const line of versions.split('\n')) {
    if (!line || line.startsWith('#')) continue;
    const match = /^([A-Z][A-Z_0-9]*)=([A-Za-z0-9_+./:=@-]+)$/.exec(line);
    if (!match || pins.has(match[1])) throw new Error('Invalid or ambiguous versions.env');
    pins.set(match[1], match[2]);
  }
  function pin(key) {
    const version = pins.get(key);
    if (!/^\d+\.\d+\.\d+$/.test(version)) throw new Error('Invalid pin: ' + key);
    return version;
  }
  if (process.platform !== 'linux' || process.arch !== 'x64' || process.versions.node !== pin('NODE_VERSION'))
    throw new Error('Use the pinned Linux AMD64 Node runtime.');
  function requireFresh() {
    if (lstatSync(destination, {throwIfNoEntry:false}))
      throw new Error('Refusing existing node_modules. Use preflight or a fresh engine.');
  }
  requireFresh();
  await withStaging(folder, async (stage, runNpm, checkCancellation) => {
    const cwd = join(stage, 'inputs'), env = installerEnv(stage);
    mkdirSync(cwd);
    for (const [file, value] of [['package.json', projection.manifest], ['package-lock.json', projection.lock]])
      writeFileSync(join(cwd, file), JSON.stringify(value) + '\n', {flag:'wx', mode:0o600});
    const npm = pin('NPM_VERSION');
    // Even --version otherwise scans ancestor package.json files for workspaces.
    if (await runNpm(['--version'], cwd, env) !== npm) throw new Error('Use npm ' + npm);
    await runNpm(['ci','--ignore-scripts','--no-audit','--no-fund'], cwd, env);
    const modules = join(cwd,'node_modules');
    if (!lstatSync(modules).isDirectory() ||
        readdirSync(modules).some(name => name !== '.package-lock.json' && !projection.names.has(name)))
      throw new Error('Unexpected installed package');
    checkPackages(projection, modules);
    readInputs(root, revision);
    // Two turns guarantee a poll phase even when the child closed in this tick.
    await nextTurn();
    await nextTurn();
    checkCancellation();
    requireFresh();
    renameSync(modules, destination);
  });
  console.log('Installed ' + projection.names.size + ' locked schema packages. Run bash bin/deliver preflight to check readiness.');
}
