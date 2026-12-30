#!/usr/bin/env bash
# Deploys the service in the current folder, and fails unless serverless says it finished.
# serverless can stall and then exit 0 without having deployed anything.
# Arguments are passed on to `serverless deploy`.
set -euo pipefail

log=$(mktemp)
serverless deploy "$@" 2>&1 | tee "$log"

if ! grep -qE 'Service deployed to stack|No changes to deploy' "$log"; then
  echo "::error::serverless exited before finishing the deploy, check what AWS is running"
  exit 1
fi
