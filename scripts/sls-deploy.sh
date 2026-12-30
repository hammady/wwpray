#!/usr/bin/env bash
# Deploys the service in the current folder, and fails unless AWS was updated
# or there was nothing to deploy.
# serverless can stall, and after an hour exit 0, at any point of a deploy: it is
# stopped here instead. A stall after the stack was updated only gets a warning.
# Arguments are passed on to `serverless deploy`, which needs --verbose for the
# stack events to be printed.
set -euo pipefail

log=$(mktemp)
status=0
timeout --kill-after=30s "${SLS_DEPLOY_TIMEOUT:-12m}" serverless deploy "$@" 2>&1 | tee "$log" || status=$?

# 124 is a stall that timeout stopped, 0 one that serverless gave up on by itself
if [ "$status" -eq 0 ] && grep -qE 'Service deployed to stack|No changes to deploy' "$log"; then
  exit 0
fi

if { [ "$status" -eq 0 ] || [ "$status" -eq 124 ]; } &&
  grep -qE '(CREATE|UPDATE)_COMPLETE - AWS::CloudFormation::Stack' "$log"; then
  echo "::warning::the stack was updated, but serverless stalled before finishing"
  exit 0
fi

echo "::error::the deploy did not finish (exit status $status), check what AWS is running"
exit 1
