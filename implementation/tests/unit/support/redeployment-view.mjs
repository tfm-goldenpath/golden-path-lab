// One closed snapshot for the local viewer. Keep the exercise as the sole
// decision source. Labels and the order of presentation never select results.
import {isDeepStrictEqual as same} from 'node:util';
import {exercises, matrix} from './redeployment-matrix.mjs';
import {clocks} from './redeployment-clocks.mjs';
import {assess} from './reassessment.mjs';

function analysis(input) {
  // GP28 belongs to the original image, even when the new request changed it.
  const {trust, history, redeploy, causes, unresolved, attempts} = assess(input.review);
  if (trust !== 'SYNTHETIC_ONLY' || history !== 'ORDERED' || !attempts.length)
    throw new Error('Unbound synthetic assessment');
  return {redeploy, causes, unresolved,
    attempts:attempts.map(({attempt, observation, dbAgeSeconds, scanAgeSeconds}) =>
      ({attempt, observation, dbAgeSeconds, scanAgeSeconds}))};
}

export function project(inputs = exercises(), results = matrix(inputs)) {
  // Check the whole association, including substitutions with the same verdict.
  // Never publish a partial set or silently replace a failed operation.
  const fixed = exercises();
  if (inputs.length !== fixed.length || !same(new Map(inputs), new Map(fixed)) ||
      !same(results, matrix(fixed))) throw new Error('Inconsistent redeployment exercise');

  const cases = fixed.map(([id, input]) => {
    const {operation, proposal, decision, action, blockers, reasons, newAuthority} = results.get(id);
    return {id, operation, proposal, decision, action, blockers, reasons, newAuthority,
      sameImage:input.request.intent.image === input.grant.intent.image, analysis:analysis(input)};
  });
  return {origin:'SYNTHETIC_ONLY', write:false, admissions:0, cases, clocks:clocks()};
}
