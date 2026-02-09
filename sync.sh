#!/usr/bin/env bash
set -euo pipefail

msg="${1:-"Sync updates"}"

cd "$(dirname "$0")"

git status --short

git add .

git commit -m "$msg"

git push

printf "Done: %s\n" "$msg"
