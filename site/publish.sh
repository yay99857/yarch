#!/usr/bin/env bash
# Publish site/ to the gh-pages branch, which GitHub Pages serves.
#
#   site/publish.sh
#
# GitHub Actions is not used: the branch itself is the site, with .nojekyll at
# the root. Commit your changes to site/ before running this.
set -euo pipefail

root=$(git -C "$(dirname "$0")" rev-parse --show-toplevel)
cd "$root"

if [[ -n $(git status --porcelain -- site) ]]; then
    echo "site/ has uncommitted changes: commit them first" >&2
    exit 1
fi

remote=$(git remote get-url origin)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

git archive HEAD:site | tar -x -C "$tmp"
touch "$tmp/.nojekyll"

cd "$tmp"
git init -q
git checkout -q -b gh-pages
git add -A
git -c user.name="$(git -C "$root" config user.name)" \
    -c user.email="$(git -C "$root" config user.email)" \
    commit -q -m "Publish the website"
git push -q -f "$remote" gh-pages

echo "published $(git rev-parse --short HEAD) to gh-pages"
