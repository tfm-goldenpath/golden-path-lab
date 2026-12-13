#!/usr/bin/env bash
# Called immediately after the ordinary delivery's authenticated evidence step.
experimental_f13_run() {
  local expected_image=$image manifest initial
  manifest=$(sha256sum -- "$state_dir/tfm-golden.json")
  node "$probe_dir/experimental-envelope-f13.mjs" preissuance "$state_dir" "$expected_image"
  delivery_step authorization attestations_authorize_results
  [[ "$image" == "$expected_image" && "$(sha256sum -- "$state_dir/tfm-golden.json")" == "$manifest" ]] ||
    fail 'F13 workload or image changed during results issuance.'
  initial=$(k -n tfm-golden get deployment quotes-node --ignore-not-found -o name)
  [[ -z "$initial" ]] || fail 'F13 expected a fresh namespace before restricted CREATE.'
  delivery_run_workload
  node "$probe_dir/experimental-envelope-f13.mjs" recovery "$state_dir" "$expected_image"
}
