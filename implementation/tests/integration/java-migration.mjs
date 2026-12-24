// Real committed engines, isolated local consumer. No tool installation or Maven traffic.
import assert from 'node:assert/strict';
import {execFileSync,spawnSync} from 'node:child_process';
import fs from 'node:fs';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';
import {ENGINE_REPOSITORY} from '../../../src/consumer.mjs';
import {JAVA_PROFILE} from '../../../src/consumer-profiles.mjs';

const source=resolve(import.meta.dirname,'../../..');
const previous='7516ad3597321eb829a6d3ca6b8a7549085d9e86';
const repository='https://example.invalid/java-migration';
const read=file=>JSON.parse(fs.readFileSync(file,'utf8'));
let stage='history';

function matrix(work) {
  // Both direct Git commands and Git inside deliver must ignore caller indexes,
  // worktrees, configuration, shell startup files and credential helpers.
  const env={PATH:process.env.PATH,HOME:join(work,'home'),TMPDIR:work,LC_ALL:'C',
    GIT_CONFIG_NOSYSTEM:'1',GIT_CONFIG_GLOBAL:'/dev/null',GIT_TERMINAL_PROMPT:'0',
    GIT_ALLOW_PROTOCOL:'file',GIT_NO_LAZY_FETCH:'1',GIT_NO_REPLACE_OBJECTS:'1'};
  fs.mkdirSync(env.HOME,{mode:0o700});
  const gitBytes=(cwd,...args)=>execFileSync('git',['-c','core.hooksPath=/dev/null',...args],
    {cwd,stdio:'pipe',timeout:30000,env});
  const git=(...args)=>gitBytes(...args).toString('utf8').trim();
  const current=git(source,'rev-parse','HEAD');
  assert.match(current,/^[a-f0-9]{40}$/);
  if(process.env.GITHUB_ACTIONS==='true') assert.equal(current,process.env.GITHUB_SHA);
  assert.notEqual(current,previous);
  git(source,'merge-base','--is-ancestor',previous,current);
  const checkout=join(work,'engine'), consumer=join(work,'Java service');
  // Use only local Git objects. The fixture origin identifies the reviewed engine,
  // like the unit fixtures. It does not authenticate a remote repository.
  git(work,'clone','--quiet','--shared','--no-checkout','--no-tags',source,checkout);
  git(checkout,'remote','set-url','origin',ENGINE_REPOSITORY);
  const deliver=join(checkout,'bin/deliver');
  const maintenance=join(source,'implementation/scripts/dependencies/maintenance.py');
  const config=join(consumer,'golden-path.json');
  const marker=join(work,'unexpected-execution');
  for(const tool of ['mvn','java','javac','docker']) {
    fs.writeFileSync(join(work,tool),'#!/bin/sh\n: > "$MARKER"\nexit 91\n',{mode:0o700});
  }
  const options={cwd:work,encoding:'utf8',stdio:'pipe',timeout:30000,
    env:{...env,PATH:work+':'+env.PATH,MARKER:marker}};
  const invoke=(...args)=>execFileSync('bash',[deliver,...args],options);
  const select=sha=>git(checkout,'checkout','--quiet','--detach',sha);
  stage='init';
  select(previous);
  invoke('init',consumer,'--profile',JAVA_PROFILE,'--repository',repository,'--engine-commit',previous);
  git(consumer,'init','--quiet');
  assert.equal(fs.existsSync(join(consumer,'bin/deliver')),false);
  fs.appendFileSync(join(consumer,'service/src/main/java/trial/Server.java'),'\n// consumer customization\n');
  fs.mkdirSync(join(consumer,'service/src/main/resources'),{recursive:true});
  fs.writeFileSync(join(consumer,'service/src/main/resources/service.properties'),'locale=es\n');
  const original=read(config);
  assert.equal(original.engine.commit,previous);
  let sources,initial;
  const cases=[];
  for(const [name,engine,pom,dockerfile] of [
    ['historical',previous,previous,previous],
    ['pom-only',previous,current,previous],['old-pom',current,previous,current],
    ['dockerfile-only',previous,previous,current],['old-dockerfile',current,current,previous],
    ['coordinated',current,current,current],['rollback',previous,previous,previous],
  ]) {
    stage=name;
    select(engine);
    const proposal={...original,engine:{...original.engine,commit:engine}};
    fs.writeFileSync(config,JSON.stringify(proposal,null,2)+'\n');
    for(const [file,revision] of [['Dockerfile',dockerfile],['.dockerignore',engine],['pom.xml',pom]]) {
      fs.writeFileSync(join(consumer,'service',file),gitBytes(checkout,'show',revision+':templates/java-http/service/'+file));
    }
    git(consumer,'add','.');
    git(consumer,'-c','user.name=Migration fixture','-c','user.email=fixture@example.invalid',
      '-c','commit.gpgSign=false','commit','--quiet','-m',name);
    const tree=git(consumer,'rev-parse','HEAD:service/src');
    sources??=tree;
    assert.equal(tree,sources);
    if(name==='historical') initial=git(consumer,'rev-parse','HEAD^{tree}');
    if(name==='rollback') assert.equal(git(consumer,'rev-parse','HEAD^{tree}'),initial);
    // Inventory compares to the target, even when the pinned historical engine
    // still accepts its own template. It must not rewrite the consumer.
    const stale=[];
    if(engine!==current) stale.push('golden-path.json');
    if(dockerfile!==current) stale.push('service/Dockerfile');
    if(pom!==current) stale.push('service/pom.xml');
    const scan=spawnSync('python3',['-B','-E','-S',maintenance,'inventory','--consumer',consumer],options);
    assert.equal(scan.stderr,'');
    assert.equal(scan.status,stale.length?1:0);
    const report=JSON.parse(scan.stdout).consumer;
    assert.equal(report.status,stale.length?'stale':'compatible');
    assert.deepEqual(report.paths,stale);
    const mixed=engine!==pom || engine!==dockerfile;
    if(mixed) {
      const result=spawnSync('bash',[deliver,'check','--consumer',consumer],options);
      assert.equal(result.status,1);
      if(engine!==dockerfile) {
        assert.match(result.stderr,/^Consumer configuration: Unsupported build context Dockerfile/);
      } else {
        assert.match(result.stderr,/^Consumer configuration: Unsupported build context pom\.xml/);
        if(engine===current) assert.match(result.stderr,/service\/pom\.xml.*engine\.commit/);
      }
      assert.equal(result.stdout,'');
    } else {
      // Quality captures the committed contract even when coverage is disabled.
      // The public positive check, including the toolchain, runs before admission.
      const output=join(work,name);
      invoke('quality','--consumer',consumer,'--output',output);
      const verified=JSON.parse(invoke('quality','--verify',output));
      assert.equal(verified.status,'HASHES_VERIFIED');
      assert.equal(verified.result,'NOT_EXECUTED');
      const receipt=read(join(output,'inputs.json'));
      assert.equal(receipt.repository,repository);
      assert.equal(receipt.binding.profile,JAVA_PROFILE);
      assert.equal(receipt.binding.engineRepository,ENGINE_REPOSITORY);
      assert.equal(receipt.binding.engineCommit,engine);
      assert.equal(receipt.commit,git(consumer,'rev-parse','HEAD'));
    }
    assert.equal(fs.existsSync(marker),false);
    assert.equal(git(consumer,'status','--porcelain'),'');
    // Keep the pinned engine's verdict separate from target compatibility.
    cases.push([name,mixed?'rejected':'compatible',report.status]);
  }
  return {previous,current,cases,quality:'NOT_EXECUTED'};
}

const work=fs.mkdtempSync(join(tmpdir(),'gp-java-migration-'));
let result;
try {
  result=matrix(work);
} catch {
  console.error('::error title=Java migration::Failed at '+stage+'. Check the full history, inventory, POM, Dockerfile and engine pin.');
  process.exitCode=1;
} finally {
  fs.rmSync(work,{recursive:true});
}
if(result) console.log('::notice title=Java migration::'+JSON.stringify({...result,cleanup:'complete'}));
