// stdin is the sole source. No GitHub client, credentials, files or subprocesses.
import {readAnnotations,readJob} from './admission-observations/reader.mjs';
import {revision} from './admission-observations/observations.mjs';

const explanations = {
  'f13-ci':'CI lacked results. 3 authenticated predicates reported before issuance.',
  'f13-admission':'Preparation failed (CONFIGURATION_ERROR). No admission request was sent.',
  'f13-recovery':'4 authenticated predicates reported. Creation admitted, rollout, deployed digest and HTTP passed.',
  'l01-initial-rollout':'I1 deployed. Restricted actor and live digest checked.',
  'l01-update':'I2 replaced I1. Generation, ReplicaSet, Pods and digest checked.',
  'l01-http-both':'HTTP responses matched both consumer commits.'
};
for (const stage of ['initial','replacement']) {
  const key = 'l01-'+stage+'-';
  explanations[key+'i3-update'] = 'I3 Deployment UPDATE rejected as expected.';
  explanations[key+'i3-pod-dry-run'] = 'Independent I3 Pod CREATE dry-run rejected as expected.';
  explanations[key+'intact'] = 'Live revision remained intact after both probes.';
}

export function report(data) {
  const {source,engine,fixed,state,gaps} = data;
  const lines = [
    state+' · admission · experimental-envelope.yml · stdin, unauthenticated',
    'Reading only. No job verdict, signature verification or authorization.',
    'Integration checkout '+(engine ?? 'UNKNOWN')+' · fixed '+fixed
  ];
  if (data.annotations) lines.push(
    'PARTIAL · Solo anotaciones. No se puede confirmar el cierre, la exhaustividad ni la autenticidad.',
    'PARTIAL · Annotations only. Job completion, completeness and authenticity cannot be established.');
  if (source) lines.push('Operator reference only · run '+source.run+' · job '+source.job+' · attempt '+source.attempt);
  if (gaps.length) lines.push('Gaps · '+gaps.join(' · '));
  for (const [name,profile] of [['F13',data.f13],['L01',data.pair]]) {
    lines.push('',name+' · '+(profile.complete ? 'observations read' : 'INCOMPLETE')+
      ' · '+(profile.runId ?? 'UNKNOWN'));
    lines.push((name === 'L01' ? 'I1 ' : 'Image ')+(profile.digest ?? 'UNKNOWN'));
    if (name === 'L01') lines.push('I2 '+(profile.replacement ?? 'UNKNOWN'),
      'Case controls refer to the pair block. No per-case identity or I3 digest in the notices.');
    for (const step of profile.steps) lines.push('  '+step.id+' · '+step.observed+' · '+
      (step.matched ? explanations[step.id] : 'UNCONFIRMED · expected '+step.expected));
    lines.push('Producer '+profile.producer+' · integrity '+profile.integrity+' · function '+profile.functional+
      ' · cleanup '+profile.cleanup+' · retention '+profile.retention);
  }
  return lines.join('\n');
}

function options(args) {
  const values = new Map();
  for (let i=0;i<args.length;i++) {
    const key = args[i];
    if (['--view','--annotations'].includes(key) && !values.has(key)) {
      values.set(key,true);
      continue;
    }
    const value = args[++i];
    if (values.has(key) || !['--expect-sha','--run','--job','--attempt'].includes(key) ||
        (key === '--expect-sha' ? !revision(value) : !/^[1-9]\d{0,18}$/.test(value)))
      throw new Error();
    values.set(key,value);
  }
  const expected = values.get('--expect-sha');
  const [run,job,attempt] = ['--run','--job','--attempt'].map(key=>values.get(key));
  if ((run || job || attempt) && !(run && job && attempt)) throw new Error();
  return {read:values.has('--annotations') ? readAnnotations : readJob,
    view:values.has('--view'),expected,source:run ? {run,job,attempt} : null};
}

if (import.meta.main) {
  try {
    const {source,expected,view,read} = options(process.argv.slice(2));
    const data = {...await read(process.stdin,expected),source};
    console.log(report(data));
    process.exitCode = data.state === 'READ' ? 0 : 2;
    if (view) {
      const {start} = await import('./admission-observations/server.mjs');
      const server = await start(data);
      function stop() {
        server.close();
        server.closeAllConnections();
      }
      process.once('SIGINT',stop);
      process.once('SIGTERM',stop);
      console.log('http://127.0.0.1:'+server.address().port+'/');
      console.log('Ctrl+C para cerrar / Press Ctrl+C to stop');
    }
  } catch {
    console.error('ERROR · Check the input, limits, identities and options. No reading available.');
    process.exitCode = 1;
  }
}
