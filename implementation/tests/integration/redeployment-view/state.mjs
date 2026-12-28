import {describe} from './cases.mjs';
import {copy} from './copy.mjs';

export const pairs = [['2','1'],['8','8a'],['18a','24a'],['20','21']];

export function catalog(data) {
  const rows = new Map(data.cases.map(row => [row.id, row]));
  if (data.origin !== 'SYNTHETIC_ONLY' || data.write !== false || data.admissions !== 0 ||
      data.cases.length !== 31 || rows.size !== 31) throw new Error('Invalid exercise');
  for (const row of rows.values()) {
    for (const [lang, t] of Object.entries(copy)) {
      const {family} = describe(row.id,lang);
      if (!Object.hasOwn(t.family,family) || !Object.hasOwn(t.action,row.action) ||
          !Object.hasOwn(t.result,row.decision) || !Object.hasOwn(t.result,row.proposal) ||
          ![null,true,false].includes(row.newAuthority)) throw new Error('Unknown outcome');
    }
  }
  return rows;
}

// Only fixed case IDs and language go into history. Search text stays in memory.
export function link({id, other, lang}) {
  const params = new URLSearchParams({case:id});
  if (other) params.set('compare',other);
  params.set('lang',lang);
  return '#' + params;
}

export function read(hash, rows) {
  if (!hash) return {id:'8', other:'', lang:'es'};
  const p = new URLSearchParams(hash.slice(1));
  for (const key of p.keys())
    if (!['case','compare','lang'].includes(key) || p.getAll(key).length !== 1) return null;
  const id = p.get('case'), other = p.get('compare') ?? '', lang = p.get('lang') ?? 'es';
  if (!rows.has(id) || (p.has('compare') && (!rows.has(other) || id === other)) ||
      !Object.hasOwn(copy,lang)) return null;
  return {id, other, lang};
}

function normalize(text) {
  return text.toLowerCase().normalize('NFD').replace(/\p{M}/gu,'');
}

export function filter(rows, lang, text, family, result) {
  const q = normalize(text.trim()).replace(/^0+(?=\d)/,'');
  return [...rows.values()].filter(row => {
    const item = describe(row.id,lang);
    return (!family || family === item.family) && (!result || row.decision === result) &&
      (row.id === q || normalize(item.title).includes(q) || normalize(copy[lang].family[item.family]).includes(q));
  });
}

// Preserve the native select cursor when an arrow key triggers navigation.
export function optionFor(selection, previous) {
  if (!selection?.other) return '';
  const {id, other} = selection;
  if (previous === other) return other;
  const guided = pairs.find(([a,b]) => a === id && b === other);
  return guided ? guided.join('/') : other;
}

export function differences(a, b, lang) {
  const t = copy[lang];
  const preset = pairs.findIndex(ids => ids.includes(a.id) && ids.includes(b.id));
  if (preset >= 0) return t.delta[preset];
  return [a,b].map(row => [t.case + ' ' + row.id, t.result[row.decision], t.action[row.action],
    t.renewal + ' · ' + t.renew[row.newAuthority]].join(' — ')).join(' / ');
}

// sameImage compares the full repository@digest. GP28 always describes the original.
export function present(row, lang) {
  const t = copy[lang];
  const subject = row.sameImage ? t.original :
    [row.reasons.includes('DIGEST_CHANGED') ? t.digest : t.repository, t.different].join(' ');
  return {...describe(row.id,lang), subject, renewal:t.renew[row.newAuthority],
    proposal:t.result[row.proposal], decision:t.result[row.decision], action:t.action[row.action]};
}
