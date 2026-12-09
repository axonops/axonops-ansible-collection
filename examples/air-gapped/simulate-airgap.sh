#!/usr/bin/env bash
# Turn a disposable RHEL-family or Debian/Ubuntu test host into a simulated
# air-gapped host.
# Run it on the target as root, for example:
#
#   ssh root@test-host 'bash -s -- --dnf-repos' < simulate-airgap.sh
#   ssh root@test-host 'bash -s -- --apt-sources' < simulate-airgap.sh
#
# Outbound traffic is rejected except DNS, replies on established connections
# (your SSH session) and the package mirrors you allow, which stand in for an
# internal mirror. Inbound traffic is untouched. The nftables table is not
# persisted: reboot or run this script with --undo to remove it.
#
# Not for production hosts.
set -euo pipefail

TABLE=airgap
HOSTS_TAG="# airgap-mirror"

allow_hosts=()
centos_stream=false
dnf_repos=false
apt_sources=false
undo=false

usage() {
  cat <<EOF
Usage: simulate-airgap.sh [--allow HOST]... [--dnf-repos | --centos-stream] [--apt-sources] | --undo

  --allow HOST       allow HTTP(S) to HOST (repeatable): your OS package mirror
  --dnf-repos        pin every enabled dnf repository that uses a metalink or
                     mirrorlist to the mirror dnf picks now, and allow those
                     mirrors. Metalinks pick random mirrors that cannot be
                     allowlisted. Works on RHEL clones, CentOS Stream and EPEL.
  --centos-stream    point the CentOS Stream BaseOS, AppStream, extras-common
                     and EPEL repositories at mirror.stream.centos.org and
                     dl.fedoraproject.org, and allow both.
  --apt-sources      allow every mirror in the apt sources (Debian/Ubuntu)
  --undo             remove the firewall table and the pinned mirror addresses
  -h, --help         show this help
EOF
}

log() { printf '==> %s\n' "$*"; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

while [ $# -gt 0 ]; do
  case $1 in
    --allow)
      if [ $# -lt 2 ] || [ -z "$2" ]; then die "--allow needs a host"; fi
      allow_hosts+=("$2"); shift 2 ;;
    --centos-stream) centos_stream=true; shift ;;
    --dnf-repos) dnf_repos=true; shift ;;
    --apt-sources) apt_sources=true; shift ;;
    --undo) undo=true; shift ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; die "unknown option: $1" ;;
  esac
done

[ "$(id -u)" -eq 0 ] || die "run as root"
command -v nft >/dev/null || die "nft is required: install the nftables package"

if [ "$undo" = true ]; then
  nft delete table inet "$TABLE" 2>/dev/null || true
  sed -i "/${HOSTS_TAG}\$/d" /etc/hosts
  log "Removed the $TABLE table and pinned mirror addresses"
  exit 0
fi

# Rewrite metalink/mirrorlist to a fixed baseurl inside one [section].
set_baseurl() {
  local file=$1 section=$2 url=$3
  [ -f "$file" ] || die "$file not found"
  grep -q "^\[${section}\]" "$file" || die "[$section] not found in $file"
  sed -i "/^\[${section}\]/,/^\[/{s|^metalink=.*|baseurl=${url}|;s|^mirrorlist=.*|baseurl=${url}|}" "$file"
}

if [ "$centos_stream" = true ]; then
  # shellcheck disable=SC1091
  . /etc/os-release
  [ "${ID:-}" = centos ] || die "--centos-stream needs CentOS Stream (found ${ID:-unknown})"
  major=${VERSION_ID%%.*}
  [ -f /etc/yum.repos.d/epel.repo ] || die "install epel-release before cutting egress"
  epel_release=$major
  [ "$major" -ge 10 ] && epel_release="${major}s"
  log "Pinning CentOS Stream $major and EPEL repositories"
  set_baseurl /etc/yum.repos.d/centos.repo baseos "https://mirror.stream.centos.org/${major}-stream/BaseOS/\$basearch/os/"
  set_baseurl /etc/yum.repos.d/centos.repo appstream "https://mirror.stream.centos.org/${major}-stream/AppStream/\$basearch/os/"
  set_baseurl /etc/yum.repos.d/centos-addons.repo extras-common \
    "https://mirror.stream.centos.org/SIGs/${major}-stream/extras/\$basearch/extras-common/"
  set_baseurl /etc/yum.repos.d/epel.repo epel "https://dl.fedoraproject.org/pub/epel/${epel_release}/Everything/\$basearch/"
  allow_hosts+=(mirror.stream.centos.org dl.fedoraproject.org)
fi

if [ "$dnf_repos" = true ]; then
  command -v dnf >/dev/null || die "--dnf-repos needs dnf"
  log "Pinning enabled dnf repositories to their current mirror"
  mapfile -t repos < <(dnf -q repolist --enabled | awk 'NR > 1 {print $1}')
  [ ${#repos[@]} -gt 0 ] || die "no enabled dnf repositories"
  for repo in "${repos[@]}"; do
    # "Repo-baseurl : https://mirror.example/path/ (62 more)"
    url=$(dnf -q repoinfo "$repo" | awk '/^Repo-baseurl/ {print $3; exit}')
    [ -n "$url" ] || die "no baseurl for repository $repo"
    file=$(grep -l "^\[${repo}\]" /etc/yum.repos.d/*.repo | head -1)
    [ -n "$file" ] || die "no repository file defines [$repo]"
    set_baseurl "$file" "$repo" "$url"
    echo "    $repo -> $url"
    allow_hosts+=("$(echo "$url" | sed -nE 's|^[a-z]+://([^/:]+).*|\1|p')")
  done
fi

if [ "$apt_sources" = true ]; then
  command -v apt-get >/dev/null || die "--apt-sources needs apt"
  mapfile -t apt_hosts < <(
    { grep -hs '^URIs:' /etc/apt/sources.list.d/*.sources | sed 's/^URIs://' | tr ' ' '\n'
      grep -hsE '^deb(-src)? ' /etc/apt/sources.list /etc/apt/sources.list.d/*.list | grep -oE '[a-z]+://[^ ]+'
    } | sed -nE 's|^[a-z]+://([^/:]+).*|\1|p' | sort -u)
  [ ${#apt_hosts[@]} -gt 0 ] || die "no mirrors found in the apt sources"
  allow_hosts+=("${apt_hosts[@]}")
fi

[ ${#allow_hosts[@]} -gt 0 ] || die "nothing to allow: pass --allow HOST, --dnf-repos, --centos-stream or --apt-sources"
mapfile -t allow_hosts < <(printf '%s\n' "${allow_hosts[@]}" | sort -u)

# Pin each mirror to the addresses resolved now, so the allowlist cannot
# drift when a CDN hands out different addresses later.
sed -i "/${HOSTS_TAG}\$/d" /etc/hosts
mirror_ips=()
for host in "${allow_hosts[@]}"; do
  mapfile -t ips < <(getent ahostsv4 "$host" | awk '{print $1}' | sort -u)
  [ ${#ips[@]} -gt 0 ] || die "cannot resolve $host"
  echo "${ips[0]} $host $HOSTS_TAG" >> /etc/hosts
  mirror_ips+=("${ips[@]}")
done

mapfile -t resolvers < <(awk '/^nameserver/ && $2 ~ /^[0-9.]+$/ {print $2}' /etc/resolv.conf)
mapfile -t resolvers6 < <(awk '/^nameserver/ && $2 ~ /:/ {print $2}' /etc/resolv.conf)
[ ${#resolvers[@]} -gt 0 ] || [ ${#resolvers6[@]} -gt 0 ] || die "no nameserver in /etc/resolv.conf"

join() { local IFS=,; echo "$*"; }

log "Rejecting egress except DNS and: ${allow_hosts[*]}"
nft delete table inet "$TABLE" 2>/dev/null || true
nft -f - <<EOF
table inet $TABLE {
  set mirrors {
    type ipv4_addr
    elements = { $(join "${mirror_ips[@]}") }
  }
  chain output {
    type filter hook output priority 0; policy accept;
    oif lo accept
    ct state established,related accept
$([ ${#resolvers[@]} -gt 0 ] && echo "    ip daddr { $(join "${resolvers[@]}") } meta l4proto { tcp, udp } th dport 53 accept")
$([ ${#resolvers6[@]} -gt 0 ] && echo "    ip6 daddr { $(join "${resolvers6[@]}") } meta l4proto { tcp, udp } th dport 53 accept")
    ip daddr @mirrors tcp dport { 80, 443 } accept
    reject with icmpx admin-prohibited
  }
}
EOF

log "Refreshing the package cache through the allowed mirrors"
if command -v dnf >/dev/null; then
  dnf -q clean all
  dnf -q makecache
else
  apt-get -q update
fi

log "Probing destinations that must be blocked"
blocked=true
for url in https://packages.axonops.com/yum/ https://cdn.azul.com/ https://artifacts.opensearch.org/ \
           https://downloads.apache.org/ https://github.com/ https://pypi.org/; do
  if curl -s -m 5 -o /dev/null "$url"; then
    echo "    reachable  $url"; blocked=false
  else
    echo "    blocked    $url"
  fi
done
[ "$blocked" = true ] || die "some destinations are still reachable"
log "Host is air-gapped. Undo with: simulate-airgap.sh --undo"
