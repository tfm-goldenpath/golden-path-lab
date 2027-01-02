.PHONY: doctor smoke-env test-env test test-unit test-policies test-bundles demo reference
doctor:
	bash scripts/check-environment.sh

smoke-env:
	bash scripts/smoke-environment.sh

test-env:
	node --test tests/environment/probe.test.mjs tests/environment/config.test.mjs

test-unit:
	python3 -B -I -S tests/unit/test_product_tools.py
	python3 -B -I -S -m unittest discover -s tests/unit -p 'test_dependency_*.py'
	python3 -I -S tests/unit/test_candidate_finalization.py
	python3 -I -S tests/unit/test_java_quality.py
	node --test services/quotes-node/test/*.test.js tests/unit/*.test.mjs

test-policies:
	# Policy tests require only stdlib Python and the pinned CLI tools.
	python3 -I -S -m unittest discover -s tests/policies -p 'test_*.py'
	python3 tests/policies/run_rego.py
	python3 tests/policies/run_kyverno.py
	bash scripts/check-policies.sh

test-bundles:
	bash tests/integration/bundle-crypto.sh
	node tests/integration/consumer-crypto.mjs
	node tests/integration/consumer-crypto.mjs java-http-consumer/v1

test: test-env test-unit test-policies test-bundles test-workflows test-defense test-release

.PHONY: test-release
test-release:
	python3 -I -S -m unittest discover -s tests/release -p 'test_*.py'

.PHONY: test-defense
test-defense:
	python3 -m unittest discover -s tests/defense_demo -p 'test_*.py'

demo:
	bash scripts/demo.sh local run

reference:
	bash scripts/demo.sh local reference

.PHONY: setup-validation
setup-validation:
	npm ci --prefix tooling --ignore-scripts --no-audit --no-fund

.PHONY: test-workflows
# Default output is verified and retired. An explicit fresh destination belongs
# to the caller (CI and historical protocols retire/preserve it themselves).
test-workflows:
	python3 tests/scenarios/workflows.py $(if $(WORKFLOW_EVIDENCE),--output "$(WORKFLOW_EVIDENCE)")

.PHONY: vulnerabilities
vulnerabilities: doctor
	bash scripts/demo.sh local vulnerabilities

.PHONY: lane-a-validation
LANE_A_SUITE ?= demo
lane-a-validation:
	python3 scripts/lane-a-validation.py run --suite "$(LANE_A_SUITE)" $(if $(LANE_A_OUTPUT),--output "$(LANE_A_OUTPUT)")

.PHONY: paired-plan paired-analyze
paired-plan:
	python3 scripts/paired-rg.py plan --seed paired-rg-pilot-v1-2026-10-01 --output evidence/measurements/pilot-plan-v1.json

paired-analyze:
	python3 scripts/paired-rg.py analyze $(PAIR_FILES) --output "$(ANALYSIS_OUTPUT)"

.PHONY: deliver
deliver:
	bash scripts/deliver.sh local

.PHONY: test-java
# Explicit opt-in; normal Node tests do not need Java or a builder container.
test-java:
ifeq ($(GP_RESOLVER_TELEMETRY),1)
	python3 -B -I -S tests/integration/maven-telemetry.py "$(JAVA_TEST_OUTPUT)"
else
	python3 ../src/java-tests.py ../templates/java-http/service "$(JAVA_TEST_OUTPUT)"
endif
