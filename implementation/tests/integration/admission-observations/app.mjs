import {story,warning,words} from './words.mjs';

const $ = selector => document.querySelector(selector);
const nav = document.querySelectorAll('nav button');
const languages = document.querySelectorAll('.language button');
let data, lang = 'es', key = 'f13';

function node(tag,cls,...children) {
  const element = document.createElement(tag);
  element.className = cls;
  element.append(...children);
  return element;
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

function eventRow(event) {
  const shape = event.matched ? {ci:'warn',admission:'stop',probe:'shield'}[event.kind] || 'check' : 'gap';
  const box = node('div','event',
    node('div','row',node('h3','',event.title),node('strong','badge',event.label)),
    node('p','',event.detail));
  if (!event.matched) {
    for (const step of event.steps)
      if (!step.matched) box.append(node('code','',step.id+' · '+step.observed));
  }
  return node('li',shape,node('span','symbol',icon(shape)),box);
}

function reference(label,value) {
  return node('div','entry',node('dt','',label),node('dd','',value ?? 'UNKNOWN'));
}

function details(t,profile) {
  const refs = $('#references');
  refs.replaceChildren(reference(t.engine,data.engine),reference(t.delivery,profile.runId),
    reference(key === 'pair' ? 'I1' : t.image,profile.digest));
  if (key === 'pair') refs.append(reference('I2',profile.replacement));
  refs.append(reference(t.checks,profile.producer),reference(t.integrity,profile.integrity),
    reference(t.functional,profile.functional),reference(t.cleanup,profile.cleanup),
    reference(t.retention,profile.retention));
  $('#codes').replaceChildren(...profile.steps.map(step=>node('section','case',
    node('h3','',step.id),node('dl','',reference(t.result,step.matched ? step.observed : step.observed+' · '+t.unmatched),
      reference(t.expected,step.expected),reference(t.control,step.control)))));
}

function render() {
  const t = words[lang], view = story(data,key,lang), profile = data[key];
  document.documentElement.lang = lang;
  document.title = t.title+' · '+(key === 'pair' ? 'L01' : 'F13')+' · Golden Path Lab';
  for (const item of document.querySelectorAll('[data-word]')) item.textContent = t[item.dataset.word];
  $('.source').classList.toggle('annotations',!!data.annotations);
  if (data.annotations) $('.source').textContent = t.annotationSource;
  for (const button of languages) button.setAttribute('aria-pressed',String(button.lang === lang));
  $('nav').setAttribute('aria-label',t.navigate);
  for (const button of nav) {
    button.setAttribute('aria-pressed',String(button.id === key));
    button.querySelector('span').textContent = t[button.id].tab;
  }
  const ref = data.source;
  $('#job').textContent = 'experimental-envelope.yml / admission · '+(ref ?
    [t.run+' '+ref.run,t.job+' '+ref.job,t.attempt+' '+ref.attempt].join(' · ') : t.unspecified);
  const caution = warning(data,lang);
  $('#scope').textContent = (caution ? t.partial : t.read)+' · fixed '+data.fixed;
  $('#warning').hidden = !caution;
  $('#warning').textContent = caution;
  $('#question').textContent = view.question;
  $('#answer').textContent = view.answer;
  $('.art').classList.toggle('absent',!profile.complete);
  $('ol').replaceChildren(...view.events.map(eventRow));
  const panel = $('aside');
  panel.replaceChildren();
  if (!profile.complete) panel.append(node('p','issue',t.checks+' '+profile.producer+' · '+
    t.integrity+' '+profile.integrity+' · '+t.functional+' '+profile.functional+' · '+
    t.cleanup+' '+profile.cleanup+' · '+t.retention+' '+profile.retention));
  for (const [name,shape] of [['protected','shield'],['limit','gap'],['next','arrow']]) {
    panel.append(node('section',name,node('h3','',icon(shape),t[name]),node('p','',view[name])));
  }
  details(t,profile);
}

async function start() {
  const response = await fetch('/summary.json',{credentials:'omit'});
  if (!response.ok) throw new Error();
  data = await response.json();
  if (!['READ','PARTIAL'].includes(data.state)) throw new Error();
  for (const button of nav) button.onclick = () => { key = button.id; render(); };
  for (const button of languages) button.onclick = () => { lang = button.lang; render(); };
  render();
  $('main').hidden = false;
}

start().catch(()=>{ $('#error').hidden = false; });
