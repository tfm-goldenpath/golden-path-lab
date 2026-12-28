import assert from 'node:assert/strict';
import {spawn, spawnSync} from 'node:child_process';
import {once} from 'node:events';
import {request} from 'node:http';
import {connect} from 'node:net';
import {createInterface} from 'node:readline';
import test from 'node:test';
import {fileURLToPath} from 'node:url';
import {start} from '../integration/redeployment-view.mjs';
import {project} from './support/redeployment-view.mjs';

const cli = fileURLToPath(new URL('../integration/redeployment-view.mjs', import.meta.url));
const host = '127.0.0.1';

function read(port, path, method = 'GET', headers = {}) {
  // Use the raw path to test traversal without URL normalization.
  return new Promise((resolve, reject) => {
    const req = request({host, port, path, method, headers, agent: false, signal: AbortSignal.timeout(5000)}, res => {
      const chunks = [];
      res.on('error', reject);
      res.on('data', chunk => chunks.push(chunk));
      res.on('end', () => resolve({status: res.statusCode, headers: res.headers, body: Buffer.concat(chunks)}));
    });
    req.on('error', reject);
    req.end();
  });
}

test('loopback serves only the fixed synthetic view and its initial projection', async t => {
  const server = await start();
  t.after(() => server.close());
  const {address, port} = server.address();
  assert.equal(address, host);
  assert.ok(port >= 1024);
  for (const [path, type] of [
    ['/', 'text/html'], ['/style.css', 'text/css'], ['/app.mjs', 'text/javascript'],
    ['/state.mjs', 'text/javascript'], ['/copy.mjs', 'text/javascript'], ['/cases.mjs', 'text/javascript'],
    ['/data.json', 'application/json']
  ]) {
    const {status, headers, body} = await read(port, path);
    assert.equal(status, 200);
    assert.ok(body.length > 0);
    assert.equal(headers['content-type'], type + '; charset=utf-8');
    assert.equal(headers['cache-control'], 'no-store');
    assert.equal(headers['x-content-type-options'], 'nosniff');
    assert.equal(headers['cross-origin-resource-policy'], 'same-origin');
    assert.equal(headers['referrer-policy'], 'no-referrer');
    assert.equal(headers['access-control-allow-origin'], undefined);
    assert.equal(headers['set-cookie'], undefined);
    assert.equal(headers['content-security-policy'],
      "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; " +
      "img-src data:; base-uri 'none'; frame-ancestors 'none'; form-action 'none'");
    if (path === '/data.json') assert.deepEqual(JSON.parse(body), project());
    const head = await read(port, path, 'HEAD');
    assert.equal(head.status, 200);
    assert.equal(head.body.length, 0);
    assert.equal(head.headers['content-length'], String(body.length));
  }
});

test('rejects unknown paths, methods, foreign hosts and origins without reflecting inputs', async t => {
  const server = await start(0);
  t.after(() => server.close());
  const {port} = server.address();
  for (const path of ['/index.html', '/favicon.ico', '/../README.md', '/%2e%2e/README.md', '//data.json',
    '/data.json?file=README.md', '/redeployment-view.mjs', '/app.mjs/', '/data.json%00']) {
    const res = await read(port, path);
    assert.equal(res.status, 404, path);
    assert.equal(res.body.length, 0);
  }
  for (const method of ['POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS']) {
    const res = await read(port, '/data.json', method);
    assert.equal(res.status, 405, method);
    assert.equal(res.headers.allow, 'GET, HEAD');
    assert.equal(res.headers['access-control-allow-origin'], undefined);
  }
  for (const headers of [{host: 'example.invalid'}, {origin: 'null'}, {origin: 'https://example.invalid'}]) {
    const res = await read(port, '/data.json', 'GET', headers);
    assert.equal(res.status, 403);
    assert.equal(res.body.length, 0);
    assert.equal(res.headers['access-control-allow-origin'], undefined);
  }
});

test('invalid ports, invalid options and busy ports fail with bounded local diagnostics', async t => {
  for (const port of [1, 1023, 65536, '1024', -1, 1024.5, NaN]) await assert.rejects(start(port), RangeError);
  const server = await start();
  t.after(() => server.close());
  const busy = String(server.address().port);
  for (const args of [['--port'], ['--host', '0.0.0.0'], ['--port', '1e4'], ['--port', '80'],
    ['--port', '65536'], ['--port', '0', 'extra'], ['--port', busy]]) {
    const result = spawnSync(process.execPath, [cli, ...args], {encoding: 'utf8', env: {}, timeout: 5000});
    assert.ifError(result.error);
    assert.equal(result.status, 1);
    assert.equal(result.stdout, '');
    assert.match(result.stderr, args[1] === busy ? /^Port in use\. Try --port 0\.\n$/ : /^Usage: [^\n]{1,80}\n$/);
  }
});

for (const [signal, args] of [['SIGINT', []], ['SIGTERM', ['--port', '0']]]) {
  test('CLI prints a local link and releases even an incomplete request on ' + signal, async t => {
    const child = spawn(process.execPath, [cli, ...args], {env: {}, timeout: 10000, killSignal: 'SIGKILL'});
    t.after(() => child.kill('SIGKILL'));
    const exit = once(child, 'exit');
    const lines = createInterface({input: child.stdout})[Symbol.asyncIterator]();
    const url = (await lines.next()).value;
    assert.match(url, /^http:\/\/127\.0\.0\.1:\d+\/$/);
    assert.match((await lines.next()).value, /Ctrl\+C/);
    const port = Number(new URL(url).port);
    assert.equal((await read(port, '/')).status, 200);
    const socket = connect(port, host);
    t.after(() => socket.destroy());
    await once(socket, 'connect');
    socket.on('error', error => assert.equal(error.code, 'ECONNRESET'));
    socket.write('GET / HTTP/1.1\r\n');
    child.kill(signal);
    assert.deepEqual(await exit, [0, null]);
    await assert.rejects(read(port, '/'), {code: 'ECONNREFUSED'});
  });
}
