PYTHON ?= python3

.DEFAULT_GOAL := help

.PHONY: help check repository-check test toolchain toolchain-python smoke smoke-required

help:
	@printf '%s\n' \
		'SiliconPilot-V Phase 0 tasks' \
		'  make check            Repository checks, infrastructure tests, Python tool check' \
		'  make repository-check Validate layout, documents, and Phase 0 boundaries' \
		'  make test             Run infrastructure tests with pytest' \
		'  make toolchain        Report tool availability and versions' \
		'  make toolchain-python Require Python, pytest, and cocotb' \
		'  make smoke            Run EDA probes for whichever tools are installed' \
		'  make smoke-required   Require Verilator, Icarus, Yosys, and SymbiYosys probes'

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
