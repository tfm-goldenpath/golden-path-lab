// Read one untrusted Actions job log or its check annotations, never a run archive.
// Only parsed notice objects can cross this boundary. Do not retain log lines.
import {summarize} from './observations.mjs';

export const limits = Object.freeze({bytes:8*1024*1024, lines:50000, lineBytes:65536, notices:128});
const prefix = /^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)\.\d{7}Z /;
const notice = '##[notice]';

function requireInput(ok) {
  if (!ok) throw new Error('Invalid or over-budget admission job');
}

// JSON.parse alone keeps the last value of a repeated member. Walk the string
// tokens of valid JSON, including escaped keys, before using any parsed value.
export function parseNotice(body) {
  requireInput(body.startsWith('{') && Buffer.byteLength(body) <= 4096);
  let data;
  try {
    data = JSON.parse(body, (key,value,context) => {
      // Do not admit 1e-500 as exit 0 or a rounded integer as a control code.
      if (typeof value === 'number' && Number.isInteger(value))
        requireInput(Number.isSafeInteger(value) && String(value) === context.source);
      return value;
    });
  } catch {
    throw new Error('Malformed admission notice');
  }
  const stack = [];
  for (const token of body.matchAll(/"(?:[^"\\]|\\.)*"|[{}\[\]]/g)) {
    const [part] = token;
    if (part === '{' || part === '[') {
      requireInput(stack.length < 24);
      stack.push(new Set());
    } else if (part === '}' || part === ']') stack.pop();
    else if (/^\s*:/.test(body.slice(token.index+part.length))) {
      const key = JSON.parse(part);
      requireInput(!stack.at(-1).has(key));
      stack.at(-1).add(key);
    }
  }
  return data;
}

async function readLines(stream, consume) {
  const decoder = new TextDecoder('utf-8',{fatal:true,ignoreBOM:true});
  const buffer = Buffer.alloc(limits.lineBytes);
  let length = 0, bytes = 0, lines = 0;

  function finishLine() {
    requireInput(++lines <= limits.lines);
    let line = decoder.decode(buffer.subarray(0,length));
    length = 0;
    if (lines === 1) line = line.replace(/^\uFEFF/,'');
    if (line.endsWith('\r')) line = line.slice(0,-1);
    requireInput(!/[\r\0\uFEFF]/.test(line));
    consume(line,lines);
  }

  for await (const chunk of stream) {
    requireInput(chunk instanceof Uint8Array && (bytes += chunk.length) <= limits.bytes);
    let start = 0;
    while (start < chunk.length) {
      const newline = chunk.indexOf(10,start);
      const end = newline < 0 ? chunk.length : newline;
      requireInput(length + end - start <= buffer.length);
      buffer.set(chunk.subarray(start,end),length);
      length += end - start;
      if (newline < 0) break;
      finishLine();
      start = end + 1;
    }
  }
  requireInput(lines && !length);
}

export async function readJob(stream, expected) {
  let named = false, ended = false, errors = false;
  const records = [];
  await readLines(stream,(line,lines) => {
    const stamp = prefix.exec(line);
    if (!stamp) {
      // Multiline action inputs (including runCmd and its blank terminator)
      // continue without timestamps. Count the bytes and physical lines but
      // never search continuation text for commands, notices or job markers.
      requireInput(lines > 1 && !ended && !/^\d{4}-\d\d-\d\dT/.test(line));
      return;
    }
    requireInput(new Date(stamp[1]+'Z').toISOString() === stamp[1]+'.000Z');
    const message = line.slice(stamp[0].length);
    requireInput(message.startsWith('Current runner version: ') === (lines === 1));
    if (message.startsWith('Complete job name:')) {
      requireInput(!named && message === 'Complete job name: admission');
      named = true;
    }
    if (message === 'Cleaning up orphan processes') {
      requireInput(named && !ended);
      ended = true;
    }
    if (message.startsWith('##[error]')) errors = true;
    if (!message.startsWith(notice)) return;
    const body = message.slice(notice.length);
    if (!body.trimStart().startsWith('{')) return; // tool notices are plain text
    requireInput(named && !ended && records.length < limits.notices);
    records.push(parseNotice(body));
  });
  requireInput(named);
  return summarize(records,{expected, ended, errors});
}

// gh --jq emits one [annotation_level,message] pair per physical line.
// Only a native notice can contribute observations. Error text is never data.
export async function readAnnotations(stream, expected) {
  const records = [];
  let errors = false, warnings = false;
  await readLines(stream,(line,count) => {
    requireInput(count <= limits.notices);
    let pair;
    try { pair = JSON.parse(line); }
    catch { throw new Error('Invalid check annotation'); }
    requireInput(Array.isArray(pair) && pair.length === 2);
    const [level,message] = pair;
    requireInput(typeof message === 'string' && ['notice','warning','failure'].includes(level));
    if (level === 'failure') errors = true;
    else if (level === 'warning') warnings = true;
    else if (message.trimStart().startsWith('{')) records.push(parseNotice(message));
  });
  return summarize(records,{expected,annotations:true,errors,warnings});
}
