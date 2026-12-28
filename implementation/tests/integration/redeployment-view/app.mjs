import {copy} from './copy.mjs';
import {catalog, differences, filter, language, link, optionFor, pairs, present, read, sameView} from './state.mjs';
import {describe} from './cases.mjs';

const $ = selector => document.querySelector(selector);
const query = $('#query'), family = $('#family'), result = $('#result'), second = $('#second');
const operations = $('#operations'), decision = $('#decision');
const languages = document.querySelectorAll('#languages button');
const number = id => id.padStart(2,'0');
let rows, clocks, selection, lang, t;

function el(tag, cls, ...children) {
  const node = document.createElement(tag);
  node.className = cls;
  node.append(...children);
  return node;
}

function icon(id) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns,'svg'), use = document.createElementNS(ns,'use');
  svg.setAttribute('class','icon');
  svg.setAttribute('aria-hidden','true');
  use.setAttribute('href','#'+id);
  svg.append(use);
  return svg;
}

function fold(symbol, title, ...content) {
  const label = el('summary','',icon(symbol),title,icon('down'));
  return el('details','',label,el('div','inside',...content));
}

function entry(label, text) {
  return el('div','entry',el('dt','',label),el('dd','',text));
}

function codes(values) {
  return values.length ? values.join(' · ') : t.none;
}

function evidence(row, item) {
  const {attempts, redeploy, causes, unresolved} = row.analysis;
  const scans = attempts.map(x => entry(t.attempt+' '+x.attempt+' · '+x.observation,
    t.database+' '+x.dbAgeSeconds+' s · '+t.scan+' '+x.scanAgeSeconds+' s'));
  return fold('inspect',t.evidence,el('p','subject',item.subject),
    el('dl','',...scans,entry(t.unresolved,String(unresolved)),entry('GP28',redeploy+' · '+codes(causes))),
    el('h4','',t.source),el('p','',t.trace),
    el('code','','redeployment-matrix.test.mjs · reassessment.test.mjs'));
}

function timing() {
  const {db24h, scan24h, tied24h, illustrativeScan12h, advisory, replacement} = clocks;
  const age = (label, x) => el('div','boundary',el('h4','',label),el('dl','',
    entry(t.clockAt,x.at+' · '+codes(x.staleAt)),entry(t.clockNext,x.next+' · '+codes(x.staleNext))));
  return fold('clock',t.d2,el('p','',t.clockIntro),
    age(t.database+' · 24 h',db24h),age(t.scan+' · 24 h',scan24h),
    age(t.tied+' · 24 h',tied24h),age(t.example+' · 12 h',illustrativeScan12h),
    el('p','',t.early+' '+advisory.at+' · '+advisory.redeploy),
    el('p','',t.replaced+' · '+replacement.usedDbSeconds+' / '+replacement.requiredDbSeconds),
    el('code','','redeployment-clocks.test.mjs'));
}

function step(symbol, label, value) {
  return el('div','step',icon(symbol),el('div','',el('h3','',label),el('p','',value)));
}

function panel(row, comparing) {
  const item = present(row,lang);
  const title = el('div','title',el('span','id',t.case+' '+number(row.id)),
    el('span','family',t.family[item.family]),el('h2','',item.title));
  const symbol = {DENY:'risk', REAUTHORIZE:'key', REVERIFY:'refresh', ALLOW:'inspect'}[row.decision] || 'info';
  const hero = el('div','hero '+row.decision,el('div','answer',
    el('strong','next',icon(symbol),t.next),el('h3','',item.action),el('p','',item.fact)));
  if (!comparing) hero.append($('#illustration').content.cloneNode(true));
  const article = el('article','',title,hero);
  if (!row.sameImage) article.append(el('p','subject',item.subject));
  article.append(el('div','steps',step('inspect',t.check,item.check),
    step('person',t.owner,item.owner),step('key',t.renewal,item.renewal)),
    el('div','outcome',el('span','',t.proposal,el('b','',item.proposal)),
      el('span','',t.decision,el('b','',item.decision))),
    fold('list',t.detail,el('dl','',
      entry(t.case+' '+row.id,row.operation), entry(t.proposal,row.proposal),
      entry(t.decision,row.decision), entry(t.actionCode,row.action),
      entry(t.blockers,codes(row.blockers)), entry(t.reasons,codes(row.reasons)))),
    evidence(row,item));
  return article;
}

function list() {
  const hits = filter(rows,lang,query.value,family.value,result.value);
  $('#count').textContent = String(hits.length);
  $('#clear').hidden = !(query.value || family.value || result.value);
  $('#empty').hidden = hits.length > 0;
  operations.replaceChildren(...hits.map(row => {
    const node = el('a','',el('span','num',number(row.id)),describe(row.id,lang).title);
    node.href = link({id:row.id,lang});
    if (row.id === selection?.id) {
      node.setAttribute('aria-current','page');
      node.append(icon('down'));
    }
    return node;
  }));
}

function options(select, label, choices) {
  const current = select.value;
  select.setAttribute('aria-label', label);
  select.replaceChildren(new Option(label,''), ...Object.entries(choices).map(([id,title]) => new Option(title,id)));
  select.value = current;
}

function compareMenu() {
  second.setAttribute('aria-label',t.compare);
  const guided = document.createElement('optgroup'), all = document.createElement('optgroup');
  guided.label = t.guided;
  all.label = t.another;
  pairs.forEach((ids,i) => guided.append(new Option(ids.join(' / ')+' · '+t.pairs[i],ids.join('/'))));
  for (const id of rows.keys())
    if (id !== selection?.id) all.append(new Option(number(id)+' · '+describe(id,lang).title,id));
  const current = optionFor(selection,second.value);
  second.replaceChildren(new Option(t.compare,''),guided,all);
  second.value = current;
  second.disabled = !selection;
  $('#close').hidden = !selection?.other;
}

function translate() {
  document.documentElement.lang = lang;
  document.title = t.name+' · Golden Path Lab';
  for (const node of document.querySelectorAll('[data-text]')) node.textContent = t[node.dataset.text];
  for (const button of languages) button.setAttribute('aria-pressed',String(button.lang === lang));
  query.placeholder = t.search;
  query.setAttribute('aria-label',t.search);
  operations.setAttribute('aria-label',t.cases);
  options(family,t.families,t.family);
  const outcomes = new Set([...rows.values()].map(row => row.decision));
  options(result,t.results,Object.fromEntries([...outcomes].map(key => [key,t.result[key]])));
}

function render(errorLanguage = language(location.hash)) {
  try {
    const fromList = operations.contains(document.activeElement);
    const selected = read(location.hash,rows);
    // The first activation of case 8 can add a hash without changing the view.
    // Keep the focused link, open details and scroll position intact.
    if (sameView(selection,selected)) return;
    const changed = selected?.id !== selection?.id || selected?.other !== selection?.other;
    selection = selected;
    lang = selected?.lang ?? errorLanguage ?? lang ?? 'es';
    t = copy[lang];
    translate();
    list();
    compareMenu();
    decision.replaceChildren();
    $('#time').replaceChildren();
    if (!selected) {
      const reset = el('a','',t.reset);
      reset.href = link({id:'8',lang});
      decision.append(el('p','invalid',t.invalid,' ',reset));
      $('#picked').textContent = t.invalid;
      return;
    }
    const a = rows.get(selected.id), b = rows.get(selected.other);
    const panels = el('div',b ? 'pair' : 'single',panel(a,!!b));
    if (b) {
      decision.append(el('p','difference',el('b','',t.change+' · '),differences(a,b,lang)));
      panels.append(panel(b,true));
    }
    decision.append(panels);
    $('#time').append(timing());
    $('#picked').textContent = [a,b].filter(Boolean).map(row =>
      t.case+' '+row.id+' · '+t.action[row.action]).join(' / ');
    if (changed) {
      const current = $('a[aria-current]');
      if (current) current.scrollIntoView({block:'nearest'});
      $('main').scrollTop = 0;
      if (fromList) {
        if (matchMedia('(max-width: 760px)').matches) $('h1').focus();
        else current?.focus({preventScroll:true});
      }
    }
  } catch {
    fail();
  }
}

function fail() {
  $('#workspace').hidden = true;
  $('#failure').hidden = false;
}

async function start() {
  const response = await fetch('/data.json',{credentials:'omit'});
  if (!response.ok) throw new Error('Unavailable');
  const data = await response.json();
  rows = catalog(data);
  clocks = data.clocks;
  $('#skip').onclick = () => $('h1').focus();
  for (const button of languages) button.onclick = () => {
    if (selection) location.hash = link({...selection,lang:button.lang});
    else render(button.lang);
  };
  $('#clear').onclick = () => {
    query.value = family.value = result.value = '';
    list();
    query.focus();
  };
  query.oninput = family.onchange = result.onchange = list;
  second.onchange = () => {
    if (!second.value) {
      location.hash = link({id:selection.id,lang});
      return;
    }
    const [a,b] = second.value.split('/');
    location.hash = link({id:b ? a : selection.id, other:b || a, lang});
  };
  $('#close').onclick = () => {
    location.hash = link({id:selection.id,lang});
    second.focus();
  };
  addEventListener('hashchange',() => render());
  $('#workspace').hidden = false;
  render();
}
start().catch(fail);
