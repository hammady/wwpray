#!/usr/bin/env bash
# Run by .github/workflows/post-as-claude.yml with the Claude app's token in GH_TOKEN
set -euo pipefail

# both go into the API path
[[ "$PR_NUMBER" =~ ^[0-9]+$ && "${REPLY_TO:-}" =~ ^[0-9]*$ ]] || {
  echo "The number and reply_to must be numbers" >&2
  exit 1
}

# reply_to is a review comment on a line; without it, comment on the conversation
if [ -n "${REPLY_TO:-}" ]; then
  path="pulls/$PR_NUMBER/comments/$REPLY_TO/replies"
else
  path="issues/$PR_NUMBER/comments"
fi

url=$(printf '%s' "$BODY" |
  gh api "repos/$GITHUB_REPOSITORY/$path" -F body=@- --jq .html_url)
echo "$url" | tee "$RUNNER_TEMP/posted-url"
