import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {ownedRegistry, publishPrepared, publishSet} from '../../../src/envelope-publication.mjs';

const hash = data => createHash('sha256').update(data).digest('hex');
const imageBytes = Buffer.from('{"schemaVersion":2}');
const target = {origin:'http://127.0.0.1:5000', repository:'fixture', digest:'sha256:'+hash(imageBytes)};
const envelopes = Object.fromEntries(['signature','sbom','provenance','results'].map(k => [k, Buffer.from(k+' synthetic bytes\n')]));
const evidence = Object.fromEntries(Object.entries(envelopes).map(([k,bytes]) => [k,{envelopeSha256:hash(bytes)}]));

function registryFixture(bytes=imageBytes) {
  const blobs = new Map(), writes = [];
  const registry = {tag:null, upload:'/v2/fixture/blobs/uploads/id', changeOnSecondRead:false, damageReadback:false, writes};
  let tagReads = 0;
  registry.fetch = async (url, opts) => {
    assert.equal(opts.redirect,'error');
    const {pathname,searchParams,origin} = new URL(url);
    assert.equal(origin,target.origin);
    const method = opts.method || 'GET';
    if (method !== 'GET') writes.push([method,pathname]);
    if (method === 'GET' && pathname.endsWith("sha256:"+hash(bytes))) return new Response(bytes);
    if (method === 'GET' && pathname.endsWith('.att')) {
      if (++tagReads===2 && registry.changeOnSecondRead) registry.tag=Buffer.from('other');
      return registry.tag ? new Response(registry.tag) : Response.json({errors:[{code:'MANIFEST_UNKNOWN'}]},{status:404});
    }
    if (method==='POST') return new Response(null,{status:202,headers:{Location:registry.upload}});
    if (method==='PUT' && pathname.endsWith('/id')) {
      const digest = searchParams.get('digest');
      assert.equal('sha256:'+hash(opts.body), digest);
      blobs.set(digest,opts.body);
      return new Response(null,{status:201});
    }
    if (method==='PUT' && pathname.endsWith('.att')) {
      assert.equal(opts.headers['If-None-Match'],'*');
      registry.tag=opts.body;
      return new Response(null,{status:201});
    }
    if (method==='GET' && pathname.includes('/blobs/')) {
      return new Response(registry.damageReadback ? Buffer.from('!') : blobs.get(pathname.split('/').pop()));
    }
    assert.fail('Unexpected registry request');
  };
  return registry;
}

test('published OCI layers are the selected exact bytes and an identical retry is read-only',async()=>{
  const registry=registryFixture();
  const id=await publishPrepared(target,evidence,envelopes,registry.fetch);
  assert.equal(id,'sha256:'+hash(registry.tag));
  assert.deepEqual(JSON.parse(registry.tag).layers.map(l=>l.digest),Object.values(evidence).map(e=>'sha256:'+e.envelopeSha256));
  registry.writes.length=0;
  assert.equal(await publishPrepared(target,evidence,envelopes,registry.fetch),id);
  assert.equal(registry.writes.length,0);
});
test('existing or concurrently observed additional candidates prevent any tag replacement',async()=>{
  for (const late of [false,true]) {
    const registry=registryFixture();
    if (late) registry.changeOnSecondRead=true;
    else registry.tag=Buffer.from('other');
    await assert.rejects(publishPrepared(target,evidence,envelopes,registry.fetch),/refusing replacement/);
    assert.equal(registry.tag.toString(),'other');
    assert.ok(!registry.writes.some(([method,path])=>method==='PUT' && path.endsWith('.att')));
  }
});
test('unverified local bytes, untrusted upload locations and changed readback cannot produce a receipt',async()=>{
  const local=registryFixture();
  await assert.rejects(publishPrepared(target,evidence,{...envelopes,results:Buffer.from('changed')},local.fetch),/prepared envelope changed/);
  assert.equal(local.writes.length,0);
  const remote=registryFixture();
  remote.upload='https://outside.invalid/v2/fixture/blobs/uploads/id';
  await assert.rejects(publishPrepared(target,evidence,envelopes,remote.fetch),/untrusted blob upload location/);
  assert.ok(!remote.writes.some(([method])=>method==='PUT'));
  const damaged=registryFixture();
  damaged.damageReadback=true;
  await assert.rejects(publishPrepared(target,evidence,envelopes,damaged.fetch),/published blob differs/);
});
test('only the exact live M1 Zot container, image repository and network are authorized for writes',()=>{
  const runId='delivery-'+'a'.repeat(32), id='b'.repeat(64), registry='tfm-zot-'+runId, cluster='tfm-'+runId;
  const receipt={runId,mode:'development',privateDirectory:'/run/private'};
  const state={registry,cluster,private:receipt.privateDirectory,mode:'local',registryNetwork:'kind',
    imageRepository:'172.18.0.4:5000/quotes-node-'+runId,digest:target.digest,ownedContainers:{[registry]:id}};
  const container={Id:id,Name:'/'+registry,Config:{Labels:{'tfm.lab':cluster}},State:{Running:true},
    NetworkSettings:{Networks:{kind:{IPAddress:'172.18.0.4'}}}};
  assert.equal(ownedRegistry(state,receipt,container).origin,'http://172.18.0.4:5000');
  for(const change of [{Id:'c'.repeat(64)}, {Name:'/another'}, {State:{Running:false}}, {Config:{Labels:{}}}]) {
    assert.throws(()=>ownedRegistry(state,receipt,{...container,...change}),/outside this live/);
  }
  for(const change of [{imageRepository:'172.18.0.5:5000/quotes-node-'+runId},{registryNetwork:'bridge'},
                       {imageRepository:'172.18.0.4:5000/other'},{ownedContainers:{}}]){
    assert.throws(()=>ownedRegistry({...state,...change},receipt,container),/outside this live/);
  }
  assert.throws(()=>ownedRegistry(state,{...receipt,mode:'candidate'},container),/outside this live/);
});

for(const stage of ['second image','second readback']) test('no installation receipt after failure at '+stage,async t=>{
  const dir=fs.mkdtempSync(path.join(os.tmpdir(),'publish-set-'));
  t.after(()=>fs.rmSync(dir,{recursive:true}));
  const secondBytes=Buffer.from('{"schemaVersion":2,"second":true}');
  const targets=[target,{...target,digest:'sha256:'+hash(secondBytes)}];
  const images=targets.map(({digest})=>({image:'fixture@'+digest,evidence}));
  const files=Object.fromEntries(Object.entries(envelopes).map(([kind,bytes])=>{
    const file=path.join(dir,kind);
    fs.writeFileSync(file,bytes);
    return [kind,file];
  }));
  const first=registryFixture(),second=registryFixture(secondBytes);
  let replacement=false;
  second.damageReadback=stage==='second readback';
  const request=(url,options)=>{
    if(url.endsWith(targets[1].digest)) {
      assert.ok(first.tag);
      replacement=true;
      if(stage==='second image') return new Response(null,{status:503});
    }
    return (replacement?second:first).fetch(url,options);
  };
  await assert.rejects(publishSet(images,targets,{envelopes:files,replacementEnvelopes:files},{used:0},request),
    stage==='second image'?/read image returned HTTP 503/:/published blob differs/);
  assert.equal(!!second.tag,stage==='second readback');
  assert.equal(first.writes.filter(([,url])=>url.endsWith('.att')).length,1);
  first.writes.length=0;
  await publishPrepared(target,evidence,envelopes,first.fetch);
  assert.deepEqual(first.writes,[]);
});
