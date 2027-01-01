#!/usr/bin/env bash
# Download everything axon-server.yml needs for an air-gapped install into a
# bundle directory. Run it on a machine with internet access, then move the
# bundle to the Ansible control node inside the air-gapped network.
#
# Every download is verified against the checksum its publisher provides, and
# against the publisher's OpenPGP signature. A file only enters the bundle
# after its checks pass.
set -euo pipefail

script_dir=$(cd "$(dirname "$0")" && pwd)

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
# the pin, and a key file may only hold the pinned key. Apache Cassandra has
# no pin: any key in its KEYS file is accepted.
default_pins="AXONOPS_KEY_FINGERPRINT=35BAA0B33E9EB396F59CA838C0BA5CE6DC6315A3
OPENSEARCH_KEY_FINGERPRINT=A8B2D9E04CD51FEF6AA2DB53BA81D99981191457
TLSTOOL_KEY_FINGERPRINT=31DD60A4C9762C29D2C85407750268B651EDB2FE
AZUL_KEY_FINGERPRINT=27BC0C8CB3D81623F59BDADCB1998361219BD9C9"
: "${OPENSEARCH_KEY_URL:=https://artifacts.opensearch.org/publickeys/opensearch-release.pgp}"
# The Search Guard key ships with this script: keys.openpgp.org rate-limits
# shared addresses such as CI runners. Set TLSTOOL_KEY_URL to download it.
: "${TLSTOOL_KEY_FILE:=$script_dir/keys/search-guard-31DD60A4C9762C29D2C85407750268B651EDB2FE.asc}"
: "${TLSTOOL_KEY_URL:=}"
: "${AZUL_KEY_URL:=https://repos.azul.com/azul-repo.key}"

# For the test suite only, which serves plain http on 127.0.0.1.
: "${FETCH_BUNDLE_ALLOW_HTTP_FOR_TESTS:=}"

output=./bundle
target_os=el
server_version=2.1.0
agent_version=2.0.36
java_agent=axon-cassandra5.0-agent-jdk17
java_agent_version=1.1.3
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

value=
for entry in $default_pins; do
  name=${entry%%=*}
  default=${entry#*=}
  eval "value=\${$name:-$default}"
  [[ $value =~ ^[0-9A-F]{40}$ ]] \
    || die "$name must be a key fingerprint of 40 upper-case hex digits, got: $value"
  [ "$value" = "$default" ] || log "note: $name is set from the environment to $value"
  eval "$name=\$value"
done

if [ "$FETCH_BUNDLE_ALLOW_HTTP_FOR_TESTS" = 1 ]; then
  curl_proto="=https,http"
  log "test mode: plain http is allowed"
else
  curl_proto="=https"
fi

skip_warning() {
  printf 'WARNING: --skip-signatures: only checksums are checked, no signatures or keys. See "Re-check Signatures Offline" in README.md.\n' >&2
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

# https only, also after redirects. curl retries timeouts, 429 and 5xx.
fetch() {
  curl -fsSL --retry 3 --proto "$curl_proto" --proto-redir "$curl_proto" -o "$2" "$1" \
    || die "download failed: $1"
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
mkdir -p "$tmp/keys" "$tmp/stage"
: > "$tmp/verified"
staged=
# Only a finished run writes SHA256SUMS, so drop the one from an earlier run.
rm -f "$output/SHA256SUMS"
[ "$verifier" = none ] || log "Signatures are checked with $verifier"

# fetch_checked URL PATH BITS SUM
# Set $staged to a file with the expected checksum for PATH in the bundle:
# the bundle's own copy if it already matches, or else a new download into
# $tmp. Nothing enters the bundle here.
fetch_checked() {
  local url=$1 rel=$2 bits=$3 expected=$4 actual
  if [ -f "$output/$rel" ] && [ "$(digest "$bits" "$output/$rel")" = "$expected" ]; then
    staged=$output/$rel
    return 0
  fi
  staged=$tmp/stage/$rel
  mkdir -p "$(dirname "$staged")"
  fetch "$url" "$staged"
  actual=$(digest "$bits" "$staged")
  [ "$actual" = "$expected" ] || die "checksum mismatch for $rel: expected $expected, got $actual"
}

# keep FILE PATH
# Move a checked FILE into the bundle as PATH, unless it is already there,
# and list PATH in SHA256SUMS.
keep() {
  local src=$1 rel=$2
  if [ "$src" != "$output/$rel" ]; then
    mkdir -p "$(dirname "$output/$rel")"
    mv -f "$src" "$output/$rel"
  fi
  printf '%s\n' "$rel" >> "$tmp/verified"
}

# load_keys LABEL FILE NAME PIN
# Write the OpenPGP keys in FILE, armored or binary, to the keyring
# $tmp/keys/NAME.gpg, which gpgv can read. NAME.gpg.info gets one line per
# key: "pub|sub FINGERPRINT EXPIRY", EXPIRY in seconds since 1970 or 0.
# Unless PIN is "any", FILE must hold the pinned primary key and no other.
# This needs no GnuPG, so a machine with only gpgv works too.
load_keys() {
  local label=$1 file=$2 ring=$tmp/keys/$3.gpg pin=$4 others
  [ "$verifier" != none ] || return 0
  python3 -I - "$file" "$ring" "$label" <<'EOF'
import base64, hashlib, re, struct, sys

src, ring, label = sys.argv[1:4]


def fail(message):
    sys.exit("error: %s: %s" % (label, message))


data = open(src, "rb").read()
if data[:1] and data[0] & 0x80:
    keys = data
else:
    keys = b""
    text = data.decode("ascii", "replace").replace("\r\n", "\n")
    for block in re.findall(r"-----BEGIN PGP PUBLIC KEY BLOCK-----\n(.*?)\n-----END PGP PUBLIC KEY BLOCK-----",
                            text, re.S):
        body = re.split(r"\n[ \t]*\n", block, maxsplit=1)[-1]
        try:
            keys += base64.b64decode("".join(line.strip() for line in body.splitlines()
                                             if not line.startswith("=")), validate=True)
        except ValueError:
            fail("broken armor")
if not keys:
    fail("no OpenPGP public key")


def packets(buf):
    i = 0
    while i < len(buf):
        first = buf[i]
        i += 1
        if not first & 0x80:
            fail("not an OpenPGP key file")
        if first & 0x40:
            tag, octet = first & 0x3F, buf[i]
            i += 1
            if octet < 192:
                size = octet
            elif octet < 224:
                size, i = ((octet - 192) << 8) + buf[i] + 192, i + 1
            elif octet == 255:
                size, i = struct.unpack(">I", buf[i:i + 4])[0], i + 4
            else:
                fail("unexpected partial packet")
        else:
            tag, kind = (first >> 2) & 0x0F, first & 3
            if kind == 3:
                size = len(buf) - i
            else:
                width = (1, 2, 4)[kind]
                size, i = int.from_bytes(buf[i:i + width], "big"), i + width
        yield tag, buf[i:i + size]
        i += size


def subpackets(area):
    j = 0
    while j < len(area):
        octet = area[j]
        j += 1
        if octet < 192:
            size = octet
        elif octet < 255:
            size, j = ((octet - 192) << 8) + area[j] + 192, j + 1
        else:
            size, j = struct.unpack(">I", area[j:j + 4])[0], j + 4
        yield area[j] & 0x7F, area[j + 1:j + size]
        j += size


# The expiry of a key comes from its newest self-signature: a user ID or
# direct-key signature for a primary key, a binding signature for a subkey.
found, primary = [], None
for tag, body in packets(keys):
    if tag in (6, 14):
        if tag == 14 and primary is None:
            fail("subkey without a primary key")
        if body[0] == 4:
            fpr = hashlib.sha1(b"\x99" + struct.pack(">H", len(body)) + body).hexdigest().upper()
        else:
            fpr = "unsupported-v%d-key" % body[0]
        key = {"fpr": fpr, "created": struct.unpack(">I", body[1:5])[0], "valid": 0,
               "signed": -1, "sub": tag == 14}
        primary = key if tag == 6 else primary
        key["primary"] = primary
        found.append(key)
    elif tag == 2 and found and body[:1] == b"\x04":
        key = found[-1]
        if body[1] not in ((0x18,) if key["sub"] else (0x10, 0x11, 0x12, 0x13, 0x1F)):
            continue
        end = 6 + struct.unpack(">H", body[4:6])[0]
        hashed = list(subpackets(body[6:end]))
        unhashed = list(subpackets(body[end + 2:end + 2 + struct.unpack(">H", body[end:end + 2])[0]]))
        created = expires = issuer = None
        for kind, value in hashed:
            if kind == 2:
                created = struct.unpack(">I", value)[0]
            elif kind == 9:
                expires = struct.unpack(">I", value)[0]
        for kind, value in hashed + unhashed:
            if kind == 33:
                issuer = value[1:].hex().upper()
            elif kind == 16 and issuer is None:
                issuer = value.hex().upper()
        if issuer and not primary["fpr"].endswith(issuer):
            continue
        if created is not None and created > key["signed"]:
            key["signed"], key["valid"] = created, expires or 0


def expiry(key):
    return key["created"] + key["valid"] if key["valid"] else 0


with open(ring + ".info", "w") as info:
    for key in found:
        ends = [t for t in (expiry(key), expiry(key["primary"])) if t]
        info.write("%s %s %d\n" % ("sub" if key["sub"] else "pub", key["fpr"], min(ends) if ends else 0))
with open(ring, "wb") as out:
    out.write(keys)
EOF
  [ "$pin" != any ] || return 0
  others=$(awk -v pin="$pin" '$1 == "pub" && $2 != pin { print $2 }' "$ring.info" | tr '\n' ' ')
  [ -z "$others" ] || die "$label holds keys other than the pinned key $pin: ${others% }"
  grep -q "^pub $pin " "$ring.info" || die "$label does not hold the pinned key $pin"
}

utc_date() {
  python3 -I -c 'import sys, time; print(time.strftime("%Y-%m-%d", time.gmtime(int(sys.argv[1]))))' "$1"
}

# check_signature LABEL FILE SIG KEYRING PIN [OUT]
# Verify SIG, a detached signature over FILE, or a clearsigned file when FILE
# is empty. The primary key fingerprint of the signer must be PIN, or any key
# in KEYRING when PIN is "any". OUT receives the signed text of a clearsigned
# file. A FILE in the bundle that fails the check is removed.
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
  # EXPIRY is that of the key that made the signature, from the keyring.
  # GnuPG accepts a signature from an expired key, even one made after the
  # key expired, so only a signature made before the expiry counts here.
  result=$(awk -v info="$keyring.info" '
    BEGIN { while ((getline line < info) > 0) { split(line, f, " "); expiry[f[2]] = f[3] + 0 } }
    $2 == "BADSIG" || $2 == "ERRSIG" || $2 == "REVKEYSIG" { print "bad" }
    $2 == "VALIDSIG" {
      primary = NF >= 12 ? $12 : $3
      e = ($3 in expiry) ? expiry[$3] : 0
      state = "good"
      if (e && $5 + 0 > e) state = "expired"
      print state, primary, e
    }' "$tmp/status")
  signer=$(awk -v pin="$pin" '$1 == "good" && (pin == "any" || $2 == pin) { print $2, $3; exit }' <<<"$result")

  if [ "$rc" -eq 0 ] && [ -n "$signer" ] && ! grep -q '^bad' <<<"$result"; then
    log "$label: good signature from ${signer% *}"
    expiry=${signer#* }
    if [ "$expiry" != 0 ] && [ "$expiry" -lt "$(date +%s)" ]; then
      log "note: the signing key expired on $(utc_date "$expiry"), after the file was signed"
    fi
    return 0
  fi

  case $file in "$output"/*) rm -f "$file" ;; esac
  # Show what GnuPG said, without user IDs.
  if [ -s "$tmp/gpg.log" ]; then
    sed -e 's/"[^"]*"/"<user ID>"/g' -e 's/^/  /' "$tmp/gpg.log" >&2
  fi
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
  if [ -n "$signer" ]; then
    die "$label: $verifier exited with status $rc after a good signature from ${signer% *}"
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
  local meta=$tmp/yum f sum href primary
  log "AxonOps yum metadata"
  mkdir -p "$meta"
  for f in repomd.xml repomd.xml.asc repomd.xml.key; do
    fetch "$AXONOPS_YUM/repodata/$f" "$meta/$f"
  done
  load_keys repo/repodata/repomd.xml.key "$meta/repomd.xml.key" axonops-yum "$AXONOPS_KEY_FINGERPRINT"
  check_signature repo/repodata/repomd.xml "$meta/repomd.xml" "$meta/repomd.xml.asc" \
    "$tmp/keys/axonops-yum.gpg" "$AXONOPS_KEY_FINGERPRINT"

  python3 -I - "$meta/repomd.xml" > "$tmp/yum-metadata" <<'EOF'
import sys
import xml.etree.ElementTree as ET
ns = {"r": "http://linux.duke.edu/metadata/repo"}
for data in ET.parse(sys.argv[1]).getroot().findall("r:data", ns):
    href = data.find("r:location", ns).get("href")
    if href.startswith("/") or ".." in href.split("/"):
        sys.exit("error: unexpected path in repomd.xml: %r" % href)
    print(data.find("r:checksum", ns).text, href)
EOF
  # repomd.xml lists the other metadata files with their sha256 checksums.
  while read -r sum href; do
    fetch_checked "$AXONOPS_YUM/$href" "repo/$href" 256 "$sum"
    keep "$staged" "repo/$href"
  done < "$tmp/yum-metadata"
  for f in repomd.xml repomd.xml.asc repomd.xml.key; do
    keep "$meta/$f" "repo/repodata/$f"
  done

  primary=$(awk '/primary\.xml/ {print $2}' "$tmp/yum-metadata")
  python3 -I - "$output/repo/$primary" \
    axon-server "$server_version" x86_64 \
    axon-agent "$agent_version" x86_64 \
    "$java_agent" "$java_agent_version" noarch \
    axon-dash "$dash_version" x86_64 \
    axon-reporting "$reporting_version" x86_64 \
    cqlai "$cqlai_version" x86_64 > "$tmp/yum-packages" <<'EOF'
import gzip, sys
import xml.etree.ElementTree as ET
ns = {"c": "http://linux.duke.edu/metadata/common"}
args = sys.argv[2:]
wanted = set(zip(args[0::3], args[1::3], args[2::3]))
found = {}
with gzip.open(sys.argv[1]) as f:
    for pkg in ET.parse(f).getroot().findall("c:package", ns):
        key = (pkg.find("c:name", ns).text,
               pkg.find("c:version", ns).get("ver"),
               pkg.find("c:arch", ns).text)
        if key in wanted:
            href = pkg.find("c:location", ns).get("href")
            if href.startswith("/") or ".." in href.split("/"):
                sys.exit("error: unexpected path in the AxonOps yum repository: %r" % href)
            found[key] = (pkg.find("c:checksum", ns).text, href)
missing = sorted(wanted - found.keys())
if missing:
    sys.exit("error: not in the AxonOps yum repository: "
             + ", ".join("%s-%s.%s" % m for m in missing))
for key in sorted(found):
    print(*found[key])
EOF
  while read -r sum href; do
    log "$(basename "$href")"
    fetch_checked "$AXONOPS_YUM/$href" "repo/$href" 256 "$sum"
    keep "$staged" "repo/$href"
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
  local meta=$tmp/apt label=apt/dists/$AXONOPS_APT_SUITE f sum path
  log "AxonOps apt metadata"
  mkdir -p "$meta"
  fetch "$AXONOPS_APT/repo-signing-key.gpg" "$meta/repo-signing-key.gpg"
  for f in InRelease Release Release.gpg; do
    fetch "$AXONOPS_APT/dists/$AXONOPS_APT_SUITE/$f" "$meta/$f"
  done
  # The playbook installs this key on every target, so it must hold only
  # the pinned key.
  load_keys apt/repo-signing-key.gpg "$meta/repo-signing-key.gpg" axonops-apt "$AXONOPS_KEY_FINGERPRINT"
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
  : > "$tmp/apt-index-files"
  while read -r sum path; do
    fetch_checked "$AXONOPS_APT/dists/$AXONOPS_APT_SUITE/$path" "$label/$path" 256 "$sum"
    keep "$staged" "$label/$path"
    printf '%s\n' "$output/$label/$path" >> "$tmp/apt-index-files"
  done < "$tmp/apt-indexes"
  keep "$meta/repo-signing-key.gpg" apt/repo-signing-key.gpg
  for f in InRelease Release Release.gpg; do
    keep "$meta/$f" "$label/$f"
  done

  python3 -I - "$tmp/apt-index-files" \
    axon-server "$server_version" \
    axon-agent "$agent_version" \
    "$java_agent" "$java_agent_version" \
    axon-dash "$dash_version" \
    axon-reporting "$reporting_version" \
    cqlai "$cqlai_version" > "$tmp/apt-packages" <<'EOF'
import sys
args = sys.argv[2:]
wanted = set(zip(args[0::2], args[1::2]))
found = {}
for index in open(sys.argv[1], encoding="utf-8").read().splitlines():
    for stanza in open(index, encoding="utf-8").read().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in stanza.splitlines()
                      if ": " in line and not line.startswith(" "))
        key = (fields.get("Package"), fields.get("Version"))
        if key in wanted and fields.get("Architecture") in ("amd64", "all"):
            path = fields["Filename"]
            if path.startswith("/") or ".." in path.split("/"):
                sys.exit("error: unexpected path in the AxonOps apt repository: %r" % path)
            found[key] = (fields["SHA256"], path)
missing = sorted(wanted - found.keys())
if missing:
    sys.exit("error: not in the AxonOps apt repository: "
             + ", ".join("%s=%s" % m for m in missing))
for key in sorted(found):
    print(*found[key])
EOF
  while read -r sum path; do
    log "$(basename "$path")"
    fetch_checked "$AXONOPS_APT/$path" "apt/$path" 256 "$sum"
    keep "$staged" "apt/$path"
  done < "$tmp/apt-packages"
}

# Zulu 17 JRE: the java role always installs Zulu from Azul's online
# repositories on EL10+ and Debian 13+/Ubuntu, so the playbook installs this
# package instead. FORMAT is rpm or deb. The Azul package metadata holds the
# checksum and the URL of the signature, and is kept next to the signature.
# It is not signed, so every value from it is checked before use.
fetch_zulu() {
  local format=$1 meta=$tmp/zulu-$1 pattern uuid zulu_sum zulu_name zulu_url zulu_sig
  mkdir -p "$meta"
  fetch "$AZUL_API/?java_version=17&os=linux&arch=x64&archive_type=$format&java_package_type=jre&javafx_bundled=false&latest=true&release_status=ga&availability_types=CA&page_size=1" \
    "$meta/list.json"
  uuid=$(python3 -I - "$meta/list.json" <<'EOF'
import json, re, sys
uuid = json.load(open(sys.argv[1]))[0]["package_uuid"]
if not re.fullmatch(r"[A-Za-z0-9-]+", uuid):
    sys.exit("error: unexpected package_uuid in the Azul metadata: %r" % uuid)
print(uuid)
EOF
)
  fetch "$AZUL_API/$uuid" "$meta/detail.json"
  python3 -I - "$meta/list.json" "$meta/detail.json" "$format" "$FETCH_BUNDLE_ALLOW_HTTP_FOR_TESTS" \
    > "$meta/fields" <<'EOF'
import json, re, sys
listing, detail_file, fmt, test_http = sys.argv[1:5]
pkg = json.load(open(listing))[0]
detail = json.load(open(detail_file))
name = pkg.get("name") or ""
if not re.fullmatch(r"zulu17[A-Za-z0-9._-]+\.(rpm|deb)", name) or not name.endswith("." + fmt):
    sys.exit("error: unexpected package name in the Azul metadata: %r" % name)
allowed = ("https://", "http://127.0.0.1:") if test_http == "1" else ("https://",)
urls = [("download_url", pkg.get("download_url") or ""),
        ("signatures[0].url", ((detail.get("signatures") or [{}])[0] or {}).get("url") or "")]
for field, url in urls:
    if not url.startswith(allowed) or any(c.isspace() for c in url):
        sys.exit("error: %s in the Azul metadata for %s must be an https:// URL, got %r" % (field, name, url))
sha = detail.get("sha256_hash") or ""
if not re.fullmatch(r"[0-9a-f]{64}", sha):
    sys.exit("error: unexpected sha256_hash in the Azul metadata for %s: %r" % (name, sha))
print(sha, name, urls[0][1], urls[1][1])
EOF
  read -r zulu_sum zulu_name zulu_url zulu_sig < "$meta/fields"
  log "$zulu_name"
  fetch "$zulu_sig" "$meta/sig"
  fetch "$AZUL_KEY_URL" "$meta/azul-repo.key"
  fetch_checked "$zulu_url" "$zulu_name" 256 "$zulu_sum"
  load_keys signatures/azul-repo.key "$meta/azul-repo.key" azul "$AZUL_KEY_FINGERPRINT"
  check_signature "$zulu_name" "$staged" "$meta/sig" "$tmp/keys/azul.gpg" "$AZUL_KEY_FINGERPRINT"

  if [ "$format" = rpm ]; then
    pattern='zulu17.*-ca-jre17.*-linux.x86_64.rpm'
  else
    pattern='zulu17.*-ca-jre17.*-linux_amd64.deb'
  fi
  # The playbook globs for one Zulu package per format, so drop older ones.
  find "$output" -maxdepth 1 -name "$pattern" ! -name "$zulu_name" -delete
  if [ -d "$sigdir" ]; then
    find "$sigdir" -maxdepth 1 \( -name "$pattern.sig" -o -name "$pattern.json" \) ! -name "$zulu_name.*" -delete
  fi
  keep "$staged" "$zulu_name"
  keep "$meta/sig" "signatures/$zulu_name.sig"
  keep "$meta/detail.json" "signatures/$zulu_name.json"
  keep "$meta/azul-repo.key" signatures/azul-repo.key
}

if [ "$target_os" != debian ]; then fetch_yum; fi
if [ "$target_os" != el ]; then fetch_apt; fi

# --- Apache Cassandra -------------------------------------------------------
cassandra_tar=apache-cassandra-$cassandra_version-bin.tar.gz
log "$cassandra_tar"
meta=$tmp/cassandra
mkdir -p "$meta"
cassandra_base=$APACHE_DOWNLOADS
# downloads.apache.org only keeps current releases; older ones move to the archive.
curl -fsI --proto "$curl_proto" --proto-redir "$curl_proto" \
  "$cassandra_base/$cassandra_version/$cassandra_tar" >/dev/null || cassandra_base=$APACHE_ARCHIVE
cassandra_url=$cassandra_base/$cassandra_version/$cassandra_tar
fetch "$cassandra_url.sha512" "$meta/sha512"
fetch "$cassandra_url.asc" "$meta/asc"
# Any release manager in KEYS may sign a release, so KEYS has no pin and may
# hold many keys. KEYS comes from the same server as the tarball, so this does
# not protect against a compromise of that server.
fetch "$cassandra_base/KEYS" "$meta/KEYS"
fetch_checked "$cassandra_url" "$cassandra_tar" 512 "$(awk '{print $1; exit}' "$meta/sha512")"
load_keys signatures/apache-cassandra-KEYS "$meta/KEYS" cassandra any
check_signature "$cassandra_tar" "$staged" "$meta/asc" "$tmp/keys/cassandra.gpg" any
keep "$staged" "$cassandra_tar"
# The roles read the .sha512 files from next to the tarballs.
keep "$meta/sha512" "$cassandra_tar.sha512"
keep "$meta/asc" "signatures/$cassandra_tar.asc"
keep "$meta/KEYS" signatures/apache-cassandra-KEYS

# --- OpenSearch -------------------------------------------------------------
# The OpenSearch signing subkey expires on 2027-03-06. After that date, the
# publisher is expected to extend it or publish a new key.
opensearch_tar=opensearch-$opensearch_version-linux-x64.tar.gz
log "$opensearch_tar"
meta=$tmp/opensearch
mkdir -p "$meta"
opensearch_url=$OPENSEARCH_DOWNLOADS/$opensearch_version/$opensearch_tar
fetch "$opensearch_url.sha512" "$meta/sha512"
fetch "$opensearch_url.sig" "$meta/sig"
fetch "$OPENSEARCH_KEY_URL" "$meta/opensearch-release.pgp"
fetch_checked "$opensearch_url" "$opensearch_tar" 512 "$(awk '{print $1; exit}' "$meta/sha512")"
load_keys signatures/opensearch-release.pgp "$meta/opensearch-release.pgp" opensearch "$OPENSEARCH_KEY_FINGERPRINT"
check_signature "$opensearch_tar" "$staged" "$meta/sig" "$tmp/keys/opensearch.gpg" "$OPENSEARCH_KEY_FINGERPRINT"
keep "$staged" "$opensearch_tar"
keep "$meta/sha512" "$opensearch_tar.sha512"
keep "$meta/sig" "signatures/$opensearch_tar.sig"
keep "$meta/opensearch-release.pgp" signatures/opensearch-release.pgp

# --- OpenSearch TLS tool ----------------------------------------------------
# Pinned sha256, plus the Maven Central signature by the Search Guard key.
tlstool_tar=search-guard-tlstool-1.5.tar.gz
log "$tlstool_tar"
meta=$tmp/tlstool
mkdir -p "$meta"
fetch "$TLSTOOL_URL.asc" "$meta/asc"
if [ -n "$TLSTOOL_KEY_URL" ]; then
  fetch "$TLSTOOL_KEY_URL" "$meta/key"
else
  [ -f "$TLSTOOL_KEY_FILE" ] || die "Search Guard key not found: $TLSTOOL_KEY_FILE"
  cp "$TLSTOOL_KEY_FILE" "$meta/key"
fi
fetch_checked "$TLSTOOL_URL" "$tlstool_tar" 256 "$TLSTOOL_SHA256"
load_keys signatures/search-guard-tlstool-key.asc "$meta/key" tlstool "$TLSTOOL_KEY_FINGERPRINT"
check_signature "$tlstool_tar" "$staged" "$meta/asc" "$tmp/keys/tlstool.gpg" "$TLSTOOL_KEY_FINGERPRINT"
keep "$staged" "$tlstool_tar"
keep "$meta/asc" "signatures/$tlstool_tar.asc"
keep "$meta/key" signatures/search-guard-tlstool-key.asc

# --- Zulu 17 JRE ------------------------------------------------------------
if [ "$with_zulu" = true ]; then
  if [ "$target_os" != debian ]; then fetch_zulu rpm; fi
  if [ "$target_os" != el ]; then fetch_zulu deb; fi
fi

# --- Manifest ---------------------------------------------------------------
# SHA256SUMS lists only the files this run downloaded and checked, or found in
# the bundle with the right checksum. Check the copy on the other side with:
# sha256sum -c SHA256SUMS
log "SHA256SUMS"
LC_ALL=C sort -u "$tmp/verified" > "$tmp/listed"
(cd "$output" && find . -type f ! -name SHA256SUMS | sed 's|^\./||' | LC_ALL=C sort) > "$tmp/present"
LC_ALL=C comm -23 "$tmp/present" "$tmp/listed" > "$tmp/unlisted"
if [ -s "$tmp/unlisted" ]; then
  printf 'warning: this run did not download or check these files, so SHA256SUMS does not list them:\n' >&2
  sed 's/^/  /' "$tmp/unlisted" >&2
fi
(
  cd "$output"
  while read -r f; do
    printf '%s  %s\n' "$(digest 256 "$f")" "$f"
  done < "$tmp/listed" > "$tmp/SHA256SUMS"
  mv "$tmp/SHA256SUMS" SHA256SUMS
)

log "Bundle ready: $output ($(du -sh "$output" | awk '{print $1}'))"
