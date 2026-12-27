#!/usr/bin/env bash
# Runs the tests of the given Python services (all by default) with coverage.
# Reports go to coverage/<service>, outside the service folders so that they are
# never packaged into a Lambda.
set -euo pipefail

root=$(cd "$(dirname "$0")/.." && pwd)
services=("$@")
[ ${#services[@]} -gt 0 ] || services=(scraper notifier subscriber forwarder alerts)

python -m pip install --quiet -r "$root/requirements-dev.txt"

for service in "${services[@]}"; do
  echo "== $service"
  out="$root/coverage/$service"
  mkdir -p "$out"
  (
    cd "$root/$service"
    python -m pip install --quiet -r requirements.txt
    export COVERAGE_FILE="$out/.coverage" COVERAGE_RCFILE="$root/.coveragerc"
    python -m coverage run -m unittest
    python -m coverage report
    python -m coverage json --quiet -o "$out/coverage.json"
    python -m coverage html --quiet -d "$out/html"
  )
done
