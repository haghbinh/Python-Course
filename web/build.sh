#!/usr/bin/env bash
# Build the course website into site/ (the notes themselves are not changed).
set -euo pipefail
cd "$(dirname "$0")/.."
rm -rf docs site
python web/prepare_docs.py
mkdocs build

# Generated folders: keep them out of git.
echo '*' > docs/.gitignore
echo '*' > site/.gitignore
