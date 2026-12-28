// Local, read-only view of the synthetic exercise. Compute once before binding.
import {once} from 'node:events';
import {readFileSync} from 'node:fs';
import {createServer} from 'node:http';
import {project} from '../unit/support/redeployment-view.mjs';

const policy = [
  "default-src 'none'", "script-src 'self'", "style-src 'self'", "connect-src 'self'",
  "img-src data:", "base-uri 'none'", "frame-ancestors 'none'", "form-action 'none'"
].join('; ');

function resources() {
  const files = new Map();
  for (const [name, type] of [
    ['index.html', 'text/html'], ['style.css', 'text/css'], ['app.mjs', 'text/javascript'],
    ['state.mjs', 'text/javascript'], ['copy.mjs', 'text/javascript'], ['cases.mjs', 'text/javascript']
  ]) {
    const bytes = readFileSync(new URL('./redeployment-view/' + name, import.meta.url));
    files.set(name === 'index.html' ? '/' : '/' + name, [type, bytes]);
  }
  files.set('/data.json', ['application/json', Buffer.from(JSON.stringify(project()))]);
  return files;
}

export async function start(port = 0) {
  if (!Number.isInteger(port) || (port !== 0 && (port < 1024 || port > 65535))) {
    throw new RangeError('Expected port 0 or 1024–65535');
  }
  const files = resources();
  const server = createServer((req, res) => {
    res.setHeader('Content-Security-Policy', policy);
    res.setHeader('Cache-Control', 'no-store');
    res.setHeader('X-Content-Type-Options', 'nosniff');
    res.setHeader('Referrer-Policy', 'no-referrer');
    res.setHeader('Cross-Origin-Resource-Policy', 'same-origin');

    const host = '127.0.0.1:' + req.socket.localPort;
    if (req.headers.host !== host || req.headersDistinct.host.length !== 1 ||
        (req.headers.origin !== undefined && req.headers.origin !== 'http://' + host)) {
      return res.writeHead(403).end();
    }
    if (req.method !== 'GET' && req.method !== 'HEAD') {
      return res.writeHead(405, {Allow: 'GET, HEAD'}).end();
    }
    const asset = files.get(req.url);
    if (!asset) return res.writeHead(404).end();
    const [type, bytes] = asset;
    res.writeHead(200, {'Content-Type': type + '; charset=utf-8', 'Content-Length': bytes.length});
    res.end(req.method === 'HEAD' ? undefined : bytes);
  });
  server.listen(port, '127.0.0.1');
  await once(server, 'listening');
  return server;
}

if (import.meta.main) {
  const args = process.argv.slice(2);
  try {
    if (args.length && (args.length !== 2 || args[0] !== '--port' || !/^(0|[1-9]\d{0,4})$/.test(args[1]))) {
      throw new RangeError();
    }
    const server = await start(args.length ? Number(args[1]) : 0);
    function stop() {
      server.close();
      server.closeAllConnections();
    }
    process.once('SIGINT', stop);
    process.once('SIGTERM', stop);
    console.log('http://127.0.0.1:' + server.address().port + '/');
    console.log('Ctrl+C para cerrar / Press Ctrl+C to stop');
  } catch (error) {
    console.error(error instanceof RangeError ? 'Usage: node redeployment-view.mjs [--port 0|1024–65535]' :
      error.code === 'EADDRINUSE' ? 'Port in use. Try --port 0.' : 'Unable to start the local synthetic view.');
    process.exitCode = 1;
  }
}
