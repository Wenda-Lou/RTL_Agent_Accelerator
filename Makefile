PYTHON ?= python3
DEPTH ?= 4
SEED ?= 1103
SCENARIO ?= random-regression

.DEFAULT_GOAL := help

.PHONY: help check repository-check test toolchain toolchain-python smoke smoke-required setup-eda phase1-check phase2-smoke phase2-check phase2-repro formal-fifo-bmc formal-fifo-prove formal-fifo-cover formal-fifo-check formal-top-baseline formal-top-check

help:
	@echo SiliconPilot-V tasks
	@echo   make check            Repository checks, infrastructure tests, Python tool check
	@echo   make repository-check Validate layout, required RTL, docs, and evidence
	@echo   make test             Run infrastructure tests with pytest
	@echo   make toolchain        Report tool availability and versions
	@echo   make toolchain-python Require Python, pytest, and cocotb
	@echo   make smoke            Run EDA probes for whichever tools are installed
	@echo   make smoke-required   Require Verilator, Icarus, Yosys, and SymbiYosys probes
	@echo   make setup-eda        Install the hash-pinned Windows EDA toolchain in .tools
	@echo   make phase1-check     Lint, synthesize-check, simulate, and capture phase 1 waveforms
	@echo   make phase2-smoke     Golden/self-test gate plus a short cocotb random smoke
	@echo   make phase2-check     Full Phase 2 directed, 15,000-transaction random, coverage gate
	@echo   make phase2-repro     One cocotb case: SCENARIO/DEPTH[/SEED]; includes blackbox-only scenarios
	@echo   make formal-fifo-bmc  Bounded model checking of sync_fifo at depths 1, 3, 4
	@echo   make formal-fifo-prove Unbounded k-induction safety proof for sync_fifo at depths 1, 3, 4
	@echo   make formal-fifo-cover Reachability covers and witness traces for sync_fifo
	@echo   make formal-fifo-check Complete Phase 3A.1 FIFO formal task matrix + fail-closed validation
	@echo   make formal-top-baseline Validate Phase 3A.2 baseline, tags and frozen RTL
	@echo   make formal-top-check Complete Phase 3A.2 top-level formal matrix + fail-closed validation

check: repository-check test toolchain-python

repository-check:
	$(PYTHON) scripts/check_repository.py

test:
	$(PYTHON) -m pytest

toolchain:
	$(PYTHON) scripts/check_toolchain.py

toolchain-python:
	$(PYTHON) scripts/check_toolchain.py --require python

smoke:
	$(PYTHON) scripts/run_smoke.py

smoke-required:
	$(PYTHON) scripts/run_smoke.py --require all

setup-eda:
	$(PYTHON) scripts/setup_eda.py

phase1-check:
	$(PYTHON) scripts/run_phase1_tests.py

phase2-smoke:
	$(PYTHON) scripts/run_phase2_tests.py --quick

phase2-check:
	$(PYTHON) scripts/run_phase2_tests.py --full

phase2-repro:
	$(PYTHON) scripts/run_phase2_tests.py --only $(SCENARIO) --depth $(DEPTH) $(if $(filter random-regression random-reset,$(SCENARIO)),--seed $(SEED))

formal-fifo-bmc:
	$(PYTHON) scripts/run_phase3a_fifo_formal.py --mode bmc

formal-fifo-prove:
	$(PYTHON) scripts/run_phase3a_fifo_formal.py --mode prove

formal-fifo-cover:
	$(PYTHON) scripts/run_phase3a_fifo_formal.py --mode cover

formal-fifo-check:
	$(PYTHON) scripts/run_phase3a_fifo_formal.py --mode all

formal-top-baseline:
	$(PYTHON) scripts/run_phase3a_top_formal.py --baseline-check

formal-top-check:
	$(PYTHON) scripts/run_phase3a_top_formal.py --all
