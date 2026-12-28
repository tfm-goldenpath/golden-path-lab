// Integration boundaries with synthetic, deliberately untrusted job text only.
import test from 'node:test';
import assert from 'node:assert/strict';
import {spawn,spawnSync} from 'node:child_process';
import {once} from 'node:events';
import {createInterface} from 'node:readline';
import {mkdtempSync,readdirSync,rmdirSync,readFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {fixtures,log} from './support/admission-observation-fixture.mjs';
import {limits,readAnnotations,readJob} from '../integration/admission-observations/reader.mjs';
import {story,words} from '../integration/admission-observations/words.mjs';

const root = fileURLToPath(new URL('../../../',import.meta.url));
const file = 'implementation/tests/integration/admission-observations.mjs';
const cli = join(root,file);
const life = 'evidence-lifecycle-summary';
const stamp = '2026-01-02T10:00:00.0000000Z ';
const invoke = (input,args=[]) => spawnSync(process.execPath,[cli,...args],
  {input,encoding:'utf8',env:{},timeout:5000});
const read = rows => readJob([log(rows)]);
const annotation = (level,message) => JSON.stringify([level,message])+'\n';
const annotations = rows => Buffer.from(rows.map(row=>annotation('notice',JSON.stringify(row))).join(''));

test('check annotations accept either whole order but never establish a complete job',async () => {
  const rows = fixtures(), expected = 'a'.repeat(40);
  const input = annotations(rows);
  const data = await readAnnotations([input.subarray(0,7),input.subarray(7)],expected);
  assert.deepEqual(await readAnnotations([annotations([...rows].reverse())],expected),data);
  assert.equal(data.annotations,true);
  assert.equal(data.state,'PARTIAL');
  assert.ok(data.gaps.includes('ANNOTATIONS_ONLY') && data.gaps.includes('NO_JOB_END'));
  assert.ok(data.f13.complete && data.pair.complete);
  const missing = await readAnnotations([annotations(rows.filter(row=>row.section!=='cases'))]);
  assert.ok(missing.gaps.includes('L01_INCOMPLETE'));
  const noise = 'PRIVATE /home/user\n##[notice]'+JSON.stringify(rows[2]);
  const other = annotation('notice',noise)+annotation('warning',JSON.stringify(rows[2]))+annotation('failure',noise);
  const cliRead = invoke(other+input,['--annotations','--expect-sha',expected]);
  assert.equal(cliRead.status,2);
  assert.match(cliRead.stdout,/Solo anotaciones/);
  assert.match(cliRead.stdout,/Annotations only/);
  assert.match(cliRead.stdout,/ANNOTATIONS_ONLY/);
  assert.match(cliRead.stdout,/CHECK_WARNING/);
  assert.match(cliRead.stdout,/RUNNER_ERROR/);
  assert.doesNotMatch(cliRead.stdout+cliRead.stderr,/PRIVATE|home|##\[notice\]/);
});

test('reject mixed annotation order, duplicate keys, malformed rows and untrusted streams',async () => {
  const rows = fixtures(), good = annotations(rows);
  const mixed = [...rows];
  [mixed[1],mixed[2]] = [mixed[2],mixed[1]];
  const duplicate = good.toString().replace(annotation('notice',JSON.stringify(rows[1])),
    annotation('notice',JSON.stringify(rows[1]).replace('{','{"section":"f13",')));
  for (const bad of [annotations(mixed),annotations([...rows,...rows]),log(),Buffer.alloc(0),
    duplicate,good+'["notice","PRIVATE"',good+'["notice",{}]\n',good+'["notice","a",2]\n',
    good+annotation('invalid','PRIVATE')]) {
    await assert.rejects(readAnnotations([Buffer.from(bad)]));
  }
  async function* interrupted() { yield good; throw new Error('PRIVATE'); }
  await assert.rejects(readAnnotations(interrupted()));
  await assert.rejects(readAnnotations([good,Buffer.alloc(limits.lineBytes+1,32)]));
  const excess = annotation('notice','ignored').repeat(limits.notices+1);
  await assert.rejects(readAnnotations([good,Buffer.from(excess)]));
  for (const args of [[],['--annotations','--annotations'],['--annotations','--expect-sha','b'.repeat(40)]]) {
    const r = invoke(good,args);
    assert.equal(r.status,1);
    assert.equal(r.stdout,'');
  }
});

test('keep both legitimate fixed batches but reject reserved F13/L01 rows in another profile',async () => {
  const values = fixtures();
  const batch = cases => ({profile:'fixed',section:'cases',cases});
  values.splice(1,0,batch({rollout:['ACCEPT','delivery/rollout']}),batch({http:['ACCEPT','delivery/http']}));
  assert.equal((await read(values)).state,'READ');
  assert.equal((await readAnnotations([annotations(values.toReversed())])).state,'PARTIAL');
  const overlap = values.toSpliced(1,0,values[1]);
  await assert.rejects(readAnnotations([annotations(overlap)]));
  for (const profile of ['fixed','node','java']) {
    for (const id of ['l01-update','l01-initial-intact','f13-admission']) {
      const bad = fixtures();
      bad.splice(bad.findIndex(x=>x.profile===profile)+1,0,
        {...batch({[id]:['INTEGRATION_ERROR','unattributed']}),profile});
      await assert.rejects(read(bad));
    }
  }
});

test('missing binding or failed integrity suppresses all affected success language in terminal and browser',async () => {
  for (const [index,key] of [[2,'f13'],[3,'pair']]) {
    for (const change of [x=>delete x[life],x=>x.integrity='ERROR',x=>delete x.engineSha,
      x=>delete x.imageDigest,x=>x[life].functionalExitStatus=1,
      x=>x[life].finishedAt='2026-02-31T12:00:00Z']) {
      const n = fixtures();
      change(n[index]);
      const data = await read(n);
      assert.equal(data.state,'PARTIAL');
      assert.ok(data[key].steps.every(x=>!x.matched && x.observed !== 'UNKNOWN'),String(change));
      for (const lang of ['en','es']) {
        const view = story(data,key,lang);
        assert.equal(view.answer,words[lang].incomplete);
        assert.ok(view.events.every(x=>!x.matched && x.label===words[lang].unmatched));
      }
    }
    const n = fixtures();
    n.splice(index,1);
    const result = invoke(log(n));
    assert.equal(result.status,2);
    assert.doesNotMatch(result.stdout,index === 2 ? /Creation admitted|CI lacked results/ : /I2 replaced I1|UPDATE rejected/);
  }
  const bad = fixtures();
  bad[3].integrity='ERROR';
  bad[4].cases['l01-update'][0]='CONFIGURATION_ERROR';
  const failure = invoke(log(bad));
  assert.equal(failure.status,2);
  assert.match(failure.stdout,/l01-update · CONFIGURATION_ERROR · UNCONFIRMED/);
});

test('retirement and global warnings remain independent of targeted controls',async () => {
  const good = fixtures();
  assert.equal((await read(good)).state,'READ'); // deliberate 143 followed by recovery
  for (const change of [n=>n[5].matrixStatus='FAILED',n=>n[5][life].cleanupStatus=1,
    n=>delete n[6][life],n=>n[6].checkStatus='FAIL',n=>n[7].recoveredLifecycle.runId=n[5][life].runId,
    n=>n[7].recoveredLifecycle.retained=true,n=>delete n[7].recoveredLifecycle,
    n=>n[7]['experimental-envelope-retirement'].revision='b'.repeat(40),
    n=>n[7]['experimental-envelope-retirement'].recoveredRetentionStatus=1]) {
    const n = fixtures();
    change(n);
    const data = await read(n);
    assert.equal(data.state,'PARTIAL',String(change));
    assert.ok(data.gaps.length && data.pair.complete && data.f13.complete);
  }
  const n = fixtures();
  Object.assign(n[3][life],{cleanupStatus:1,retentionStatus:1,retained:true,exitStatus:1});
  const data = await read(n);
  assert.equal(data.state,'PARTIAL');
  assert.equal(data.pair.functional,'PASS');
  assert.equal(data.pair.cleanup,'FAILED');
  assert.equal(data.pair.retention,'RETAINED');
  assert.ok(data.pair.steps.every(x=>x.matched));
  for (const lang of ['en','es']) {
    const view = story(data,'pair',lang);
    assert.equal(view.answer,words[lang].cleanupPending);
    assert.equal(view.protected,words[lang].pair.protected);
    assert.notEqual(view.next,words[lang].pair.next);
  }
});

test('limits, bad bytes and mid-stream failure cannot release an earlier reading',async () => {
  const good = log();
  const many = Buffer.from((stamp+'ordinary\n').repeat(limits.lines));
  const large = Buffer.from((stamp+'x'.repeat(60000)+'\n').repeat(141));
  const excess = Buffer.from((stamp+'##[notice]{}\n').repeat(limits.notices+1));
  for (const part of [many,large,excess,Buffer.from([255,10]),Buffer.from('x'.repeat(limits.lineBytes+1)+'\n')])
    await assert.rejects(readJob([good,part]));
  async function* interrupted() { yield good; throw new Error('PRIVATE'); }
  await assert.rejects(readJob(interrupted()));
  const raw = good.toString();
  for (const bad of [raw.replace('"authorizedExit":0','"authorizedExit":1e-500'),
    raw.replace('"section":"cases"','"section":"cases","section":"cases"'),
    raw.replace('##[notice]{','##[notice] {'),raw.replace('##[notice]{','##[notice]{"bad":')]) {
    const r = invoke(bad,['--view']);
    assert.equal(r.status,1);
    assert.equal(r.stdout,'');
  }
});

test('ignore arbitrary text and reject malformed or duplicate operator references',async () => {
  const n = fixtures();
  n.splice(3,0,{profile:'f13',section:'diagnostics',messages:['PRIVATE /home/user <script>\\u001b[0m']});
  const input = log(n).toString().replace(stamp+'##[notice]',stamp+'echo ##[notice]{"PRIVATE":true}\n'+stamp+'##[notice]');
  const data = await readJob([Buffer.from(input)]);
  assert.equal(data.state,'READ');
  assert.doesNotMatch(JSON.stringify(data),/PRIVATE|home|script|001b/);
  for (const args of [['--job','1'],['--run','1','--attempt','0','--job','1'],
    ['--expect-sha','b'.repeat(40)],['--run','PRIVATE'],['--view','--view'],['--file','PRIVATE'],
    ['--run','1','--job','2','--attempt','1','--job','3']]) {
    const r = invoke(input,args);
    assert.equal(r.status,1);
    assert.equal(r.stdout,'');
    assert.doesNotMatch(r.stderr,/PRIVATE|home|script|001b/);
  }
});

test('synthetic inputs agree with the existing F13 and pair oracles', () => {
  const oracle = join(root,'implementation/tests/integration/experimental-envelope-observations.py');
  const python = spawnSync('python3',['-B','-I','-S','-c',[
    'import json,sys,runpy',
    'c=runpy.run_path(sys.argv[1])',
    'n=json.load(sys.stdin)',
    'f=n[2]',
    'c["validate_f13"](list(n[1]["observations"].values()),f["engineSha"],f["evidence-lifecycle-summary"]["runId"],f["imageDigest"])',
    'assert n[4]["cases"]=={k:list(v) for k,v in c["PAIR"].items()}'
  ].join('\n'),oracle],{input:JSON.stringify(fixtures()),encoding:'utf8',timeout:5000});
  assert.equal(python.status,0,python.stderr);
});

test('both guides give the same Bash pipelines and the real CLI exits without retaining input',async t => {
  function commands(lang) {
    const path = join(root,'docs',lang,'maintainers/immutable-envelope-authorization.md');
    const section = readFileSync(path,'utf8').split('<a id="admission-observations"></a>')[1].split('\n### ').slice(0,2).join('');
    return Array.from(section.matchAll(/```bash\n([\s\S]*?)\n```/g),match=>match[1]);
  }
  const examples = commands('EN');
  assert.deepEqual(examples,commands('ES'));
  assert.equal(examples.length,2);
  const [checkArgs,logArgs] = examples.map((example,index) => {
    assert.equal(spawnSync('bash',['-n'],{input:example}).status,0);
    const [producer,reader] = example.replaceAll('\\\n',' ').split(/\|\s+node\s+/);
    assert.match(producer,/^set -o pipefail\ngh api '?repos\/tfm-goldenpath\/golden-path-lab\//);
    const [path,...args] = reader.trim().split(/\s+/);
    assert.equal(path,file);
    if (index===0) {
      assert.match(producer,/check-runs\/\d+\/annotations\?per_page=100'\s+--paginate --jq '\.\[\] \| \[\.annotation_level,\.message\]'/);
      assert.equal(args.shift(),'--annotations');
    } else assert.match(producer,/jobs\/\d+\/logs\s+$/);
    assert.equal(args[3],producer.match(/(?:jobs|check-runs)\/(\d+)\//)[1]);
    assert.match(args[7],/^[a-f0-9]{40}$/);
    return args;
  });
  assert.deepEqual(checkArgs,logArgs);
  // Only the syntax and the reader are exercised here. Never request a real log.
  const refs = ['1','2','1','a'.repeat(40)];
  refs.forEach((value,i)=>{logArgs[2*i+1]=value;});
  const cwd = mkdtempSync(join(tmpdir(),'gp-admission-reader-'));
  t.after(()=>rmdirSync(cwd));
  const options = {cwd,env:{HOME:cwd,TMPDIR:cwd},timeout:15000,killSignal:'SIGKILL'};
  for (const mode of ['log','failed','annotations']) {
    const partial = mode!=='log', checks = mode==='annotations';
    const args = checks ? ['--annotations',...logArgs] : logArgs;
    const values = fixtures();
    if (mode==='failed') values[5].matrixStatus='FAILED';
    const input = checks ? annotations(values.reverse()) : log(values);
    const plain = spawnSync(process.execPath,[cli,...args.slice(0,-1)],{...options,input,encoding:'utf8'});
    assert.equal(plain.status,partial ? 2 : 0);
    assert.doesNotMatch(plain.stdout,/http:|##\[notice\]/);
    const child = spawn(process.execPath,[cli,...args],options);
    const done = once(child,'exit');
    child.stdin.end(input);
    let text = '', url;
    try {
      for await (const line of createInterface({input:child.stdout})) {
        if (line.startsWith('http:')) url=line;
        else if (line.includes('Ctrl+C')) break;
        else text += line+'\n';
      }
      assert.equal(text,plain.stdout);
      assert.match(url,/^http:\/\/127\.0\.0\.1:\d+\/$/);
      const response = await fetch(url+'summary.json',{signal:AbortSignal.timeout(3000)});
      const data = await response.json();
      const expected = checks ? await readAnnotations([input]) : await read(values);
      assert.deepEqual(data,{...expected,source:{run:'1',job:'2',attempt:'1'}});
      for (const key of ['f13','pair'])
        for (const step of data[key].steps) assert.ok(text.includes(step.id+' · '+step.observed));
    } finally {
      child.kill(partial ? 'SIGTERM' : 'SIGINT');
      assert.deepEqual(await done,[partial ? 2 : 0,null]);
    }
    await assert.rejects(fetch(url,{signal:AbortSignal.timeout(3000)}));
    assert.deepEqual(readdirSync(cwd),[]);
  }
});
