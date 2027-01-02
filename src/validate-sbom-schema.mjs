// Offline official CycloneDX schema validation. No document URL is resolved.
import module, {createRequire} from 'node:module';
import {lstatSync, readFileSync, realpathSync, writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {fileURLToPath, pathToFileURL} from 'node:url';
import {join, relative} from 'node:path';
import {isDeepStrictEqual} from 'node:util';
const tooling = fileURLToPath(new URL('../implementation/tooling/', import.meta.url));
const modules = join(tooling, 'node_modules');
const require = createRequire(join(tooling, 'package.json'));
const directory = fileURLToPath(new URL('../implementation/schemas/cyclonedx-1.7/', import.meta.url));
const sha256 = b => createHash('sha256').update(b).digest('hex');
const dialect = 'http://json-schema.org/draft-07/schema#';
let cached;

function installed(name, directory = modules) {
  const file = join(directory, name, 'package.json');
  if (!lstatSync(file, {throwIfNoEntry:false})?.isFile() || realpathSync(file) !== file)
    throw new Error('Missing or linked local schema dependency: ' + name);
  return JSON.parse(readFileSync(file));
}

function validatorMetadata() {
  return {name:'ajv', version:installed('ajv').version, formats:installed('ajv-formats').version,
    internationalFormats:installed('ajv-formats-draft2019').version, formatMode:'full'};
}

function checkVersions(report) {
  if (report.validator.version!=='8.20.0' || report.validator.formats!=='3.0.1' || report.validator.internationalFormats!=='1.6.1')
    throw new Error('Unpinned schema validator');
}

// The editor launcher is the only separate leaf in the shared npm lock.
// Project the closed, flat dependency graph without resolving a second set of pins.
export function schemaProjection(manifest, lock) {
  const launcher = '@devcontainers/cli';
  const names = new Set(['ajv', 'ajv-formats', 'ajv-formats-draft2019']);
  const {name, version, dependencies} = manifest;
  const root = {name, version, dependencies};
  if (name !== 'golden-path-validation-tools' || !version ||
      !isDeepStrictEqual(manifest, {...root, private:true, type:'module'}) ||
      !isDeepStrictEqual(new Set(Object.keys(dependencies)), new Set([...names, launcher])) ||
      !isDeepStrictEqual(lock, {name, version, lockfileVersion:3, requires:true, packages:lock.packages}) ||
      !isDeepStrictEqual(lock.packages[''], root))
    throw new Error('Schema tooling manifest and lock disagree');
  checkVersions({validator:{version:dependencies.ajv, formats:dependencies['ajv-formats'],
    internationalFormats:dependencies['ajv-formats-draft2019']}});
  const packages = {...lock.packages};
  for (const dependency of [launcher, ...names]) {
    if (packages['node_modules/' + dependency]?.version !== dependencies[dependency])
      throw new Error('Unpinned schema validator dependency: ' + dependency);
  }
  for (const dependency of names) {
    if (!/^[a-z0-9][a-z0-9.-]*$/.test(dependency)) throw new Error('Unexpected schema package path');
    const pin = packages['node_modules/' + dependency];
    if (!pin || !/^\d+\.\d+\.\d+$/.test(pin.version) ||
        Object.keys(pin).some(key => !['version','resolved','integrity','license','funding','engines',
          'dependencies','peerDependencies','peerDependenciesMeta','bin'].includes(key)) ||
        pin.resolved !== 'https://registry.npmjs.org/' + dependency + '/-/' + dependency + '-' + pin.version + '.tgz' ||
        !/^sha512-[A-Za-z0-9+/]{86}==$/.test(pin.integrity))
      throw new Error('Unpinned schema validator dependency: ' + dependency);
    for (const edges of [pin.dependencies, pin.peerDependencies]) {
      for (const [child, range] of Object.entries(edges ?? {})) {
        if (!/^(?:\*|[\^~]?\d+\.\d+\.\d+)$/.test(range)) throw new Error('Unsupported schema dependency range');
        names.add(child);
      }
    }
  }
  if (Object.keys(packages).length !== names.size + 2)
    throw new Error('Unexpected schema lock contents');
  const selected = {...dependencies};
  delete selected[launcher];
  delete packages['node_modules/' + launcher];
  packages[''] = {...root, dependencies:selected};
  return {names, manifest:{...manifest, dependencies:selected}, lock:{...lock, packages}};
}

export function checkPackages({names, lock}, directory = modules) {
  for (const name of names) {
    const pkg = installed(name, directory), pin = lock.packages['node_modules/' + name];
    if (pkg.name !== name || pin.version !== pkg.version ||
        !isDeepStrictEqual(pkg.dependencies ?? {}, pin.dependencies ?? {}))
      throw new Error('Unpinned schema validator dependency: ' + name);
  }
}

export function checkLocalSchema() {
  const validator = validatorMetadata();
  checkVersions({validator});
  const projection = schemaProjection(JSON.parse(readFileSync(join(tooling, 'package.json'))),
    JSON.parse(readFileSync(join(tooling, 'package-lock.json'))));
  checkPackages(projection);
  const {names} = projection;
  // Node also searches ancestor directories and NODE_PATH. Check each resolution,
  // including imports inside the validators, before executing the resolved file.
  const hooks = module.registerHooks({resolve(request, context, next) {
    const result = next(request, context);
    if (result.url.startsWith('node:')) return result;
    const file = fileURLToPath(result.url);
    const [name, ...parts] = relative(modules, file).split('/');
    if (!names.has(name) || parts.includes('node_modules') || realpathSync(file) !== file ||
        (!request.startsWith('.') && request.split('/')[0] !== name))
      throw new Error('Expected local schema dependency: ' + request);
    return result;
  }});
  try {
    compileSchema();
    return validator;
  } finally {
    hooks.deregister();
  }
}

export function compileSchema(folder = directory) {
  const lock = JSON.parse(readFileSync(join(folder,'lock.json')));
  const files = ['LICENSE','bom-1.7.schema.json','cryptography-defs.schema.json','jsf-0.82.schema.json','spdx.schema.json'];
  if (folder === directory && (lock.repository !== 'https://github.com/CycloneDX/specification' ||
      lock.tag !== '1.7' || lock.license !== 'Apache-2.0' || !/^[0-9a-f]{40}$/.test(lock.revision) ||
      !isDeepStrictEqual(Object.keys(lock.files).sort(), files)))
    throw new Error('Unexpected CycloneDX schema lock');
  const Ajv = require('ajv'), formats = require('ajv-formats'), internationalFormats=require('ajv-formats-draft2019');
  // Official schemas contain annotation extensions; strict schema linting is
  // disabled, not validation. Formats remain assertions; no coercion/defaults.
  const ajv = new Ajv({strict:false,allErrors:true,validateFormats:true});
  formats(ajv,{mode:'full'});
  internationalFormats(ajv);
  // uri-js normalizes whitespace/percent escapes before the extension checks
  // syntax. Reject those invalid lexical forms before normalization.
  for (const name of ['iri','iri-reference']) {
    const validate=ajv.formats[name];
    ajv.addFormat(name,value=>!/[\u0000-\u0020\u007f]/u.test(value)
      && !/%(?![0-9a-f]{2})/i.test(value) && validate(value));
  }
  // Refuse unrecognized formats even though official annotation keywords are allowed.
  const checkFormats=value=>{
    if (!value || typeof value!=='object') return;
    if (typeof value.format==='string' && !ajv.formats[value.format]) throw new Error('Unconfigured schema format: '+value.format);
    for (const child of Object.values(value)) checkFormats(child);
  };
  for (const [file, hash] of Object.entries(lock.files)) {
    const bytes=readFileSync(join(folder,file));
    if (sha256(bytes)!==hash) throw new Error('Schema integrity mismatch: '+file);
    if (!file.endsWith('.schema.json')) continue;
    const schema=JSON.parse(bytes);
    if (schema.$schema!==dialect) throw new Error('Unsupported schema dialect');
    checkFormats(schema);
    ajv.addSchema(schema);
  }
  const id='http://cyclonedx.org/schema/bom-1.7.schema.json';
  const validate=ajv.getSchema(id);
  if (!validate) throw new Error('Official CycloneDX schema missing');
  return {validate,lock,id};
}
export function validateSchema(document, reportFile, documentBytes=Buffer.from(JSON.stringify(document)), folder=directory, context={}) {
  const report={...context,documentSha256:sha256(documentBytes),specVersion:document?.specVersion,
    schema:'http://cyclonedx.org/schema/bom-1.7.schema.json',dialect,
    validator:validatorMetadata(),
    status:'ERROR'};
  try {
    checkVersions(report);
    const compiled=folder===directory ? (cached ??= compileSchema()) : compileSchema(folder);
    report.schemaRevision=compiled.lock.revision; report.schemaFiles=compiled.lock.files;
    if (document?.specVersion!=='1.7') throw new Error('Unsupported CycloneDX specVersion; allowed: 1.7');
    if (!compiled.validate(document)) {
      report.status='INVALID'; report.errors=compiled.validate.errors;
      throw new Error('Official CycloneDX schema validation failed');
    }
    report.status='VALID';
    return report;
  } catch(e) { report.reason=e.message; throw e; }
  finally { if (reportFile) writeFileSync(reportFile,JSON.stringify(report,null,2)+'\n'); }
}
if (process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href) {
  const [, , file,report]=process.argv;
  try {
    const bytes=readFileSync(file);
    let doc;
    try { doc=JSON.parse(bytes); } catch(e) {
      writeFileSync(report,JSON.stringify({status:'MALFORMED',documentSha256:sha256(bytes),schema:'http://cyclonedx.org/schema/bom-1.7.schema.json',dialect,validator:{name:'ajv',version:installed('ajv').version},reason:e.message})+'\n'); throw e;
    }
    validateSchema(doc,report,bytes);
  } catch(e) { console.error('SBOM schema: '+e.message); process.exitCode=1; }
}
