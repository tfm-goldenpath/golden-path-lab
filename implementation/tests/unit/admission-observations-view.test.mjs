import test from 'node:test';
import assert from 'node:assert/strict';
import {fixtures,log} from './support/admission-observation-fixture.mjs';
import {readJob} from '../integration/admission-observations/reader.mjs';
import {story,warning,words} from '../integration/admission-observations/words.mjs';

test('complete controls from annotations still show a partial source in both languages', async () => {
  const data = await readJob([log()]);
  for (const lang of ['en','es']) {
    assert.equal(warning(data,lang),'');
    const input = {...data,state:'PARTIAL',annotations:true,gaps:['ANNOTATIONS_ONLY','NO_JOB_END']};
    assert.match(warning(input,lang),lang === 'es' ?
      /^PARTIAL.*anotaciones sin autenticar.*cierre.*resultado.*todos los avisos/ :
      /^PARTIAL.*unauthenticated check annotations.*completion.*result.*all notices/);
    for (const key of ['f13','pair']) assert.deepEqual(story(input,key,lang),story(data,key,lang));
    input.gaps.push('RUNNER_ERROR','JAVA_OUTCOME_INCOMPLETE');
    assert.match(warning(input,lang),/RUNNER_ERROR · JAVA_OUTCOME_INCOMPLETE/);
  }
});

test('both translations cover every step once with a separate recommendation',async () => {
  const data = await readJob([log()]);
  for (const lang of ['en','es']) {
    for (const key of ['f13','pair']) {
      const view = story(data,key,lang);
      assert.deepEqual(view.events.flatMap(x => x.steps),data[key].steps);
      assert.ok(view.events.every(x=>x.title && x.detail && x.label));
      assert.ok(view.question && view.answer && view.next && view.protected && view.limit);
      assert.equal(view.answer,words[lang][key].answer);
    }
    const before = story(data,'f13',lang).events[1];
    assert.match(before.detail,lang==='es' ? /no se envió/i : /never sent/i);
    assert.doesNotMatch(before.detail,/Kyverno/);
    const probes = story(data,'pair',lang).events.filter(x=>x.steps.length===3);
    assert.equal(probes.length,2);
    for (const probe of probes) assert.match(probe.detail,/UPDATE.*dry-run/);
  }
});

test('missing data, infrastructure errors and retention suppress the complete explanation',async () => {
  const input = fixtures();
  delete input[1].observations['f13-admission'];
  input[3]['evidence-lifecycle-summary'].retained = true;
  input[4].cases['l01-update'][0] = 'INTEGRATION_ERROR';
  const data = await readJob([log(input)]);
  for (const lang of ['en','es']) {
    const f13 = story(data,'f13',lang), pair = story(data,'pair',lang);
    assert.equal(f13.answer,words[lang].incomplete);
    assert.equal(pair.answer,words[lang].incomplete);
    assert.equal(f13.events[1].steps[0].observed,'UNKNOWN');
    assert.equal(pair.events[2].steps[0].observed,'INTEGRATION_ERROR');
    assert.notEqual(pair.events[2].detail,words[lang].events.replace[1]);
    assert.notEqual(pair.protected,words[lang].pair.protected);
  }
});
