.DEFAULT_GOAL := status
export PYTHONPATH := $(CURDIR)/scripts
export LIGHT ?= 0
export CONFIRM
PY := $(if $(wildcard .lab/python/bin/python),.lab/python/bin/python,python3)
TASKS = doctor setup cluster build deploy start stop restart cleanup status urls accounts logs gotest monitor
.PHONY: $(TASKS) seed test test-isolation test-provisioning test-storage test-sync test-monitoring test-healing test-worker-failure test-rolling-update test-autoscaling test-noisy-neighbor benchmark load-light load-medium load-heavy report dependencies test-normal test-import
$(TASKS):
	@$(PY) scripts/lab.py $@
dependencies:
	@python3 -m venv .lab/python
	@.lab/python/bin/python -m pip install -r requirements.txt
	@if [ "$$(uname -s)" = Linux ]; then .lab/python/bin/python -m playwright install chromium; fi
seed:
	@$(PY) scripts/lab.py seed_all
test: gotest
	@$(PY) tests/scenarios/application.py normal provisioning isolation storage imports
	@$(PY) tests/scenarios/browser.py
test-normal:
	@$(PY) tests/scenarios/application.py normal
test-isolation:
	@$(PY) tests/scenarios/application.py isolation
test-provisioning:
	@$(PY) tests/scenarios/application.py provisioning
test-storage:
	@$(PY) tests/scenarios/application.py storage
test-import:
	@$(PY) tests/scenarios/application.py imports
test-sync:
	@$(PY) tests/scenarios/browser.py
test-monitoring:
	@$(PY) tests/scenarios/monitoring.py
test-healing:
	@$(PY) tests/scenarios/faults.py healing
test-worker-failure:
	@$(PY) tests/scenarios/faults.py worker
test-rolling-update:
	@$(PY) tests/scenarios/faults.py rolling
test-autoscaling:
	@$(PY) tests/scenarios/load.py auto
test-noisy-neighbor:
	@$(PY) tests/scenarios/load.py noisy
benchmark:
	@$(PY) tests/scenarios/load.py benchmark
load-light load-medium load-heavy:
	@$(PY) tests/scenarios/load.py $(subst load-,,$@)
report:
	@$(PY) scripts/report.py
.PHONY: verify-evidence
verify-evidence:
	@$(PY) scripts/verify_evidence.py
.PHONY: test-restart
test-restart:
	@$(PY) tests/scenarios/lifecycle.py
.PHONY: export
export: report verify-evidence
	@$(PY) scripts/export.py
.PHONY: test-workspace
test-workspace:
	@$(PY) tests/scenarios/workspace.py
.PHONY: restore-workers
restore-workers:
	@$(PY) scripts/lab.py restore_workers
