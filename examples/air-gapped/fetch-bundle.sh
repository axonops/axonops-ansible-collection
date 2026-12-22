#!/usr/bin/env bash
# Download everything axon-server.yml needs for an air-gapped install into a
# bundle directory. Run it on a machine with internet access, then move the
# bundle to the Ansible control node inside the air-gapped network.
#
# Every download is verified against the checksum its publisher provides.
set -euo pipefail

AXONOPS_YUM=https://packages.axonops.com/yum
AXONOPS_APT=https://packages.axonops.com/apt
AXONOPS_APT_SUITE=axonops-apt
APACHE_DOWNLOADS=https://downloads.apache.org/cassandra
APACHE_ARCHIVE=https://archive.apache.org/dist/cassandra
OPENSEARCH_DOWNLOADS=https://artifacts.opensearch.org/releases/bundle/opensearch
TLSTOOL_URL=https://repo1.maven.org/maven2/com/floragunn/search-guard-tlstool/1.5/search-guard-tlstool-1.5.tar.gz
TLSTOOL_SHA256=97efc3cbc560a99e59bfdab3d896749a124d1945ce9c92d40bbfdbb10568aa70
AZUL_API=https://api.azul.com/metadata/v1/zulu/packages

output=./bundle
target_os=el
server_version=2.1.0
agent_version=2.0.36
java_agent=axon-cassandra5.0-agent-jdk17
java_agent_version=1.1.2
dash_version=2.1.0
reporting_version=1.0.6
cqlai_version=0.4.4
cassandra_version=5.0.9
opensearch_version=3.8.0
with_zulu=true

usage() {
  cat <<EOF
Usage: $(basename "$0") [options]

Downloads the AxonOps packages, Cassandra, OpenSearch, the TLS tool and a
Zulu 17 JRE into a bundle directory for axon-server.yml.

Options (defaults match axon-server.yml):
  -o, --output DIR              bundle directory            ($output)
      --os el|debian|all        target OS family: RPMs, debs or both ($target_os)
      --server-version V        axon-server                 ($server_version)
      --agent-version V         axon-agent                  ($agent_version)
      --java-agent NAME         Cassandra Java agent        ($java_agent)
      --java-agent-version V    Java agent version          ($java_agent_version)
      --dash-version V          axon-dash                   ($dash_version)
      --reporting-version V     axon-reporting              ($reporting_version)
      --cqlai-version V         cqlai                       ($cqlai_version)
      --cassandra-version V     Apache Cassandra tarball    ($cassandra_version)
      --opensearch-version V    OpenSearch tarball          ($opensearch_version)
      --no-zulu                 skip the Zulu 17 JRE (only EL10+ and
                                Debian 13+/Ubuntu targets need it)
  -h, --help                    show this help

Requires: bash, curl, python3, and sha256sum/sha512sum or shasum.
With gpg installed, the AxonOps apt repository signature is checked as well.
EOF
}

log() { printf '==> %s\n' "$*"; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

need_arg() {
  if [ $# -lt 2 ] || [ -z "$2" ]; then die "$1 needs a value"; fi
}

while [ $# -gt 0 ]; do
  case $1 in
    -o|--output) need_arg "$@"; output=$2; shift 2 ;;
    --os) need_arg "$@"; target_os=$2; shift 2 ;;
    --server-version) need_arg "$@"; server_version=$2; shift 2 ;;
    --agent-version) need_arg "$@"; agent_version=$2; shift 2 ;;
    --java-agent) need_arg "$@"; java_agent=$2; shift 2 ;;
    --java-agent-version) need_arg "$@"; java_agent_version=$2; shift 2 ;;
    --dash-version) need_arg "$@"; dash_version=$2; shift 2 ;;
    --reporting-version) need_arg "$@"; reporting_version=$2; shift 2 ;;
    --cqlai-version) need_arg "$@"; cqlai_version=$2; shift 2 ;;
    --cassandra-version) need_arg "$@"; cassandra_version=$2; shift 2 ;;
    --opensearch-version) need_arg "$@"; opensearch_version=$2; shift 2 ;;
    --no-zulu) with_zulu=false; shift ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; die "unknown option: $1" ;;
  esac
done

case $target_os in
  el|debian|all) ;;
  *) die "--os must be el, debian or all" ;;
esac

for cmd in curl python3; do
  command -v "$cmd" >/dev/null || die "$cmd is required"
done

# sha256sum/sha512sum on Linux, shasum on macOS.
digest() {
  local bits=$1 file=$2
  if command -v "sha${bits}sum" >/dev/null; then
    "sha${bits}sum" "$file" | awk '{print $1}'
  elif command -v shasum >/dev/null; then
    shasum -a "$bits" "$file" | awk '{print $1}'
  else
    die "no sha${bits}sum or shasum found"
  fi
}

fetch() {
  curl -fsSL --retry 3 -o "$2" "$1"
}

# Download URL to FILE unless FILE already has the expected checksum, then verify it.
fetch_verified() {
  local url=$1 file=$2 bits=$3 expected=$4 actual
  if [ -f "$file" ] && [ "$(digest "$bits" "$file")" = "$expected" ]; then
    return 0
  fi
  mkdir -p "$(dirname "$file")"
  fetch "$url" "$file"
  actual=$(digest "$bits" "$file")
  [ "$actual" = "$expected" ] || die "checksum mismatch for $file: expected $expected, got $actual"
}

mkdir -p "$output"
output=$(cd "$output" && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

# --- AxonOps RPMs -----------------------------------------------------------
# A partial copy of the yum repository: the full metadata, so dnf can use it as
# a file:// repository, plus only the packages the playbook installs.
fetch_yum() {
  log "AxonOps yum metadata"
  mkdir -p "$output/repo/repodata"
  fetch "$AXONOPS_YUM/repodata/repomd.xml" "$output/repo/repodata/repomd.xml"
  python3 -I - "$output/repo/repodata/repomd.xml" > "$tmp/yum-metadata" <<'EOF'
import sys
import xml.etree.ElementTree as ET
ns = {"r": "http://linux.duke.edu/metadata/repo"}
for data in ET.parse(sys.argv[1]).getroot().findall("r:data", ns):
    print(data.find("r:checksum", ns).text, data.find("r:location", ns).get("href"))
EOF
  # repomd.xml lists the other metadata files with their sha256 checksums.
  while read -r sum href; do
    fetch_verified "$AXONOPS_YUM/$href" "$output/repo/$href" 256 "$sum"
  done < "$tmp/yum-metadata"

  local primary
  primary=$(awk '/primary\.xml/ {print $2}' "$tmp/yum-metadata")
  python3 -I - "$output/repo/$primary" > "$tmp/yum-packages" <<EOF
import gzip, sys
import xml.etree.ElementTree as ET
ns = {"c": "http://linux.duke.edu/metadata/common"}
wanted = {
    ("axon-server", "$server_version", "x86_64"),
    ("axon-agent", "$agent_version", "x86_64"),
    ("$java_agent", "$java_agent_version", "noarch"),
    ("axon-dash", "$dash_version", "x86_64"),
    ("axon-reporting", "$reporting_version", "x86_64"),
    ("cqlai", "$cqlai_version", "x86_64"),
}
found = {}
with gzip.open(sys.argv[1]) as f:
    for pkg in ET.parse(f).getroot().findall("c:package", ns):
        key = (pkg.find("c:name", ns).text,
               pkg.find("c:version", ns).get("ver"),
               pkg.find("c:arch", ns).text)
        if key in wanted:
            found[key] = (pkg.find("c:checksum", ns).text,
                          pkg.find("c:location", ns).get("href"))
missing = sorted(wanted - found.keys())
if missing:
    sys.exit("error: not in the AxonOps yum repository: "
             + ", ".join("%s-%s.%s" % m for m in missing))
for key in sorted(found):
    print(*found[key])
EOF
  while read -r sum href; do
    log "$(basename "$href")"
    fetch_verified "$AXONOPS_YUM/$href" "$output/repo/$href" 256 "$sum"
  done < "$tmp/yum-packages"
}

# --- AxonOps debs -----------------------------------------------------------
# A partial copy of the apt repository: the signed release files and the amd64
# and all package indexes, so apt trusts it with the AxonOps key, plus only the
# packages the playbook installs.
fetch_apt() {
  local dists=$output/apt/dists/$AXONOPS_APT_SUITE
  log "AxonOps apt metadata"
  mkdir -p "$dists"
  fetch "$AXONOPS_APT/repo-signing-key.gpg" "$output/apt/repo-signing-key.gpg"
  for f in InRelease Release Release.gpg; do
    fetch "$AXONOPS_APT/dists/$AXONOPS_APT_SUITE/$f" "$dists/$f"
  done

  if command -v gpg >/dev/null; then
    gpg --batch --yes --dearmor -o "$tmp/axonops.gpg" "$output/apt/repo-signing-key.gpg"
    gpg --batch --no-default-keyring --keyring "$tmp/axonops.gpg" --verify "$dists/InRelease" 2>/dev/null \
      || die "InRelease is not signed by the AxonOps repository key"
    log "InRelease signature verified"
  else
    log "gpg not found: skipping the InRelease signature check (apt checks it on the target)"
  fi

  # Release lists every index with its sha256 checksum.
  awk '/^SHA256:/ {s=1; next} /^[^ ]/ {s=0} s && $3 ~ /^main\/binary-(amd64|all)\/Packages$/ {print $1, $3}' \
    "$dists/Release" > "$tmp/apt-indexes"
  [ -s "$tmp/apt-indexes" ] || die "no amd64 or all package index in the AxonOps Release file"
  while read -r sum path; do
    fetch_verified "$AXONOPS_APT/dists/$AXONOPS_APT_SUITE/$path" "$dists/$path" 256 "$sum"
  done < "$tmp/apt-indexes"

  python3 -I - "$dists/main/binary-amd64/Packages" "$dists/main/binary-all/Packages" > "$tmp/apt-packages" <<EOF
import sys
wanted = {
    ("axon-server", "$server_version"),
    ("axon-agent", "$agent_version"),
    ("$java_agent", "$java_agent_version"),
    ("axon-dash", "$dash_version"),
    ("axon-reporting", "$reporting_version"),
    ("cqlai", "$cqlai_version"),
}
found = {}
for index in sys.argv[1:]:
    for stanza in open(index, encoding="utf-8").read().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in stanza.splitlines()
                      if ": " in line and not line.startswith(" "))
        key = (fields.get("Package"), fields.get("Version"))
        if key in wanted and fields.get("Architecture") in ("amd64", "all"):
            found[key] = (fields["SHA256"], fields["Filename"])
missing = sorted(wanted - found.keys())
if missing:
    sys.exit("error: not in the AxonOps apt repository: "
             + ", ".join("%s=%s" % m for m in missing))
for key in sorted(found):
    print(*found[key])
EOF
  while read -r sum path; do
    log "$(basename "$path")"
    fetch_verified "$AXONOPS_APT/$path" "$output/apt/$path" 256 "$sum"
  done < "$tmp/apt-packages"
}

# Zulu 17 JRE: the java role always installs Zulu from Azul's online
# repositories on EL10+ and Debian 13+/Ubuntu, so the playbook installs this
# package instead. FORMAT is rpm or deb.
fetch_zulu() {
  local format=$1 pattern zulu_sum zulu_name zulu_url
  python3 -I - "$AZUL_API" "$format" > "$tmp/zulu-$format" <<'EOF'
import json, sys, urllib.request
api, archive = sys.argv[1], sys.argv[2]
query = ("?java_version=17&os=linux&arch=x64&archive_type=%s&java_package_type=jre"
         "&javafx_bundled=false&latest=true&release_status=ga&availability_types=CA&page_size=1") % archive
with urllib.request.urlopen(api + "/" + query) as r:
    pkg = json.load(r)[0]
with urllib.request.urlopen(api + "/" + pkg["package_uuid"]) as r:
    detail = json.load(r)
print(detail["sha256_hash"], pkg["name"], pkg["download_url"])
EOF
  read -r zulu_sum zulu_name zulu_url < "$tmp/zulu-$format"
  log "$zulu_name"
  if [ "$format" = rpm ]; then
    pattern='zulu17.*-ca-jre17.*-linux.x86_64.rpm'
  else
    pattern='zulu17.*-ca-jre17.*-linux_amd64.deb'
  fi
  # The playbook globs for one Zulu package per format, so drop older ones.
  find "$output" -maxdepth 1 -name "$pattern" ! -name "$zulu_name" -delete
  fetch_verified "$zulu_url" "$output/$zulu_name" 256 "$zulu_sum"
}

if [ "$target_os" != debian ]; then fetch_yum; fi
if [ "$target_os" != el ]; then fetch_apt; fi

# --- Apache Cassandra -------------------------------------------------------
cassandra_tar=apache-cassandra-$cassandra_version-bin.tar.gz
log "$cassandra_tar"
cassandra_base=$APACHE_DOWNLOADS
# downloads.apache.org only keeps current releases; older ones move to the archive.
curl -fsI "$cassandra_base/$cassandra_version/$cassandra_tar" >/dev/null || cassandra_base=$APACHE_ARCHIVE
# The .sha512 files go into the bundle: the roles check the tarballs against them.
fetch "$cassandra_base/$cassandra_version/$cassandra_tar.sha512" "$output/$cassandra_tar.sha512"
fetch_verified "$cassandra_base/$cassandra_version/$cassandra_tar" "$output/$cassandra_tar" 512 \
  "$(awk '{print $1; exit}' "$output/$cassandra_tar.sha512")"

# --- OpenSearch -------------------------------------------------------------
opensearch_tar=opensearch-$opensearch_version-linux-x64.tar.gz
log "$opensearch_tar"
fetch "$OPENSEARCH_DOWNLOADS/$opensearch_version/$opensearch_tar.sha512" "$output/$opensearch_tar.sha512"
fetch_verified "$OPENSEARCH_DOWNLOADS/$opensearch_version/$opensearch_tar" "$output/$opensearch_tar" 512 \
  "$(awk '{print $1; exit}' "$output/$opensearch_tar.sha512")"

# --- OpenSearch TLS tool ----------------------------------------------------
log "search-guard-tlstool-1.5.tar.gz"
fetch_verified "$TLSTOOL_URL" "$output/search-guard-tlstool-1.5.tar.gz" 256 "$TLSTOOL_SHA256"

# --- Zulu 17 JRE ------------------------------------------------------------
if [ "$with_zulu" = true ]; then
  if [ "$target_os" != debian ]; then fetch_zulu rpm; fi
  if [ "$target_os" != el ]; then fetch_zulu deb; fi
fi

# --- Manifest ---------------------------------------------------------------
# Check the copy on the other side with: sha256sum -c SHA256SUMS
log "SHA256SUMS"
(
  cd "$output"
  find . -type f ! -name SHA256SUMS | LC_ALL=C sort | while read -r f; do
    printf '%s  %s\n' "$(digest 256 "$f")" "${f#./}"
  done > "$tmp/SHA256SUMS"
  mv "$tmp/SHA256SUMS" SHA256SUMS
)

log "Bundle ready: $output ($(du -sh "$output" | awk '{print $1}'))"
