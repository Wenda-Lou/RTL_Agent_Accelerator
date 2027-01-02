#!/bin/sh
# Bootstrap cocotb inside the pinned LibreLane image and run the H-03 GLS
# runner.  The image's Nix Python 3.14 environment intentionally provides no
# pip, so the workflow supplies this small, pinned, offline wheelhouse.
set -eu

if [ "$#" -lt 2 ]; then
    echo "usage: $0 WHEELHOUSE_DIR RUNNER_ARGS..." >&2
    exit 2
fi

WHEELHOUSE=$1
shift
BOOT=/tmp/h03-gls-bootstrap
rm -rf "$BOOT"
mkdir -p "$BOOT"

python3 - "$WHEELHOUSE" "$BOOT" <<'PY'
import sys
import zipfile
from pathlib import Path

wheelhouse = Path(sys.argv[1])
boot = Path(sys.argv[2])
pip_wheels = sorted(wheelhouse.glob("pip-*.whl"))
if len(pip_wheels) != 1:
    raise SystemExit(f"expected exactly one pip wheel, found {pip_wheels}")
target = boot / "pip"
target.mkdir(parents=True, exist_ok=True)
with zipfile.ZipFile(pip_wheels[0]) as archive:
    archive.extractall(target)
print(f"bootstrapped pip from {pip_wheels[0].name}")
PY

OLD_PYTHONPATH=${PYTHONPATH-}
if [ -n "$OLD_PYTHONPATH" ]; then
    export PYTHONPATH="$BOOT/pip:$OLD_PYTHONPATH"
else
    export PYTHONPATH="$BOOT/pip"
fi

python3 -m pip --version
python3 -m pip install \
    --no-index \
    --find-links "$WHEELHOUSE" \
    --target "$BOOT/site" \
    --no-cache-dir \
    --disable-pip-version-check \
    "cocotb==2.1.0"

if [ -n "$OLD_PYTHONPATH" ]; then
    export PYTHONPATH="$BOOT/site:$OLD_PYTHONPATH"
else
    export PYTHONPATH="$BOOT/site"
fi

python3 - <<'PY'
import importlib.metadata
for name in (
    "cocotb",
    "find_libpython",
    "pytest",
    "iniconfig",
    "packaging",
    "pluggy",
    "Pygments",
):
    try:
        print(f"{name} {importlib.metadata.version(name)}")
    except importlib.metadata.PackageNotFoundError:
        print(f"{name} MISSING")
PY

exec python3 scripts/run_phase6c_h03_gls.py "$@"
