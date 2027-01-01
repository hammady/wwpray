#!/usr/bin/env bash
# Run by .github/workflows/post-as-claude.yml with the Claude app's token in GH_TOKEN
set -euo pipefail

url=$(printf '%s' "$BODY" | gh pr create --repo "$GITHUB_REPOSITORY" \
  --base main --head "$PR_HEAD" --title "$PR_TITLE" --body-file -)
echo "$url" | tee "$RUNNER_TEMP/posted-url"

# whoever sent the event reviews it; the pull request stays open if this fails
gh pr edit "$url" --add-assignee "$GITHUB_ACTOR" --add-reviewer "$GITHUB_ACTOR" ||
  echo "Could not assign $GITHUB_ACTOR" >&2
