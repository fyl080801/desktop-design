PYTHON := python3
SOLIDCRAFT_CLI := /opt/homebrew/bin/solidcraft-cli

.PHONY: all parts assemblies master check check-master export print snapshots textconv-setup clean

all: parts assemblies master check check-master

parts:
	$(PYTHON) scripts/build_parts.py

assemblies:
	$(PYTHON) scripts/build_assemblies.py

master:
	$(PYTHON) scripts/build_master.py

check:
	$(PYTHON) scripts/verify.py

check-master:
	$(PYTHON) scripts/verify_master.py

export:
	$(PYTHON) scripts/export_print.py --step

print:
	$(PYTHON) scripts/export_print.py --stl

snapshots:
	$(PYTHON) scripts/render_snapshots.py

textconv-setup:
	git config diff.solidcraft.textconv "$(SOLIDCRAFT_CLI) textconv"

clean:
	rm -rf build print
