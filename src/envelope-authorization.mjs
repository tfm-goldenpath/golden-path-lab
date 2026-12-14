// Experimental, opt-in local preparation. This is not an admission controller.
// E identifies every byte of the classic OCI DSSE envelope blob, not a statement,
// bundle, manifest, publisher annotation or verifier's reserialized JSON.
import fs from 'node:fs';
import path from 'node:path';
import {createHash, createPublicKey} from 'node:crypto';
import {spawnSync} from 'node:child_process';
import {isDeepStrictEqual} from 'node:util';
import {pathToFileURL} from 'node:url';
import {parseEnvelopes} from './bundle-envelope.mjs';
import {RESULTS_TYPE, RESULTS_POLICY_VERSION, assertDigest, validateProducer, validateConsumerBinding, validateStatementPredicate, validateDeliveryChecks} from './contracts.mjs';

export const EVIDENCE_TYPES = Object.freeze({signature:'https://sigstore.dev/cosign/sign/v1',sbom:'https://cyclonedx.org/bom',provenance:'https://slsa.dev/provenance/v1',results:RESULTS_TYPE});
const kinds=Object.keys(EVIDENCE_TYPES);
const MAX_FILE_BYTES=16*1024*1024, MAX_TOTAL_BYTES=128*1024*1024, MAX_CATALOG_BYTES=256*1024;
const hex=value=>typeof value==='string' && /^[a-f0-9]{64}$/.test(value);
const sha=bytes=>createHash('sha256').update(bytes).digest('hex');
const object=value=>value!==null && typeof value==='object' && !Array.isArray(value);
const label=value=>typeof value==='string' && /^[a-z0-9][a-z0-9._-]{0,62}$/.test(value);
const filename=value=>typeof value==='string' && value.length>0 && value.length<=4096 && !value.includes('\0');
const namespace=value=>typeof value==='string' && /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(value);
function shape(value,required,optional=[]) {
  return object(value) && required.every(k=>Object.hasOwn(value,k)) && Object.keys(value).every(k=>required.includes(k)||optional.includes(k));
}
export class EnvelopeAuthorizationError extends Error {
  constructor(category,reason) {super(`${category}: ${reason}`);this.name='EnvelopeAuthorizationError';this.category=category;this.reason=reason;}
}
const fail=(category,reason)=>{throw new EnvelopeAuthorizationError(category,reason);};
const config=reason=>fail('CONFIGURATION_ERROR',reason);
function parse(bytes,category='CONFIGURATION_ERROR',reason='MALFORMED_JSON') {
  try {return JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes));}
  catch {fail(category,reason);}
}
function asBytes(value,limit=MAX_CATALOG_BYTES) {
  if(!(typeof value==='string'||Buffer.isBuffer(value))) config('INVALID_DOCUMENT_BYTES');
  const bytes=Buffer.isBuffer(value)?value:Buffer.from(value);
  if(!bytes.length||bytes.length>limit) config('DOCUMENT_SIZE_LIMIT');
  return bytes;
}
// Pin each path across the operation, including repeated reads of the same
// state through the delivery checks. A renamed file can leave the fd intact.
export function safeRead(file,budget,limit=MAX_FILE_BYTES) {
  let fd;
  try {
    const parent=path.dirname(file);
    if(fs.realpathSync(parent)!==path.resolve(parent)) fail('INTEGRATION_ERROR','INPUT_SYMLINK_PARENT');
    const directory=ownedDirectory(parent);
    const stat=()=>fs.lstatSync(file,{bigint:true});
    const identity=s=>[s.dev,s.ino,s.ctimeNs,s.mtimeNs,s.size,directory.dev,directory.ino].join('/');
    const initial=stat();
    if(!initial.isFile()||initial.nlink!==1n||initial.uid!==BigInt(process.getuid())||initial.size<1||initial.size>limit) {
      fail('INTEGRATION_ERROR','INPUT_SIZE_OR_TYPE');
    }
    const expected=identity(initial);
    if(budget) {
      budget.files??=new Map();
      if(budget.files.has(file)&&budget.files.get(file)!==expected) fail('INTEGRATION_ERROR','INPUT_CHANGED');
      budget.files.set(file,expected);
      if((budget.used+=Number(initial.size))>MAX_TOTAL_BYTES) fail('INTEGRATION_ERROR','INPUT_BUDGET_EXCEEDED');
    }
    fd=fs.openSync(file,fs.constants.O_RDONLY|fs.constants.O_NOFOLLOW|fs.constants.O_NONBLOCK);
    const verify=()=>{
      if(identity(fs.fstatSync(fd,{bigint:true}))!==expected) fail('INTEGRATION_ERROR','INPUT_CHANGED');
    };
    verify();
    const bytes=Buffer.alloc(Number(initial.size));
    let offset=0;
    while(offset<bytes.length) {
      const n=fs.readSync(fd,bytes,offset,bytes.length-offset,null);
      if(!n) fail('INTEGRATION_ERROR','INPUT_CHANGED');
      offset+=n;
    }
    const current=ownedDirectory(parent);
    if(fs.readSync(fd,Buffer.alloc(1),0,1,null)||identity(stat())!==expected||
       current.dev!==directory.dev||current.ino!==directory.ino) fail('INTEGRATION_ERROR','INPUT_CHANGED');
    verify();
    return bytes;
  } catch(error) {
    if(error instanceof EnvelopeAuthorizationError) throw error;
    fail('INTEGRATION_ERROR','INPUT_UNAVAILABLE');
  } finally {if(fd!==undefined) fs.closeSync(fd);}
}

export function readDeliveryState(directory,budget) {
  const state=parse(safeRead(path.join(directory,'state.json'),budget,1024*1024));
  if(!object(state)||state.mode!=='local'||state.identity!=='local-development-key'||
     !['delivery-v1','consumer-v1'].includes(state.profile)||!filename(state.private)||
     !filename(state.imageRepository)||!/^sha256:[a-f0-9]{64}$/.test(state.digest)) config('LOCAL_DEVELOPMENT_RECEIPT_REQUIRED');
  return state;
}
function imageConfiguration(value) {
  if(!shape(value,['image','source','producer'],['consumerBinding','deliveryConfigurationSha256']) || !shape(value.source,['repository','commit'],['snapshot'])
    || typeof value.source.repository!=='string'||!/^https:\/\/[^\s]+$/.test(value.source.repository)
    || typeof value.source.commit!=='string'||!/^[a-f0-9]{40}$/.test(value.source.commit)) config('INVALID_IMAGE_CONFIGURATION');
  if((Object.hasOwn(value.source,'snapshot')&&!hex(value.source.snapshot)) || (Object.hasOwn(value,'deliveryConfigurationSha256')&&!hex(value.deliveryConfigurationSha256))) config('INVALID_IMAGE_CONFIGURATION');
  try {
    assertDigest(value.image);
    validateProducer(value.producer,value.consumerBinding?'consumer-v1':'laboratory');
    if(value.consumerBinding) {
      validateConsumerBinding(value.consumerBinding,value.consumerBinding);
      if(value.producer!==value.consumerBinding.producer) config('PRODUCER_BINDING_MISMATCH');
    }
  } catch {config('INVALID_IMAGE_CONFIGURATION');}
}
function commonConfiguration(value) {
  if(value.policyVersion!==RESULTS_POLICY_VERSION || !shape(value.admission,['namespace','context'])
    || !namespace(value.admission.namespace)||!label(value.admission.context)
    || !Array.isArray(value.images)||value.images.length<1||value.images.length>4) config('INVALID_PREPARATION_CONTEXT');
  const images=new Set();
  for(const image of value.images) {
    imageConfiguration(image);
    if(images.has(image.image)) config('DUPLICATE_IMAGE');
    images.add(image.image);
  }
}
function validateConfiguration(value) {
  if(!shape(value,['schema','authority','policyVersion','admission','images'])||value.schema!=='experimental-envelope-preparation/v1'
    || !shape(value.authority,['name','mode','publicKey','trustedRoot'])||!label(value.authority.name)
    ||value.authority.mode!=='local-key'||!filename(value.authority.publicKey)||!filename(value.authority.trustedRoot)) config('INVALID_PREPARATION_CONFIGURATION');
  commonConfiguration(value);
  return value;
}
function publicKey(bytes) {
  try {
    const pem=new TextDecoder('utf-8',{fatal:true}).decode(bytes);
    if(!/^-----BEGIN PUBLIC KEY-----\r?\n[A-Za-z0-9+/=\r\n]+-----END PUBLIC KEY-----\r?\n?$/.test(pem)) config('INVALID_PUBLIC_KEY');
    createPublicKey(pem);
    return pem;
  } catch {config('INVALID_PUBLIC_KEY');}
}
function validateAssociations(associations,configuration) {
  if(!shape(associations,['images'])||!Array.isArray(associations.images)||associations.images.length!==configuration.images.length) config('INVALID_ASSOCIATIONS');
  const seen=new Set();
  for(const association of associations.images) {
    if(!shape(association,['image','evidence'])||seen.has(association.image)||!configuration.images.some(i=>i.image===association.image)
      || !shape(association.evidence,kinds)) config('INVALID_ASSOCIATIONS');
    seen.add(association.image);
    for(const kind of kinds) {
      const files=association.evidence[kind];
      if(!shape(files,['bundle','envelope'])||!filename(files.bundle)||!filename(files.envelope)) config('INVALID_EVIDENCE_ASSOCIATION');
    }
  }
}
export function validatePreparedStatement(statement,image,kind) {
  try {
    if(!Object.hasOwn(EVIDENCE_TYPES,kind)||statement?.predicateType!==EVIDENCE_TYPES[kind]
      ||!Array.isArray(statement.subject)||!statement.subject.length
      ||statement.subject.some(s=>s?.digest?.sha256!==image.image.split('@sha256:')[1])) throw new Error();
    validateStatementPredicate(statement.predicate,EVIDENCE_TYPES[kind],image.source.repository,image.source.commit,image.producer,image.consumerBinding);
  } catch {fail('POLICY_REJECTED','SELECTED_CONTENT_NOT_CONFORMING');}
}
function associate(bundleBytes,envelopeBytes) {
  try {
    const bundle=parse(bundleBytes,'POLICY_REJECTED','INVALID_BUNDLE');
    if(!shape(bundle,['mediaType','verificationMaterial','dsseEnvelope'])) fail('POLICY_REJECTED','INVALID_BUNDLE');
    const [statement]=parseEnvelopes(bundleBytes.toString('utf8'),{bundlesOnly:true});
    const envelope=parse(envelopeBytes,'POLICY_REJECTED','INVALID_ENVELOPE');
    if(!shape(envelope,['payloadType','payload','signatures'])||!shape(bundle.dsseEnvelope,['payloadType','payload','signatures'])
      ||!isDeepStrictEqual(envelope,bundle.dsseEnvelope)) fail('POLICY_REJECTED','ENVELOPE_BUNDLE_MISMATCH');
    const statementBytes=Buffer.from(envelope.payload,'base64');
    new TextDecoder('utf-8',{fatal:true}).decode(statementBytes);
    return {statement,statementBytes};
  } catch(error) {
    if(error instanceof EnvelopeAuthorizationError) throw error;
    fail('POLICY_REJECTED','INVALID_BUNDLE_OR_ENVELOPE');
  }
}
function verifyVersion(cosign) {
  const run=spawnSync(cosign,['version','--json'],{encoding:'utf8',timeout:5000,maxBuffer:16384,stdio:['ignore','pipe','ignore']});
  let version;
  try {version=JSON.parse(run.stdout).gitVersion;} catch { /* Missing/untrusted output remains an integration error. */ }
  if(run.error||run.status!==0||version!=='v3.1.4') fail('INTEGRATION_ERROR','PINNED_COSIGN_UNAVAILABLE');
}
function verifyBundle(cosign,bundle,key,root,image,type) {
  const run=spawnSync(cosign,['verify-blob-attestation','--key',key,'--trusted-root',root,'--insecure-ignore-tlog',
    '--bundle',bundle,'--digest',image.split('@sha256:')[1],'--digestAlg','sha256','--type',type],
  {timeout:30000,stdio:'ignore'});
  // A nonzero process status does not distinguish an invalid signature from a
  // verifier/environment failure. Never label it an attributable policy rejection.
  if(run.error||run.status!==0) fail('INTEGRATION_ERROR','AUTHENTICATION_NOT_ESTABLISHED');
}
function ownedDirectory(directory) {
  let stat;
  try {stat=fs.lstatSync(directory);} catch {fail('INTEGRATION_ERROR','WORK_DIRECTORY_UNAVAILABLE');}
  if(!stat.isDirectory()||stat.uid!==process.getuid()||fs.realpathSync(directory)!==path.resolve(directory)) fail('INTEGRATION_ERROR','WORK_DIRECTORY_NOT_OWNED');
  return stat;
}
// Caller supplies a trusted, owned work directory under the existing lifecycle
// supervisor. Crashes are recovered by that owner, not a second retention system.
export function prepareEnvelopeAuthorization(configurationBytes,associations,{baseDirectory=process.cwd(),workDirectory,cosign='cosign',budget={used:0}}={}) {
  const bytes=asBytes(configurationBytes), configuration=validateConfiguration(parse(bytes));
  validateAssociations(associations,configuration);
  if(!filename(workDirectory)) config('WORK_DIRECTORY_REQUIRED');
  ownedDirectory(workDirectory);
  const keyBytes=safeRead(path.resolve(baseDirectory,configuration.authority.publicKey),budget,16384);
  const pem=publicKey(keyBytes);
  const rootBytes=safeRead(path.resolve(baseDirectory,configuration.authority.trustedRoot),budget,1024*1024);
  if(!object(parse(rootBytes))) config('INVALID_TRUSTED_ROOT');
  // Snapshot all selected bytes before invoking the verifier. Later source-file
  // replacement cannot make content validation consume a different statement.
  const snapshots=configuration.images.map(image=>({image,evidence:Object.fromEntries(kinds.map(kind=>{
    const files=associations.images.find(a=>a.image===image.image).evidence[kind];
    const bundle=safeRead(path.resolve(baseDirectory,files.bundle),budget),envelope=safeRead(path.resolve(baseDirectory,files.envelope),budget);
    return [kind,{bundle,envelope,...associate(bundle,envelope)}];
  }))}));
  verifyVersion(cosign);
  const scratch=fs.mkdtempSync(path.join(workDirectory,'.envelope-auth-')), identity=ownedDirectory(scratch);
  let primary, catalog;
  try {
    const key=path.join(scratch,'authority.pub'),root=path.join(scratch,'trusted-root.json');
    fs.writeFileSync(key,keyBytes,{flag:'wx',mode:0o600});fs.writeFileSync(root,rootBytes,{flag:'wx',mode:0o600});
    const images=[];
    for(const [index,snapshot] of snapshots.entries()) {
      const evidence={};
      for(const kind of kinds) {
        const selected=snapshot.evidence[kind],file=path.join(scratch,`${index}-${kind}.bundle`);
        fs.writeFileSync(file,selected.bundle,{flag:'wx',mode:0o600});
        verifyBundle(cosign,file,key,root,snapshot.image.image,EVIDENCE_TYPES[kind]);
        validatePreparedStatement(selected.statement,snapshot.image,kind);
        evidence[kind]={predicateType:EVIDENCE_TYPES[kind],envelopeSha256:sha(selected.envelope),bundleSha256:sha(selected.bundle),statementSha256:sha(selected.statementBytes)};
      }
      images.push({...snapshot.image,evidence});
    }
    catalog={schema:'experimental-envelope-authorization/v1',representation:'oci-dsse-envelope-blob/v1',
      authority:{name:configuration.authority.name,mode:'local-key',publicKey:pem,publicKeySha256:sha(keyBytes),trustedRootSha256:sha(rootBytes),transparency:'not-required-local-experimental'},
      policyVersion:configuration.policyVersion,configurationSha256:sha(bytes),admission:configuration.admission,images};
  } catch(error) {primary=error instanceof EnvelopeAuthorizationError?error:new EnvelopeAuthorizationError('INTEGRATION_ERROR','PREPARATION_IO_FAILED');}
  finally {
    try {
      const current=ownedDirectory(scratch);
      if(current.dev!==identity.dev||current.ino!==identity.ino) fail('INTEGRATION_ERROR','SCRATCH_IDENTITY_CHANGED');
      fs.rmSync(scratch,{recursive:true});
    } catch {if(primary) primary.cleanup='INCOMPLETE';else primary=new EnvelopeAuthorizationError('INTEGRATION_ERROR','SCRATCH_CLEANUP_INCOMPLETE');}
  }
  if(primary) throw primary;
  return catalog;
}
// Integrity is checked against an independently supplied preparation receipt.
// Computing an expected digest from workload-controlled bytes grants no trust.
export function validateCatalog(catalogBytes,expectedSha256) {
  const bytes=asBytes(catalogBytes);
  if(!hex(expectedSha256)) config('EXPECTED_CATALOG_DIGEST_REQUIRED');
  if(sha(bytes)!==expectedSha256) config('CATALOG_DIGEST_MISMATCH');
  const value=parse(bytes);
  if(!shape(value,['schema','representation','authority','policyVersion','configurationSha256','admission','images'])
    ||value.schema!=='experimental-envelope-authorization/v1'||value.representation!=='oci-dsse-envelope-blob/v1'||!hex(value.configurationSha256)
    ||!shape(value.authority,['name','mode','publicKey','publicKeySha256','trustedRootSha256','transparency'])||!label(value.authority.name)
    ||value.authority.mode!=='local-key'||value.authority.transparency!=='not-required-local-experimental'
    ||!hex(value.authority.trustedRootSha256)||!hex(value.authority.publicKeySha256)||typeof value.authority.publicKey!=='string') config('INVALID_CATALOG');
  publicKey(Buffer.from(value.authority.publicKey));
  if(sha(value.authority.publicKey)!==value.authority.publicKeySha256) config('AUTHORITY_DIGEST_MISMATCH');
  if(!Array.isArray(value.images)) config('INVALID_CATALOG_IMAGES');
  const configuration={...value,images:value.images.map(image=>{
    if(!shape(image,['image','source','producer','evidence'],['consumerBinding','deliveryConfigurationSha256'])||!shape(image.evidence,kinds)) config('INVALID_CATALOG_IMAGE');
    const seen=new Set();
    for(const kind of kinds) {
      const e=image.evidence[kind];
      if(!shape(e,['predicateType','envelopeSha256','bundleSha256','statementSha256'])||e.predicateType!==EVIDENCE_TYPES[kind]
        ||!hex(e.envelopeSha256)||!hex(e.bundleSha256)||!hex(e.statementSha256)||seen.has(e.envelopeSha256)) config('INVALID_CATALOG_EVIDENCE');
      seen.add(e.envelopeSha256);
    }
    const {evidence,...context}=image;return context;
  })};
  commonConfiguration(configuration);
  return value;
}
// The existing development lifecycle owns these inputs. Original bundles remain
// canonical. The four additional envelope blobs are functional admission inputs
// under the same supervisor; they are neither historical copies nor an archive.
function deliveryInputs(stateDirectory, lifecycle, budget) {
  ownedDirectory(stateDirectory);
  const original = name => safeRead(path.join(stateDirectory, name), budget);
  const state = readDeliveryState(stateDirectory,budget);
  if (state.private !== lifecycle.privateDirectory) config('LOCAL_DEVELOPMENT_RECEIPT_REQUIRED');
  const deliveryBytes=original('delivery-config.json'), delivery=parse(deliveryBytes), source=parse(original('source-inputs.json'));
  if(sha(deliveryBytes)!==state.configurationSha256||!hex(state.sourceSnapshot)||!Array.isArray(source.files)||!source.files.length
    ||sha(JSON.stringify(source.files))!==source.sha256||source.sha256!==state.sourceSnapshot) config('DELIVERY_SOURCE_OR_CONFIGURATION_MISMATCH');
  if(state.profile==='delivery-v1') {
    if(delivery.schema!=='legitimate-delivery/v1'||delivery.mode!=='local'||delivery.producer!==state.producer
      ||delivery.source?.repository!==state.sourceRepository||delivery.source?.commit!==state.sourceCommit||delivery.source?.snapshot!==state.sourceSnapshot) config('DELIVERY_CONFIGURATION_MISMATCH');
  } else {
    if(delivery.schema!=='legitimate-consumer-delivery/v1') config('DELIVERY_CONFIGURATION_MISMATCH');
    try {validateConsumerBinding(state.consumerBinding,delivery.binding);} catch {config('DELIVERY_CONFIGURATION_MISMATCH');}
    const engine=parse(original('engine-inputs.json'));
    if(sha(original('consumer-config.json'))!==state.consumerBinding.configurationSha256||!Array.isArray(engine.files)||!engine.files.length
      ||sha(JSON.stringify(engine.files))!==engine.sha256||engine.sha256!==state.consumerBinding.engineSnapshot) config('CONSUMER_CONFIGURATION_MISMATCH');
  }
  const image=state.imageRepository+'@'+state.digest, steps=parse(original('delivery-steps.json'));
  for(const name of ['sourceRecheck','authorization']) {
    const step=steps[name];
    if(step?.status!=='PASS'||step.image!==image||step.sourceCommit!==state.sourceCommit||step.sourceSnapshot!==state.sourceSnapshot) config('DELIVERY_STAGE_NOT_ESTABLISHED');
  }
  try {validateDeliveryChecks(stateDirectory,state.sourceRepository,state.sourceCommit,original);}
  catch(error) {
    if(error instanceof EnvelopeAuthorizationError) throw error;
    config('DELIVERY_CHECKS_NOT_ESTABLISHED');
  }
  const keyBytes=original('development-public-key.pem');
  if(sha(keyBytes)!==state.trustPublicKeySha256) config('DELIVERY_AUTHORITY_MISMATCH');
  const descriptor = {image, source:{repository:state.sourceRepository, commit:state.sourceCommit, snapshot:state.sourceSnapshot},
    producer:state.producer, deliveryConfigurationSha256:state.configurationSha256};
  if (state.consumerBinding) descriptor.consumerBinding = state.consumerBinding;
  return {state, descriptor, original, stateDirectory};
}

function checkReplacement(first, second, lifecycle, admission) {
  const a = first.state, b = second.state;
  if (a.cluster !== 'tfm-' + lifecycle.runId || admission.context !== a.cluster ||
      admission.namespace !== 'tfm-golden' || a.registry !== 'tfm-zot-' + lifecycle.runId ||
      !a.ownedContainers?.[a.registry] || !a.vulnerabilityDatabase ||
      ['cluster','registry','registryNetwork','imageRepository','sourceRepository','producer','profile',
        'vulnerabilityDatabase','trustPublicKeySha256','ownedContainers'].some(key => !isDeepStrictEqual(a[key], b[key]))) {
    config('REPLACEMENT_OWNER_MISMATCH');
  }
  if (a.digest === b.digest || a.sourceCommit === b.sourceCommit || a.sourceSnapshot === b.sourceSnapshot ||
      a.consumerBinding?.profile !== 'node-http-consumer/v1' ||
      !isDeepStrictEqual({...a.consumerBinding, consumerSnapshot:b.sourceSnapshot}, b.consumerBinding)) {
    config('REPLACEMENT_REVISION_MISMATCH');
  }
  for (const name of ['database-identity.json','development-public-key.pem','local-trusted-root.json']) {
    if (!first.original(name).equals(second.original(name))) config('REPLACEMENT_TRUST_OR_DATABASE_MISMATCH');
  }
}

function deliveryAssociations(input, directory) {
  const evidence = {};
  for (const kind of kinds) {
    const name = (kind === 'signature' ? 'image' : kind) + '.bundle.json';
    const original = input.original(name);
    const bundle = parse(original, 'POLICY_REJECTED', 'INVALID_BUNDLE');
    // E names the exact bytes that will be published, including the newline.
    const bytes = Buffer.from(JSON.stringify(bundle.dsseEnvelope) + '\n');
    associate(original, bytes);
    const envelope = path.join(directory, kind + '.envelope.json');
    fs.writeFileSync(envelope, bytes, {flag:'wx',mode:0o600});
    evidence[kind] = {bundle:path.join(input.stateDirectory, name), envelope};
  }
  return {image:input.descriptor.image, evidence};
}

export function prepareDelivery(stateDirectory,workPrivate,output,admissionNamespace,context,{cosign='cosign',replacement=false,budget={used:0}}={}) {
  stateDirectory=path.resolve(stateDirectory);workPrivate=path.resolve(workPrivate);output=path.resolve(output);
  ownedDirectory(stateDirectory);ownedDirectory(path.dirname(workPrivate));ownedDirectory(path.dirname(output));
  if(fs.existsSync(workPrivate)||fs.existsSync(output)||!namespace(admissionNamespace)||!label(context)) config('FRESH_DELIVERY_PREPARATION_REQUIRED');
  if(!replacement && fs.lstatSync(path.join(stateDirectory,'replacement'),{throwIfNoEntry:false})) config('INCOMPLETE_REPLACEMENT');
  const lifecycle = parse(safeRead(path.join(stateDirectory,'evidence-lifecycle.json'), budget));
  if(lifecycle.schema!=='evidence-lifecycle/v1'||lifecycle.mode!=='development'||lifecycle.stateDirectory!==stateDirectory
    ||!filename(lifecycle.privateDirectory)) config('LOCAL_DEVELOPMENT_RECEIPT_REQUIRED');
  ownedDirectory(lifecycle.privateDirectory);
  const relative=path.relative(lifecycle.privateDirectory,workPrivate);
  if(!relative||relative.startsWith('..'+path.sep)||relative==='..'||path.isAbsolute(relative)) config('WORK_OUTSIDE_DELIVERY_PRIVATE');
  const inputs = [deliveryInputs(stateDirectory, lifecycle, budget)];
  const admission = {namespace:admissionNamespace, context};
  if (replacement) {
    const second = deliveryInputs(path.join(stateDirectory,'replacement'), lifecycle, budget);
    checkReplacement(inputs[0], second, lifecycle, admission);
    inputs.push(second);
  }
  const configuration = {schema:'experimental-envelope-preparation/v1', authority:{name:'local',mode:'local-key',
    publicKey:path.join(stateDirectory,'development-public-key.pem'),trustedRoot:path.join(stateDirectory,'local-trusted-root.json')},
    policyVersion:RESULTS_POLICY_VERSION, admission, images:inputs.map(input => input.descriptor)};
  validateConfiguration(configuration);
  fs.mkdirSync(workPrivate,{mode:0o700});
  const identity=ownedDirectory(workPrivate);
  try {
    const images = inputs.map((input, index) => {
      const directory = index ? path.join(workPrivate, 'replacement') : workPrivate;
      if (index) fs.mkdirSync(directory, {mode:0o700});
      return deliveryAssociations(input, directory);
    });
    const catalog=prepareEnvelopeAuthorization(Buffer.from(JSON.stringify(configuration)),{images},{workDirectory:workPrivate,cosign,budget});
    const bytes=Buffer.from(JSON.stringify(catalog,null,2)+'\n');validateCatalog(bytes,sha(bytes));
    const files = images.map(({evidence}) => Object.fromEntries(kinds.map(kind => [kind,evidence[kind].envelope])));
    for (const input of inputs) readDeliveryState(input.stateDirectory,budget);
    fs.writeFileSync(output,bytes,{flag:'wx',mode:0o600});
    return {status:'PREPARED',catalogSha256:sha(bytes),context,envelopes:files[0],
      ...(replacement ? {replacementEnvelopes:files[1]} : {})};
  } catch(error) {
    try {
      const current=ownedDirectory(workPrivate);
      if(current.ino!==identity.ino||current.dev!==identity.dev) throw new Error();
      fs.rmSync(workPrivate,{recursive:true});
    } catch {if(error instanceof EnvelopeAuthorizationError) error.cleanup='INCOMPLETE';}
    if(error instanceof EnvelopeAuthorizationError) throw error;
    fail('INTEGRATION_ERROR','DELIVERY_PREPARATION_FAILED');
  }
}
function main(args) {
  if(args[0]==='prepare-delivery'&&args.length===6) {
    console.log(JSON.stringify(prepareDelivery(...args.slice(1),{cosign:process.env.COSIGN_BIN||'cosign'})));return;
  }
  if(args[0]==='validate'&&args.length===3) {
    const bytes=safeRead(path.resolve(args[1]),undefined,MAX_CATALOG_BYTES),catalog=validateCatalog(bytes,args[2]);
    console.log(JSON.stringify({status:'VALID',catalogSha256:args[2],context:catalog.admission.context}));
    return;
  }
  if(args[0]!=='prepare'||args.length!==4) config('USAGE_PREPARE_CONFIG_ASSOCIATIONS_OUTPUT_OR_VALIDATE_CATALOG_HASH');
  const [configurationFile,associationsFile,output]=args.slice(1).map(f=>path.resolve(f));
  if(fs.existsSync(output)||fs.lstatSync(path.dirname(output)).isSymbolicLink()) config('OUTPUT_MUST_BE_NEW');
  const configurationBytes=safeRead(configurationFile,undefined,MAX_CATALOG_BYTES),associations=parse(safeRead(associationsFile,undefined,MAX_CATALOG_BYTES));
  const catalog=prepareEnvelopeAuthorization(configurationBytes,associations,{baseDirectory:path.dirname(configurationFile),workDirectory:path.dirname(output),cosign:process.env.COSIGN_BIN||'cosign'});
  const bytes=Buffer.from(JSON.stringify(catalog,null,2)+'\n');
  validateCatalog(bytes,sha(bytes));
  try {fs.writeFileSync(output,bytes,{flag:'wx',mode:0o600});} catch {fail('INTEGRATION_ERROR','CATALOG_WRITE_FAILED');}
  console.log(JSON.stringify({status:'PREPARED',catalogSha256:sha(bytes),context:catalog.admission.context,images:catalog.images.length}));
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href) {
  try {main(process.argv.slice(2));}
  catch(error) {
    const safe=error instanceof EnvelopeAuthorizationError?error:new EnvelopeAuthorizationError('INTEGRATION_ERROR','PREPARATION_FAILED');
    console.error(JSON.stringify({status:safe.category,reason:safe.reason,...(safe.cleanup?{cleanup:safe.cleanup}:{})}));process.exitCode=1;
  }
}
