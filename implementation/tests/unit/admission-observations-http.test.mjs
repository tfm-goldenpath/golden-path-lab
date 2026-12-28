import test from 'node:test';
import assert from 'node:assert/strict';
import {request} from 'node:http';
import {once} from 'node:events';
import {readJob} from '../integration/admission-observations/reader.mjs';
import {start} from '../integration/admission-observations/server.mjs';
import {log} from './support/admission-observation-fixture.mjs';

const host = '127.0.0.1';

// Pass raw paths, including traversal attempts, without browser normalization.
function read(port, path, method = 'GET', headers = {}) {
  return new Promise((resolve,reject) => {
    const req = request({host,port,path,method,headers,agent:false,signal:AbortSignal.timeout(5000)}, res => {
      const chunks = [];
      res.on('error',reject);
      res.on('data',chunk => chunks.push(chunk));
      res.on('end',() => resolve({status:res.statusCode,headers:res.headers,body:Buffer.concat(chunks)}));
    });
    req.on('error',reject);
    req.end();
  });
}

test('loopback serves the fixed assets and an immutable projected summary, never log lines', async t => {
  const data = await readJob([log()]);
  const snapshot = structuredClone(data);
  const server = await start(data);
  t.after(() => server.close());
  const {address,port} = server.address();
  assert.equal(address,host);
  assert.ok(port >= 1024);
  data.private = 'do not serve';
  for (const [path,type] of [['/','text/html'],['/style.css','text/css'],['/app.mjs','text/javascript'],
    ['/words.mjs','text/javascript'],['/summary.json','application/json']]) {
    const {status,headers,body} = await read(port,path);
    assert.equal(status,200);
    assert.ok(body.length > 0);
    assert.equal(headers['content-type'],type+'; charset=utf-8');
    assert.equal(headers['cache-control'],'no-store');
    assert.equal(headers['referrer-policy'],'no-referrer');
    assert.equal(headers['cross-origin-resource-policy'],'same-origin');
    assert.equal(headers['x-content-type-options'],'nosniff');
    assert.equal(headers['access-control-allow-origin'],undefined);
    assert.equal(headers['set-cookie'],undefined);
    assert.equal(headers['content-security-policy'],
      "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; " +
      "img-src data:; base-uri 'none'; frame-ancestors 'none'; form-action 'none'");
    if (path === '/summary.json') {
      assert.deepEqual(JSON.parse(body),snapshot);
      assert.doesNotMatch(body.toString(),/##\[notice\]|Complete job name|Current runner version/);
    }
    const head = await read(port,path,'HEAD');
    assert.equal(head.status,200);
    assert.equal(head.headers['content-length'],String(body.length));
    assert.equal(head.body.length,0);
  }
});

test('reject other paths, writes and foreign requests without reflecting inputs', async t => {
  const server = await start(await readJob([log()]));
  t.after(() => server.close());
  const {port} = server.address();
  for (const path of ['/index.html','/reader.mjs','/server.mjs','/data.json','//summary.json',
    '/summary.json?job=1','/summary.json/','/%2e%2e/README.md','/../README.md','/app.mjs%00']) {
    const res = await read(port,path);
    assert.equal(res.status,404,path);
    assert.equal(res.body.length,0);
  }
  for (const method of ['POST','PUT','PATCH','DELETE','OPTIONS']) {
    const res = await read(port,'/summary.json',method);
    assert.equal(res.status,405);
    assert.equal(res.headers.allow,'GET, HEAD');
    assert.equal(res.headers['access-control-allow-origin'],undefined);
    assert.equal(res.body.length,0);
  }
  for (const headers of [{host:'localhost:'+port},{origin:'null'},{origin:'https://example.invalid'},
    {'sec-fetch-site':'same-site'},{'sec-fetch-site':'cross-site'}]) {
    const res = await read(port,'/summary.json','GET',headers);
    assert.equal(res.status,403);
    assert.equal(res.body.length,0);
  }
});

test('only ephemeral or unprivileged ports and reliable release after shutdown', async () => {
  const data = await readJob([log()]);
  for (const port of [1,1023,65536,'8080',NaN,8080.5,-1]) await assert.rejects(start(data,port),RangeError);
  const server = await start(data,0);
  const {port} = server.address();
  try {
    await assert.rejects(start(data,port),{code:'EADDRINUSE'});
  } finally {
    const closed = once(server,'close');
    server.close();
    await closed;
  }
  await assert.rejects(read(port,'/'),{code:'ECONNREFUSED'});
});
