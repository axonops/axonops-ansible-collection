#!/usr/bin/env bash
# Download everything axon-server.yml needs for an air-gapped install into a
# bundle directory. Run it on a machine with internet access, then move the
# bundle to the Ansible control node inside the air-gapped network.
#
# Every download is verified against the checksum its publisher provides, and
# against the publisher's OpenPGP signature.
set -euo pipefail

# Each setting below can be overridden from the environment, for mirrors and tests.
: "${AXONOPS_YUM:=https://packages.axonops.com/yum}"
: "${AXONOPS_APT:=https://packages.axonops.com/apt}"
: "${AXONOPS_APT_SUITE:=axonops-apt}"
: "${APACHE_DOWNLOADS:=https://downloads.apache.org/cassandra}"
: "${APACHE_ARCHIVE:=https://archive.apache.org/dist/cassandra}"
: "${OPENSEARCH_DOWNLOADS:=https://artifacts.opensearch.org/releases/bundle/opensearch}"
: "${TLSTOOL_URL:=https://repo1.maven.org/maven2/com/floragunn/search-guard-tlstool/1.5/search-guard-tlstool-1.5.tar.gz}"
: "${TLSTOOL_SHA256:=97efc3cbc560a99e59bfdab3d896749a124d1945ce9c92d40bbfdbb10568aa70}"
: "${AZUL_API:=https://api.azul.com/metadata/v1/zulu/packages}"

# Signing keys. A signature only counts if its primary key fingerprint matches
# the pin. Apache Cassandra has no pin: any key in its KEYS file is accepted.
: "${AXONOPS_KEY_FINGERPRINT:=35BAA0B33E9EB396F59CA838C0BA5CE6DC6315A3}"
: "${OPENSEARCH_KEY_URL:=https://artifacts.opensearch.org/publickeys/opensearch-release.pgp}"
: "${OPENSEARCH_KEY_FINGERPRINT:=A8B2D9E04CD51FEF6AA2DB53BA81D99981191457}"
: "${TLSTOOL_KEY_FINGERPRINT:=31DD60A4C9762C29D2C85407750268B651EDB2FE}"
: "${TLSTOOL_KEY_URL:=https://keys.openpgp.org/vks/v1/by-fingerprint/$TLSTOOL_KEY_FINGERPRINT}"
: "${AZUL_KEY_URL:=https://repos.azul.com/azul-repo.key}"
: "${AZUL_KEY_FINGERPRINT:=27BC0C8CB3D81623F59BDADCB1998361219BD9C9}"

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
skip_signatures=false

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
      --skip-signatures         check checksums only, not signatures
                                (for a machine without gpgv or gpg)
  -h, --help                    show this help

Requires: bash, curl, python3, sha256sum/sha512sum or shasum, and gpgv or gpg.
Every file is checked against its publisher's checksum and signature.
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
    --skip-signatures) skip_signatures=true; shift ;;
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

skip_warning() {
  printf 'WARNING: --skip-signatures: only checksums are checked, no signatures. See "Re-check signatures offline" in README.md.\n' >&2
}

# gpgv only checks signatures and reads no GnuPG configuration. gpg is the
# fallback, with its own empty home directory so that settings such as
# use-keyboxd in ~/.gnupg do not apply.
if [ "$skip_signatures" = true ]; then
  verifier=none
  skip_warning
elif command -v gpgv >/dev/null; then
  verifier=gpgv
elif command -v gpg >/dev/null; then
  verifier=gpg
else
  die "gpgv or gpg is required to check signatures. Install GnuPG, or rerun with --skip-signatures to check checksums only"
fi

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
sigdir=$output/signatures
tmp=$(mktemp -d)
cleanup() {
  rm -rf "$tmp"
  if [ "$skip_signatures" = true ]; then skip_warning; fi
}
trap cleanup EXIT
gnupg_home=$tmp/gnupg
mkdir -m 700 "$gnupg_home"
mkdir -p "$tmp/keys" "$sigdir"
# Only a finished run writes SHA256SUMS, so drop the one from an earlier run.
rm -f "$output/SHA256SUMS"
[ "$verifier" = none ] || log "Signatures are checked with $verifier"

# Write the OpenPGP keys in FILE, armored or binary, to the keyring
# $tmp/keys/NAME.gpg. gpgv only reads binary keyrings.
load_keys() {
  python3 -I - "$1" "$tmp/keys/$2.gpg" <<'EOF'
import base64, re, sys
data = open(sys.argv[1], "rb").read()
if data[:1] and data[0] & 0x80:
    keys = data
else:
    keys = b""
    text = data.decode("ascii", "replace").replace("\r\n", "\n")
    for block in re.findall(r"-----BEGIN PGP PUBLIC KEY BLOCK-----\n(.*?)\n-----END PGP PUBLIC KEY BLOCK-----",
                            text, re.S):
        body = re.split(r"\n[ \t]*\n", block, maxsplit=1)[-1]
        keys += base64.b64decode("".join(line.strip() for line in body.splitlines()
                                         if not line.startswith("=")))
if not keys:
    sys.exit("error: no OpenPGP public key in " + sys.argv[1])
open(sys.argv[2], "wb").write(keys)
EOF
}

utc_date() {
  python3 -I -c 'import sys, time; print(time.strftime("%Y-%m-%d", time.gmtime(int(sys.argv[1]))))' "$1"
}

# check_signature LABEL FILE SIG KEYRING PIN [OUT]
# Verify SIG, a detached signature over FILE, or a clearsigned file when FILE
# is empty. The primary key fingerprint of the signer must be PIN, or any key
# in KEYRING when PIN is "any". OUT receives the signed text of a clearsigned
# file. A downloaded FILE that fails the check is removed from the bundle.
check_signature() {
  local label=$1 file=$2 sig=$3 keyring=$4 pin=$5 out=${6:-} rc=0 result signer expiry others
  [ "$verifier" != none ] || return 0
  if [ "$verifier" = gpgv ]; then
    gpgv --homedir "$gnupg_home" --keyring "$keyring" --status-fd 3 ${out:+--output -} \
      "$sig" ${file:+"$file"} 3>"$tmp/status" >"${out:-/dev/null}" 2>"$tmp/gpg.log" || rc=$?
  elif [ -n "$file" ]; then
    gpg --homedir "$gnupg_home" --batch --no-default-keyring --keyring "$keyring" \
      --trust-model always --status-fd 3 --verify "$sig" "$file" \
      3>"$tmp/status" >/dev/null 2>"$tmp/gpg.log" || rc=$?
  else
    gpg --homedir "$gnupg_home" --batch --no-default-keyring --keyring "$keyring" \
      --trust-model always --status-fd 3 --output - --decrypt "$sig" \
      3>"$tmp/status" >"${out:-/dev/null}" 2>"$tmp/gpg.log" || rc=$?
  fi

  # One line per signature: "good FPR EXPIRY", "expired FPR EXPIRY" or "bad".
  # GnuPG accepts a signature from an expired key, even one made after the
  # key expired. Only a signature made before the expiry counts here.
  result=$(awk '
    BEGIN { expiry = 0; expkey = 0 }
    $2 == "NEWSIG" { expiry = 0; expkey = 0 }
    $2 == "KEYEXPIRED" && (expiry == 0 || $3 + 0 < expiry) { expiry = $3 + 0 }
    $2 == "EXPKEYSIG" { expkey = 1 }
    $2 == "BADSIG" || $2 == "ERRSIG" || $2 == "REVKEYSIG" { print "bad" }
    $2 == "VALIDSIG" {
      fpr = NF >= 12 ? $12 : $3
      if (!expkey) expiry = 0
      state = "good"
      if (expiry && $5 + 0 > expiry) state = "expired"
      print state, fpr, expiry
    }' "$tmp/status")
  signer=$(awk -v pin="$pin" '$1 == "good" && (pin == "any" || $2 == pin) { print $2, $3; exit }' <<<"$result")

  if [ "$rc" -eq 0 ] && [ -n "$signer" ] && ! grep -q '^bad' <<<"$result"; then
    log "$label: good signature from ${signer% *}"
    expiry=${signer#* }
    if [ "$expiry" != 0 ]; then
      log "note: this key expired on $(utc_date "$expiry"), after the file was signed"
    fi
    return 0
  fi

  case $file in "$output"/*) rm -f "$file" ;; esac
  if grep -q ' NO_PUBKEY ' "$tmp/status"; then
    die "$label is signed by key $(awk '$2 == "NO_PUBKEY" { print $3; exit }' "$tmp/status"), which is not in the publisher's key file"
  fi
  if [ -z "$result" ] || grep -q '^bad' <<<"$result"; then
    die "bad signature on $label"
  fi
  expiry=$(awk -v pin="$pin" '$1 == "expired" && (pin == "any" || $2 == pin) { print $2, $3; exit }' <<<"$result")
  if [ -n "$expiry" ]; then
    die "$label is signed by ${expiry% *}, but that key expired on $(utc_date "${expiry#* }"), before the file was signed. Check whether the publisher has a new key and set it with the variables at the top of $(basename "$0"), or rerun with --skip-signatures to check checksums only"
  fi
  others=$(awk '{ print $2 }' <<<"$result" | sort -u | tr '\n' ' ')
  die "$label is signed by ${others% }, not by the pinned key $pin"
}

# --- AxonOps RPMs -----------------------------------------------------------
# A partial copy of the yum repository: the full metadata, so dnf can use it as
# a file:// repository, plus only the packages the playbook installs.
# repomd.xml is signed; it holds the checksums of the other metadata files,
# and primary.xml.gz holds the checksum of every RPM.
fetch_yum() {
  local repodata=$output/repo/repodata meta=$tmp/yum f
  log "AxonOps yum metadata"
  mkdir -p "$repodata" "$meta"
  for f in repomd.xml repomd.xml.asc repomd.xml.key; do
    fetch "$AXONOPS_YUM/repodata/$f" "$meta/$f"
  done
  load_keys "$meta/repomd.xml.key" axonops-yum
  check_signature repo/repodata/repomd.xml "$meta/repomd.xml" "$meta/repomd.xml.asc" \
    "$tmp/keys/axonops-yum.gpg" "$AXONOPS_KEY_FINGERPRINT"
  mv "$meta/repomd.xml" "$meta/repomd.xml.asc" "$meta/repomd.xml.key" "$repodata/"

  python3 -I - "$repodata/repomd.xml" > "$tmp/yum-metadata" <<'EOF'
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

# The amd64 and all package indexes in a Release file, with their sha256.
apt_indexes() {
  awk '/^SHA256:/ {s=1; next} /^[^ ]/ {s=0} s && $3 ~ /^main\/binary-(amd64|all)\/Packages$/ {print $1, $3}' "$1"
}

fetch_apt() {
  local dists=$output/apt/dists/$AXONOPS_APT_SUITE meta=$tmp/apt f
  local label=apt/dists/$AXONOPS_APT_SUITE
  log "AxonOps apt metadata"
  mkdir -p "$dists" "$meta"
  fetch "$AXONOPS_APT/repo-signing-key.gpg" "$output/apt/repo-signing-key.gpg"
  for f in InRelease Release Release.gpg; do
    fetch "$AXONOPS_APT/dists/$AXONOPS_APT_SUITE/$f" "$meta/$f"
  done
  load_keys "$output/apt/repo-signing-key.gpg" axonops-apt
  check_signature "$label/Release" "$meta/Release" "$meta/Release.gpg" \
    "$tmp/keys/axonops-apt.gpg" "$AXONOPS_KEY_FINGERPRINT"
  check_signature "$label/InRelease" "" "$meta/InRelease" \
    "$tmp/keys/axonops-apt.gpg" "$AXONOPS_KEY_FINGERPRINT" "$meta/InRelease.txt"

  # The signed Release lists every index with its sha256 checksum. apt on the
  # target reads InRelease first, so both must list the same indexes.
  apt_indexes "$meta/Release" > "$tmp/apt-indexes"
  [ -s "$tmp/apt-indexes" ] || die "no amd64 or all package index in the AxonOps Release file"
  if [ "$verifier" != none ]; then
    apt_indexes "$meta/InRelease.txt" > "$tmp/apt-indexes-inrelease"
    cmp -s "$tmp/apt-indexes-inrelease" "$tmp/apt-indexes" \
      || die "$label/InRelease and $label/Release list different package indexes"
  fi
  mv "$meta/InRelease" "$meta/Release" "$meta/Release.gpg" "$dists/"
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
# package instead. FORMAT is rpm or deb. The Azul package detail holds the
# checksum and the URL of the signature; it is kept next to the signature.
fetch_zulu() {
  local format=$1 pattern zulu_sum zulu_name zulu_url zulu_sig
  python3 -I - "$AZUL_API" "$format" "$tmp/zulu-$format.json" > "$tmp/zulu-$format" <<'EOF'
import json, sys, urllib.request
api, archive, detail_file = sys.argv[1:4]
query = ("?java_version=17&os=linux&arch=x64&archive_type=%s&java_package_type=jre"
         "&javafx_bundled=false&latest=true&release_status=ga&availability_types=CA&page_size=1") % archive
with urllib.request.urlopen(api + "/" + query) as r:
    pkg = json.load(r)[0]
with urllib.request.urlopen(api + "/" + pkg["package_uuid"]) as r:
    raw = r.read()
detail = json.loads(raw)
signatures = detail.get("signatures") or [{}]
if not signatures[0].get("url"):
    sys.exit("error: Azul publishes no signature for " + pkg["name"])
with open(detail_file, "wb") as f:
    f.write(raw)
print(detail["sha256_hash"], pkg["name"], pkg["download_url"], signatures[0]["url"])
EOF
  read -r zulu_sum zulu_name zulu_url zulu_sig < "$tmp/zulu-$format"
  log "$zulu_name"
  if [ "$format" = rpm ]; then
    pattern='zulu17.*-ca-jre17.*-linux.x86_64.rpm'
  else
    pattern='zulu17.*-ca-jre17.*-linux_amd64.deb'
  fi
  # The playbook globs for one Zulu package per format, so drop older ones.
  find "$output" -maxdepth 1 -name "$pattern" ! -name "$zulu_name" -delete
  find "$sigdir" -maxdepth 1 \( -name "$pattern.sig" -o -name "$pattern.json" \) ! -name "$zulu_name.*" -delete
  mv "$tmp/zulu-$format.json" "$sigdir/$zulu_name.json"
  fetch "$zulu_sig" "$sigdir/$zulu_name.sig"
  fetch "$AZUL_KEY_URL" "$sigdir/azul-repo.key"
  fetch_verified "$zulu_url" "$output/$zulu_name" 256 "$zulu_sum"
  load_keys "$sigdir/azul-repo.key" azul
  check_signature "$zulu_name" "$output/$zulu_name" "$sigdir/$zulu_name.sig" \
    "$tmp/keys/azul.gpg" "$AZUL_KEY_FINGERPRINT"
}

if [ "$target_os" != debian ]; then fetch_yum; fi
if [ "$target_os" != el ]; then fetch_apt; fi

# --- Apache Cassandra -------------------------------------------------------
cassandra_tar=apache-cassandra-$cassandra_version-bin.tar.gz
log "$cassandra_tar"
cassandra_base=$APACHE_DOWNLOADS
# downloads.apache.org only keeps current releases; older ones move to the archive.
curl -fsI "$cassandra_base/$cassandra_version/$cassandra_tar" >/dev/null || cassandra_base=$APACHE_ARCHIVE
cassandra_url=$cassandra_base/$cassandra_version/$cassandra_tar
fetch "$cassandra_url.sha256" "$sigdir/$cassandra_tar.sha256"
fetch "$cassandra_url.asc" "$sigdir/$cassandra_tar.asc"
# Any release manager in KEYS may sign a release. KEYS comes from the same
# server as the tarball, so this does not protect against a compromise of
# that server.
fetch "$cassandra_base/KEYS" "$sigdir/apache-cassandra-KEYS"
fetch_verified "$cassandra_url" "$output/$cassandra_tar" 256 \
  "$(awk '{print $1; exit}' "$sigdir/$cassandra_tar.sha256")"
load_keys "$sigdir/apache-cassandra-KEYS" cassandra
check_signature "$cassandra_tar" "$output/$cassandra_tar" "$sigdir/$cassandra_tar.asc" \
  "$tmp/keys/cassandra.gpg" any

# --- OpenSearch -------------------------------------------------------------
# The OpenSearch signing subkey expires on 2027-03-06. After that date, the
# publisher is expected to extend it or publish a new key.
opensearch_tar=opensearch-$opensearch_version-linux-x64.tar.gz
log "$opensearch_tar"
opensearch_url=$OPENSEARCH_DOWNLOADS/$opensearch_version/$opensearch_tar
fetch "$opensearch_url.sha512" "$sigdir/$opensearch_tar.sha512"
fetch "$opensearch_url.sig" "$sigdir/$opensearch_tar.sig"
fetch "$OPENSEARCH_KEY_URL" "$sigdir/opensearch-release.pgp"
fetch_verified "$opensearch_url" "$output/$opensearch_tar" 512 \
  "$(awk '{print $1; exit}' "$sigdir/$opensearch_tar.sha512")"
load_keys "$sigdir/opensearch-release.pgp" opensearch
check_signature "$opensearch_tar" "$output/$opensearch_tar" "$sigdir/$opensearch_tar.sig" \
  "$tmp/keys/opensearch.gpg" "$OPENSEARCH_KEY_FINGERPRINT"

# --- OpenSearch TLS tool ----------------------------------------------------
# Pinned sha256, plus the Maven Central signature by the Search Guard key.
tlstool_tar=search-guard-tlstool-1.5.tar.gz
log "$tlstool_tar"
fetch "$TLSTOOL_URL.asc" "$sigdir/$tlstool_tar.asc"
fetch "$TLSTOOL_KEY_URL" "$sigdir/search-guard-tlstool-key.asc"
fetch_verified "$TLSTOOL_URL" "$output/$tlstool_tar" 256 "$TLSTOOL_SHA256"
load_keys "$sigdir/search-guard-tlstool-key.asc" tlstool
check_signature "$tlstool_tar" "$output/$tlstool_tar" "$sigdir/$tlstool_tar.asc" \
  "$tmp/keys/tlstool.gpg" "$TLSTOOL_KEY_FINGERPRINT"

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
