#!/usr/bin/env bash
# Runs every check of this repository with the pinned compiler, and stops at
# the first failure. CI runs this same script.
set -euo pipefail
cd "$(dirname "$0")/.."

# Run the tests again even when Blood has a cached result for them.
export BLOOD_NO_VERDICT_CACHE=1

step() {
  echo "== $*"
  "$@"
}

step mise exec -- blood --version
step mise exec -- blood check
step mise exec -- blood lint
step mise exec -- blood test
step mise exec -- blood build
step scripts/smoke.sh ./g2ctl
echo "verify: all steps passed"
