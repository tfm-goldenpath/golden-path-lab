// Take one projected summary from the CLI before listening. No log or file input via HTTP.
import {once} from 'node:events';
import {readFileSync} from 'node:fs';
import {createServer} from 'node:http';

const policy = [
  "default-src 'none'", "script-src 'self'", "style-src 'self'", "connect-src 'self'",
  "img-src data:", "base-uri 'none'", "frame-ancestors 'none'", "form-action 'none'"
].join('; ');

export async function start(data, port = 0) {
  if (!Number.isInteger(port) || (port !== 0 && (port < 1024 || port > 65535)))
    throw new RangeError('Expected port 0 or 1024–65535');
  const files = new Map();
  for (const [name,type] of [['index.html','text/html'],['style.css','text/css'],
    ['app.mjs','text/javascript'],['words.mjs','text/javascript']]) {
    const bytes = readFileSync(new URL(name,import.meta.url));
    files.set(name === 'index.html' ? '/' : '/'+name,[type,bytes]);
  }
  files.set('/summary.json',['application/json',Buffer.from(JSON.stringify(data))]);

  const server = createServer((req,res) => {
    res.setHeader('Content-Security-Policy',policy);
    res.setHeader('Cache-Control','no-store');
    res.setHeader('X-Content-Type-Options','nosniff');
    res.setHeader('Referrer-Policy','no-referrer');
    res.setHeader('Cross-Origin-Resource-Policy','same-origin');

    const host = '127.0.0.1:'+req.socket.localPort;
    const site = req.headers['sec-fetch-site'];
    if (req.headers.host !== host || req.headersDistinct.host.length !== 1 ||
        (req.headers.origin !== undefined && req.headers.origin !== 'http://'+host) ||
        (site !== undefined && !['none','same-origin'].includes(site))) {
      return res.writeHead(403).end();
    }
    if (req.method !== 'GET' && req.method !== 'HEAD') return res.writeHead(405,{Allow:'GET, HEAD'}).end();
    const asset = files.get(req.url);
    if (!asset) return res.writeHead(404).end();
    const [type,bytes] = asset;
    res.writeHead(200,{'Content-Type':type+'; charset=utf-8','Content-Length':bytes.length});
    res.end(req.method === 'HEAD' ? undefined : bytes);
  });
  server.listen(port,'127.0.0.1');
  await once(server,'listening');
  return server;
}
