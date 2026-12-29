#!/usr/bin/env bash
# Check the contents of a collection tarball built by `ansible-galaxy collection build`.
#
# Usage: ci/check-collection-package.sh <tarball> [source-dir] [listing-file]
#
# Fails when the tarball holds test, CI or local tool files, or when it lacks a
# file that users need. Every file under playbooks/ in the source tree must
# also be in the tarball. The listing, with any leading "./" removed, is
# written to listing-file (default: a temporary file) and printed.
set -euo pipefail

tarball="${1:?usage: $0 <tarball> [source-dir] [listing-file]}"
src="${2:-.}"
listing="${3:-$(mktemp)}"

tar -tzf "$tarball" | sed -e 's|^\./||' -e '/^$/d' | sort > "$listing"

echo "Contents of $tarball:"
cat "$listing"
echo "Entries: $(wc -l < "$listing" | tr -d ' ')"

status=0

forbidden=(
  '^roles/[^/]+/molecule/'
  '^roles/elastic/test/'
  '^extensions/molecule/'
  '^tests/'
  '^(cli|configurations_exporter)/tests/'
  '^\.github/'
  '^ci/'
  '^\.ansible/'
  '^\.claude/'
  '(^|/)CLAUDE\.md$'
  '\.tar\.gz$'
)

for pattern in "${forbidden[@]}"; do
  if matches=$(grep -E "$pattern" "$listing"); then
    echo "FAIL: $(grep -c . <<< "$matches") entries match forbidden pattern $pattern, first 10:"
    head -n 10 <<< "$matches" | sed 's/^/  /'
    status=1
  fi
done

required=(
  MANIFEST.json
  FILES.json
  README.md
  LICENSE
  meta/runtime.yml
  requirements.yml
  requirements.txt
  roles/cassandra/tasks/main.yml
  roles/dash/defaults/main.yml
  docs/roles/README.md
  examples/cassandra-5.0.yml
)

# Playbooks shipped with the collection, run as axonops.axonops.<name>.
if [ -d "$src/playbooks" ]; then
  while IFS= read -r f; do
    required+=("${f#"$src"/}")
  done < <(find "$src/playbooks" -type f ! -name '.DS_Store' ! -name '*.swp' ! -path '*__pycache__*' | sort)
fi

for path in "${required[@]}"; do
  if ! grep -qxF "$path" "$listing"; then
    echo "FAIL: required path missing: $path"
    status=1
  fi
done

if ! grep -qE '^plugins/.+[^/]$' "$listing"; then
  echo "FAIL: no file under plugins/"
  status=1
fi

if [ "$status" -eq 0 ]; then
  echo "OK: package contents pass all checks"
fi
exit "$status"
