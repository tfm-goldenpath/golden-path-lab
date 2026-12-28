import test from 'node:test';
import assert from 'node:assert/strict';
import {project} from './support/redeployment-view.mjs';
import {describe} from '../integration/redeployment-view/cases.mjs';
import {copy} from '../integration/redeployment-view/copy.mjs';
import {read, language, sameView, link, filter, optionFor, pairs, differences, catalog, present} from '../integration/redeployment-view/state.mjs';

const data = project(), rows = catalog(data);

test('links round trip selection and comparison, invalid choices have no fallback verdict', () => {
  assert.deepEqual(read('', rows), {id:'8', other:'', lang:'es'});
  for (const id of rows.keys()) {
    for (const lang of ['en','es']) {
      const state = {id, other:id === '1' ? '' : '1', lang};
      assert.deepEqual(read(link(state), rows), state);
    }
  }
  for (const bad of ['case=0','case=8&case=2','case=18A','case=3&compare=3','case=5&compare=99',
    'case=1&lang=xx','case=1&extra=x','case=<script>','case=__proto__','compare=1'])
    assert.equal(read('#'+bad, rows), null);
});

test('activating the default operation keeps its focused list without redrawing the same view', () => {
  const initial = read('',rows), canonical = read('#case=8&lang=es',rows);
  assert.ok(sameView(initial,canonical));
  assert.ok(sameView(canonical,read(link(canonical),rows)));
  for (const hash of ['#case=8a','#case=8&lang=en','#case=8&compare=8a','#case=99'])
    assert.equal(sameView(initial,read(hash,rows)),false);
  assert.equal(sameView(null,null),false);
});

test('one valid language can label an invalid selection without recovering a decision', () => {
  for (const hash of ['#case=99&lang=en','#lang=en&compare=1','#case=1&case=2&lang=en']) {
    assert.equal(read(hash,rows),null);
    assert.equal(language(hash),'en');
  }
  for (const hash of ['#lang=en&lang=es','#lang=en&lang=en','#lang=toString','#lang=xx','#case=99'])
    assert.equal(language(hash),undefined);
});

test('both languages cover all decisions, actions, families and guided changes', () => {
  assert.deepEqual(pairs, [['2','1'],['8','8a'],['18a','24a'],['20','21']]);
  for (const lang of ['es','en']) {
    const t = copy[lang];
    for (const row of rows.values()) {
      const item = describe(row.id,lang);
      for (const text of [item.title,item.check,item.owner,item.fact,t.family[item.family],
        t.action[row.action],t.result[row.decision],t.result[row.proposal],t.renew[row.newAuthority]])
        assert.ok(text && text.trim(), row.id);
    }
    for (const [a,b] of pairs) {
      const diff = differences(rows.get(a), rows.get(b), lang);
      assert.equal(diff, differences(rows.get(b), rows.get(a), lang));
      assert.ok(diff.includes(a) && diff.includes(b));
    }
    assert.ok(differences(rows.get('22'),rows.get('23'),lang).includes(t.result.OPERATIONAL_ERROR));
  }
  assert.throws(() => describe('unknown','es'));
  assert.throws(() => describe('1','fr'));
});

test('free comparison identifies different changes even when the next step is identical', () => {
  for (const lang of ['en','es']) {
    const diff = differences(rows.get('13'),rows.get('14'),lang);
    for (const id of ['13','14']) assert.ok(diff.includes(describe(id,lang).title));
    assert.equal(diff.split(copy[lang].action.REQUEST_NEW_GRANT).length,2);
  }
});

test('comparison navigation keeps the active keyboard option on redraw', () => {
  for (const [id,other] of pairs) {
    const value = id+'/'+other;
    assert.equal(optionFor({id,other},value),value);
    assert.equal(optionFor({id,other},other),other);
    assert.equal(optionFor({id,other:''},value),'');
  }
  assert.equal(optionFor({id:'22',other:'23'},''),'23');
});

test('filter on the actual decision, name, family and ID independently of the visible selection', () => {
  const find = (q='', family='', result='') => filter(rows,'es',q,family,result).map(r => r.id);
  assert.deepEqual(find('08a'),['8a']);
  assert.deepEqual(find('  CRITICO  '),['20']);
  assert.deepEqual(find('', 'retry'),['1','2']);
  assert.deepEqual(find('','security','DENY'),['20','22']);
  assert.deepEqual(find('','security','OPERATIONAL_ERROR'),['23']);
  assert.deepEqual(find('','trust','REVERIFY'),['19','24']);
  assert.deepEqual(find('inexistente'),[]);
  assert.equal(find().length,31);
  assert.deepEqual(filter(rows,'en','registry','','').map(r => r.id),['23']);
});

test('the client refuses an incomplete or contradictory envelope before rendering any case', () => {
  for (const edit of [x => x.cases.pop(), x => x.cases[0] = x.cases[1],
    x => x.origin = 'LIVE', x => x.write = true, x => x.admissions++, x => x.cases[0].id = 'fake',
    x => x.cases[0].action = 'fake', x => delete x.cases[0].newAuthority]) {
    const broken = structuredClone(data);
    edit(broken);
    assert.throws(() => catalog(broken));
  }
});

test('both languages separate the reference from the digest, proposal from action and unknown renewal', () => {
  for (const lang of ['es','en']) {
    const t = copy[lang], view = id => present(rows.get(id),lang);
    const repository = lang === 'es' ? /mismo digest/i : /same digest/i;
    const digest = lang === 'es' ? /digest distinto/i : /different digest/i;
    assert.match(view('13').subject, repository);
    for (const id of ['14','17']) assert.match(view(id).subject, digest);
    for (const id of ['13','14','17']) {
      assert.match(view(id).subject, lang === 'es' ? /solo.*referencia original/i : /original reference only/i);
      assert.doesNotMatch(view('8').subject, /solo|only/i);
    }
    for (const [id, proposal, decision, action] of [
      ['19','REAUTHORIZE','REVERIFY','REFRESH_AND_RESCAN'],
      ['20','REVERIFY','DENY','STOP'], ['21','REVERIFY','REVERIFY','REFRESH_AND_RESCAN']
    ]) {
      const row = view(id);
      assert.deepEqual([row.proposal, row.decision, row.action], [t.result[proposal], t.result[decision], t.action[action]]);
    }
    for (const id of ['22','23']) assert.equal(view(id).renewal, lang === 'es' ? 'Por determinar' : 'Undetermined');
  }
});
